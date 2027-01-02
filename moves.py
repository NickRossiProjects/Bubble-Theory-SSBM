"""Action IDs of each move. A chain is a move made of several game states in a row.

A chain entry is an action ID, (action ID, last frame to play), or ("wait", frames)
where the game state leading into the hit was never recorded.
"""
import math

from melee import Character as C

GROUND = [[i] for i in (44, 51, 53, 55, 56, 57, 60, 63, 64, 212)]
AERIALS = [65, 66, 67, 68, 69]
STANDARD_GRABS = (212, 214)            # standing and running grab
COMMAND_GRABS = {
    C.CPTFALCON: (353, 354), C.GANONDORF: (353, 354), C.BOWSER: (347, 353), C.YOSHI: (346, 351),
    C.KIRBY: (353, 371), C.MEWTWO: (351, 352),
    C.LINK: (360,), C.YLINK: (360,), C.SAMUS: (357,),       # tether grabs in the air
}   # Falcon Dive catches rather than strikes


def is_grab(char, chain):
    first = chain[0]
    return first in STANDARD_GRABS or first in COMMAND_GRABS.get(char, ())


OUT_OF_SHIELD = [[212], [63]]          # grab, jump-cancelled up smash
# Jigglypuff and Kirby jump again and again in midair. These are the states of those jumps, and the frame of one
# from which the next can come out (measured with Jigglypuff in replays; the game itself says when it is that far).
MULTIJUMPERS, MULTIJUMP, JUMP_AGAIN = (C.JIGGLYPUFF, C.KIRBY), range(341, 346), 28
# The double jumps of these characters follow an animation instead of starting at a speed: how far up they go on each
# frame, measured in replays. An attack ends it, and they go on from the speed they had. Mewtwo's is like it, but there
# was no replay of him to measure.
JUMP_ANIMATION = {
    C.PEACH: (0, -0.67, -0.83, -0.81, -0.62, -0.25, 0.1, 0.29, 0.46, 0.6, 0.73, 0.84, 0.92, 0.99, 1.04, 1.06,
        1.07, 1.05, 1.02, 0.96, 0.95, 0.99, 1.02, 1.05, 1.07, 1.09, 1.1, 1.11, 1.11, 1.1, 1.09, 1.08, 1.05,
        1.03, 1, 0.96, 0.91, 0.87, 0.82, 0.78, 0.74, 0.69, 0.64, 0.59, 0.54, 0.48, 0.42, 0.36, 0.3, 0.23, 0.12,
        -0.03, -0.15, -0.24, -0.3, -0.33, -0.33, -0.31, -0.25, -0.17),
    C.NESS: (0, 0.3, 0.58, 0.72, 0.72, 0.57, 0.51, 0.63, 0.75, 0.86, 0.96, 1.06, 1.15, 1.23, 1.31, 1.39, 1.45,
        1.51, 1.57, 1.62, 1.66, 1.7, 1.74, 1.73, 1.68, 1.63, 1.59, 1.53, 1.48, 1.42, 1.36, 1.3, 1.23, 1.16,
        1.09, 1.02, 0.94, 0.87, 0.79, 0.7, 0.62, 0.53, 0.44, 0.34, 0.25, 0.15, 0.05, -0.03, -0.1, -0.17, -0.25,
        -0.34, -0.44, -0.64, -0.91, -1.11, -1.25, -1.32),
    C.YOSHI: (0, -0.78, -0.67, -0.56, -0.44, -0.32, -0.19, -0.07, 0.26, 0.64, 0.98, 1.28, 1.54, 1.76, 1.94,
        2.08, 2.18, 2.24, 2.27, 2.23, 2.16, 2.1, 2.03, 1.96, 1.9, 1.83, 1.76, 1.69, 1.63, 1.56, 1.49, 1.43,
        1.36, 1.29, 1.23, 1.16, 1.09, 1.02, 0.96, 0.89, 0.83, 0.76, 0.69, 0.63, 0.56, 0.49, 0.43, 0.36),
}
DOUBLE_JUMPING = (27, 28)
# Jigglypuff's Pound in the air: how far it carries on each frame from the 12th on, across and up, measured in replays.
POUND = 364
POUND_FROM = 12
POUND_ACROSS = tuple(round(1.9 * .922 ** k, 3) for k in range(22))
POUND_UP = tuple(round(.69 * .924 ** k, 3) for k in range(22))
# Jigglypuff's Rest is one of four states (facing x ground/air); only one was recorded.
REST_ALIASES = {369: 371, 370: 371, 372: 371}

