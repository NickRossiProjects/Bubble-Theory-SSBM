"""Tests for the stun counter and the follow-up check."""
import melee
import numpy as np
import pytest

import combo
import di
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
    assert combo.stun(player(FOX, 88, hitstun_frames_left=18, hitlag_left=4)) == (22, "hit")
    assert combo.stun(player(FOX, 181, hitlag_left=3), shield=6) == (9, "shield")
    for free in (player(FOX), player(FOX, 38, False), player(FOX, 57, hitlag_left=5),
                 player(FOX, 88, hitstun_frames_left=0)):
        assert combo.stun(free) == (0, None)


def test_the_count_matches_what_the_heatmap_waits():
    """Someone with N frames of stun cannot hit anything on frames 1 to N."""
    grid = reach.compute(player(FOX, 88, hitstun_frames_left=12, hitlag_left=3), 30, cell=1.0)
    assert grid.min() > 15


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
    monkeypatch.setattr(s.game, "launch", lambda port: None)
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
    s.pool = s.checker = None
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
