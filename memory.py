"""Shared game reader. Defaults are for Melee NTSC 1.02 (GALE01) in Dolphin.

Addresses and offsets follow the doldecomp/melee decompilation.
`read(address, size)` is injected so this can be tested without Dolphin.
"""
import csv
import math
import os
import struct
from collections import namedtuple

import melee

from di import Launch
import moves
from stats import NAMES, Stats

SCENE = 0x80479D30                # current game mode (u8)
FRAMES = 0x80479D60               # frames since this scene began (u32), the count Slippi uses too
CAMERA = 0x80452C68
CAMERA_SETUP = 0x8036A4A8         # the instruction every version of the widescreen code replaces with a jump
SLOTS, SLOT_SIZE = 0x80453080, 0xE90
STAGE_INFO = 0x8049E6C8
STAGE_KIND = STAGE_INFO + 0x88
ITEM_LISTS = 0x804D782C           # pointer to the game's object lists
ITEM_LIST = 9                     # which of them holds items
HITBOXES, HITBOX_SIZE = 0x5D4, 0x13C    # an item's four hitboxes
STAGE_POINTS, STAGE_LINES = 0x804D64B8, 0x804D64BC   # pointers to the stage collision
FIGHTER_HITBOXES, FIGHTER_HITBOX_SIZE = 0x914, 0x138    # the same layout as an item's, packed tighter
FLOOR_LINE = 0x83C                # fighter: the line last stood on
LINE_ENABLED, LINE_HIDDEN = 1 << 16, 1 << 18
COMMON = 0x804D6554               # pointer to the game's shared physics constants

# Allow-list, so anything unknown (including Slippi online, mode 8) draws nothing.
OFFLINE_MODES = {0x02: "versus", 0x0E: "debug/replay", 0x1C: "training", 0x2B: "event"}
LEDGES = {0x0A: 56.0, 0x0C: 63.35, 0x10: 87.75, 0x1C: 77.27, 0x24: 68.4, 0x25: 85.57}

Camera = namedtuple("Camera", "eye interest fov wide", defaults=(False,))
UnknownAction = namedtuple("UnknownAction", "value name")

# Offsets into the fighter struct (ftCo_DatAttrs starts at 0x110).
ATTRIBUTES = {
    "walk": 0x118, "friction": 0x128, "dash": 0x12C, "run": 0x138, "squat": 0x148,
    "full_vy": 0x150, "hop_vy": 0x15C, "dj_mult": 0x160, "max_jumps": 0x168,
    "gravity": 0x16C, "fall": 0x170, "air_accel": 0x178, "air_speed": 0x17C,
    "fast_fall": 0x184, "ledge_vx": 0x1B8, "ledge_vy": 0x1BC, "land": 0x1F4,
    "nair": 0x1F8, "fair": 0x1FC, "bair": 0x200, "uair": 0x204, "dair": 0x208,
}
assert set(ATTRIBUTES) == set(NAMES)

with open(os.path.join(os.path.dirname(melee.__file__), "actiondata.csv")) as f:
    ZERO_INDEXED = {(int(r["character"]), int(r["action"]))
                    for r in csv.DictReader(f) if r["zeroindex"] == "True"}