# Which jab follows which, and the frame of the first from which it can: the earliest seen in replays. Holding or tapping A
# brings them out long before anything else can be done.
_THREE = {44: (45, 5), 45: (46, 5)}
_RAPID = {44: (45, 5), 45: (47, 6), 47: (48, 6)}
NEXT_JAB = {C.FOX: _RAPID, C.FALCO: _RAPID, C.LUIGI: _THREE, C.MARIO: _THREE, C.DOC: _THREE,
            C.NESS: {44: (45, 4), 45: (46, 5)}, C.SHEIK: {44: (45, 9), 45: (47, 9), 47: (48, 6)},
            C.CPTFALCON: {44: (45, 8), 45: (46, 7), 46: (47, 11), 47: (48, 5)},
            C.JIGGLYPUFF: {44: (45, 7)}, C.PEACH: {44: (45, 9)}, C.LINK: {44: (45, 9), 45: (46, 10)},
            C.YLINK: {44: (45, 9)}, C.YOSHI: {44: (45, 7)}, C.MARTH: {44: (45, 19)}}

# Marth's Dolphin Slash can be tilted forward, by up to this many degrees, until it leaves the ground on this frame.
TILTED = {C.MARTH: ((367, 368), 6, (0, 9, 18, 28))}

PEACH_FSMASH = [[349], [350], [351]]
FLOAT_AERIALS = [344, 345, 346, 347, 348]

