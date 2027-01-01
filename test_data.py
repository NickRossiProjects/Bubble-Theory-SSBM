"""Tests for the filled-in moves, projectiles before they are fired, and learning hitboxes from the game."""
import json

import melee
import numpy as np
import pytest

import hitdata
import lasers
import learn
import moves
import overlay
import reach
from test_overlay import fake, player, reached

C, A = melee.Character, melee.Action


def active(char, action):
    data = reach.move_arrays(char, action)
    return [int(f) for f, on in zip(data[0], data[6]) if on.any()]


@pytest.mark.parametrize("char, action, frames", [
    (C.JIGGLYPUFF, 50, range(4, 15)), (C.LUIGI, 50, (4, 10, 16, 22, 29, 37)), (C.MARIO, 50, range(6, 26)),
    (C.YOSHI, 50, range(10, 24)), (C.ROY, 50, range(12, 16)), (C.BOWSER, 50, range(10, 18)), (C.DK, 50, range(9, 21)), (C.ROY, 69, range(7, 11))])
def test_filled_in_moves_hit_on_the_published_frames(char, action, frames):
    assert active(char, action) == list(frames)


def test_jigglypuffs_dash_attack_reaches_what_it_hit_in_replays():
    """On frame 4 it hit opponents up to about 14 units away and missed from about 15."""
    data = reach.move_arrays(C.JIGGLYPUFF, 50)
    i = list(data[0]).index(4)
    front = data[3][i][0] + data[5][i][0]
    assert 9 < front < 12                                             # plus 4 or so for the opponent's own body
    p = player(C.JIGGLYPUFF, 20, action_frame=3)                      # dashing
    with_it = reach.compute(p, 14)
    without = reach.compute(p, 14, off=frozenset({"dashattack"}))
    assert (with_it <= 14).sum() > (without <= 14).sum()


@pytest.mark.parametrize("char", list(lasers.THROWN))
def test_projectiles_appear_when_and_where_they_are_fired(char):
    kind = lasers.THROWN[char]
    p, fire = player(char), lasers.fire_frame(kind, False)
    (x, y), window = kind.ground_muzzle, fire + 6
    grid = reach.compute(p, window, enabled={"specials"}, off=frozenset(set(moves.MOVE_KEYS) - {kind.key}))
    assert reached(grid, x, y, window) in (fire, fire + 1)
    vx, vy = kind.ground_speed
    if kind.bounce != "crawl":
        assert abs(reached(grid, x + 5 * vx, y + 5 * vy + kind.fall * 15, window) - fire - 5) <= 2
    off = reach.compute(p, window, enabled={"specials"}, off=frozenset({kind.key}))
    early = reach.compute(p, fire - 1, enabled={"specials"}, off=frozenset(set(moves.MOVE_KEYS) - {kind.key}))
    assert (off != grid).any() and reached(early, x + 3, y, fire - 1) is None


def test_a_throw_already_under_way_comes_out_sooner():
    kind = lasers.THROWN[C.LUIGI]
    assert lasers.frames_left(kind, 341, 5) == 12 and lasers.frames_left(kind, 341, 17) is None
    assert lasers.frames_left(kind, 14, 1) is None and lasers.frames_left(lasers.THROWN[C.SHEIK], 342, 9) == 5
    x, y = kind.ground_muzzle
    grid = reach.compute(player(C.LUIGI, 341, action_frame=12), 8, enabled={"specials"})
    assert reached(grid, x, y, 8) == 5


def test_pills_bounce_and_stop_speeding_up():
    kind = lasers.THROWN[C.DOC]
    pieces = lasers.flight(kind, 14, 0.0, 6.65, 1, False, 0.0)
    assert pieces[0][5] <= 6 and pieces[1][4] > 0                     # down for 6 frames or so, then up again
    assert pieces[1][3] == pytest.approx(kind.ground_speed[0] * .85)
    assert sum(p[5] for p in pieces) == kind.life
    long = lasers.flight(kind, 14, 0.0, 6.65, 1, True, None)
    assert long[-1][4] == -lasers.FASTEST and long[-1][7] == 0