class Melee:
    # GameCube layout. The native reader overrides the fields that move on x64.
    SCENE, FRAMES, SLOTS, SLOT_SIZE = SCENE, FRAMES, SLOTS, SLOT_SIZE
    STAGE_INFO, STAGE_KIND, COMMON = STAGE_INFO, STAGE_KIND, COMMON
    STAGE_LINES, STAGE_POINTS, ITEM_LISTS = STAGE_LINES, STAGE_POINTS, ITEM_LISTS
    FLOOR_LINE, HITBOXES, HITBOX_SIZE = FLOOR_LINE, HITBOXES, HITBOX_SIZE
    FIGHTER_HITBOXES, FIGHTER_HITBOX_SIZE = FIGHTER_HITBOXES, FIGHTER_HITBOX_SIZE
    ptr_size, line_stride, attr_shift = 4, 8, 0
    user_data, skeleton, sibling, child, joint_anim = 0x2C, 0x28, 8, 16, 0x7C
    hit_pos, owner, item_pos, item_vel, item_life = 0x4C, 0x518, 0x4C, 0x40, 0xD44
    kind, motion, facing = 0x04, 0x10, 0x2C
    position, velocity, knockback = 0xB0, 0x80, 0x8C
    ground_air, ground_speed, stick = 0xE0, 0xEC, 0x620
    ecb, animation_frame, animation_rate = 0x794, 0x894, 0x89C
    percent, hitlag, jumps_used, hitstun = 0x1830, 0x195C, 0x1968, 0x2340

    def __init__(self, read):
        self.read = read

    def attribute(self, fp, offset, fmt="f"):
        return struct.unpack(">" + fmt, self.read(fp + self.attr_shift + offset, 4))[0]

    def u8(self, a):
        return self.read(a, 1)[0]

    def u32(self, a):
        return struct.unpack(">I", self.read(a, 4))[0]

    pointer = u32

    def floats(self, a, n=1):
        return struct.unpack(f">{n}f", self.read(a, 4 * n))

    disc_floats = floats   # DISC_STRUCT data stays big-endian on both platforms

    @staticmethod
    def valid(ptr):
        return 0x80000000 <= ptr < 0x81800000 - 0x3000

    def mode(self):
        return self.u8(self.SCENE)

    def frames(self):
        return self.u32(self.FRAMES)

    def camera(self):
        if not self.valid(self.u32(CAMERA)):
            return None
        ix, iy, iz = self.floats(CAMERA + 0x14, 3)
        ex, ey, ez = self.floats(CAMERA + 0x2C, 3)
        fov, = self.floats(CAMERA + 0x44)
        tx, ty = self.floats(CAMERA + 0x84, 2)        # screen shake etc.
        if not 1 < fov < 170:
            return None
        return Camera((ex + tx, ey + ty, ez), (ix + tx, iy + ty, iz), fov,
                      wide=self.u32(CAMERA_SETUP) >> 26 == 18)

    def player(self, port, follower=False):
        """PlayerState for port 1-4, or None if there is no live fighter.

        follower: the second Ice Climber instead of the one being controlled.
        """
        fp = self.fighter(port, follower)
        if fp is None:
            return None
        try:
            char = melee.Character(self.u32(fp + self.kind))
        except ValueError:
            return None
        action_id = self.u32(fp + self.motion)
        try:
            action = melee.Action(action_id)
        except ValueError:
            action = UnknownAction(action_id, f"ACTION_{action_id}")
        x, y = self.floats(fp + self.position, 2)
        vx, vy = self.floats(fp + self.velocity, 2)
        recorded = (moves.REST_ALIASES.get(action_id, action_id)
                    if char == melee.Character.JIGGLYPUFF else action_id)
        frame = int(self.floats(fp + self.animation_frame)[0]) + ((char.value, recorded) in ZERO_INDEXED)
        ledge = LEDGES.get(self.u32(self.STAGE_KIND))
        return melee.PlayerState(
            character=char, action=action, action_frame=frame,
            position=melee.gamestate.Position(x, y),
            facing=self.floats(fp + self.facing)[0] > 0,
            on_ground=self.u32(fp + self.ground_air) == 0,
            speed_air_x_self=vx, speed_y_self=vy,
            speed_ground_x_self=self.floats(fp + self.ground_speed)[0],
            hitlag_left=int(self.floats(fp + self.hitlag)[0]),
            hitstun_frames_left=int(self.floats(fp + self.hitstun)[0]) if 75 <= action_id <= 91 else 0,
            off_stage=ledge is not None and abs(x) > ledge,
            percent=self.floats(fp + self.percent)[0],
            jumps_left=max(int(self.stats_at(fp).max_jumps) - self.u8(fp + self.jumps_used), 0),
        )

    def fighter(self, port, follower=False):
        """Address of the port's active fighter (or of Nana), or None."""
        slot = self.SLOTS + self.SLOT_SIZE * (port - 1)
        active = self.u8(slot + 0x0C) & 1
        if follower:
            # Sheik and Zelda also fill both places, so only Nana counts as a follower.
            other = self.pointer(slot + 0xB0 + self.ptr_size * (active ^ 1))
            if not self.valid(other) or not self.valid(self.pointer(other + self.user_data)):
                return None
            fp = self.pointer(other + self.user_data)
            if self.pointer(fp) != other or self.u32(fp + self.kind) != melee.Character.NANA.value:
                return None
            return fp
        gobj = self.pointer(slot + 0xB0 + self.ptr_size * active)
        if not self.valid(gobj):
            return None
        fp = self.pointer(gobj + self.user_data)
        if not self.valid(fp) or self.pointer(fp) != gobj:     # fighter must point back
            return None
        return fp

    def shield_stun(self, port, follower=False):
        """Frames of shieldstun left, not counting hitlag.

        The game speeds the shield-hit animation up or down to last exactly as long as the stun,
        so what is left of the animation is what is left of the stun.
        """
        fp = self.fighter(port, follower)
        if fp is None or self.u32(fp + self.motion) != 181:
            return 0
        rate, now = self.floats(fp + self.animation_rate)[0], self.floats(fp + self.animation_frame)[0]
        gobj = self.pointer(fp)
        pending, seen = [self.pointer(gobj + self.skeleton)], 0       # the skeleton, searched as the game does
        while pending and seen < 200 and rate > 0:
            joint = pending.pop()
            seen += 1
            if not self.valid(joint):
                continue
            animation = self.pointer(joint + self.joint_anim)
            if self.valid(animation):
                frames = (self.floats(animation + 0x0C)[0] + 0.1 - now) / rate
                return math.ceil(frames - 0.01) if 0 < frames < 60 else 0
            pending += [self.pointer(joint + self.sibling), self.pointer(joint + self.child)]     # child goes first
        return 0

    def floor_edges(self, port, follower=False):
        """(left, right) ends of the surface a grounded fighter is on, or None.

        Read from the live collision data, so moving platforms are where they are now.
        """
        fp = self.fighter(port, follower)
        if fp is None or self.u32(fp + self.ground_air) != 0:
            return None
        points, lines = self.pointer(self.STAGE_POINTS), self.pointer(self.STAGE_LINES)
        start = self.u32(fp + self.FLOOR_LINE)
        if not (self.valid(points) and self.valid(lines) and start < 1536):
            return None

        def line(i):
            """(address of the line's data, flags), or None if it is not usable."""
            address = lines + self.line_stride * i
            inner, flags = self.pointer(address), self.u32(address + self.ptr_size)
            if not self.valid(inner) or not flags & LINE_ENABLED or flags & LINE_HIDDEN:
                return None
            return inner, flags

        def point(inner, end):                    # end 0 is a floor's left, 1 its right
            index = struct.unpack(">H", self.read(inner + 2 * end, 2))[0]
            return self.floats(points + 0x18 * index + 8, 2)

        first = line(start)
        if first is None:
            return None
        edges = []
        for end, links in ((0, (8, 4)), (1, (10, 6))):     # walk left, then right
            inner, flags = first
            for _ in range(32):                   # a floor can be several joined lines
                for offset in links:
                    i = struct.unpack(">h", self.read(inner + offset, 2))[0]
                    other = line(i) if 0 <= i < 1536 else None
                    if other is None:
                        continue
                    a, b = point(inner, end), point(other[0], 1 - end)
                    joined = (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 < 4
                    if joined or offset == links[1]:
                        break
                else:
                    break
                if other[1] & 0xF != flags & 0xF:          # a wall or ceiling: this is the edge
                    break
                inner, flags = other
            edges.append(point(inner, end)[0])
        left, right = edges
        return (left, right) if left < right else None

    def hitboxes(self, port, follower=False):
        """A fighter's hitboxes that are out right now, in stage coordinates: ((x, y, radius), ...)."""
        fp = self.fighter(port, follower)
        if fp is None:
            return ()
        out, (cx, cy) = [], self.floats(fp + self.position, 2)
        for k in range(4):
            box = fp + self.FIGHTER_HITBOXES + k * self.FIGHTER_HITBOX_SIZE
            if 0 < self.u32(box) <= 4:
                (radius,), (x, y) = self.floats(box + 0x1C), self.floats(box + self.hit_pos, 2)
                if 0 < radius < 60 and abs(x - cx) < 100 and abs(y - cy) < 100:
                    out.append((x, y, radius))
        return tuple(out)

    def projectiles(self, port):
        """This port's items that can hit right now.

        Each is (id, x, y, vx, vy, frames of life or None, ((x, y, radius), ...)).
        """
        fp = self.fighter(port)
        lists = self.pointer(self.ITEM_LISTS)
        if fp is None or not self.valid(lists):
            return []
        owners = {fp, self.fighter(port, follower=True)}
        out, gobj, seen = [], self.pointer(lists + self.ptr_size * ITEM_LIST), 0
        while self.valid(gobj) and seen < 64:
            seen += 1
            item = self.pointer(gobj + self.user_data)
            if self.valid(item):
                owner = self.pointer(item + self.owner)
                if self.valid(owner) and self.pointer(owner + self.user_data) in owners:
                    boxes = []
                    for k in range(4):
                        box = item + self.HITBOXES + k * self.HITBOX_SIZE
                        if not 0 < self.u32(box) <= 4:          # switched off
                            continue
                        radius = self.floats(box + 0x1C)[0]
                        x, y = self.floats(box + self.hit_pos, 2)
                        if 0 < radius < 60 and abs(x) < 1000 and abs(y) < 1000:
                            boxes.append((x, y, radius))
                    if boxes:
                        x, y = self.floats(item + self.item_pos, 2)
                        vx, vy = self.floats(item + self.item_vel, 2)
                        life = self.floats(item + self.item_life)[0]
                        out.append((gobj, x, y, vx, vy, life if 0 < life < 1000 else None,
                                    tuple(boxes)))
            gobj = self.pointer(gobj + 0x08)
        return out

    def launch(self, port):
        """What is needed to predict the flight of a character in hitstun, or None."""
        fp = self.fighter(port)
        if fp is None or not 75 <= self.u32(fp + self.motion) <= 91 or self.u32(fp + self.ground_air) == 0:
            return None                                    # not damaged, or on the ground
        hitstun = self.floats(fp + self.hitstun)[0]
        if not 0 < hitstun < 1000:
            return None
        decay, degrees, min_stick, asdi, ko_speed = 0.051, 18.0, 0.7, 3.0, 2.4
        common = self.pointer(self.COMMON)
        if self.valid(common):
            decay, degrees = self.disc_floats(common + 0x204)[0], self.disc_floats(common + 0x1A8)[0]
            min_stick, asdi = self.disc_floats(common + 0x4B0)[0], self.disc_floats(common + 0x4BC)[0]
            ko_speed = self.disc_floats(common + 0x4F0)[0]
        return Launch(*self.floats(fp + self.position, 2), *self.floats(fp + self.velocity, 2),
                      *self.floats(fp + self.knockback, 2), *self.floats(fp + self.stick, 2),
                      self.floats(fp + self.hitlag)[0], hitstun,
                      self.attribute(fp, 0x16C), self.attribute(fp, 0x170),
                      self.attribute(fp, 0x180), decay, degrees, min_stick, asdi,
                      LEDGES.get(self.u32(self.STAGE_KIND)),
                      tuple(self.floats(fp + self.ecb + 8 * i, 2) for i in range(4)),
                      self.blast_zone(), ko_speed)

    def blast_zone(self):
        """(left, right, top, bottom) of the current stage, or None."""
        dx, dy = self.floats(self.STAGE_INFO + 0x10, 2)         # the camera offset moves it too
        left, right, top, bottom = self.floats(self.STAGE_INFO + 0x74, 4)
        if not (left < right and bottom < top):
            return None
        return (left + dx, right + dx, top + dy, bottom + dy)

    def stats_at(self, fp):
        """This character's movement values, straight from the game."""
        values = {}
        for name, offset in ATTRIBUTES.items():
            if name == "max_jumps":
                values[name] = self.attribute(fp, offset, "I")
            else:
                values[name] = self.attribute(fp, offset)
        for name in ("squat", "land", "nair", "fair", "bair", "uair", "dair"):
            values[name] = int(round(values[name]))
        values["air_accel"] += self.attribute(fp, 0x174)        # stick part + base part
        return Stats(**values)
