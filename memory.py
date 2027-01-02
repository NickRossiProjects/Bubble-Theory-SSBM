"""Read what the overlay needs from Melee NTSC 1.02 (GALE01) memory.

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
import kill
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
TEAMS = 0x8046DB70                # whether this match is played in teams (u8), in the rules it was started with
COMMON = 0x804D6554               # pointer to the game's shared physics constants

# Allow-list, so anything unknown (including Slippi online, mode 8) draws nothing.
OFFLINE_MODES = {0x02: "versus", 0x0E: "debug/replay", 0x1C: "training", 0x2B: "event"}
LEDGES = {0x0A: 56.0, 0x0C: 63.35, 0x10: 87.75, 0x1C: 77.27, 0x24: 68.4, 0x25: 85.57}

TEAM_NAMES = "red", "blue", "green"

Camera = namedtuple("Camera", "eye interest fov wide", defaults=(False,))
UnknownAction = namedtuple("UnknownAction", "value name")

# Offsets into the fighter struct (ftCo_DatAttrs starts at 0x110).
ATTRIBUTES = {
    "walk": 0x118, "friction": 0x128, "dash": 0x12C, "run": 0x138, "squat": 0x148,
    "full_vy": 0x150, "hop_vy": 0x15C, "dj_mult": 0x160, "max_jumps": 0x168,
    "gravity": 0x16C, "fall": 0x170, "air_accel": 0x178, "air_speed": 0x17C,
    "fast_fall": 0x184, "ledge_vx": 0x1B8, "ledge_vy": 0x1BC, "land": 0x1F4,
    "jump_x": 0x14C, "jump_carry": 0x154, "jump_x_max": 0x158, "jump_x_air": 0x164, "air_friction": 0x180,
    "nair": 0x1F8, "fair": 0x1FC, "bair": 0x200, "uair": 0x204, "dair": 0x208,
}
assert set(ATTRIBUTES) == set(NAMES)

with open(os.path.join(os.path.dirname(melee.__file__), "actiondata.csv")) as f:
    ZERO_INDEXED = {(int(r["character"]), int(r["action"]))
                    for r in csv.DictReader(f) if r["zeroindex"] == "True"}


def sane(*values, limit=2000):
    """Whether these could be real. While a stage loads, the game's memory holds leftovers of anything."""
    return all(abs(v) < limit for v in values)                 # not true of NaN either


class Fighter(melee.PlayerState):
    """A character as read from the game, with what melee.PlayerState has no room for."""
    lag_left = None            # frames until a laggy landing or a throw is over
    jump_frames = None         # Peach, Ness and Yoshi: frames of their double jump so far
    jump_wait = None           # Jigglypuff and Kirby: frames until they can jump again, during a midair jump


