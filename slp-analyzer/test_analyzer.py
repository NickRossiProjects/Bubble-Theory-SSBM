"""pytest test_analyzer.py: checks on made-up players whose reaction time is known."""
import numpy as np

import events
from reaction import LAGS, estimate


def fake(delay, spread=3, games=60, per=10, follow=.5, guess=0.0, seed=0):
    """Players who follow the opponent `delay` frames later in some cases, and drift otherwise."""
    rng, out = np.random.default_rng(seed), []
    for _ in range(games):
        rows = []
        for _ in range(per):
            dx, ox = rng.uniform(-60, 60), rng.uniform(-60, 60)
            way = int(rng.choice([-1, 0, 1], p=[.25, .5, .25]))
            if way and rng.random() < .3:
                way = -int(np.sign(ox)) or 1                 # tends to go to the middle
            stick = np.zeros(len(LAGS))
            value = np.sign(dx) * (rng.random() < .4)
            t = max(1, rng.normal(delay, spread))
            guessed = rng.random() < guess
            for k, lag in enumerate(LAGS):
                if rng.random() < .06:
                    value = rng.choice([-1, 0, 1, np.sign(dx)])
                stick[k] = value
            if way and guessed:
                stick[LAGS >= -10] = way
            elif way and rng.random() < follow:
                stick[LAGS >= t] = way
            rows.append(["tech", way, dx, ox, rng.normal(), rng.normal(),
                         [int(100 * v) for v in stick]])
        out.append(rows)
    return out


def test_known_reaction_times():
    for delay in (12, 16, 20, 25):
        found = [estimate(fake(delay, seed=s), draws=100) for s in range(6)]
        assert all(e["ok"] for e in found)
        half = np.mean([e["half"] for e in found])
        first = np.mean([e["first"] for e in found])
        print(delay, "half", round(half, 1), "first", round(first, 1),
              "range", [np.round(e["first_range"], 1).tolist() for e in found[:2]])
        assert abs(half - delay) < 1.5                       # the typical reaction
        assert delay - 7 < first < delay - 1                 # about two spreads quicker


def test_random_play_gives_no_estimate():
    assert sum(estimate(fake(16, follow=0, seed=s), draws=100)["ok"] for s in range(10)) <= 1


def test_guessing_does_not_shorten_the_estimate():
    e = estimate(fake(18, guess=.25, seed=3), draws=100)
    assert e["ok"] and abs(e["half"] - 18) < 2.5 and e["guess"] > .1


class P:
    """A bare player for the event code."""
    def __init__(self, n=200, **kw):
        z = np.zeros(n)
        for k in "x y age pct hitlag vy sx sy".split():
            setattr(self, k, z.copy())
        for k in "air lcancel buttons".split():
            setattr(self, k, z.astype(int))
        for k in "stun hurt held down gone ledge".split():
            setattr(self, k, z.astype(bool))
        self.state, self.face, self.char = np.full(n, 14), np.ones(n), 1
        self.keys, self.boxes = {57: "dtilt"}, {57: {f: [[10, 2, 3]] for f in (7, 8, 9)}}
        self.__dict__.update(kw)


def tilt(distance, hit=False, punished=False):
    me, op = P(), P()
    op.x[:] = distance
    me.state[50:78], me.age[50:78] = 57, np.arange(1, 29)
    if hit:
        me.hitlag[56:60] = op.hitlag[56:60] = 3
        op.pct[56:] = 9
    if punished:
        me.hitlag[85:89] = op.hitlag[85:89] = 3
        me.pct[85:] = 12
    return events.attacks(me, op, 80)[0]


def test_attack_outcomes():
    assert tilt(12, hit=True)["outcome"] == "hit"
    far = tilt(25)
    assert (far["outcome"], far["way"]) == ("whiff", "in front") and 7 < far["gap"] < 9.5
    assert tilt(25, punished=True)["punished"] and not far["punished"]


def test_wavedash_and_idle():
    me, op = P(), P()
    me.state[50:53], me.state[53:55], me.state[55:65], me.state[70:90] = 24, 236, 43, 20
    me.sx[53], me.sy[53] = .95, -.3
    e = events.execution(me, op)
    assert e["wavedash"][0][:2] == [0, 17.5]
    assert e["idle"] == [["wavedash or waveland", 5]]