def test_a_jolt_follows_the_floor():
    pieces = lasers.flight(lasers.THROWN[C.PIKACHU], 18, 0.0, 10.0, 1, True, 0.0)
    after = [p for p in pieces if p[0] > pieces[1][0]]
    assert all(-2 < p[2] < 14 for p in after) and after[-1][1] > 60


def test_rising_laser_starts_lower_than_the_old_estimate():
    """The muzzle is 9.6 above where Fox was a frame earlier, however fast he rises or falls."""
    x, y = lasers.BLASTERS[C.FOX].air_muzzle
    p = player(C.FOX, 344, False, y=60.0, action_frame=3, speed_y_self=0.0, off_stage=True)
    assert (x, y) == (16.40, 9.59)
    grid = reach.compute(p, 12, enabled={"specials"}, off=frozenset(set(moves.MOVE_KEYS) - {"neutralb"}))
    assert (grid <= 12).any()


# -- learning ----------------------------------------------------------------

def use(learner, char=C.DK, action=50, last=30, hits=range(9, 21), after=14, skip=(), start=1, check=False, face=True):
    way = 1 if face else -1
    for f in [f for f in range(start, last + 1) if f not in skip]:
        for _ in range(2):                                            # read more often than the game updates
            x = 100.0 + way * f
            p = player(char, action, x=x, action_frame=f, facing=face)
            box = ((x + way * 12.0, 6.0, 5.5),) if f in hits else ()
            learner.see([((1, 0), p, None, (), None, 0)], {(1, 0): box}, check)
    learner.see([((1, 0), player(char, after), None, (), None, 0)], {})


@pytest.fixture
def table(monkeypatch):
    """As if Donkey Kong's dash attack were still missing and Luigi's an estimate. Puts the table back afterwards."""
    saved = {c: dict(v) for c, v in reach.FD.framedata.items()}
    del reach.FD.framedata[C.DK][learn.melee.Action(50)]
    monkeypatch.setattr(learn.hitdata, "LAST_HIT", {(C.DK, 50): 20, (C.LUIGI, 50): 37})
    monkeypatch.setattr(learn.hitdata, "ESTIMATED", {(C.LUIGI, 50)})
    reach.move_arrays.cache_clear()
    reach.chain_arrays.cache_clear()
    reach.tilts.cache_clear()
    yield
    for c, v in saved.items():
        reach.FD.framedata[c] = v
    reach.move_arrays.cache_clear()
    reach.chain_arrays.cache_clear()
    reach.tilts.cache_clear()


@pytest.mark.parametrize("face", [True, False])
def test_learns_a_missing_move(table, face):
    assert reach.move_arrays(C.DK, 50) is None
    before = reach.compute(player(C.DK, 20, action_frame=3), 14)
    learner = learn.Learner()
    use(learner, face=face)
    data = reach.move_arrays(C.DK, 50)
    assert active(C.DK, 50) == list(range(9, 21))
    i = list(data[0]).index(9)
    assert (data[3][i][0], data[4][i][0], data[5][i][0]) == (12.0, 6.0, 5.5) and data[1][i] == pytest.approx(8)
    assert (reach.compute(player(C.DK, 20, action_frame=3), 14) <= 14).sum() > (before <= 14).sum()
    saved = json.loads(learn.FILE.read_text())
    assert list(saved["moves"]) == ["DK"] and "DK dash attack" not in learner.summary()


def test_what_was_learned_is_used_next_time(table):
    use(learn.Learner())
    reach.FD.framedata[C.DK].pop(A(50))
    reach.move_arrays.cache_clear()
    assert reach.move_arrays(C.DK, 50) is None
    learn.Learner()
    assert active(C.DK, 50) == list(range(9, 21))


