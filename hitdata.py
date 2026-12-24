"""Moves the frame data that comes with libmelee is missing, filled in as well as they can be.

Frames, sizes and damage are published (SmashWiki, FightCore). How far each move travels was measured from
replays, and matches the recorded data exactly for the characters that have both. Where a hitbox sits:

  measured   read from the game (Jigglypuff's dash attack, Roy's down air)
  exact      placed relative to the character, or shared with a twin whose recorded moves match
  estimated  worked out from which attacks hit and missed in replays, or taken from a similar character

The overlay replaces any of these with the game's own hitboxes once it has seen them (see learn.py). Bowser's and
Donkey Kong's dash attacks are left out until then: nothing to place them by was found.
"""
import math

from melee import Action, Character as C

DASH_ATTACK, DAIR = 50, 69
ESTIMATED = {(C.ROY, DASH_ATTACK), (C.LUIGI, DASH_ATTACK)}

# The last frame each of these can hit on, so that a move cut short is not taken for a whole one. (Published.)
LAST_HIT = {(C.LUIGI, DASH_ATTACK): 37, (C.ROY, DASH_ATTACK): 15,
            (C.BOWSER, DASH_ATTACK): 17, (C.DK, DASH_ATTACK): 20}

# Distance travelled by the end of each frame.
_PUFF = (1.0, 2.8, 5.0, 7.5, 9.4, 10.8, 12.2, 13.5, 14.8, 16.1, 17.3, 18.5, 19.7, 20.9, 22.1, 23.2, 24.3, 25.4, 26.4,
         27.3, 28.1, 28.7, 29.4, 30.0, 30.4, 30.7, 30.7, 30.8, 30.9, 31.0, 31.2, 31.5, 31.6, 31.6, 31.7, 31.8, 31.8,
         31.8, 32.0)
_LUIGI = (.7, 1.4, 2.1, 2.9, 3.6, 4.4, 5.1, 5.9, 6.7, 7.4, 8.2, 8.9, 9.6, 10.4, 11.2, 11.8, 12.7, 13.4, 14.2, 14.9,
          15.7, 16.5, 17.2, 17.9, 18.7, 19.4, 20.1, 20.9, 21.6, 22.3, 23.0, 23.6, 24.3, 25.0, 25.7, 26.2, 26.7, 27.1,
          27.5, 27.9, 28.3, 28.7, 29.1, 29.4, 29.8, 30.1, 30.5, 30.8, 31.0, 31.3, 31.5, 31.7, 31.9, 32.1, 32.2, 32.4,
          32.5, 32.7, 32.7, 32.7, 32.7, 32.7, 32.7)
_YOSHI = (.7, 2.3, 3.7, 4.3, 4.7, 5.8, 8.3, 11.4, 14.4, 16.7, 18.4, 20.0, 21.6, 23.0, 24.4, 25.6) + (26.8,) * 27


# Read from the game itself with learn.py: {frame: circles}.
_PUFF_DASH = {
    4: ((4.628, 8.726, 4.6872),),
    5: ((4.9, 8.489, 4.6872),),
    6: ((4.885, 8.472, 4.6872),),
    7: ((4.864, 8.467, 4.6872),),
    8: ((4.863, 8.465, 4.6872),),
    9: ((4.842, 8.456, 4.6872),),
    10: ((4.843, 8.43, 4.6872),),
    11: ((4.85, 8.38, 4.6872),),
    12: ((4.858, 8.296, 4.6872),),
    13: ((4.865, 8.169, 4.6872),),
    14: ((4.865, 8.169, 4.6872),),
}
_ROY_DAIR = {
    7: ((11.465, -1.14, 3.5154), (5.925, 0.908, 4.2966), (2.866, 3.997, 3.1248), (2.499, 9.9, 2.3436),),
    8: ((-1.97, -6.116, 3.5154), (-1.542, -0.226, 4.2966), (0.062, 3.797, 3.1248), (2.576, 9.547, 2.3436),),
    9: ((-10.641, -0.118, 3.5154), (-6.117, 3.67, 4.2966), (-2.365, 5.699, 3.1248), (2.429, 9.294, 2.3436),),
    10: ((-13.498, 6.132, 3.5154), (-7.8, 7.675, 4.2966), (-3.49, 7.701, 3.1248), (2.083, 9.11, 2.3436),),
}


def row(circles=(), dx=0.0, dy=0.0, iasa=False):
    """One frame in libmelee's format. circles: (forward, up, radius)."""
    out = {"locomotion_x": dx, "locomotion_y": dy, "iasa": iasa, "facing_changed": False, "projectile": False}
    for k in range(1, 5):
        on = k <= len(circles)
        x, y, r = circles[k - 1] if on else (0.0, 0.0, 0.0)
        out.update({f"hitbox_{k}_status": on, f"hitbox_{k}_x": x, f"hitbox_{k}_y": y, f"hitbox_{k}_size": r})
    return out


def rows(travel, hits, iasa):
    """travel: as above. hits: {frame: circles}. iasa: first frame that can be interrupted."""
    before = (0.0,) + tuple(travel)
    return {f: row(hits.get(f, ()), travel[f - 1] - before[f - 1], iasa=f >= iasa) for f in range(1, len(travel) + 1)}


def twin(source, sizes=(), later=0, iasa=None, last=None):
    """Another character's move, with its own sizes and `later` frames of extra start-up."""
    out = {}
    for f, r in source.items():
        r = dict(r)
        for k, size in enumerate(sizes, 1):
            if r[f"hitbox_{k}_status"]:
                r[f"hitbox_{k}_size"] = size
        r["iasa"] = f + later >= iasa if iasa else r["iasa"]
        out[f + later] = r
    first = min(source)
    for f in range(first, first + later):
        out[f] = row()
    end = max(out)
    for f in range(end + 1, (last or end) + 1):
        out[f] = row(iasa=bool(iasa and f >= iasa))
    return {f: r for f, r in out.items() if last is None or f <= last}


def install(data):
    """Add what is missing to libmelee's table, {character: {action: {frame: row}}}."""
    dash, dair = Action(DASH_ATTACK), Action(DAIR)
    new = {
        (C.JIGGLYPUFF, dash): rows(_PUFF, _PUFF_DASH, 39),
        (C.LUIGI, dash): rows(_LUIGI, {f: ((7.812, 7.812, 3.906),) for f in (4, 10, 16, 22, 29, 37)}, 59),
        (C.YOSHI, dash): rows(_YOSHI, {f: ((9.316, 5.988, 5.0778), (.996, 5.988, 4.6872)) for f in range(10, 24)}, 42),
        (C.MARIO, dash): twin(data[C.DOC][dash]),
        (C.ROY, dash): twin(data[C.MARTH][dash], (3.906, 3.906, 2.3436, 2.7342), iasa=40, last=57),
        (C.ROY, dair): rows((0.0,) * 68, _ROY_DAIR, 64),
    }
    for (char, action), frames in new.items():
        if not data[char].get(action):
            data[char][action] = frames
