"""Predicted flight path of a character in hitstun, with and without DI.

Follows the knockback, DI and falling code in the doldecomp/melee decompilation. It does not
predict SDI, platforms, walls, ceilings or techs.
"""
import math
from collections import namedtuple

Launch = namedtuple("Launch", "x y vx vy kbx kby stick_x stick_y hitlag hitstun gravity fall "
                              "friction decay di_degrees min_stick asdi floor "
                              "ecb blast ko_speed",
                    defaults=(((0.0, 0.0),) * 4,       # ECB: top bottom right left
                              None, 2.4))              # blast zone: left right top bottom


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


def ticks(points, step):
    """Indexes into a path every `step` frames of flight (none if step is 0)."""
    return range(step, len(points), step) if step > 0 else range(0)


def box(launch):
    """The collision box (ECB) in world coordinates: top, right, bottom, left."""
    top, bottom, right, left = launch.ecb
    return [(launch.x + dx, launch.y + dy) for dx, dy in (top, right, bottom, left)]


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