_SPACIE = {
    "ground": [[360], [347, 348, 349], [353]],
    "air": [[365], [350, 351, 352], [354, 356]],
    "up": [[353]],
}
_FALCO = {                              # no hitbox recorded for his grounded up-B charge
    "ground": [[360], [347, 348, 349]],
    "air": _SPACIE["air"],
    "up": [],
}
SPECIALS = {
    C.FOX: _SPACIE,
    C.FALCO: _FALCO,
    C.MARTH: {
        "ground": [[("wait", 10), 343], [(349, 14), (350, 20), (353, 19), 356], [(349, 14), 351],
                   [(349, 14), (350, 20), 354], [367]],
        "air": [[("wait", 10), 347], [(358, 14), (359, 20)], [368]],
        "up": [[367]],
    },
    C.SHEIK: {
        "ground": [[349, 350, 351], [355]],
        "air": [[352, 353], [358]],
        "up": [[355]],
    },
    C.JIGGLYPUFF: {
        "ground": [[363], [371], [365]],
        "air": [[364], [371], [366]],
        "up": [[365]],
    },
    C.CPTFALCON: {
        "ground": [[347], [349], [353], [357]],
        "air": [[348], [351], [354], [359]],
        "up": [[353]],
    },
    C.PEACH: {
        "ground": [[354, 360], [361]],
        "air": [[357, 360], [363]],
        "up": [[361]],
    },
    C.LUIGI: {
        "ground": [[("wait", 5), 343, 351], [355], [357]],
        "air": [[("wait", 5), 349, 351], [356], [358]],
        "up": [[355]],
    },
    C.DOC: {
        "ground": [[345], [347], [("wait", 3), 349]],
        "air": [[346], [348], [350]],
        "up": [[347]],
    },
    C.MARIO: {
        "ground": [[345], [347], [("wait", 5), 349]],
        "air": [[346], [348], [350]],
        "up": [[347]],
    },
    C.DK: {
        "ground": [[372], [373], [379], [381], [383, 384]],
        "air": [[377], [378], [380], [382]],
        "up": [[381]],
    },
    C.KIRBY: {
        "ground": [[353, 354], [383]],
        "air": [[371, 372], [("wait", 1), 390], [("wait", 29), 397]],
        "up": [],
    },
    C.BOWSER: {
        "ground": [[347], [359]],
        "air": [[353], [360], [362, 363]],
        "up": [[359]],
    },
    C.LINK: {"ground": [[356]], "air": [[357], [360]], "up": [[356]]},
    C.YLINK: {"ground": [[356]], "air": [[357], [360]], "up": [[356]]},
    C.NESS: {"ground": [], "air": [], "up": []},      # his up special only hits once PK Thunder has hit him
    C.POPO: {"ground": [[341], [("wait", 2), 344]],
             "air": [[342], [("wait", 2), 345], [("wait", 2), 346]], "up": []},
    C.NANA: {"ground": [[341], [("wait", 2), 344]],
             "air": [[342], [("wait", 2), 345], [("wait", 2), 346]], "up": []},
    C.PIKACHU: {"ground": [[353, 354]], "air": [[("wait", 4), 350], [356, 357]], "up": [[353, 354]]},
    C.PICHU: {"ground": [], "air": [[("wait", 4), 350]], "up": []},
    C.SAMUS: {"ground": [[353]], "air": [[354], [357]], "up": [[353]]},
    C.YOSHI: {"ground": [[346], [366]], "air": [[351], [357], [362], [368]], "up": []},
    C.MEWTWO: {"ground": [[("wait", 16), 342], [("wait", 16), 343], [351]],
              "air": [[("wait", 16), 347], [("wait", 16), 348], [352]], "up": []},
    C.ZELDA: {"ground": [[341], [349]], "air": [[342], [352]], "up": [[349]]},
    C.GAMEANDWATCH: {                  # Judge has nine random versions: all are included
        "ground": [[353], *[[i] for i in range(355, 364)], [373]],
        "air": [[354], *[[i] for i in range(364, 373)], [374]],
        "up": [[373]],
    },
    C.GANONDORF: {
        "ground": [[347], [349, 350], [353], [357]],
        "air": [[348], [351], [354], [359]],
        "up": [[353]],
    },
    C.ROY: {
        "ground": [[("wait", 15), 343], [("wait", 15), 344], [(349, 14), (350, 20), (353, 19), 356],
                   [(349, 14), 351], [(349, 14), (350, 20), 354], [367]],
        "air": [[("wait", 10), 347], [(358, 14), (359, 20)], [368]],
        "up": [[367]],
    },
}

# Characters whose normal attacks live in their own game states.
EXTRA_GROUND = {C.PEACH: PEACH_FSMASH, C.GAMEANDWATCH: [[341], [345], [346]],
                C.NESS: [[341], [342], [345]]}
EXTRA_AERIALS = {C.GAMEANDWATCH: [347, 348, 349]}
EXTRA_DASH = {C.KIRBY: [[351]]}


def aerials(char):
    return AERIALS + EXTRA_AERIALS.get(char, [])

LAGGY_LANDINGS = (43, 70, 71, 72, 73, 74)         # after an air dodge and similar, and after each aerial
LANDING_FRAMES = 30.1           # their animations all have this many frames, squeezed or stretched into the lag

