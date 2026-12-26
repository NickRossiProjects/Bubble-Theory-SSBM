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