class Melee:
    def __init__(self, read):
        self.read = read
        self.tried = None          # when that last failed
        self.scripts = {}          # {where a character's moves are in memory: see strikes()}

    def u8(self, a):
        return self.read(a, 1)[0]

    def u32(self, a):
        return struct.unpack(">I", self.read(a, 4))[0]

    def floats(self, a, n=1):
        return struct.unpack(f">{n}f", self.read(a, 4 * n))

    @staticmethod
    def valid(ptr):
        return 0x80000000 <= ptr < 0x81800000 - 0x3000

    def mode(self):
        return self.u8(SCENE)

    def frames(self):
        return self.u32(FRAMES)

    def camera(self):
        if not self.valid(self.u32(CAMERA)):
            return None
        ix, iy, iz = self.floats(CAMERA + 0x14, 3)
        ex, ey, ez = self.floats(CAMERA + 0x2C, 3)
        fov, = self.floats(CAMERA + 0x44)
        tx, ty = self.floats(CAMERA + 0x84, 2)        # screen shake etc.
        if not 1 < fov < 170 or not sane(ix, iy, iz, ex, ey, ez, tx, ty, limit=20000):
            return None
        if ez < 1 or math.hypot(ex - ix, ez - iz) < 1:         # level with the players, or not looking anywhere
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
            char = melee.Character(self.u32(fp + 0x04))
        except ValueError:
            return None
        action_id = self.u32(fp + 0x10)
        try:
            action = melee.Action(action_id)
        except ValueError:
            action = UnknownAction(action_id, f"ACTION_{action_id}")
        x, y = self.floats(fp + 0xB0, 2)
        vx, vy = self.floats(fp + 0x80, 2)
        recorded = (moves.REST_ALIASES.get(action_id, action_id)
                    if char == melee.Character.JIGGLYPUFF else action_id)
        shown, _, rate = self.floats(fp + 0x894, 3)
        values, ground, (percent, hitlag, hitstun) = self.stats_at(fp), self.floats(fp + 0xEC)[0], (
            self.floats(fp + at)[0] for at in (0x1830, 0x195C, 0x2340))
        if not (values and sane(x, y, shown, percent, hitlag) and sane(vx, vy, ground, limit=200)):
            return None
        frame = int(shown) + ((char.value, recorded) in ZERO_INDEXED)
        ledge = LEDGES.get(self.u32(STAGE_KIND))
        player = Fighter(
            character=char, action=action, action_frame=frame,
            position=melee.gamestate.Position(x, y),
            facing=self.floats(fp + 0x2C)[0] > 0,
            on_ground=self.u32(fp + 0xE0) == 0,
            speed_air_x_self=vx, speed_y_self=vy,
            speed_ground_x_self=ground,
            hitlag_left=int(hitlag),
            hitstun_frames_left=int(hitstun) if 75 <= action_id <= 91 and sane(hitstun) else 0,
            off_stage=ledge is not None and abs(x) > ledge,
            percent=percent,
            jumps_left=max(int(values.max_jumps) - self.u8(fp + 0x1968), 0),
        )
        if 0.1 < rate < 40:
            if action_id in moves.LAGGY_LANDINGS:          # played faster or slower, to last as long as the lag
                player.lag_left = max(round((moves.LANDING_FRAMES - shown) / rate), 0)
            elif action_id in moves.THROWS and char in moves.THROW_LENGTH:
                player.lag_left = moves.throw_left(char, action_id, shown, rate)
        if char in moves.JUMP_ANIMATION and action_id in moves.DOUBLE_JUMPING:
            player.jump_frames = int(shown) + 1
        if char in moves.MULTIJUMPERS and action_id in moves.MULTIJUMP:
            ready = self.u32(fp + 0x2200)                  # set by the animation
            player.jump_wait = 1 if ready else max(moves.JUMP_AGAIN - int(shown), 1)
        return player

    def teams(self, ports):
        """{port: "red", "blue" or "green"} for those of these ports that are playing, or {} if it is not a teams match."""
        if self.u8(TEAMS) != 1:
            return {}
        found = {port: self.u8(fp + 0x61B) for port in ports if (fp := self.fighter(port))}
        return {port: TEAM_NAMES[team] for port, team in found.items()} if all(t < 3 for t in found.values()) else {}

    def fighter(self, port, follower=False):
        """Address of the port's active fighter (or of Nana), or None."""
        slot = SLOTS + SLOT_SIZE * (port - 1)
        active = self.u8(slot + 0x0C) & 1
        if follower:
            # Sheik and Zelda also fill both places, so only Nana counts as a follower.
            other = self.u32(slot + 0xB0 + 4 * (active ^ 1))
            if not self.valid(other) or not self.valid(self.u32(other + 0x2C)):
                return None
            fp = self.u32(other + 0x2C)
            if self.u32(fp) != other or self.u32(fp + 0x04) != melee.Character.NANA.value:
                return None
            return fp
        gobj = self.u32(slot + 0xB0 + 4 * active)
        if not self.valid(gobj):
            return None
        fp = self.u32(gobj + 0x2C)
        if not self.valid(fp) or self.u32(fp) != gobj:     # fighter must point back
            return None
        return fp

    def shield_stun(self, port, follower=False):
        """Frames of shieldstun left, not counting hitlag.

        The game speeds the shield-hit animation up or down to last exactly as long as the stun,
        so what is left of the animation is what is left of the stun.
        """
        fp = self.fighter(port, follower)
        if fp is None or self.u32(fp + 0x10) != 181:
            return 0
        rate, now = self.floats(fp + 0x89C)[0], self.floats(fp + 0x894)[0]
        gobj = self.u32(fp)
        pending, seen = [self.u32(gobj + 0x28)], 0       # the skeleton, searched as the game does
        while pending and seen < 200 and rate > 0:
            joint = pending.pop()
            seen += 1
            if not self.valid(joint):
                continue
            animation = self.u32(joint + 0x7C)
            if self.valid(animation):
                frames = (self.floats(animation + 0x0C)[0] + 0.1 - now) / rate
                return math.ceil(frames - 0.01) if 0 < frames < 60 else 0
            pending += [self.u32(joint + 0x08), self.u32(joint + 0x10)]     # child goes first
        return 0

    def floor_edges(self, port, follower=False):
        """(left, right) ends of the surface a grounded fighter is on, or None.

        Read from the live collision data, so moving platforms are where they are now.
        """
        fp = self.fighter(port, follower)
        if fp is None or self.u32(fp + 0xE0) != 0:
            return None
        points, lines = self.u32(STAGE_POINTS), self.u32(STAGE_LINES)
        start = self.u32(fp + FLOOR_LINE)
        if not (self.valid(points) and self.valid(lines) and start < 1536):
            return None

        def line(i):
            """(address of the line's data, flags), or None if it is not usable."""
            inner, flags = self.u32(lines + 8 * i), self.u32(lines + 8 * i + 4)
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
        return (left, right) if left < right and sane(left, right) else None

    def hitboxes(self, port, follower=False):
        """A fighter's hitboxes that are out right now, in stage coordinates: ((x, y, radius), ...)."""
        fp = self.fighter(port, follower)
        if fp is None:
            return ()
        out, (cx, cy) = [], self.floats(fp + 0xB0, 2)
        for k in range(4):
            box = fp + FIGHTER_HITBOXES + k * FIGHTER_HITBOX_SIZE
            if 0 < self.u32(box) <= 4:
                (radius,), (x, y) = self.floats(box + 0x1C), self.floats(box + 0x4C, 2)
                if 0 < radius < 60 and abs(x - cx) < 100 and abs(y - cy) < 100:
                    out.append((x, y, radius))
        return tuple(out)

    def projectiles(self, port):
        """This port's items that can hit right now.

        Each is (id, x, y, vx, vy, frames of life or None, ((x, y, radius), ...)).
        """
        fp = self.fighter(port)
        lists = self.u32(ITEM_LISTS)
        if fp is None or not self.valid(lists):
            return []
        owners = {fp, self.fighter(port, follower=True)}
        out, gobj, seen = [], self.u32(lists + 4 * ITEM_LIST), 0
        while self.valid(gobj) and seen < 64:
            seen += 1
            item = self.u32(gobj + 0x2C)
            if self.valid(item):
                owner = self.u32(item + 0x518)
                if self.valid(owner) and self.u32(owner + 0x2C) in owners:
                    boxes = []
                    for k in range(4):
                        box = item + HITBOXES + k * HITBOX_SIZE
                        if not 0 < self.u32(box) <= 4:          # switched off
                            continue
                        radius = self.floats(box + 0x1C)[0]
                        x, y = self.floats(box + 0x4C, 2)
                        if 0 < radius < 60 and sane(x, y, limit=1000):
                            boxes.append((x, y, radius))
                    if boxes:
                        x, y = self.floats(item + 0x4C, 2)
                        vx, vy = self.floats(item + 0x40, 2)
                        life = self.floats(item + 0xD44)[0]
                        if sane(x, y, limit=1000) and sane(vx, vy, limit=200):
                            out.append((gobj, x, y, vx, vy, life if 0 < life < 1000 else None, tuple(boxes)))
            gobj = self.u32(gobj + 0x08)
        return out

    def sticks(self, port):
        """The control stick on this frame and on the one before, or None."""
        fp = self.fighter(port)
        if fp is None:
            return None
        now = self.floats(fp + 0x620, 4)
        return (now[:2], now[2:]) if sane(*now, limit=2) else None

    def launch(self, port, sliding=False):
        """What is needed to predict the flight of a character in hitstun, or None.

        sliding: also for a hit that leaves them standing.
        """
        fp = self.fighter(port)
        if fp is None or not 75 <= self.u32(fp + 0x10) <= 91:
            return None                                    # not damaged
        standing = self.u32(fp + 0xE0) == 0
        if standing and not sliding:
            return None
        hitstun = self.floats(fp + 0x2340)[0]
        if not 0 < hitstun < 1000:
            return None
        decay, degrees, min_stick, asdi, ko_speed, rub = 0.051, 18.0, 0.7, 3.0, 2.4, 1.0
        common = self.u32(COMMON)
        if self.valid(common):
            decay, degrees = self.floats(common + 0x204)[0], self.floats(common + 0x1A8)[0]
            min_stick, asdi = self.floats(common + 0x4B0)[0], self.floats(common + 0x4BC)[0]
            ko_speed, rub = self.floats(common + 0x4F0)[0], self.floats(common + 0x200)[0]
        ground = None
        if standing:
            speed = self.floats(fp + 0xF0)[0] or self.floats(fp + 0x8C)[0]
            ground = (speed, self.floats(fp + 0x128)[0] * rub,
                      *(self.floor_edges(port) or (-math.inf, math.inf)))
        launch = Launch(*self.floats(fp + 0xB0, 2), *self.floats(fp + 0x80, 2),
                      *self.floats(fp + 0x8C, 2), *self.floats(fp + 0x620, 2),
                      self.floats(fp + 0x195C)[0], hitstun,
                      self.floats(fp + 0x16C)[0], self.floats(fp + 0x170)[0],
                      self.floats(fp + 0x180)[0], decay, degrees, min_stick, asdi,
                      LEDGES.get(self.u32(STAGE_KIND)),
                      tuple(self.floats(fp + 0x794 + 8 * i, 2) for i in range(4)),
                      self.blast_zone(), ko_speed, ground)
        numbers = (*launch[:17], ko_speed, *(v for point in launch.ecb for v in point), *(ground or ())[:2])
        return launch if sane(*numbers) and sane(launch.kbx, launch.kby, launch.vx, launch.vy, limit=200) else None

    def rules(self):
        """The constants that decide how far a hit sends someone, or None."""
        common = self.u32(COMMON)
        if not self.valid(common):
            return None
        f = lambda at, n=1: self.floats(common + at, n)
        rules = kill.Rules(*f(0xF4, 2), self.u32(common + 0xFC), *f(0x100), *f(0x108), *f(0x110, 5), *f(0x144, 5)[:4],
                           *f(0x154), *f(0x160), *f(0x1E8, 2), self.u32(common + 0x7E8), self.u32(common + 0x7EC))
        good = sane(*rules, limit=10000) and min(rules.weight_scale, rules.weight_top, rules.speed, rules.most, rules.per_percent,
                                                 rules.per_damage, rules.scale, rules.stun) > 0
        return rules if good else None

    def victim(self, port, follower=False):
        """What decides where a hit would send this character, or None."""
        fp, blast, common = self.fighter(port, follower), self.blast_zone(), self.u32(COMMON)
        if fp is None or blast is None or not self.valid(common):
            return None
        one = lambda at: self.floats(at)[0]
        foot = self.floats(fp + 0x794 + 8, 2)[1]                      # the lowest point of the collision box
        victim = kill.Victim(one(fp + 0x1830), one(fp + 0x198), one(fp + 0x16C), one(fp + 0x170), one(fp + 0x180),
                             LEDGES.get(self.u32(STAGE_KIND)), foot, blast, one(common + 0x4F0), one(common + 0x204),
                             one(common + 0x1A8), *self.floats(fp + 0x8C, 2), self.u32(fp + 0x18AC))
        numbers = (*victim[:5], foot, *victim[8:13])
        return victim if sane(*numbers) and victim.weight > 0 and victim.decay > 0 and victim.since < 1 << 31 else None

    def stale(self, port):
        """The moves of this port that last hit, by the game's numbers, newest first."""
        table = SLOTS + SLOT_SIZE * (port - 1) + 0xBC
        now = self.u32(table)
        if now > 9:
            return ()
        queue = [self.u32(table + 4 + 4 * ((now - 1 - k) % 10)) >> 16 for k in range(9)]
        return tuple(queue[:queue.index(0)] if 0 in queue else queue)

    def strikes(self, port, follower=False):
        """{state: its hitboxes, see kill.Strike} of everything this character can do, from the moves as the game has them.

        Read once for each character. {} until it can be.
        """
        fp = self.fighter(port, follower)
        if fp is None:
            return {}
        kind, first, shared, own, scripts = (self.u32(fp + at) for at in (0x04, 0x18, 0x1C, 0x20, 0x24))
        key = kind, shared, own, scripts
        if key in self.scripts:
            return self.scripts[key]
        now = self.frames()
        if first != 341 or not all(self.valid(a) for a in key[1:]) or self.tried is not None and 0 <= now - self.tried < 60:
            return {}
        try:
            states = moves.states_of(melee.Character(kind))
        except ValueError:
            return {}
        found = {}
        for state in states:
            entry = own + 0x20 * (state - first) if state >= first else shared + 0x20 * state
            animation = self.u32(entry)
            if animation < 1000:                                      # not the "none" there also is
                made = kill.read_script(self.u32, self.u32(scripts + 0x18 * animation + 0x0C), state, self.u8(entry + 8))
                if made and all(s.damage <= 100 and s.angle <= 361 and 0 < s.size < 60 for s in made):
                    found[state] = made
        for state, source in moves.HITBOX_FROM.get(melee.Character(kind), {}).items():
            if source in found:
                found.setdefault(state, tuple(s._replace(action=state, start=0, end=kill.FOREVER) for s in found[source][:1]))
        if len(found) >= 10:                                          # fewer: still loading, or not what it looks like
            self.scripts[key] = found
            return found
        self.tried = now
        return {}

    def charged(self, port, follower=False):
        """strikes() as strong as they would be right now: with the charge held or saved up, which is not in the moves themselves."""
        strikes, fp = self.strikes(port, follower), self.fighter(port, follower)
        if not strikes:
            return strikes
        char, state = melee.Character(self.u32(fp + 0x04)), self.u32(fp + 0x10)
        own = self.u32(fp + 0x2D4)                                    # this character's own numbers
        whole = lambda a: struct.unpack(">i", self.read(a, 4))[0]
        held, changed = whole(fp + 0x2340), {}
        if moves.move_key(char, (state,)) in ("fsmash", "usmash", "dsmash") and self.u32(fp + 0x2114) in (2, 3):
            frames, most, times = self.floats(fp + 0x2118, 3)         # charging, or just let go
            if 0 <= frames <= most <= 600 and 1 <= times < 10:
                changed[state] = lambda s: s.damage * ((times - 1) * frames / max(most, 1) + 1)
        if self.valid(own):
            if char in (melee.Character.MARTH, melee.Character.ROY):
                loops, base, more = (whole(own + 4 * k) for k in range(3))
                held = held if 341 <= state <= 348 and 0 <= held < 10000 else 0
                full = state in (344, 348) or held > loops * 30       # that one has a state, and a strength, of its own
                changed.update(dict.fromkeys((343, 347), None if full else lambda s: base + held // 30 * more))
                if not full:
                    changed.update(dict.fromkeys((344, 348)))
            elif char == melee.Character.DK:
                most, more = whole(own + 0x2C), whole(own + 0x30)
                swings = whole(fp + 0x234C) if state in (372, 377) else whole(fp + 0x222C)
                full = state in (373, 378) or swings >= most
                changed.update(dict.fromkeys((372, 377), None if full else lambda s: s.damage + max(swings, 0) * more))
                if not full:
                    changed.update(dict.fromkeys((373, 378)))
            elif char in moves.HITBOX_FROM:                           # Green Missile and Skull Bash
                base, more = self.floats(own + (0x10 if char == melee.Character.LUIGI else 0x28), 2)
                last = 354 if char == melee.Character.LUIGI else 352
                held = held if 343 <= state <= last and 0 <= held < 1000 else 0
                if sane(base, more, limit=100):
                    changed.update(dict.fromkeys((345, 347, 350, 351, 352, 353), lambda s: base + held * more))
        if char in moves.BY_SPEED:
            out = {k: self.u32(box + 8) for k in range(4) for box in (fp + FIGHTER_HITBOXES + k * FIGHTER_HITBOX_SIZE,)
                   if 0 < self.u32(box) <= 4}
            changed.update(dict.fromkeys(moves.BY_SPEED[char]))
            if state in moves.BY_SPEED[char] and out:
                changed[state] = lambda s: out.get(s.box, s.damage)
        now = dict(strikes)
        for state, stronger in changed.items():
            made = now.pop(state, None)
            if made and stronger:
                now[state] = tuple(s._replace(damage=int(d)) if 0 < (d := stronger(s)) <= 200 else s for s in made)
        return now

    def striking(self, port, follower=False):
        """{number: (angle, growth, fixed, base)} of the hitboxes this character has out right now."""
        fp = self.fighter(port, follower)
        boxes = [] if fp is None else [(k, fp + FIGHTER_HITBOXES + k * FIGHTER_HITBOX_SIZE) for k in range(4)]
        return {k: tuple(self.u32(box + 0x20 + 4 * i) for i in range(4)) for k, box in boxes if 0 < self.u32(box) <= 4}

    def blast_zone(self):
        """(left, right, top, bottom) of the current stage, or None."""
        dx, dy = self.floats(STAGE_INFO + 0x10, 2)         # the camera offset moves it too
        left, right, top, bottom = self.floats(STAGE_INFO + 0x74, 4)
        if not (left < right and bottom < top and sane(left, right, top, bottom, dx, dy)):
            return None
        return (left + dx, right + dx, top + dy, bottom + dy)

    def stats_at(self, fp):
        """This character's movement values, straight from the game, or None if they cannot be."""
        values = {}
        for name, offset in ATTRIBUTES.items():
            if name == "max_jumps":
                values[name] = self.u32(fp + offset)
            else:
                values[name] = self.floats(fp + offset)[0]
        jumps = values["max_jumps"]
        if not (sane(*values.values(), limit=500) and 1 <= jumps <= 10 and values["gravity"] > 0 and values["fall"] > 0):
            return None
        for name in ("squat", "land", "nair", "fair", "bair", "uair", "dair"):
            values[name] = int(round(values[name]))
        values["air_accel"] += self.floats(fp + 0x174)[0]        # stick part + base part
        values["walk_start"] = sum(self.floats(fp + 0x110, 2))
        values["dash_accel"] = sum(self.floats(fp + 0x130, 2))
        if self.u32(fp + 0x04) in (c.value for c in moves.MULTIJUMPERS):
            table = self.u32(fp + 0x2D0)
            if self.valid(table):
                values["air_jumps"] = self.floats(table + 0x14, 5)
                values["jump_x_air"] = self.floats(table + 0x08)[0]
        rest = values["air_accel"], values["walk_start"], values["dash_accel"], values["jump_x_air"]
        return Stats(**values) if sane(*rest, *values.get("air_jumps", ()), limit=500) else None
