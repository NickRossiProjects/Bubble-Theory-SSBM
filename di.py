"""Predicted flight path of a character in hitstun, with and without DI.

Follows the knockback, DI and falling code in the doldecomp/melee decompilation. It does not
predict SDI, platforms, walls, ceilings or techs.
"""
import math
from collections import namedtuple
from functools import lru_cache

import cv2
import numpy as np

WAYS = 37                              # how finely the area is worked out: DI in steps of a degree

Launch = namedtuple("Launch", "x y vx vy kbx kby stick_x stick_y hitlag hitstun gravity fall "
                              "friction decay di_degrees min_stick asdi floor "
                              "ecb blast ko_speed ground before",
                    defaults=(((0.0, 0.0),) * 4,       # ECB: top bottom right left
                              None, 2.4,               # blast zone: left right top bottom
                              None,                    # sliding along a floor: its speed, friction, left and right end
                              None))                   # after a throw: the launch as it was before their DI
SOON = 6                               # a throw is noticed within this many frames
THICK = 1.2                            # half the height of the strip a slide is drawn as


def influence(kbx, kby, sx, sy, degrees):
    """Knockback velocity after trajectory DI with the stick at (sx, sy)."""
    size2 = kbx * kbx + kby * kby
    if (not sx and not sy) or size2 < 1e-5:
        return kbx, kby
    cross = kbx * sy - kby * sx                     # the stick's part across the knockback
    turn = math.radians(degrees) * math.copysign(cross * cross / size2, cross)
    angle, size = math.atan2(kby, kbx) + turn, math.sqrt(size2)
    return size * math.cos(angle), size * math.sin(angle)


def strength(launch, sx, sy):
    """How much of the largest possible turn the stick gives, from 0 to 1."""
    size = math.hypot(launch.kbx, launch.kby)
    held = math.hypot(sx, sy)
    if not size or not held:
        return 0.0
    return min(((launch.kbx * sy - launch.kby * sx) / size) ** 2, 1.0)


def fly(launch, kbx, kby, x=None, y=None):
    """World positions for the rest of hitstun, ending early on landing or a KO."""
    return trace(launch, kbx, kby, x, y)[0]


def trace(launch, kbx, kby, x=None, y=None):
    """The positions of fly(), and whether they end past a blast zone."""
    x, y = launch.x if x is None else x, launch.y if y is None else y
    if launch.ground:
        return slide(launch, x, y)
    vx, vy = launch.vx, launch.vy
    points = [(x, y)]
    foot = launch.ecb[1][1]                # the collision box's lowest point is what lands
    for _ in range(math.ceil(launch.hitstun)):
        vy = max(vy - launch.gravity, -launch.fall)
        vx = math.copysign(max(abs(vx) - launch.friction, 0), vx)
        size = math.hypot(kbx, kby)
        keep = max(size - launch.decay, 0) / size if size else 0
        kbx, kby = kbx * keep, kby * keep
        nx, ny = x + vx + kbx, y + vy + kby
        if launch.floor is not None and y + foot >= 0 > ny + foot:
            cross = x + (nx - x) * (y + foot) / (y - ny)
            if abs(cross) <= launch.floor:
                points.append((cross, -foot))
                break
        x, y = nx, ny
        points.append((x, y))
        if launch.blast:
            left, right, top, bottom = launch.blast
            # The top only KOs while the knockback is still carrying the character upwards.
            if x < left or x > right or y < bottom or (y > top and kby > launch.ko_speed):
                return points, True
    return points, False


def slide(launch, x, y):
    """trace() for a hit that leaves them standing: along the floor, and off its end if they get that far."""
    speed, friction, left, right = launch.ground
    points = [(x, y)]
    for gone in range(1, math.ceil(launch.hitstun) + 1):
        speed = math.copysign(max(abs(speed) - friction, 0), speed)
        x += speed
        points.append((x, y))
        if not left <= x <= right:
            floor = launch.floor if y + launch.ecb[1][1] > 1 else None      # it was the stage itself that ended
            fall = launch._replace(x=x, y=y, vx=0.0, vy=0.0, hitstun=launch.hitstun - gone, ground=None, floor=floor)
            rest, ko = trace(fall, speed, 0.0)
            return points + rest[1:], ko
    return points, False