# An aerial that lands on one of these frames, first to last, has its own landing lag. Before and after, it auto-cancels
# into a normal landing. Neutral, forward, back, up and down air. From FightCore, checked against 24,000 landings in
# replays, which corrected Fox's and Dr. Mario's down air.
LAGGY = {
    C.MARIO: ((3, 35), (3, 42), (6, 18), (2, 15), (6, 32)),
    C.FOX: ((4, 36), (6, 48), (4, 22), (8, 25), (5, 30)),
    C.CPTFALCON: ((4, 33), (7, 34), (7, 20), (1, 21), (4, 35)),
    C.DK: ((10, 38), (1, 59), (7, 19), (6, 12), (3, 49)),
    C.KIRBY: ((10, 37), (10, 37), (6, 27), (11, 16), (18, 47)),
    C.BOWSER: ((8, 39), (9, 30), (9, 44), (10, 39), (14, 69)),
    C.LINK: ((4, 31), (1, 50), (1, 28), (5, 55), (13, 64)),
    C.SHEIK: ((3, 30), (5, 10), (4, 24), (5, 29), (3, 48)),
    C.NESS: ((5, 26), (8, 29), (10, 24), (8, 26), (20, 28)),
    C.PEACH: ((3, 35), (16, 38), (6, 22), (7, 21), (12, 39)),
    C.POPO: ((6, 29), (2, 55), (8, 18), (6, 26), (3, 57)),
    C.PIKACHU: ((3, 34), (10, 33), (4, 49), (3, 17), (1, 38)),
    C.SAMUS: ((5, 34), (1, 46), (9, 30), (5, 33), (3, 33)),
    C.YOSHI: ((3, 35), (4, 35), (10, 32), (5, 32), (16, 49)),
    C.JIGGLYPUFF: ((6, 28), (7, 33), (9, 24), (9, 36), (5, 41)),
    C.MEWTWO: ((5, 36), (1, 34), (3, 29), (4, 32), (6, 44)),
    C.LUIGI: ((3, 35), (2, 19), (6, 18), (2, 15), (6, 23)),
    C.MARTH: ((6, 24), (1, 26), (1, 31), (5, 26), (6, 47)),
    C.ZELDA: ((6, 37), (8, 24), (5, 25), (14, 44), (1, 39)),
    C.YLINK: ((4, 31), (1, 46), (1, 28), (5, 55), (13, 64)),
    C.DOC: ((3, 35), (3, 42), (6, 18), (2, 15), (6, 32)),
    C.FALCO: ((4, 36), (6, 48), (4, 22), (8, 25), (5, 29)),
    C.PICHU: ((3, 34), (10, 33), (4, 49), (4, 17), (1, 38)),
    C.GAMEANDWATCH: ((3, 44), (3, 44), (10, 39), (7, 39), (6, 49)),
    C.GANONDORF: ((4, 25), (7, 33), (7, 18), (1, 21), (4, 35)),
    C.ROY: ((7, 31), (1, 29), (1, 33), (5, 29), (7, 54)),
}
LAGGY[C.NANA] = LAGGY[C.POPO]


# How long each throw takes, on a character of middling weight: forward, back, up and down. Some are quicker on light
# characters. From FightCore, checked against replays. Donkey Kong's forward throw is him lifting them.
THROWS = range(219, 223)
THROW_LENGTH = {
    C.MARIO: (27, 66, 39, 39),
    C.FOX: (33, 38, 38, 43),
    C.CPTFALCON: (39, 49, 43, 39),
    C.DK: (19, 39, 43, 59),
    C.KIRBY: (61, 49, 79, 87),
    C.BOWSER: (59, 39, 43, 39),
    C.LINK: (39, 39, 49, 49),
    C.SHEIK: (47, 47, 57, 57),
    C.NESS: (52, 52, 55, 49),
    C.PEACH: (33, 49, 49, 64),
    C.POPO: (49, 39, 59, 49),
    C.PIKACHU: (43, 49, 43, 47),
    C.SAMUS: (41, 41, 41, 41),
    C.YOSHI: (39, 43, 43, 43),
    C.JIGGLYPUFF: (35, 49, 41, 84),
    C.MEWTWO: (74, 49, 69, 49),
    C.LUIGI: (27, 66, 39, 39),
    C.MARTH: (31, 44, 44, 42),
    C.ZELDA: (49, 49, 49, 64),
    C.YLINK: (39, 39, 49, 49),
    C.DOC: (27, 66, 39, 39),
    C.FALCO: (33, 38, 38, 43),
    C.PICHU: (43, 49, 43, 47),
    C.GAMEANDWATCH: (27, 66, 39, 39),
    C.GANONDORF: (39, 49, 43, 39),
    C.ROY: (31, 44, 44, 42),
}
THROW_LENGTH[C.NANA] = THROW_LENGTH[C.POPO]