@pytest.mark.parametrize("how", [dict(last=15), dict(skip=(10,)), dict(start=4)])       # each on its own
def test_a_move_not_seen_whole_is_not_learned(table, how):
    use(learn.Learner(), **how)
    assert reach.move_arrays(C.DK, 50) is None


def test_estimates_are_replaced_but_exact_moves_are_not(table):
    learner = learn.Learner()
    fox = reach.move_arrays(C.FOX, 56)[3].copy()
    use(learner, C.FOX, 56, hits=range(5, 9))
    assert (reach.move_arrays(C.FOX, 56)[3] == fox).all()
    travel = reach.move_arrays(C.LUIGI, 50)[1].copy()
    use(learner, C.LUIGI, 50, last=45, hits=(4, 10, 16, 22, 29, 37))
    data = reach.move_arrays(C.LUIGI, 50)
    assert data[3][3][0] == 12.0 and reach.frames_of(C.LUIGI, 50)[59]["iasa"]
    assert np.allclose(data[1], travel)                                 # how far it goes was already known exactly


def test_check_against_the_game(table):
    learner = learn.Learner()
    data = reach.move_arrays(C.FOX, 56)
    for f in range(1, 24):
        i = {int(v): k for k, v in enumerate(data[0])}.get(f)
        box = tuple((data[3][i][k], data[4][i][k], data[5][i][k]) for k in range(4) if data[6][i][k]) if i is not None else ()
        learner.see([((1, 0), player(C.FOX, 56, action_frame=f), None, (), None, 0)], {(1, 0): box}, True)
    learner.see([((1, 0), player(C.FOX), None, (), None, 0)], {}, True)
    assert learner.wrong() == [] and "ok      FOX" in learn.REPORT.read_text()
    use(learner, C.FALCO, 56, hits=range(5, 9), check=True)
    assert learner.wrong() == [(C.FALCO, 56)] and "DIFFERS FALCO" in learn.REPORT.read_text()
    assert "2 checked, 1 different" in learner.summary()


def test_several_uses_are_put_together(table):
    """A slow computer misses frames, different ones each time. Any one gap used to throw the whole use away."""
    learner = learn.Learner()
    use(learner, skip=range(3, 40, 5))
    assert reach.move_arrays(C.DK, 50) is None and "DK dash attack (" in learner.summary()
    use(learner, start=2, skip=range(5, 40, 5))                       # first seen a frame later
    assert active(C.DK, 50) == list(range(9, 21))
    data = reach.move_arrays(C.DK, 50)
    assert data[1][19] == pytest.approx(19) and "DK" not in learner.summary()


def test_a_laggy_game_is_learned_in_a_few_tries(table, tmp_path):
    rng, tries = np.random.default_rng(0), []
    for _ in range(20):
        learner, n = learn.Learner(tmp_path / f"{len(tries)}.json"), 0
        reach.FD.framedata[C.DK].pop(learn.melee.Action(50), None)
        reach.move_arrays.cache_clear()
        while C.DK not in learner.known and n < 20:
            n += 1
            use(learner, skip=[f for f in range(1, 31) if rng.random() < .2])       # one frame in five is missed
        tries.append(n)
    assert max(tries) <= 7


def test_a_position_read_too_early_is_put_right():
    smooth = {f: (float(2 * f), 0.0, [[5.0, 8.0, 4.0]]) for f in range(1, 9)}
    late = dict(smooth)
    late[4] = 6.0, 0.0, [[7.0, 8.0, 4.0]]                            # the fighter not moved on yet, the hitbox moved
    late[7] = 12.0, 0.0, [[5.0, 8.0, 4.0]]                           # neither moved on yet
    assert learn.mend(late) == smooth and learn.mend(smooth) == smooth
    still = {f: (3.0, 0.0, [[5.0, 8.0, 4.0]]) for f in range(1, 9)}
    assert learn.mend(still) == still