def flown(launch):
    """Frames since they were launched, if that was only just now, or 0.

    Being launched stops them, so the speed gravity has given them since tells.
    """
    if launch.ground or launch.hitlag > 0 or abs(launch.vx) > 0.01 or not launch.gravity:
        return 0
    frames = round(-launch.vy / launch.gravity)
    exact = abs(launch.vy + frames * launch.gravity) < 0.01
    return frames if exact and 0 < frames <= SOON and -launch.vy < launch.fall else 0


def undone(launch, frames, stick):
    """A launch without hitlag (a throw) as it was `frames` ago, before the DI that `stick` gave.

    The game bends a throw once, as it lets go, so what DI could have done has to be worked out backwards.
    """
    size = math.hypot(launch.kbx, launch.kby)
    if not size:
        return None
    end = math.atan2(launch.kby, launch.kbx)
    x, y = launch.x, launch.y
    for frame in range(frames, 0, -1):
        x -= size * math.cos(end)
        y -= size * math.sin(end) - min(frame * launch.gravity, launch.fall)
        size += launch.decay
    angle = end
    for _ in range(40):                             # each round leaves less than a third of the error
        kbx, kby = influence(size * math.cos(angle), size * math.sin(angle), *stick, launch.di_degrees)
        angle += math.remainder(end - math.atan2(kby, kbx), 2 * math.pi)
    # No stick: a throw does not move them as hitlag ends (ASDI), because it has none.
    return launch._replace(x=x, y=y, vy=0.0, kbx=size * math.cos(angle), kby=size * math.sin(angle),
                           stick_x=0.0, stick_y=0.0, hitlag=1.0, hitstun=launch.hitstun + frames)


def ticks(points, step):
    """Indexes into a path every `step` frames of flight (none if step is 0)."""
    return range(step, len(points), step) if step > 0 else range(0)


def box(launch):
    """The collision box (ECB) in world coordinates: top, right, bottom, left."""
    top, bottom, right, left = launch.ecb
    return [(launch.x + dx, launch.y + dy) for dx, dy in (top, right, bottom, left)]


def middle(launch):
    """How far the middle of the collision box is above the point that moves."""
    return (launch.ecb[0][1] + launch.ecb[1][1]) / 2


def paths(launch):
    """[(kind, points)]. Before DI happens (during hitlag) there is one line per choice.

    A line that ends in a KO has the kind "ko", whichever choice it was.
    """
    def line(kind, kbx, kby, x=None, y=None):
        points, ko = trace(launch, kbx, kby, x, y)
        return ("ko" if ko else kind, points)

    kbx, kby = launch.kbx, launch.kby
    if launch.hitlag <= 0:                          # DI is already part of the velocity
        return [line("path", kbx, kby)]
    out = [line("none", kbx, kby)]
    if launch.ground:                               # DI does nothing to a slide, except that ASDI shifts it
        out += [line("max", kbx, kby, launch.x + side * launch.asdi) for side in (1, -1)]
        if math.hypot(launch.stick_x, launch.stick_y) >= launch.min_stick:
            out.append(line("stick", kbx, kby, launch.x + launch.stick_x * launch.asdi))
        return out
    size = math.hypot(kbx, kby)
    if size:
        for side in (1, -1):                        # stick square to the knockback: most DI
            stick = (-kby / size * side, kbx / size * side)
            out.append(line("max", *influence(kbx, kby, *stick, launch.di_degrees)))
    sx, sy = launch.stick_x, launch.stick_y
    if sx or sy:
        x, y = launch.x, launch.y
        if math.hypot(sx, sy) >= launch.min_stick:  # the small shift as hitlag ends (ASDI)
            x, y = x + sx * launch.asdi, y + sy * launch.asdi
        kb = influence(kbx, kby, sx, sy, launch.di_degrees)
        out.append(line("stick", *kb, x, y))
    return out


Area = namedtuple("Area", "safe ko marks")
# safe, ko: outlines of where they could be, in world units; ko for DI that ends past a blast zone.
# marks: {frame: lines through all the places they could be on it}


def area(launch):
    """Everywhere they could be during hitstun, over every amount of DI, or None once the DI is decided, or if
    the hit is too weak for it to matter.

    Without the shift from holding the stick as hitlag ends, unless they slide along the ground: then that
    shift is all there is. The same for all of one hit, so it is kept.
    """
    if launch.hitlag <= 0 or not (launch.ground or math.hypot(launch.kbx, launch.kby)):
        return None
    return _area(launch._replace(hitlag=1.0, stick_x=0.0, stick_y=0.0))