def throw_left(char, action_id, frame, rate=1.0):
    """Frames until a throw is over. frame: how far the animation is, which moves on by `rate` a frame."""
    return max(math.ceil((THROW_LENGTH[char][action_id - THROWS[0]] + 1 - frame) / rate - 0.05), 0)


def landing_lag(char, action_id, frame):
    """Which lag an aerial has if it lands on a frame: "nair" and so on, and whether L-cancelling halves it, or None."""
    if action_id in AERIALS:
        which, halved = action_id - AERIALS[0], True
    elif char == C.PEACH and action_id in FLOAT_AERIALS:
        which, halved = action_id - FLOAT_AERIALS[0], True
    elif action_id in EXTRA_AERIALS.get(char, ()):                  # Mr. Game & Watch's own cannot be L-cancelled
        which, halved = (0, 2, 3)[action_id - EXTRA_AERIALS[char][0]], False
    else:
        return None
    first, last = LAGGY[char][which]
    return (("nair", "fair", "bair", "uair", "dair")[which], halved) if first <= frame <= last else None


# What can be switched off: (category key, label, [(move key, label)]).
CATEGORIES = [
    ("ground", "Jab and Tilts", [("jab", "Jab"), ("ftilt", "Forward Tilt"),
                                 ("utilt", "Up Tilt"), ("dtilt", "Down Tilt")]),
    ("smashes", "Smashes", [("fsmash", "Forward Smash"), ("usmash", "Up Smash"),
                            ("dsmash", "Down Smash")]),
    ("aerials", "Aerials", [("nair", "Neutral Air"), ("fair", "Forward Air"),
                            ("bair", "Back Air"), ("uair", "Up Air"), ("dair", "Down Air")]),
    ("grabs", "Grabs", [("grab", "Standing Grab"), ("dashgrab", "Dash Grab")]),
    ("specials", "Specials", [("neutralb", "Neutral Special"), ("sideb", "Side Special"),
                              ("upb", "Up Special"), ("downb", "Down Special")]),
    ("other", "Other Attacks", [("dashattack", "Dash Attack"), ("ledgeattack", "Ledge and Get-Up Attack"),
                                ("projectile", "Projectiles in Flight")]),
]
CATEGORY_KEYS = tuple(c[0] for c in CATEGORIES)
MOVE_KEYS = tuple(key for c in CATEGORIES for key, _ in c[2])

_NORMALS = {key: ids for key, ids in (
    ("jab", (44, 45, 46, 47, 48, 49)), ("dashattack", (50,)), ("ftilt", (51, 52, 53, 54, 55)),
    ("utilt", (56,)), ("dtilt", (57,)), ("fsmash", (58, 59, 60, 61, 62)), ("usmash", (63,)),
    ("dsmash", (64,)), ("nair", (65,)), ("fair", (66,)), ("bair", (67,)), ("uair", (68,)),
    ("dair", (69,)), ("grab", (212,)), ("dashgrab", (214,)), ("ledgeattack", (256, 257)))}
_NORMAL_KEY = {i: key for key, ids in _NORMALS.items() for i in ids}
_PEACH_KEY = {344: "nair", 345: "fair", 346: "bair", 347: "uair", 348: "dair",
              349: "fsmash", 350: "fsmash", 351: "fsmash"}