def test_drift_is_not_part_of_an_aerial(table):
    reach.FD.framedata[C.ROY].pop(learn.melee.Action(69))
    learner = learn.Learner()
    use(learner, C.ROY, 69, hits=range(7, 11), after=29)
    data = reach.move_arrays(C.ROY, 69)
    assert active(C.ROY, 69) == [7, 8, 9, 10] and not data[1].any()


def test_a_reading_that_straddles_two_frames_is_not_learned_from(table, monkeypatch):
    """Bowser's last hitbox was lost like that: the frame was read, then the hitboxes after it had ended."""
    s, count, seen = overlay.Source(fake(), overlay.parse(["--delay", "0"])), iter([5, 5, 6, 7, 8, 8]), []
    monkeypatch.setattr(s.game, "frames", lambda: next(count))
    monkeypatch.setattr(s.learner, "see", lambda *a: seen.append(1))
    for want in (1, 1, 2):
        s.next()
        assert len(seen) == want


def test_a_move_built_in_since_is_not_replaced_by_an_old_file():
    learn.FILE.write_text(json.dumps({"moves": {"BOWSER": {"50": {"10": [0, 0, [[1, 1, 1]]], "11": [0, 0, []]}}}, "radii": {}}))
    learner = learn.Learner()
    assert not learner.known and active(C.BOWSER, 50) == list(range(10, 18)) and "No gaps" in learner.summary()


def test_checking_keeps_the_measurements(table):
    learner = learn.Learner()
    use(learner, C.FALCO, 56, hits=range(5, 9), check=True)
    use(learner, C.FALCO, 353, hits=range(3, 6), after=354, check=True)            # one stage of a longer move
    saved = json.loads(learn.CHECKED.read_text())["FALCO"]
    assert saved["56"]["ran its course"] == 30 and saved["353"]["ran its course"] is None
    assert saved["353"]["frames"]["4"][2] == [[12.0, 6.0, 5.5]] and not learner.known


def test_measured_moves_are_built_in():
    """Read from a real game: Jigglypuff's is much higher than the estimate was."""
    data = reach.move_arrays(C.JIGGLYPUFF, 50)
    assert all(8 < y < 9 for y in data[4][data[6]]) and (C.JIGGLYPUFF, 50) not in learn.hitdata.ESTIMATED
    data = reach.move_arrays(C.ROY, 69)
    assert data[6].sum() == 16 and data[3][data[6]].min() == pytest.approx(-13.498)


def test_real_projectile_size_is_learned():
    learner = learn.Learner()
    see = lambda vx, r: learner.see([((1, 0), player(C.LUIGI), None, ((9.0, 8.0, vx, 0.0, 40, r, 0.0),), None, 0)], {})
    see(3.3, 9.0)                                                     # something else he sent flying
    assert lasers.RADII == {}
    see(-1.2, 2.7)
    assert lasers.RADII == {C.LUIGI: 2.7} and json.loads(learn.FILE.read_text())["radii"] == {"LUIGI": 2.7}


def test_a_damaged_file_is_ignored():
    learn.FILE.write_text("{not json")
    assert learn.Learner().known == {}


def test_overlay_learns_as_it_runs(table, monkeypatch):
    s = overlay.Source(fake(fighters=((1, C.DK, 0.0), (2, C.FOX, 60.0))), overlay.parse(["--delay", "0"]))
    real, now = s.game.player, [1]
    def one(port, follower=False):
        p = real(port, follower)
        return player(C.DK, 50 if now[0] <= 30 else 14, action_frame=now[0]) if p and port == 1 else p
    monkeypatch.setattr(s.game, "player", one)
    monkeypatch.setattr(s.game, "hitboxes", lambda port, follower=False:
                        ((12.0, 6.0, 5.5),) if port == 1 and 9 <= now[0] <= 20 else ())
    for f in range(1, 33):
        now[0] = f
        s.next()
    assert active(C.DK, 50) == list(range(9, 21)) and s.learner.summary().startswith("1 learned")