def released(launch):
    """The launch as hitlag ends: moved by the stick (ASDI), but not into the stage."""
    if launch.ground or math.hypot(launch.stick_x, launch.stick_y) < launch.min_stick:
        return launch
    x, y = launch.x + launch.stick_x * launch.asdi, launch.y + launch.stick_y * launch.asdi
    foot = launch.ecb[1][1]
    if launch.floor is not None and abs(x) <= launch.floor and launch.y + foot >= 0 > y + foot:
        y = -foot
    return launch._replace(x=x, y=y)


@lru_cache(maxsize=16)
def _area(launch):
    size, angle = math.hypot(launch.kbx, launch.kby), math.atan2(launch.kby, launch.kbx)
    turns = np.radians(np.linspace(-launch.di_degrees, launch.di_degrees, WAYS)) + angle
    if launch.ground:
        ways = [slide(launch, launch.x + shift, launch.y) for shift in np.linspace(-launch.asdi, launch.asdi, WAYS)]
    else:
        ways = [trace(launch, size * math.cos(a), size * math.sin(a)) for a in turns]
    if launch.blast:                                        # the last step ends at the blast zone, not past it
        left, right, _, bottom = launch.blast
        ways = [([(min(max(x, left), right), max(y, bottom)) for x, y in points] if ko else points, ko)
                for points, ko in ways]
    longest = max(len(points) for points, _ in ways)
    where = np.array([points + points[-1:] * (longest - len(points)) for points, _ in ways])
    dies = np.array([ko for _, ko in ways])
    dies = dies[:-1] | dies[1:]                             # between two amounts of DI: the worse of them
    if launch.ground:                                       # nothing joins those who fell off to those who did not
        fell = where[..., 1] < launch.y
        same = (fell[:-1] == fell[1:])[:, 1:]
        dies = np.repeat(dies[:, None], longest - 1, 1)
        return Area(_outline(where, same & ~dies, THICK), _outline(where, same & dies, THICK), {})
    marks = {}
    for frame in range(1, longest):
        lines, run = [], []
        for points, _ in ways + [((), False)]:              # a gap where they have landed or are gone
            if frame < len(points):
                run.append(points[frame])
            else:
                lines, run = lines + [run[:-1:4] + run[-1:]] * (len(run) > 1), []       # smooth enough to thin out
        marks[frame] = lines
    safe, ko = _outline(where, ~dies), _outline(where, dies)
    return Area(safe, ko, marks) if safe or ko else None      # hardly any knockback: too small to see


def _outline(where, use, thick=0.0):
    """Outlines around the strips between neighbouring paths, for the strips in `use`, made wider by `thick`."""
    if not use.any():
        return []
    edge = 1 + thick
    low = where.min((0, 1)) - edge
    scale = 1000 / max((where.max((0, 1)) + edge - low).max(), 50)             # pixels per unit
    at = (where - low) * scale
    picture = np.zeros((int(at[..., 1].max() + edge * scale) + 1, int(at[..., 0].max() + edge * scale) + 1), np.uint8)
    at = np.rint(at).astype(np.int32)
    a, b, c, d = at[:-1, :-1][use], at[1:, :-1][use], at[1:, 1:][use], at[:-1, 1:][use]
    for corners in (np.stack([a, b, c], -2), np.stack([a, c, d], -2)):        # triangles: a strip may be twisted
        for triangle in corners.reshape(-1, 3, 2):
            cv2.fillConvexPoly(picture, triangle, 255)
    if thick:
        # By how far away it is, which takes the same time however thick.
        picture = cv2.compare(cv2.distanceTransform(cv2.bitwise_not(picture), cv2.DIST_L2, 5), thick * scale, cv2.CMP_LE)
    out = []
    for line in cv2.findContours(picture, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]:
        line = line[:, 0].astype(np.float32)
        if len(line) < 12:
            continue
        line = sum(np.roll(line, k, 0) for k in range(-2, 3)) / 5           # smooth off the pixels
        line = cv2.approxPolyDP(line[:, None], 0.3, True)[:, 0]
        out.append((line / scale + low).tolist())
    return out
