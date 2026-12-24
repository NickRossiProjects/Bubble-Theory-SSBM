"""Where your attacks work, and how soon you answer theirs.

For every attack you start in neutral: did it hit, or did it miss or get shielded and leave you hit or
grabbed? The difference between the two, by the distance at which the move starts, shows where attacking pays off.
"""
from collections import defaultdict

import numpy as np

from events import ANSWERS, BAND, STEPS, STYLES

PAYS = .10                     # hitting this much more often than being punished counts as paying off
MIN_ATTACKS, MIN_NEAR, MIN_MOVE, MIN_ANSWERS, DRAWS, PRIOR = 300, 25, 25, 40, 300, 15
MID = (np.arange(STEPS) + .5) * BAND
NEAR = np.exp(-((MID[:, None] - MID[None]) / 5) ** 2 / 2)     # neighbouring distances share evidence
QUICKEST = 15                  # used until your own quickest reaction has been measured


def counts(games):
    """(games x distance x [attacks, hits, punished], {move: distance x the same})."""
    out, moves = np.zeros((len(games), STEPS, 3)), defaultdict(lambda: np.zeros((STEPS, 3)))
    for g, game in enumerate(games):
        for a in game["attacks"]:
            k = int(np.hypot(a["dx"], a["dy"]) // BAND)
            if a["neutral"] and k < STEPS:
                hit = a["outcome"] == "hit"
                row = 1, hit, a["punished"] and not hit
                out[g, k] += row
                moves[a["move"]][k] += row
    return out, moves


def edge(total, level):
    """The distance where hits stop being `level` more common than punishes, or None."""
    smooth = NEAR @ total
    known = smooth[:, 0] >= MIN_NEAR
    last = len(known) if known.all() else int(np.argmin(known))
    if last < 2:
        return None
    net = (smooth[:last, 1] - smooth[:last, 2]) / smooth[:last, 0]
    fine = np.linspace(MID[0], MID[last - 1], 400)
    under = np.interp(fine, MID[:last], net) < level
    return float(fine[np.argmax(under)]) if under.any() and not under[0] else None


def model(games):
    """Everything the report needs, or None with too few attacks."""
    each, moves = counts(games)
    total = each.sum(0)
    if total[:, 0].sum() < MIN_ATTACKS:
        return None
    rng, rings = np.random.default_rng(3), {}
    draws = [np.tensordot(np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games)), each, 1)
             for _ in range(DRAWS)]
    for name, level in (("pays", PAYS), ("even", 0.0)):
        at, found = edge(total, level), [e for e in (edge(d, level) for d in draws) if e is not None]
        if at is not None and len(found) > .9 * DRAWS:
            rings[name] = [at, *np.percentile(found, [2.5, 97.5]).tolist()]
    bands, best = [], []
    for k in range(STEPS):
        n, hit, lost = near = total[max(0, k - 1):k + 2].sum(0)
        bands.append([int(n), hit / n, lost / n] if n >= MIN_NEAR else None)
        rows = []
        for key, table in moves.items():
            m, h, p = table[max(0, k - 1):k + 2].sum(0)
            if m >= MIN_MOVE:                                    # a few extra average attacks steady small samples
                score = (h - p + PRIOR * (near[1] - near[2]) / n) / (m + PRIOR)
                rows.append((score, key, h / m, p / m, int(m)))
        best.append([list(r[1:]) for r in sorted(rows, reverse=True)[:3]])
    return {"rings": rings, "bands": bands, "moves": best, "total": total}


def answers(games, quickest=None):
    """How often you answer their attack too soon for it to be a reaction, by what you do, and how attacks go."""
    rows = np.array([a for g in games for a in g["answers"]], float).reshape(-1, 4)
    if len(rows) < MIN_ANSWERS:
        return None
    limit = round(quickest or QUICKEST)
    soon, striking = rows[:, 0] < limit, rows[:, 2] < 2                       # attacks and grabs
    won = lambda part: round(float(rows[part, 1].mean()), 3) if part.sum() >= MIN_ANSWERS / 2 else None
    kinds = {}
    for k, kind in enumerate(ANSWERS):
        mine = rows[:, 2] == k
        if mine.sum() >= MIN_ANSWERS / 2:
            kinds[kind] = [int(mine.sum()), round(float(soon[mine].mean()), 3)]
    return {"n": len(rows), "limit": limit, "threats": round(float(rows[:, 3].mean()), 3), "early": round(float(soon.mean()), 3), "kinds": kinds,
            "early_won": won(soon & striking), "late_won": won(~soon & striking)}


def play_style(games):
    """{style: [share, low, high, times, share that hit, share punished]}, or None with too few attacks."""
    each = np.zeros((len(games), len(STYLES), 3))
    for g, game in enumerate(games):
        for k, hit, lost in game["styles"]:
            each[g, k] += 1, hit, lost
    total = each.sum(0)
    if total[:, 0].sum() < MIN_ATTACKS:
        return None
    rng = np.random.default_rng(6)
    draws = [each[rng.integers(0, len(games), len(games)), :, 0].sum(0) for _ in range(DRAWS)]
    low, high = np.percentile([d / max(d.sum(), 1) for d in draws], [2.5, 97.5], 0)
    return {k: [float(v) for v in (n / total[:, 0].sum(), low[i], high[i], n, hit / max(n, 1), lost / max(n, 1))]
            for i, (k, (n, hit, lost)) in enumerate(zip(STYLES, total))}