def player_with_line(line, games=40, seed=0, answer=0.0):
    """Someone who commits when closer than `line`, and shields `answer` more after an attack."""
    from events import DECISIONS, SPAN, STEPS, BAND, EARLY, LATE
    rng, out = np.random.default_rng(seed), []
    for _ in range(games):
        step = rng.integers(0, STEPS, 120)
        chance = 1 / (1 + np.exp(((step + .5) * BAND - line) / 6))
        kind = np.where(rng.random(120) < chance, DECISIONS.index("attack"), DECISIONS.index("dash in"))
        near = lambda extra: [[9, 0, 1, float(rng.binomial(9, .1)), 1],
                              [17, 0, 2, float(rng.binomial(17, .1 + extra)), 2]]
        usual = np.zeros((STEPS, 3, 5))
        for s in range(STEPS):
            usual[s] = [[20, 0, 0, 0, 0], [180, 0, 20, 18, 20], [340, 0, 40, 34, 40]]
        out.append({"habits": {"time": [600] * STEPS, "mine": list(zip(step.tolist(), kind.tolist())),
                               "theirs": [[0, int(rng.integers(0, STEPS)), near(answer)] for _ in range(8)],
                               "usual": usual.tolist()}})
    assert EARLY.sum() == 9 and LATE.sum() == 17 and len(SPAN) == 33
    return out


def test_commit_line_is_found():
    import habits
    for line in (18, 27, 38):
        c, lo, hi = habits.decisions(player_with_line(line))["lines"]["commit"]
        assert abs(c - line) < 2.5 and lo < c < hi


def test_responses_only_when_real():
    import habits
    row = habits.responses(player_with_line(25, answer=.12))[0]
    assert habits.words(row) == ["shield more"]
    false = sum(bool(habits.words(r)) for s in range(10)
                for r in habits.responses(player_with_line(25, seed=s)))
    assert false <= 1


def test_look_names():
    from types import SimpleNamespace as N
    from replay import look
    assert look(N(character=2, costume=3, name_tag="")) == "FOX GREEN"
    assert look(N(character=2, costume=3, name_tag="ＡＢＣＤ")) == "FOX GREEN [ABCD]"
    assert look(N(character=15, costume=4, name_tag=None)) == "JIGGLYPUFF YELLOW"


def test_decision_timing_is_recovered():
    import deciding as q
    rng, games = np.random.default_rng(4), []
    true = .15 * np.exp(-q.MID / 40)
    what, gap = np.ones(len(q.DOING)), np.array([1.3, 1.0, .7])
    what[1] = 1.6
    for _ in range(60):
        cells = []
        for d in range(q.STEPS):
            for w in range(len(q.DOING)):
                for v in range(3):
                    n = int(rng.integers(0, 12))
                    cells.append([d, w, v, n, int(rng.binomial(n, min(1, true[d] * what[w] * gap[v])))])
        games.append({"picking": {"cells": cells, "kinds": [[1, 0]] * 10}})
    m = q.model(games)
    assert np.allclose(m["chance"][1:-1] / true[1:-1], m["chance"][5] / true[5], rtol=.3)
    assert 1.35 < m["what"][1] / m["what"][0] < 1.85 and 1.5 < m["gap"][0] / m["gap"][2] < 2.2
    assert abs(m["rings"][q.NOW][0] - 40 * np.log(.15 / (np.log(2) / q.NOW))) < 12
    assert q.ring(np.full(q.STEPS, .001), q.NOW) is None                 # someone who never hurries


def attacker(pays, even, games=60, seed=0):
    """Someone whose hits minus punishes fall in a line through .1 at `pays` and 0 at `even`."""
    rng, out = np.random.default_rng(seed), []
    for _ in range(games):
        rows = []
        for d in rng.uniform(0, 70, 60):
            net = np.clip(.1 * (even - d) / (even - pays), -.5, .5)
            u = rng.random()
            hit, lost = u < .3 + net / 2, u > .7 + net / 2
            rows.append({"move": "bair" if rng.random() < .5 else "nair", "neutral": True, "dx": float(d), "dy": 0.0,
                         "outcome": "hit" if hit else "whiff", "punished": bool(lost), "gap": 1.0})
        out.append({"attacks": rows})
    return out


def test_where_attacks_work_is_found():
    import outcomes
    for pays, even in ((25, 35), (35, 50)):
        found = np.array([[outcomes.model(attacker(pays, even, seed=s))["rings"][n][0] for n in ("pays", "even")]
                          for s in range(6)])
        assert np.all(abs(found.mean(0) - (pays, even)) < 3.5), found
    m = outcomes.model(attacker(25, 35))
    assert len(m["moves"][2]) == 2 and m["bands"][2][1] > m["bands"][2][2]
    assert outcomes.model(attacker(25, 35, games=3)) is None                          # too few


