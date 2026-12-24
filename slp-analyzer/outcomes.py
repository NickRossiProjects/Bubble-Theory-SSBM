"""Where your attacks work, and how soon you attack back after theirs.

For every attack you start in neutral: did it hit, or did it miss or get shielded and leave you hit or
grabbed? The difference between the two, by the distance at which the move starts, is what the overlay draws.
"""
from collections import defaultdict

import numpy as np

from events import BAND, STEPS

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
    """Everything the report and the overlay need, or None with too few attacks."""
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
    """How often you attack back too soon after their attack for it to be a reaction, and how each kind goes."""
    rows = np.array([a for g in games for a in g["answers"]], float).reshape(-1, 2)
    if len(rows) < MIN_ANSWERS:
        return None
    limit = round(quickest or QUICKEST)
    soon = rows[:, 0] < limit
    won = lambda part: round(float(rows[part, 1].mean()), 3) if part.sum() >= MIN_ANSWERS / 2 else None
    return {"n": len(rows), "limit": limit, "early": round(float(soon.mean()), 3),
            "early_won": won(soon), "late_won": won(~soon)}


def for_overlay(games):
    m = model(games)
    if m is None or not m["rings"]:
        return None
    tidy = lambda row: row and [v if isinstance(v, (int, str)) else round(float(v), 2) for v in row]
    ring = lambda name: round(m["rings"][name][0], 1) if name in m["rings"] else None
    return {"step": BAND, "pays": ring("pays"), "even": ring("even"), "bands": [tidy(b) for b in m["bands"]],
            "moves": [[tidy(r) for r in rows] for rows in m["moves"]]}