_CHARACTER_KEY = {
    C.PEACH: _PEACH_KEY,
    C.GAMEANDWATCH: {341: "jab", 343: "jab", 345: "dtilt", 346: "fsmash", 347: "nair",
                     348: "bair", 349: "uair"},
    C.NESS: {341: "fsmash", 342: "usmash", 345: "dsmash"},
    C.KIRBY: {351: "dashattack"},
    C.LINK: {360: "grab"}, C.YLINK: {360: "grab"}, C.SAMUS: {357: "grab"},
}

# The first action ID of each special's chain.
_SPACIE_KEYS = {"neutralb": (341, 342, 343, 344, 345, 346),   # the laser
                "downb": (360, 365), "sideb": (347, 350), "upb": (353, 354)}
_SPECIAL_KEYS = {
    C.FOX: _SPACIE_KEYS,
    C.FALCO: _SPACIE_KEYS,
    C.MARTH: {"neutralb": (343, 347), "sideb": (349, 358), "upb": (367, 368)},
    C.SHEIK: {"sideb": (349, 352), "upb": (355, 358)},
    C.JIGGLYPUFF: {"sideb": (363, 364), "upb": (365, 366), "downb": (369, 370, 371, 372)},
    C.CPTFALCON: {"neutralb": (347, 348), "sideb": (349, 351), "upb": (353, 354),
                  "downb": (357, 359)},
    C.PEACH: {"sideb": (354, 357), "upb": (361, 363)},
    C.LUIGI: {"sideb": (343, 349), "upb": (355, 356), "downb": (357, 358)},
    C.DOC: {"sideb": (345, 346), "upb": (347, 348), "downb": (349, 350)},
    C.MARIO: {"sideb": (345, 346), "upb": (347, 348), "downb": (349, 350)},
    C.DK: {"neutralb": (372, 373, 377, 378), "sideb": (379, 380), "upb": (381, 382),
           "downb": (383, 384)},
    C.KIRBY: {"neutralb": (353, 354, 371, 372), "sideb": (383,), "upb": (390,), "downb": (397,)},
    C.BOWSER: {"sideb": (347, 353), "upb": (359, 360), "downb": (362, 363)},
    C.LINK: {"upb": (356, 357)},
    C.YLINK: {"upb": (356, 357)},
    C.NESS: {"upb": (365,)},
    C.POPO: {"neutralb": (341, 342), "sideb": (344, 345, 346)},
    C.NANA: {"neutralb": (341, 342), "sideb": (344, 345, 346)},
    C.PIKACHU: {"sideb": (350,), "upb": (353, 356)},
    C.PICHU: {"sideb": (350,)},
    C.SAMUS: {"upb": (353, 354)},
    C.YOSHI: {"neutralb": (346, 351), "sideb": (357, 362), "downb": (366, 368)},
    C.MEWTWO: {"neutralb": (342, 343, 347, 348), "sideb": (351, 352)},
    C.ZELDA: {"neutralb": (341, 342), "upb": (349, 352)},
    C.GAMEANDWATCH: {"neutralb": (353, 354), "sideb": tuple(range(355, 373)), "upb": (373, 374)},
    C.GANONDORF: {"neutralb": (347, 348), "sideb": (349, 351), "upb": (353, 354),
                  "downb": (357, 359)},
    C.ROY: {"neutralb": (343, 344, 347), "sideb": (349, 358), "upb": (367, 368)},
}


def _later_states():
    """{character: {action ID: key}} for the follow-up states of each special's chain.

    Needed to recognise a move that is already under way.
    """
    out = {}
    for char, keys in _SPECIAL_KEYS.items():
        table = out.setdefault(char, {})
        chains = _SPACIE if char == C.FALCO else SPECIALS[char]      # Falco's up-B too
        for chain in sum(chains.values(), []):
            ids = [e[0] if isinstance(e, tuple) else e for e in chain
                   if not (isinstance(e, tuple) and e[0] == "wait")]
            for key, firsts in keys.items():
                if ids[0] in firsts:
                    table.update({i: key for i in ids})
    return out


