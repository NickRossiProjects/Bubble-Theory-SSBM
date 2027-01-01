"""Tests for the stun counter and the follow-up check."""
import dataclasses
import struct

import melee
import numpy as np
import pytest

import combo
import di
import memory
import moves
import overlay
import reach
from test_overlay import fake, launched, player

FOX, FALCO = melee.Character.FOX, melee.Character.FALCO


def verdict(gap, left, lag=0, paths=None, attacker=None):
    foe = attacker or player(FOX)
    near = combo.reachable(reach.compute(foe, min(left + combo.SHORT, 60), cell=combo.CELL))
    return combo.judge(near, (foe.position.x, foe.position.y), paths or [[(gap, 0.0)]], lag, left,
                       grounded=paths is None)


def test_stun_count():
    assert combo.stun(player(FOX, 88, hitstun_frames_left=18, hitlag_left=4)) == (21, "hit")
    assert combo.stun(player(FOX, 181, hitlag_left=3), shield=6) == (8, "shield")
    for free in (player(FOX), player(FOX, 38, False), player(FOX, 57, hitlag_left=5),
                 player(FOX, 88, hitstun_frames_left=0)):
        assert combo.stun(free) == (0, None)


def test_the_count_matches_what_the_heatmap_waits():
    """Someone with N frames of stun is free on the Nth, and a hit takes one more at the least."""
    grid = reach.compute(player(FOX, 88, hitstun_frames_left=12, hitlag_left=3), 30, cell=1.0)
    assert grid.min() == 14


def test_near_is_true_and_far_is_not():
    assert verdict(8, 20)[0] == combo.TRUE
    word, late = verdict(60, 6)
    assert word == combo.NO and (late is None or late >= 1)
    assert verdict(105, 5) == (combo.NO, None)


def test_spare_frames_are_exact():
    found = [verdict(12, left) for left in range(1, 25)]
    first = next(k for k, (word, _) in enumerate(found) if word == combo.TRUE)
    assert found[first][1] == 0                                       # just in time
    assert found[first + 4] == (combo.TRUE, 4)
    assert found[first - 1] == (combo.NO, 1)                          # one frame late


def test_attacker_in_lag_loses_the_follow_up():
    stuck = player(FOX, 88, hitstun_frames_left=30)
    assert verdict(8, 15)[0] == combo.TRUE and verdict(8, 15, attacker=stuck)[0] == combo.NO


def test_di_can_decide():
    near, far = [(8.0, 0.0)] * 21, [(8.0 + 6 * k, 0.0) for k in range(21)]
    assert verdict(0, 6, paths=[near[:7], near[:7]])[0] == combo.TRUE
    assert verdict(0, 3, paths=[near[:4], [(100.0, 0.0)] * 4])[0] == combo.DEPENDS
    assert verdict(0, 3, paths=[far[10:14]])[0] == combo.NO


def test_landing_ends_the_check():
    """They can tech once they land, so frames after that do not count."""
    assert verdict(0, 30, paths=[[(30.0, 0.0)] * 31])[0] == combo.TRUE
    assert verdict(0, 30, paths=[[(30.0, 0.0)] * 2])[0] == combo.NO


def test_flight_follows_the_di_lines():
    l = launched(5).launch(1)
    assert combo.flights(player(FOX), l) == [points for _, points in di.paths(l)]
    assert combo.flights(player(FOX, x=7.0), None) == [[(7.0, 0.0)]]


def stunned(monkeypatch, *options, frames=20):
    s = overlay.Source(fake(0x02, ((1, FOX, 0.0), (2, FALCO, 10.0))),
                       overlay.parse(["--delay", "0", *options]))
    real = s.game.player
    def one(port, follower=False):
        p = real(port, follower)
        if p and port == 2:
            p = player(FALCO, 88, x=10.0, hitstun_frames_left=frames)
        return p
    monkeypatch.setattr(s.game, "player", one)
    monkeypatch.setattr(s.game, "launch", lambda port, sliding=False: None)
    return s


def test_overlay_counts_and_judges(monkeypatch):
    s = stunned(monkeypatch, "--stun", "--combo", "--ports", "1")
    layers = s.next()[1]
    assert [(key, left) for key, _, left, _ in s.stuns] == [((2, 0), 20)]        # port 2 not ticked
    assert s.verdicts[(2, 0)][0] == combo.TRUE and "to spare" in s.verdicts[(2, 0)][1]
    assert [bool(image.size) for _, image, *_ in layers] == [True, False]        # no extra heatmap
    off = stunned(monkeypatch)
    off.next()
    assert off.stuns == [] and off.verdicts == {}


