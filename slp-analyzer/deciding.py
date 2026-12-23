"""When you decide: how soon you stop moving around and pick something, by distance and situation.

While you are free in neutral there is some chance, each frame, that you pick: attack, jump, grab,
shield, dodge. That chance is modelled as

    chance = by distance  x  what the opponent is doing  x  whether the gap is closing

and turned into a typical wait: the number of frames by which you have picked half of the time.
"""
import numpy as np

from events import BAND, DOING, GAP, PICKS, STEPS

SOON, NOW = 15, 8              # typical waits, in frames, that the two rings stand for
MIN_PICKS, PRIOR, DRAWS = 300, 30, 200
MID = (np.arange(STEPS) + .5) * BAND


def counts(games):
    frames, picks = np.zeros((2, len(games), STEPS, len(DOING), len(GAP)))
    for g, game in enumerate(games):
        for d, w, v, n, k in game["picking"]["cells"]:
            frames[g, d, w, v], picks[g, d, w, v] = n, k
    return frames, picks


def fit(frames, picks):
    """(chance per frame by distance, factor for each thing they do, factor for the gap)."""
    what, gap = np.ones(len(DOING)), np.ones(len(GAP))
    # Neighbouring distances share evidence, weighted by how many frames each has.
    near = np.exp(-((MID[:, None] - MID[None]) / 5) ** 2 / 2)
    for _ in range(12):
        expected = (frames * what[None, :, None] * gap[None, None]).sum((1, 2))
        chance = near @ picks.sum((1, 2)) / np.maximum(near @ expected, 1e-9)
        base = frames * chance[:, None, None]
        # PRIOR extra picks at the average pull rare situations towards no effect.
        what = (picks.sum((0, 2)) + PRIOR) / ((base * gap).sum((0, 2)) + PRIOR)
        gap = (picks.sum((0, 1)) + PRIOR) / ((base * what[None, :, None]).sum((0, 1)) + PRIOR)
    return chance, what, gap


def wait(chance):
    """Typical frames until a pick."""
    return np.log(2) / np.maximum(chance, 1e-6)


def ring(chance, frames):
    """How far out the typical wait stays at or under `frames`; None if it never does, even up close."""
    fine = np.linspace(MID[0], MID[-1], 400)
    slow = wait(np.interp(fine, MID, chance)) > frames
    if slow[0]:
        return None
    return float(fine[np.argmax(slow)] if slow.any() else fine[-1])


def model(games):
    """Everything the report and overlay need, or None with too few picks."""
    frames, picks = counts(games)
    if picks.sum() < MIN_PICKS:
        return None
    chance, what, gap = fit(frames.sum(0), picks.sum(0))
    rng, spread = np.random.default_rng(2), {NOW: [], SOON: []}
    for _ in range(DRAWS):
        w = np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games)).astype(float)
        c, *_ = fit(np.tensordot(w, frames, 1), np.tensordot(w, picks, 1))
        for limit in spread:
            spread[limit].append(ring(c, limit) or 0.0)
    kinds = np.zeros((STEPS, len(PICKS)))
    for game in games:
        for d, k in game["picking"]["kinds"]:
            kinds[d, k] += 1
    return {"chance": chance, "what": what, "gap": gap, "kinds": kinds, "picks": int(picks.sum()),
            "seen": frames.sum((0, 2, 3)), "seen_what": frames.sum((0, 1, 3)),
            "rings": {n: [ring(chance, n), *np.percentile(spread[n], [2.5, 97.5])] for n in spread}}


def for_overlay(games):
    m = model(games)
    if m is None or m["rings"][SOON][0] is None:
        return None
    bands = []
    for k in range(STEPS):
        c = m["kinds"][max(0, k - 1):k + 2].sum(0)
        bands.append([[PICKS[t], round(float(c[t] / c.sum()), 2)] for t in np.argsort(-c)[:3] if c[t] >= 5])
    return {"step": BAND, "picks": m["picks"], "chance": np.round(m["chance"], 5).tolist(), "now": NOW, "soon": SOON,
            "what": dict(zip(DOING, np.round(m["what"], 3).tolist())),
            "gap": dict(zip(GAP, np.round(m["gap"], 3).tolist())), "bands": bands}