_LATER_STATES = _later_states()


# Attacks only ever seen already under way: get-up attacks, landing hitboxes and later parts of moves.
_UNDER_WAY = {187: "ledgeattack", 195: "ledgeattack",
              70: "nair", 71: "fair", 72: "bair", 73: "uair", 74: "dair"}
_SWORD_DANCE = {**dict.fromkeys((344, 348), "neutralb"), **dict.fromkeys((352, 355, 357, 360, 361, 362, 363, 364, 365, 366), "sideb")}
_CHARACTER_UNDER_WAY = {
    C.FOX: {355: "upb"}, C.FALCO: {355: "upb"},           # flying along the ground
    C.MARTH: _SWORD_DANCE, C.ROY: _SWORD_DANCE,
    C.SHEIK: {354: "sideb", 359: "upb"},
    C.JIGGLYPUFF: {350: "neutralb", 358: "neutralb", 367: "upb", 368: "upb"},
    C.CPTFALCON: {350: "sideb"},
    C.PEACH: {369: "upb", 370: "upb"},
    C.LINK: {341: "fsmash"}, C.YLINK: {341: "fsmash"},
    C.PIKACHU: {361: "downb", 365: "downb"}, C.PICHU: {361: "downb", 365: "downb"},
    C.GAMEANDWATCH: {350: "nair", 351: "bair", 352: "uair"},
}


def move_key(char, chain):
    """Which move a chain (or a single action ID) belongs to, or None if it is not listed."""
    first = chain[0]
    if isinstance(first, tuple):
        if first[0] == "wait":
            first = chain[1]
        else:
            first = first[0]
    own = _CHARACTER_KEY.get(char, {})
    if first in own:
        return own[first]
    for key, ids in _SPECIAL_KEYS.get(char, {}).items():
        if first in ids:
            return key
    return (_NORMAL_KEY.get(first) or _LATER_STATES.get(char, {}).get(first)
            or _CHARACTER_UNDER_WAY.get(char, {}).get(first) or _UNDER_WAY.get(first))


# Which part of a move comes out is up to chance: a racket, club or pan, and the nine numbers of Judge.
CHANCY = {C.PEACH: {"fsmash"}, C.GAMEANDWATCH: {"sideb"}}
# The flights of these start in another state, which has the hitbox: {flying: where it was made}.
HITBOX_FROM = {C.LUIGI: {345: 347, 351: 353}, C.PIKACHU: {345: 347, 350: 352}, C.PICHU: {345: 347, 350: 352}}
# As strong as they are fast, which is only known once they are out.
BY_SPEED = {C.JIGGLYPUFF: (350, 358), C.YOSHI: (357, 362)}


def states_of(char):
    """Every state one of this character's listed moves is made of."""
    special = {i for chain in sum(SPECIALS.get(char, {}).values(), []) for e in chain
               for i in ((e[0],) if isinstance(e, tuple) and e[0] != "wait" else () if isinstance(e, tuple) else (e,))}
    grabs = {*STANDARD_GRABS, *COMMAND_GRABS.get(char, ())}
    return sorted({*_NORMAL_KEY, *_UNDER_WAY, *_CHARACTER_KEY.get(char, {}), *_LATER_STATES.get(char, {}),
                   *_CHARACTER_UNDER_WAY.get(char, {}), *special, *HITBOX_FROM.get(char, {}).values()} - grabs)


def expand(disabled):
    """Move keys covered by a mix of category and move keys."""
    off = set(disabled)
    for category, _, moves in CATEGORIES:
        if category in disabled:
            off.update(key for key, _ in moves)
    return frozenset(off) - frozenset(CATEGORY_KEYS)