def test_nothing_online(monkeypatch):
    s = stunned(monkeypatch, "--stun", "--combo")
    s.next()
    s.game = fake(0x08)
    assert s.next() is None and s.stuns == [] and s.verdicts == {}


@pytest.mark.parametrize("options", [("--stun",), ("--combo",), ("--stun", "--combo", "--display", "bubble")])
def test_it_is_drawn(monkeypatch, options):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def picture(*o):
        s = stunned(monkeypatch, *o)
        w = overlay.make_widget(s, s.args)
        w.resize(730, 600)
        w.frame = s.next()
        img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return img
    plain = [o for o in options if o not in ("--stun", "--combo")]
    assert picture(*options) != picture(*plain) and app


@pytest.mark.parametrize("answer", [combo.TRUE, combo.DEPENDS, combo.NO, None])
def test_the_stun_number_takes_the_verdicts_colour(monkeypatch, answer):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    s = stunned(monkeypatch, "--stun", "--combo")
    w = overlay.make_widget(s, s.args)
    w.resize(730, 600)
    w.frame = s.next()
    s.verdicts = {(2, 0): (answer, "x")} if answer else {}
    painted = []
    fill = QtGui.QPainter.fillPath
    monkeypatch.setattr(QtGui.QPainter, "fillPath", lambda p, path, brush: (
        painted.append((path.boundingRect().height(), QtGui.QColor(brush).getRgb()[:3])), fill(p, path, brush))[1])
    img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    number = max(p for p in painted if p[1] != (12, 14, 20))              # the tallest text
    assert number[1] == (combo.COLOURS[answer] if answer else (255, 255, 255)) and app


def test_panel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--display", "bubble"])
    box = panel.make_panel(args, lambda: None)
    box.show()
    counted = box.findChild(QtWidgets.QGroupBox, "counted_group")
    assert not counted.isVisible()
    for name in ("stun", "combo"):
        box.findChild(QtWidgets.QCheckBox, name).setChecked(True)
    assert args.stun and args.combo and counted.isVisible() and app


def test_a_hit_is_not_its_own_follow_up():
    """A hitbox that connected cannot hit again, but the next kick of a drill can."""
    A = melee.Action
    up_air = reach.move_arrays(melee.Character.CPTFALCON, A.UAIR.value)     # active 6-13
    drill = reach.move_arrays(FOX, A.DAIR.value)                           # 5-6, 8-9, ...
    assert reach.spent_until(up_air, 6) == reach.spent_until(up_air, 5) == 13
    assert reach.spent_until(drill, 5) == 6 and reach.spent_until(drill, None) == -1
    falcon = player(melee.Character.CPTFALCON, A.UAIR.value, False, y=10.0, action_frame=6)
    assert reach.compute(falcon, 6).min() == 1 and reach.compute(falcon, 6, spent=6).min() == reach.NEVER
    fox = player(FOX, A.DAIR.value, False, y=10.0, action_frame=5)
    assert reach.compute(fox, 6, spent=5).min() == 3


FAST = dict(cell=combo.CELL, off=moves.expand(["neutralb"]))


def test_hitlag_comes_before_the_rest_of_the_move():
    """Neither can do anything in hitlag, so it does not eat into the attacker's endlag."""
    up_tilt = dict(action=melee.Action.UPTILT.value, action_frame=6)              # free on frame 23, shine on the first
    for lag in (1, 4, 7):                                                         # the counter includes the frame shown
        assert reach.compute(player(FOX, hitlag_left=lag, **up_tilt), 40, spent=6, **FAST).min() == 17 + lag - 1
    assert reach.compute(player(FOX, hitlag_left=9, **up_tilt), 6, spent=6, **FAST).min() == reach.NEVER
    shot = [(30.0, 5.0, 5.0, 0.0, 40, 1.0, 0.0)]                                  # shots fly on meanwhile
    frozen = player(FOX, hitlag_left=9, **up_tilt)
    for split in (False, True):
        grid = reach.compute(frozen, 6, spent=6, projectiles=shot, split_grabs=split, cell=combo.CELL)
        assert (grid[0] if split else grid).min() == 1


