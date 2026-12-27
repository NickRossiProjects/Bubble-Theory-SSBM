"""Movement values per character.

The overlay reads the real values from the game. This table is only the fallback for
replay files, and was typed in by hand, so treat it as approximate.
"""
from dataclasses import dataclass, fields

from melee import Character as C


@dataclass
class Stats:
    walk: float
    friction: float
    dash: float            # dash initial velocity
    run: float
    squat: int             # jumpsquat frames
    full_vy: float
    hop_vy: float
    dj_mult: float         # double jump speed as a multiple of full_vy
    max_jumps: int
    gravity: float
    fall: float
    air_accel: float
    air_speed: float
    fast_fall: float
    ledge_vx: float
    ledge_vy: float
    land: int              # normal landing lag
    nair: int
    fair: int
    bair: int
    uair: int
    dair: int
    jump_x: float = 1.0        # sideways speed that the stick adds to a jump off the ground
    jump_carry: float = 0.8    # how much of the speed on the ground a jump keeps
    jump_x_max: float = 1.5    # and the most the two can come to
    jump_x_air: float = 0.9    # sideways speed of a midair jump, which replaces what they had
    air_friction: float = 0.016
    walk_start: float = 0.25   # speed of the first step of a walk
    dash_accel: float = 0.1    # and how much faster a dash gets on every frame
    air_jumps: tuple = ()  # Jigglypuff and Kirby: the speed each of their midair jumps starts with, before gravity


NAMES = [f.name for f in fields(Stats) if f.name not in ("air_jumps", "walk_start", "dash_accel")]

#             walk fric  dash run sq full  hop   dj  j  grav  fall accel air   ff  lvx lvy land n  f  b  u  d
_TABLE = {
    C.FOX:        (1.6, .08, 1.9, 2.2, 3, 3.68, 2.1, 1.2, 2, .23, 2.8, .08, .83, 3.4, 1, 2.6, 4, 15, 22, 20, 18, 18),
    C.FALCO:      (1.4, .08, 1.9, 1.5, 5, 4.1, 1.9, .94, 2, .17, 3.1, .07, .83, 3.5, 1, 2.6, 4, 15, 22, 20, 18, 18),
    C.MARTH:      (1.6, .06, 1.5, 1.8, 4, 2.4, 1.5, .88, 2, .085, 2.2, .05, .9, 2.5, 1, 2.4, 4, 15, 15, 24, 15, 32),
    C.SHEIK:      (1.2, .08, 1.7, 1.8, 3, 2.8, 2.14, 1.1, 2, .12, 2.13, .06, .8, 3.0, 1, 2.5, 4, 16, 16, 16, 30, 30),
    C.JIGGLYPUFF: (.7, .09, 1.4, 1.1, 5, 1.6, 1.05, 1.0, 6, .064, 1.3, .28, 1.35, 1.6, 1, 2.0, 4, 20, 20, 20, 20, 30),
    C.CPTFALCON:  (.85, .08, 2.0, 2.3, 4, 3.1, 1.9, .9, 2, .13, 2.9, .06, 1.12, 3.5, 1, 2.6, 4, 15, 19, 18, 15, 24),
    C.PEACH:      (.85, .1, 1.2, 1.3, 5, 2.2, 1.6, 1.0, 2, .08, 1.5, .07, 1.1, 2.0, 1, 2.2, 4, 15, 15, 15, 15, 15),
    C.LUIGI:      (1.1, .025, 1.3, 1.34, 4, 2.3, 1.4, 1.1, 2, .069, 1.6, .04, .68, 2.0, 1, 2.3, 4, 15, 25, 20, 14, 18),
    C.DOC:        (1.1, .06, 1.5, 1.5, 4, 2.3, 1.4, 1.0, 2, .095, 1.7, .044, .9, 2.3, 1, 2.3, 4, 15, 15, 24, 15, 24),
}
# No hand-entered values for the others: replays borrow Dr. Mario's.
for _char in (C.MARIO, C.DK, C.KIRBY, C.BOWSER, C.LINK, C.YLINK, C.NESS, C.POPO, C.NANA,
              C.PIKACHU, C.PICHU, C.SAMUS, C.YOSHI, C.MEWTWO, C.ZELDA, C.GAMEANDWATCH,
              C.GANONDORF, C.ROY):
    _TABLE[_char] = _TABLE[C.DOC]
CHARACTERS = tuple(_TABLE)
FALLBACK = {c: Stats(*v) for c, v in _TABLE.items()}
# Measured in replays: jump_x, jump_carry, jump_x_max, jump_x_air, air_friction
_JUMPS = {
    C.FOX: (.72, .83, 1.7, .9, .02), C.FALCO: (.7, 1.0, 1.7, .94, .02), C.MARTH: (1.0, .8, 1.2, 1.0, .005),
    C.SHEIK: (.8, .8, 1.4, 1.0, .04), C.JIGGLYPUFF: (.7, 1.0, 1.08, .62, .05), C.CPTFALCON: (.95, .75, 2.1, .97, .01),
    C.PEACH: (.7, .7, 1.06, .97, .005), C.LUIGI: (.75, .8, .75, .9, .01),
}
_STEPS = {C.FOX: (.3, .12), C.FALCO: (.3, .12), C.MARTH: (.15, .06), C.SHEIK: (.3, .1), C.JIGGLYPUFF: (.26, .1),
          C.CPTFALCON: (.25, .16), C.PEACH: (.3, .12), C.LUIGI: (.2, .08), C.DOC: (.2, .08)}       # walk_start, dash_accel
for _char, _values in {C.FOX: (1.1, 4.0), C.FALCO: (1.0, 3.9), C.MARTH: (1.0, 2.4), C.SHEIK: (1.0, 2.8),
                       C.CPTFALCON: (1.0, 3.3)}.items():                                         # off the ledge
    FALLBACK[_char].ledge_vx, FALLBACK[_char].ledge_vy = _values
for _char, _values in _STEPS.items():
    FALLBACK[_char].walk_start, FALLBACK[_char].dash_accel = _values
for _char, _values in _JUMPS.items():
    _s = FALLBACK[_char]
    _s.jump_x, _s.jump_carry, _s.jump_x_max, _s.jump_x_air, _s.air_friction = _values
FALLBACK[C.JIGGLYPUFF].air_jumps = 1.65, 1.59, 1.47, 1.36, 1.25        # measured in replays