def test_answers_to_an_attack():
    def play(mine, theirs=50, gap=14, hit=False, hurt=None, face=-1, stopped=None):
        me, op = P(), P()
        op.x[:], op.face[:] = gap, face
        op.state[theirs:theirs + 28], op.age[theirs:theirs + 28] = 57, np.arange(1, 29)
        me.state[mine:mine + 28], me.age[mine:mine + 28] = 57, np.arange(1, 29)
        if hit:
            me.hitlag[mine + 6:mine + 9] = op.hitlag[mine + 6:mine + 9] = 3
            op.pct[mine + 6:] = 9
        if hurt:
            me.hurt[hurt:hurt + 3] = True
        if stopped:
            op.state[stopped:], op.hurt[stopped:] = 76, True
        return events.answers(me, op)
    assert play(54) == [[4, 0, 0, 1]] and play(68, hit=True) == [[18, 1, 0, 1]]
    assert play(54, gap=22) == [[4, 0, 0, 0]]                                      # would have just missed
    assert play(54, gap=60) == play(54, gap=22, face=1) == play(40) == play(54, hurt=52) == play(110) == []
    assert play(52, stopped=54) == [[2, 0, 0, 1]]                                 # stopped before its hitbox came out


def test_share_of_early_answers():
    import outcomes
    games = [{"answers": [[5, 1, 0, 1]] * 5 + [[5, 0, 2, 0]] + [[20, 0, 1, 0]] * 4}] * 10
    found = outcomes.answers(games, 15.0)
    assert (found["n"], found["early"], found["early_won"], found["late_won"]) == (100, .6, 1.0, 0.0)
    assert found["threats"] == .5
    assert found["kinds"] == {"attack": [50, 1.0], "grab": [40, 0.0]}                 # too few shields
    assert outcomes.answers(games[:2]) is None and outcomes.answers(games, 4)["early"] == 0


def test_play_style():
    me, op = P(), P()
    op.x[:] = 30
    me.state[60:88], me.age[60:88] = 57, np.arange(1, 29)
    look = lambda: [events.STYLES[r[0]] for r in events.styles(me, op, events.attacks(me, op, 80))]
    assert look() == ["wall"]
    op.state[40:68], op.age[40:68] = 57, np.arange(1, 29)
    assert look() == ["punish"]
    me.x[:32] = 12                                                    # stood closer until just before their attack
    assert look() == ["bait"]


def test_play_style_shares():
    import outcomes
    games = [{"styles": [[0, 1, 0]] * 3 + [[1, 0, 1]] * 7}] * 40
    m = outcomes.play_style(games)
    assert abs(m["wall"][0] - .3) < 1e-9 and m["wall"][4] == 1 and m["in"][5] == 1 and m["bait"][0] == 0
    assert outcomes.play_style(games[:5]) is None


def test_version_is_in_the_changelog():
    import pathlib
    import ranges
    text = pathlib.Path(ranges.__file__).with_name("CHANGELOG.md").read_text(encoding="utf-8")
    assert text.split("**")[1] == ranges.VERSION


def test_old_folder_is_carried_over(tmp_path, monkeypatch):
    import analyze
    old, new = tmp_path / "old", tmp_path / "new"
    (old / "players").mkdir(parents=True)
    (old / "cache" / "x").mkdir(parents=True)
    (old / "ranges.json").write_text("mine")
    (old / "players" / "ABCD-123.json").write_text("old")
    (old / "cache" / "x" / "a.gz").write_text("read")
    (new / "players").mkdir(parents=True)
    (new / "players" / "ABCD-123.json").write_text("newer")
    monkeypatch.setattr(analyze, "OLD_DIR", old)
    monkeypatch.setattr(analyze, "DATA_DIR", new)
    monkeypatch.setattr(analyze, "CACHE", new / "analyzer" / "cache")
    analyze.carry_over()
    analyze.carry_over()                                         # harmless a second time
    assert (new / "ranges.json").read_text() == "mine" and (old / "ranges.json").exists()
    assert (new / "players" / "ABCD-123.json").read_text() == "newer"
    assert (new / "analyzer" / "cache" / "x" / "a.gz").read_text() == "read"


def test_a_handful_of_decisions_is_not_drawn(monkeypatch):
    """Too few to fill even the first distance band: this used to divide by zero."""
    import report
    monkeypatch.setattr(report, "decisions", lambda games: {"last": 0, "counts": np.zeros((4, 1))})
    assert "Not enough" in report.habit_section([], "Fox", [])