def test_an_aerial_brings_its_own_landing_lag():
    def lands(char, action, frame, y=6.0, **kw):
        p = player(char, action, False, y=y, action_frame=frame, speed_y_self=-2.8, **kw)
        return int(reach.compute(p, 40, spent=frame, enabled=reach.ALL - {"doublejump", "specials"}, **FAST).min())
    nair, bair = melee.Action.NAIR.value, melee.Action.BAIR.value
    late = lands(FOX, nair, 40)                                                   # auto-cancels: the normal 4 frames
    assert lands(FOX, nair, 10) == late + 3 and lands(FOX, bair, 10) == late + 6
    # Falling takes 3 frames and fast falling 2, and frame 36 is the last with lag.
    assert [lands(FOX, nair, frame) for frame in (33, 34, 35)] == [late + 3, late + 1, late]
    lag = lambda *a: moves.landing_lag(*a)
    C = melee.Character
    assert lag(FOX, 69, 30) == ("dair", True) and lag(FOX, 69, 31) is None and lag(FOX, 69, 4) is None
    assert lag(C.PEACH, 345, 20) == ("fair", True) and lag(FOX, 345, 20) is None and lag(FOX, 14, 5) is None
    assert lag(C.GAMEANDWATCH, 348, 20) == ("bair", False)
    assert set(moves.LAGGY) == set(moves.THROW_LENGTH) >= {c for c in C if c.value < 26}


def test_a_laggy_landing_is_counted_in_real_frames():
    """The animation is squeezed into the lag, so its own frame number runs ahead."""
    def after(frame, **kw):
        p = player(FOX, 70, action_frame=frame)
        for k, v in kw.items():
            p = with_lag(p, v)
        return int(reach.compute(p, 30, **FAST).min())
    def with_lag(p, left):
        q = memory.Fighter(**{f.name: getattr(p, f.name) for f in dataclasses.fields(p)})
        q.lag_left = left
        return q
    assert [after(f) for f in (1, 5, 9, 13)] == [7, 6, 5, 4]                      # 4.3 of its frames each real one
    assert after(1, left=15) == 15 and after(9, left=5) == 5                      # as the game has it


def test_throws_have_endlag():
    first = lambda frame: int(reach.compute(player(FOX, 221, action_frame=frame), 40, **FAST).min())
    assert first(10) == 29 and first(38) == 1                                     # 38 frames long
    assert moves.throw_left(FOX, 221, 10, 1.3) == 23                              # quicker on somebody light
    game = fake(fighters=((1, FOX, 0.0),), action=221)
    ram = bytearray(game.read(0x80000000, 0x1800000))
    struct.pack_into(">3f", ram, game.fighter(1) + 0x894 - 0x80000000, 10.0, 0.0, 1.3)
    game.read = lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n])
    assert game.player(1).lag_left == 23


def test_a_hit_has_to_land_before_they_can_act():
    left = 12
    grid = reach.compute(player(FOX, 88, hitstun_frames_left=left), 30, cell=1.0)
    assert grid.min() == left == combo.stun(player(FOX, 88, hitstun_frames_left=left))[0]      # and could be shielding


def test_contacts_are_remembered_for_the_move():
    s = overlay.Source(fake(), overlay.parse([]))
    def see(action, frame, lag, foe_lag=0):
        s.note_contacts([((1, 0), player(FOX, action, action_frame=frame, hitlag_left=lag)),
                         ((2, 0), player(FALCO, 88, hitstun_frames_left=20, hitlag_left=foe_lag))])
        return s.contacts.get((1, 0))
    up_tilt = melee.Action.UPTILT.value
    assert see(up_tilt, 5, 0) is None
    assert see(up_tilt, 6, 4, 4) == (up_tilt, 6) == see(up_tilt, 9, 0)
    assert see(up_tilt, 1, 0) is None                                 # a second up tilt is a new hit
    see(up_tilt, 6, 4, 4)
    assert see(melee.Action.UPSMASH.value, 7, 0) is None


def test_later_than_ten_frames_is_out_of_reach():
    seen = [verdict(gap, 6) for gap in range(8, 100, 2)]
    late = [f for word, f in seen if word == combo.NO and f is not None]
    assert late and max(late) <= 10 and (combo.NO, None) in seen


def test_looking_a_short_way_first_changes_nothing(monkeypatch):
    for frames in (4, 12, 20, 35, 50):
        s = stunned(monkeypatch, "--combo", frames=frames)
        s.next()
        quick = s.verdicts
        monkeypatch.setattr(combo, "SOON", 60)
        s.next()
        assert s.verdicts == quick
        monkeypatch.undo()


def test_the_check_never_holds_up_the_heatmap(monkeypatch):
    import threading
    s = stunned(monkeypatch, "--stun", "--combo")
    s.pool = s.checker = s.lister = None
    s.close()
    s = overlay.Source(s.game, s.args, background=True)
    gate = threading.Event()
    monkeypatch.setattr(s, "judge", lambda *a: gate.wait(20) and {})
    for _ in range(200):
        s.next()
        if s.drawn:
            break
        threading.Event().wait(0.02)
    assert s.drawn and s.checking and not s.checking.done()
    gate.set()
    s.close()


