"""How long a character is still stunned, and whether a follow-up can hit before that ends.

The follow-up check puts two things together: the earliest frame the other player could hit each spot
(the heatmap), and where the stunned character will be on each frame (the DI lines). It is an estimate:
the attacker is taken to act perfectly, and the victim's body is a simple upright shape.
"""
import cv2
import numpy as np

import di
import lasers
import reach

CELL = 1.0
BODY, HEIGHTS = 3.5, (4.0, 8.0, 11.0)      # radius of the body, and points up its middle
LONGEST = 60                               # frames looked ahead at most
SOON = 15                                  # looked at first: enough for most true follow-ups
FAR = 30                                   # and for the list of the moves that do it
GRABS = ("grab", "dashgrab")
SHORT = 10                                 # a follow-up later than this after the stun is no follow-up
TRUE, DEPENDS, NO = "true", "depends", "no"
COLOURS = {TRUE: (110, 220, 130), DEPENDS: (255, 190, 40), NO: (200, 200, 200)}


def stun(p, shield=0):
    """(frames until this character can act again, "hit" or "shield"), or (0, None).

    Hitlag counts, because nobody can act during it. shield: shieldstun left after hitlag.
    """
    lag, action = reach.frozen(p), p.action.value
    if action in reach.DAMAGED and p.hitstun_frames_left > 0:
        return lag + p.hitstun_frames_left, "hit"
    if action == reach.SHIELD_STUN and (shield or p.hitlag_left > 0):
        return lag + int(shield), "shield"
    return 0, None


def counted_shots(char, shots, off):
    """Projectiles in flight that may count: none from an unticked Neutral special."""
    return () if "neutralb" in off and char in lasers.ONLY_NEUTRAL else shots


def flights(p, launch):
    """Where the body may be on each coming frame after hitlag: one path per DI choice."""
    if launch is None:                      # on the ground: taken to stay put
        return [[(p.position.x, p.position.y)]]
    return [points for _, points in di.paths(launch)]


def reachable(grid, cell=CELL):
    """The earliest frame anything touches a body centred on each cell."""
    r = int(round(BODY / cell))
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.erode(grid.astype(np.float32), disc)       # the smallest value within the body


def earliest(near, attacker, spot, cell=CELL):
    """Earliest frame the attacker could hit a body standing or floating at a spot."""
    x = int(round((spot[0] - attacker[0] - reach.X_MIN) / cell))
    best = float(reach.NEVER)
    for h in HEIGHTS:
        y = int(round((spot[1] + h - attacker[1] - reach.Y_MIN) / cell))
        if 0 <= x < near.shape[1] and 0 <= y < near.shape[0]:
            best = min(best, float(near[y, x]))
    return best


def judge(near, attacker, paths, lag, left, grounded=False, cell=CELL):
    """(verdict, frames to spare or short; None if out of reach).

    lag: frames of hitlag before the victim moves. left: the last frame a hit is sure to land on, hitlag included.
    A path that ends early has landed, and landing gives the chance to tech.
    """
    first, short = [], []
    for points in paths:
        last = left if grounded else min(left, lag + len(points) - 1)
        found = next((t for t in range(1, last + 1)
                      if earliest(near, attacker, points[min(max(t - lag, 0), len(points) - 1)], cell) <= t), None)
        first.append(None if found is None else last - found)
        if found is None:
            short.append(earliest(near, attacker, points[-1], cell) - last)
    spare = [f for f in first if f is not None]
    if len(spare) == len(first):
        return TRUE, min(spare)
    if spare:
        return DEPENDS, max(spare)
    least = min(short)
    return NO, int(max(least, 1)) if least <= SHORT else None


def connecting(by_move, attacker, paths, lag, left, grounded=False, ahead=None):
    """{move: (frames to spare, its hitboxes that connect)} for the moves that hit in time whatever the DI.

    by_move: from reach.by_move(). The rest as for judge(). Hitboxes: (x, y, radius, frame it connects) as 4 rows, where
    they are in the world. A hitbox that is there early can wait for the victim to come by. ahead: look no further than this,
    while the frames to spare still count up to the end of the stun.
    """
    ends = [left if grounded else min(left, lag + len(points) - 1) for points in paths]
    if min(ends) < 1:
        return {}
    ahead = min(ahead or left, left)
    frames = np.arange(1, ahead + 1)
    bodies = [np.asarray(points, float)[np.clip(frames - lag, 0, len(points) - 1)] - attacker for points in paths]
    (x0, y0), (x1, y1) = np.min([b.min(0) for b in bodies], 0), np.max([b.max(0) for b in bodies], 0)
    out = {}
    for key, hitboxes in by_move.items():
        x, y, r, _ = hitboxes
        near = (x > x0 - BODY - r) & (x < x1 + BODY + r) & (y > y0 - r) & (y < y1 + HEIGHTS[-1] + BODY + r)
        if not near.any():
            continue
        hitboxes = hitboxes[:, near]
        spots = np.rint(hitboxes[:3] * 2).astype(int)              # those within half a unit are as good as one: the earliest
        order = np.lexsort((hitboxes[3], *spots))
        spots = spots[:, order]
        x, y, r, t = hitboxes[:, order[np.r_[True, (spots[:, 1:] != spots[:, :-1]).any(0)]]]
        spare, connects = [], np.full(len(x), np.inf)
        for body, end in zip(bodies, ends):
            seen = min(end, ahead)
            up = y - body[:seen, 1:]
            gap = np.hypot(x - body[:seen, :1], np.maximum(np.maximum(HEIGHTS[0] - up, up - HEIGHTS[-1]), 0))
            hit = (gap <= r + BODY) & (t <= frames[:seen, None])
            when = np.where(hit.any(0), hit.argmax(0) + 1, np.inf)
            if np.isinf(when.min()):
                break
            spare.append(int(end - when.min()))
            connects = np.minimum(connects, when)
        if len(spare) == len(paths):
            on = np.isfinite(connects)
            out[key] = min(spare), np.stack([x[on] + attacker[0], y[on] + attacker[1], r[on], connects[on]])
    return out


def describe(verdict, frames, kind):
    """The verdict as a few words for the screen."""
    if kind == "shield":
        if verdict == TRUE:
            return f"no gap, {frames}f to spare"
        return "out of reach" if frames is None else f"gap: {frames}f late"
    if verdict == TRUE:
        return f"true, {frames}f to spare"
    if verdict == DEPENDS:
        return f"depends on DI, up to {frames}f to spare"
    return "out of reach" if frames is None else f"not true, {frames}f late"
