"""Estimate reaction time from how your stick follows the opponent's choices.

When the opponent techs or rolls left rather than right, your stick should start to differ too, but
only once you have seen it. For each frame after the choice this fits

    my stick = b * (their direction) + where we both were and were moving beforehand

`b` is near zero until you react, then climbs. Where the climb begins is the estimate, and resampling whole
games gives the range. Guesses do not move it: they are measured
separately, as already moving their way before a reaction was possible.
"""
import numpy as np

from events import LAGS

MIN_EVENTS = 60


def _design(rows):
    way = np.array([r[1] for r in rows], float)
    dx, ox, ovx, mvx = (np.array([r[k] for r in rows], float) / s
                        for k, s in ((2, 40), (3, 60), (4, 10), (5, 10)))
    stick = np.array([r[6] for r in rows], float) / 100
    before = stick[:, (LAGS >= -4) & (LAGS <= 0)].mean(1)
    kinds = sorted({r[0] for r in rows})
    kind = [np.array([r[0] == k for r in rows], float) for k in kinds]
    still = [(way == 0) * k for k in kind]
    X = np.column_stack([way, dx, np.sign(dx), ox, ovx, mvx, before, *kind, *still])
    return X, stick


def _slope(XX, XY):
    return np.linalg.lstsq(XX, XY, rcond=None)[0][0]


def corner(b):
    """(first response, half way up, height) of a curve over LAGS; None if it never climbs."""
    after = LAGS >= 0
    lag, y = LAGS[after], b[after]
    smooth = np.convolve(np.pad(y, 1, mode="edge"), np.ones(3) / 3, "valid")
    top = int(np.argmax(smooth))
    base = y[:6].mean()
    height = smooth[top] - base
    if height < .1 or top < 8:
        return None
    def crossing(share):
        level = base + share * height
        k = int(np.flatnonzero(smooth[:top + 1] < level)[-1]) if (smooth[:top + 1] < level).any() else 0
        k = min(k, top - 1)
        rise = smooth[k + 1] - smooth[k]
        return lag[k] + (np.clip((level - smooth[k]) / rise, 0, 1) if rise > 0 else 0)
    # The straight part of the climb, extended down to the starting level.
    early, late = crossing(.25), crossing(.75)
    first = early - (late - early) / 2
    return float(max(first, 0)), float(crossing(.5)), float(height)


def estimate(by_game, draws=400, seed=1):
    """by_game: one list of stimulus rows per game."""
    by_game = [g for g in by_game if g]
    rows = [r for g in by_game for r in g]
    moving = sum(r[1] != 0 for r in rows)
    out = {"events": len(rows), "directional": moving, "games": len(by_game)}
    if moving < MIN_EVENTS or len(by_game) < 8:
        return {**out, "ok": False, "why": "too few examples"}
    X, Y = _design(rows)
    cuts = np.cumsum([0] + [len(g) for g in by_game])
    XX = np.array([X[a:b].T @ X[a:b] for a, b in zip(cuts, cuts[1:])])
    XY = np.array([X[a:b].T @ Y[a:b] for a, b in zip(cuts, cuts[1:])])
    curve = _slope(XX.sum(0), XY.sum(0))
    rng, curves, corners = np.random.default_rng(seed), [], []
    for _ in range(draws):
        w = np.bincount(rng.integers(0, len(by_game), len(by_game)), minlength=len(by_game))
        c = _slope(np.tensordot(w, XX, 1), np.tensordot(w, XY, 1))
        curves.append(c)
        corners.append(corner(c))
    low, high = np.percentile(curves, [2.5, 97.5], axis=0)
    # Moving their way before you could have reacted: here your earlier stick must not be adjusted for.
    free = [k for k in range(X.shape[1]) if k != 6]
    soon = (LAGS >= 0) & (LAGS <= 8)
    XX2, XY2 = XX[:, free][:, :, free], XY[:, free]
    early = []
    for _ in range(draws):
        w = np.bincount(rng.integers(0, len(by_game), len(by_game)), minlength=len(by_game))
        early.append(_slope(np.tensordot(w, XX2, 1), np.tensordot(w, XY2, 1))[soon].mean())
    out["guess"] = float(_slope(XX2.sum(0), XY2.sum(0))[soon].mean())
    out["guess_range"] = np.percentile(early, [2.5, 97.5]).tolist()
    out.update(curve=curve.tolist(), low=low.tolist(), high=high.tolist())
    found, good = corner(curve), [c for c in corners if c]
    peak = int(np.argmax(curve))
    if found is None or len(good) < .8 * draws or low[peak] <= 0:
        return {**out, "ok": False, "why": "your stick does not clearly follow these choices"}
    first, half = (np.percentile([c[k] for c in good], [2.5, 97.5]) for k in (0, 1))
    width = first[1] - first[0]
    out.update(ok=True, first=found[0], first_range=first.tolist(), half=found[1],
               half_range=half.tolist(), found_in=len(good) / draws,
               confidence="good" if width <= 5 else "fair" if width <= 10 else "low")
    return out