def test_blaster_tick_covers_lasers_in_flight():
    laser = ((-20.0, 8.0, 7.0, 0.0, 30, 2.5, 0.0),)
    assert combo.counted_shots(FOX, laser, {"upb"}) == laser
    assert combo.counted_shots(FOX, laser, {"neutralb"}) == combo.counted_shots(FALCO, laser, {"neutralb"}) == ()
    assert combo.counted_shots(melee.Character.LINK, laser, {"neutralb"}) == laser      # could be a boomerang


@pytest.mark.parametrize("in_flight", [False, True])
def test_only_ticked_moves_count(monkeypatch, in_flight):
    """Falco is far away: only a laser gets there in time."""
    def ask(*off, x=110.0):
        s = stunned(monkeypatch, "--combo", *(["--disable-moves", *off] if off else []))
        real = s.game.player
        def one(port, follower=False):
            p = real(port, follower)
            return player(FALCO, 88, x=x, hitstun_frames_left=28) if p and port == 2 else p
        monkeypatch.setattr(s.game, "player", one)
        if in_flight:
            monkeypatch.setattr(s.game, "projectiles", lambda port: [
                (1, 60.0, 8.0, 7.0, 0.0, 30.0, ((60.0, 8.0, 2.5),))] if port == 1 else [])
        s.next()
        return s.verdicts[(2, 0)][0]
    assert ask() == combo.TRUE and ask("neutralb") == combo.NO
    assert ask("neutralb", x=10.0) == combo.TRUE                       # other moves still count
    assert ask(*moves.CATEGORY_KEYS, x=10.0) == combo.NO


def test_di_ports_are_their_own_setting():
    for flags, drawn in ((["--ports", "2"], True), (["--di-ports", "1", "--ports", "2"], True),
                         (["--di-ports", "2"], False), (["--di-ports", "2", "--display", "bubble"], False)):
        s = overlay.Source(launched(5.0), overlay.parse(["--delay", "0", "--di-lines", *flags]))
        s.next()
        assert bool(s.lines) is drawn, flags


def test_new_settings_in_the_panel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--combo"])
    box = panel.make_panel(args, lambda: None)
    box.show()
    box.findChild(QtWidgets.QToolButton, "di_group_head").setChecked(True)
    box.findChild(QtWidgets.QCheckBox, "di_port1").setChecked(False)
    assert args.di_ports == [2, 3, 4] and args.ports == [1, 2, 3, 4]
    box.findChild(QtWidgets.QCheckBox, "port2").setChecked(False)
    assert args.di_ports == [2, 3, 4] and args.ports == [1, 3, 4]
    note = box.findChild(QtWidgets.QLabel, "combo_note")
    assert note.isVisible()
    box.findChild(QtWidgets.QCheckBox, "combo").setChecked(False)
    assert not note.isVisible() and app


def test_no_attack_under_way_slips_past_the_ticks():
    everything = moves.expand(moves.CATEGORY_KEYS)
    for char in overlay.stats.CHARACTERS:
        for action in melee.Action:
            data = reach.move_arrays(char, action.value)
            if data is None or not data[6].any():
                continue
            if action.name != "TAUNT_RIGHT":                          # Luigi's, which has no tick
                assert moves.move_key(char, (action.value,)) in moves.MOVE_KEYS, (char, action)
            grid = reach.compute(player(char, action.value, action.value < 65, y=0.0), 12, off=everything)
            assert grid.min() == reach.NEVER, (char, action)


def test_listing_hitboxes_by_move_agrees_with_the_heatmap():
    for char, state, ground, y in ((FOX, 14, True, 0.0), (melee.Character.MARTH, 29, False, 20.0), (melee.Character.PEACH, 14, True, 0.0)):
        p = player(char, state, ground=ground, y=y)
        listed = reach.by_move(p, 14)
        for key in moves.MOVE_KEYS:
            grid = reach.compute(p, 14, cell=1.0, off=frozenset(moves.MOVE_KEYS) - {key} | {"projectile"})
            assert bool((grid <= 14).any()) == (key in listed), (char, key)
            if key in listed:
                assert int(grid.min()) == int(listed[key][3].min())
        assert "nair" not in reach.by_move(p, 14, off=frozenset({"nair"}))
        p.hitlag_left = 4                                          # 3 more frames of it
        later = reach.by_move(p, 17)
        assert later.keys() == listed.keys() and all(later[k][3].min() == listed[k][3].min() + 3 for k in listed)


