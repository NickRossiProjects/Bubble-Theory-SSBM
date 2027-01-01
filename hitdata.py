"""Moves the frame data that comes with libmelee is missing, filled in.

Frames, sizes and damage are published (SmashWiki, FightCore). How far each move travels was measured from
replays, and matches the recorded data exactly for the characters that have both. Where a hitbox sits:

  measured   read from the game itself with learn.py: the dash attacks of Bowser, Donkey Kong, Jigglypuff, Luigi and
             Roy, Roy's down air, and Kirby's Hammer on the ground
  exact      placed relative to the character, or shared with a twin whose recorded moves match

The overlay also learns any other move it has no hitboxes for once it has seen it (see learn.py).
"""
from melee import Action, Character as C

DASH_ATTACK, DAIR = 50, 69
HAMMER = 383                   # Kirby's side special on the ground
ESTIMATED = set()              # (character, state) of anything that is only an estimate. None are left.

# The last published frame that a missing or estimated move can hit on, so that one cut short is not taken for whole.
LAST_HIT = {}

# Distance travelled by the end of each frame.
_PUFF = (1.0, 2.8, 5.0, 7.5, 9.4, 10.8, 12.2, 13.5, 14.8, 16.1, 17.3, 18.5, 19.7, 20.9, 22.1, 23.2, 24.3, 25.4, 26.4,
         27.3, 28.1, 28.7, 29.4, 30.0, 30.4, 30.7, 30.7, 30.8, 30.9, 31.0, 31.2, 31.5, 31.6, 31.6, 31.7, 31.8, 31.8,
         31.8, 32.0)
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
_BOWSER = (
    0.58, 1.16, 1.74, 2.33, 2.96, 3.66, 4.43, 5.3, 6.3, 7.92, 10.28, 12.81, 15.11, 17.13, 18.89, 20.42, 21.74, 22.87,
    23.84, 24.66, 25.37, 25.99, 26.53, 27.03, 27.45, 27.81, 28.16, 28.54, 28.96, 29.39, 29.81, 30.23, 30.64, 31.04,
    31.43, 31.79, 32.14, 32.45, 32.74, 32.99, 33.21, 33.39, 33.53, 33.66, 33.76, 33.84, 33.92, 33.98, 34.04, 34.1,
    34.16, 34.22, 34.27, 34.32, 34.36, 34.4, 34.43, 34.45, 34.46,
)
_BOWSER_DASH = {
    10: ((8.085, 10.781, 6.2496), (0, 10.781, 6.2496),),
    11: ((8.085, 10.781, 6.2496), (0, 10.781, 6.2496),),
    12: ((8.085, 10.781, 6.2496), (0, 10.781, 6.2496),),
    13: ((8.085, 10.781, 6.2496), (0, 10.781, 6.2496),),
    14: ((9.433, 10.781, 6.2496), (0, 10.781, 6.2496),),
    15: ((9.433, 10.781, 6.2496), (0, 10.781, 6.2496),),
    16: ((9.433, 10.781, 6.2496), (0, 10.781, 6.2496),),
    17: ((9.433, 10.781, 6.2496), (0, 10.781, 6.2496),),
}
_DK = (
    0.5, 1.56, 3.13, 5.04, 7.15, 9.29, 11.28, 12.99, 14.24, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87,
    14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87,
    14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87, 14.87,
    14.87, 14.87, 14.87, 14.87, 14.87,
)
_DK_DASH = {
    9: ((3.743, 8.081, 5.9879), (0.691, 10.246, 4.6872),),
    10: ((5.689, 8.341, 5.9879), (1.814, 7.946, 4.6872),),
    11: ((5.866, 8.604, 5.9879), (1.999, 8.115, 4.6872),),
    12: ((6.044, 8.782, 5.9879), (2.183, 8.234, 4.6872),),
    13: ((6.226, 8.886, 4.6872), (2.368, 8.309, 3.1248),),
    14: ((6.412, 8.926, 4.6872), (2.554, 8.345, 3.1248),),
    15: ((6.603, 8.906, 4.6872), (2.742, 8.346, 3.1248),),
    16: ((6.795, 8.829, 4.6872), (2.931, 8.311, 3.1248),),
    17: ((6.987, 8.697, 4.6872), (3.118, 8.24, 3.1248),),
    18: ((7.172, 8.482, 4.6872), (3.3, 8.117, 3.1248),),
    19: ((7.346, 7.822, 4.6872), (3.475, 7.739, 3.1248),),
    20: ((7.374, 6.824, 4.6872), (3.564, 7.166, 3.1248),),
}
_LUIGI = (
    0.7, 1.42, 2.14, 2.88, 3.62, 4.37, 5.13, 5.89, 6.66, 7.44, 8.22, 9, 9.79, 10.58, 11.37, 12.16, 12.95, 13.74,
    14.53, 15.32, 16.11, 16.89, 17.67, 18.44, 19.21, 19.97, 20.72, 21.47, 22.21, 22.94, 23.66, 24.37, 25.07, 25.76,
    26.43, 27.1, 27.75, 28.38, 29, 29.6, 30.19, 30.76, 31.31, 31.84, 32.35, 32.85, 33.32, 33.77, 34.2, 34.6, 34.99,
    35.34, 35.68, 35.98, 36.27, 36.52, 36.75, 36.94, 37.11, 37.25, 37.36, 37.44, 37.48,
)
_LUIGI_DASH = {
    4: ((9.765, 9.765, 3.906), (-0.272, 5.34, 3.1248),),
    10: ((9.765, 9.765, 3.906), (-0.378, 5.375, 3.1248),),
    16: ((9.765, 9.765, 3.906), (-0.272, 5.34, 3.1248),),
    22: ((9.765, 9.765, 3.906), (-0.378, 5.375, 3.1248),),
    29: ((9.765, 9.765, 3.906), (-0.263, 5.537, 3.1248),),
    37: ((9.765, 9.765, 3.906), (-0.358, 5.569, 3.1248),),
}
_ROY = (
    0.76, 2.15, 4.14, 6.47, 8.89, 11.13, 12.94, 14.01, 14.58, 15.22, 16.17, 17.21, 18.17, 18.88, 19.39, 19.89, 20.37,
    20.82, 21.26, 21.68, 22.09, 22.48, 22.85, 23.21, 23.56, 23.9, 24.22, 24.53, 24.81, 25.07, 25.31, 25.53, 25.74,
    25.92, 26.1, 26.26, 26.41, 26.56, 26.69, 26.81, 26.92, 27.02, 27.1, 27.17, 27.23, 27.27, 27.3, 27.32, 27.33,
    27.33, 27.33, 27.33, 27.33, 27.33, 27.33, 27.33, 27.33,
)
_ROY_DASH = {
    12: ((2.134, 2.55, 3.906), (5.241, 3.878, 3.906), (5.106, 9.202, 2.3436), (-2.631, 3.367, 2.7342),),
    13: ((5.593, 1.294, 3.906), (7.001, 3.777, 3.906), (4.903, 9.082, 2.3436), (-0.18, 0.359, 2.7342),),
    14: ((9.591, 3.198, 3.906), (8.726, 5.267, 3.906), (4.915, 8.753, 2.3436), (5.338, 1.141, 2.7342),),
    15: ((14.136, 5.832, 3.906), (9.783, 6.68, 3.906), (5.789, 7.663, 2.3436), (18.461, 3.018, 2.7342),),
}
_HAMMER = {
    22: ((-1.146, 4.965, 2.3436), (-4.537, 4.89, 2.3436), (-8.775, 4.795, 3.3201),),
    23: ((2.78, 4.731, 2.3436), (4.341, 3.899, 2.3436), (6.293, 2.859, 3.3201),),
    24: ((5.37, 4.365, 2.3436), (9.978, 4.091, 2.3436), (15.738, 3.749, 3.3201),),
    25: ((4.651, 4.66, 2.3436), (8.997, 4.098, 2.3436), (14.429, 3.394, 3.3201),),
    26: ((0.523, 4.818, 2.3436), (1.185, 5.793, 2.3436), (2.013, 7.011, 3.3201),),
    27: ((1.596, 3.775, 2.3436), (-0.595, 6.581, 2.3436), (-3.335, 10.088, 3.3201),),
    28: ((1.934, 3.594, 2.3436), (-0.904, 7.053, 2.3436), (-4.452, 11.378, 3.3201),),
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


# Recorded facing the other way, so that their hitboxes come out behind them: Samus's grapple beam in the air, the up B
# of Luigi and Ganondorf in the air (each the mirror image of the one on the ground), and Ganondorf's side B as it hits.
MIRRORED = {C.SAMUS: (357,), C.LUIGI: (356,), C.GANONDORF: (350, 354)}


def turned(frames):
    """The same move with its hitboxes on the other side."""
    return {f: {**r, **{f"hitbox_{k}_x": -r[f"hitbox_{k}_x"] for k in range(1, 5)}} for f, r in frames.items()}


def install(data):
    """Add what is missing to libmelee's table, {character: {action: {frame: row}}}."""
    dash, dair = Action(DASH_ATTACK), Action(DAIR)
    new = {
        (C.JIGGLYPUFF, dash): rows(_PUFF, _PUFF_DASH, 39),
        (C.LUIGI, dash): rows(_LUIGI, _LUIGI_DASH, 59),
        (C.BOWSER, dash): rows(_BOWSER, _BOWSER_DASH, 56),
        (C.KIRBY, Action(HAMMER)): rows((0.0,) * 59, _HAMMER, 60),
        (C.DK, dash): rows(_DK, _DK_DASH, 55),
        (C.ROY, dash): rows(_ROY, _ROY_DASH, 40),
        (C.YOSHI, dash): rows(_YOSHI, {f: ((9.316, 5.988, 5.0778), (.996, 5.988, 4.6872)) for f in range(10, 24)}, 42),
        (C.MARIO, dash): twin(data[C.DOC][dash]),
        (C.ROY, dair): rows((0.0,) * 68, _ROY_DAIR, 64),
    }
    for (char, action), frames in new.items():
        if not data[char].get(action):
            data[char][action] = frames
    for char, states in MIRRORED.items():
        for action in map(Action, states):
            frames = data[char][action]
            if sum(r[f"hitbox_{k}_x"] for r in frames.values() for k in range(1, 5) if r[f"hitbox_{k}_status"]) < 0:
                data[char][action] = turned(frames)                # not if it is put right at the source one day