def test_kirbys_hammer_is_counted():
    assert active(C.KIRBY, 383) == list(range(22, 29)) and moves.move_key(C.KIRBY, [383]) == "sideb"
    only = frozenset(set(moves.MOVE_KEYS) - {"sideb"})
    with_it = reach.compute(player(C.KIRBY), 25, enabled={"specials"}, off=only)
    assert reached(with_it, 15.7, 3.7, 25) == 24
    assert not (reach.compute(player(C.KIRBY), 25, enabled={"specials"}, off=only | {"sideb"}) <= 25).any()


@pytest.mark.parametrize("char, action, speed, travel, hitbox", [            # measured in the real game
    (C.FOX, 355, (0, 0), (49.2, 0.0), (3.8, 5.3)), (C.FOX, 356, (2.639, 2.735), (35.0, 36.3), (4.5, 8.9)),
    (C.FOX, 356, (0, 3.8), (0.0, 50.0), (2.7, 11.7)), (C.FALCO, 356, (0, 4.2), (0.0, 47.5), (1.4, 12.3))])
@pytest.mark.parametrize("face", [1, -1])
def test_fire_fox_goes_where_it_is_aimed(char, action, speed, travel, hitbox, face):
    """It used to be drawn going straight up, whatever its direction."""
    p = player(char, action, action == 355, facing=face > 0, speed_air_x_self=face * speed[0], speed_y_self=speed[1])
    _, x, y, hx, hy, r, on = reach.flight(p)
    if speed != (0, 3.8):
        assert (x[15] - x[0], y[15] - y[0]) == pytest.approx(travel, abs=1)
    assert (hx[0][0], hy[0][0]) == pytest.approx(hitbox, abs=.35) and on.sum() == len(x)
    grid = reach.compute(p, 8)                                               # and that is what is drawn
    assert reached(grid, face * (x[8] - x[0] + hx[0][0]), y[8] - y[0] + hy[0][0], 8) in (7, 8)          # its edge gets there first


def test_flights_are_not_learned_as_one_fixed_move():
    learner = learn.Learner()
    use(learner, C.FOX, 355, hits=range(1, 30), check=True)
    assert not learner.known and not learner.checked and reach.flight(player(C.MARTH, 356)) is None


def test_every_character_has_every_normal():
    missing = {(c, i) for c in overlay.stats.CHARACTERS for i in (50, 53, 56, 57, 60, 63, 64, 65, 66, 67, 68, 69)
               if reach.move_arrays(c, i) is None}
    own = {(C.PEACH, 60), (C.NESS, 60), (C.NESS, 63), (C.NESS, 64), (C.KIRBY, 50)}     # kept under other numbers
    own |= {(C.GAMEANDWATCH, i) for i in (57, 60, 65, 67, 68)}
    assert missing == own and not learn.hitdata.ESTIMATED and not learn.hitdata.LAST_HIT


@pytest.mark.parametrize("char, where, key, first", [
    (C.MEWTWO, "ground", "neutralb", 17), (C.KIRBY, "air", "downb", 30), (C.LUIGI, "ground", "sideb", 23),
    (C.PIKACHU, "air", "sideb", 5), (C.ROY, "ground", "neutralb", 16), (C.MARIO, "ground", "downb", 8),
    (C.DOC, "ground", "downb", 8), (C.POPO, "ground", "sideb", 12), (C.FOX, "ground", "upb", 20),
    (C.JIGGLYPUFF, "ground", "sideb", 12), (C.CPTFALCON, "ground", "neutralb", 52)])
def test_specials_start_on_the_published_frame(char, where, key, first):
    starts = []
    for chain in moves.SPECIALS[char][where]:
        if moves.move_key(char, chain) == key:
            data = reach.chain_arrays(char, tuple(chain))
            starts += [int(t) for t, on in zip(data[0], data[6]) if on.any()]
    assert min(starts) == first


def test_ness_cannot_hit_with_pk_thunder_two_out_of_nowhere():
    assert moves.SPECIALS[C.NESS]["air"] == [] and moves.move_key(C.NESS, (365,)) == "upb"