def test_moves_that_connect_whatever_the_di():
    at = lambda x, y, r, t: np.array([[x], [y], [r], [t]], np.float32)
    left, right = [(0.0, 0.0)] * 11, [(0.0, 0.0), *[(20.0, 0.0)] * 10]
    listed = {"jab": at(0, 8, 3, 2), "fair": at(20, 8, 3, 6), "uair": np.hstack([at(0, 8, 3, 4), at(20, 8, 3, 7), at(90, 8, 3, 1)])}
    found = combo.connecting(listed, (0.0, 0.0), [left, right], 0, 10)
    assert set(found) == {"uair"}                                  # the others depend on the DI
    spare, hits = found["uair"]
    assert spare == 3 and sorted(hits[3]) == [4, 7]                # and only the hitboxes that touch them
    assert set(combo.connecting(listed, (0.0, 0.0), [left], 0, 10)) == {"jab", "uair"}
    assert not combo.connecting(listed, (0.0, 0.0), [left, right], 0, 6)       # too late
    early = {"jab": at(20, 8, 3, 1)}                               # out early, and waits for them to come by
    assert combo.connecting(early, (0.0, 0.0), [[(2.0 * k, 0.0) for k in range(16)]], 0, 15)["jab"][1][3].tolist() == [7]


@pytest.mark.parametrize("display", ["heatmap", "bubble"])
def test_the_moves_that_combo_are_listed(monkeypatch, display):
    s = stunned(monkeypatch, "--combo-list", "--display", display)
    w = overlay.make_widget(s, s.args)
    w.resize(960, 720)
    def right_side():
        w.frame = s.next()
        picture = w.grab().toImage()
        return sum(picture.pixelColor(x, y).alpha() > 200 for x in range(840, 960, 4) for y in range(180, 700, 4))
    full = right_side()
    (by, rows), = s.follow_ups
    spares = [spare for _, spare in rows]
    assert by == (1, 0) and "jab" in dict(rows) and spares == sorted(spares, reverse=True) and min(spares) >= 0
    players, count = s.history[-1][1][1], s.history[-1][1][4]
    late = count + overlay.HOLD + 1
    later = dict(s.listed(players, late)[0][1])
    assert later == {move: spare - 4 for move, spare in rows if spare >= 4}   # counts down, then it is gone
    assert s.listed(players, count - 60) == []                                # the replay jumped back
    s.args.disable_moves = sorted(moves.MOVE_KEYS)
    none = right_side()
    assert s.follow_ups == [((1, 0), [])] and 0 < none < full                 # says that there are none
    s.args.combo_list = False
    assert right_side() == 0 and s.follow_ups == [] and not s.failures


def test_every_move_has_a_name_for_the_list():
    assert {key for c in moves.CATEGORIES for key, _ in c[2]} == set(moves.MOVE_KEYS)


def test_a_move_at_the_limit_does_not_blink_in_the_list(monkeypatch):
    s = stunned(monkeypatch, "--combo-list")
    s.next()
    players, count = s.history[-1][1][1], s.history[-1][1][4]
    boxes, row = np.zeros((4, 1)), lambda at: s.listed(players, at)[0][1]
    s.combos = {(2, 0): ((1, 0), count, {"jab": (1, boxes)})}
    s.held = {}
    assert row(count) == [("jab", 1)]
    s.combos = {(2, 0): ((1, 0), count + 1, {})}
    assert row(count + 1) == row(count + overlay.HOLD) == [("jab", 0)] and row(count + overlay.HOLD + 1) == []
    s.combos = {(2, 0): ((1, 0), count, {"jab": (9, boxes)})}
    assert row(count) == [("jab", 9)]
    s.combos = {(2, 0): ((1, 0), count + 1, {})}
    assert row(count + 1) == []                                               # it was not close: it is just not true any more
    s.combos = {(2, 0): ((1, 0), count, {"jab": (1, boxes)})}
    assert row(count) and s.held[2, 0][0] == 20
    s.held[2, 0] = 5, s.held[2, 0][1]                                         # a new hit: nothing is left of the last one
    s.combos = {(2, 0): ((1, 0), count + 1, {})}
    assert row(count + 1) == []


def test_frames_to_spare_count_to_the_end_of_the_stun():
    reach_it = {"jab": np.array([[5.0], [8.0], [4.0], [3.0]])}
    still = [[(5.0, 0.0)] * 80]
    for paths, left, ahead, spare in ((still, 40, 15, 37), (still, 40, None, 37), ([still[0][:10]], 40, 15, 6)):   # lands early
        found = combo.connecting(reach_it, (0.0, 0.0), paths, 0, left, ahead=ahead)
        assert found["jab"][0] == spare
    assert not combo.connecting(reach_it, (0.0, 0.0), still, 0, 40, ahead=2)