def reaches(p, x, y, window):
    """Whether the point is covered within the window."""
    xs, ys = reach.axes(reach.CELL)
    return reach.compute(p, window)[int(np.abs(ys - y).argmin()), int(np.abs(xs - x).argmin())] <= window


def test_about_to_land_is_not_under_the_stage():
    """Falling fast, they are a little below the floor on the last frame in the air."""
    p = player(C.FOX, 67, ground=False, y=-2.2, speed_y_self=-3.4)
    p.action_frame = 22
    assert reaches(p, 3.0, 6.0, 7)                            # shine, on the fifth frame after touching down
    p.off_stage = True
    assert not reaches(p, 3.0, 6.0, 7)


def test_the_next_jab_of_a_string():
    p = player(C.LUIGI, 44)
    p.action_frame = 5
    fresh = player(C.LUIGI, 45)
    fresh.action_frame = 0
    first = lambda q: int(reach.compute(q, 7)[reach.compute(q, 7) <= 7].min())
    assert first(p) <= first(fresh) + 1                        # at once, not after the first jab is over


def test_fire_fox_covers_every_way_it_can_go():
    p = player(C.FOX, 354, ground=False, y=60.0)
    p.action_frame = 41
    for angle in range(0, 360, 15):
        a = np.radians(angle)
        assert reaches(p, 20 * np.cos(a), 8 + 20 * np.sin(a), 7), angle
    p.action_frame = 34                                        # it does not go within this window
    assert not reaches(p, 20.0, 8.0, 7)
    p = player(C.FOX, 353)
    p.action_frame = 41
    assert reaches(p, 20.0, 8.0, 7) and not reaches(p, 14.0, -14.0, 7)


def test_dolphin_slash_can_be_tilted():
    p = player(C.MARTH, 368, ground=False, y=30.0)
    p.action_frame = 2
    assert reaches(p, 22.0, 45.0, 7) and reaches(p, -22.0, 45.0, 7)
    p.action_frame, p.speed_air_x_self, p.speed_y_self = 7, 0.0, 15.0            # already going straight up
    straight = reach.compute(p, 3)
    p.speed_air_x_self = 5.0
    assert not np.array_equal(straight, reach.compute(p, 3))


def test_a_special_drifts_while_it_winds_up():
    p = player(C.JIGGLYPUFF, 364, ground=False, y=60.0)
    p.action_frame = 5
    still = np.flatnonzero((reach.compute(p, 7, off=frozenset({"nair"})) <= 7).any(0)).max()
    p.speed_air_x_self = 1.2
    assert np.flatnonzero((reach.compute(p, 7, off=frozenset({"nair"})) <= 7).any(0)).max() > still + 5 / reach.CELL


def test_moves_that_were_recorded_facing_the_other_way():
    ahead = lambda char, state: (m := reach.move_arrays(char, state))[3][m[6]]
    for char, states in hitdata.MIRRORED.items():
        for state in states:
            assert (ahead(char, state) > 0).all(), (char, state)
    for char, ground, air in ((C.LUIGI, 355, 356), (C.GANONDORF, 353, 354)):        # the same move in the air
        assert np.allclose(ahead(char, ground)[:8], ahead(char, air)[:8], atol=.3)
    before = {k: dict(v) for k, v in reach.FD.framedata.items()}
    hitdata.install(reach.FD.framedata)                                            # does not turn them back
    assert all(before[c][a] is reach.FD.framedata[c][a] for c in hitdata.MIRRORED for a in before[c])
    samus = player(C.SAMUS, 357, ground=False, y=40.0)
    samus.action_frame = 8
    grid = reach.compute(samus, 20, off=frozenset(moves.expand([k for k in moves.CATEGORY_KEYS if k != "grabs"])))
    xs = np.flatnonzero((grid <= 20).any(0)) * reach.CELL + reach.X_MIN
    assert xs.max() > 40 and xs.min() > -5
