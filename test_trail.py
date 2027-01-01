"""Tests for the record of true combos that happened."""
import melee
import pytest

import di
import overlay
import trail
from test_overlay import fake, launched, player, poke

FOX, FALCO = melee.Character.FOX, melee.Character.FALCO
A = melee.Action
BOX = ((12.0, 8.0, 4.0),)


class Game:
    """Feeds a Trail one frame at a time: P1 Fox attacks P2 Falco."""

    def __init__(self):
        self.t, self.trail, self.percent, self.x = 0, trail.Trail(), 0.0, 10.0

    def frame(self, action=14, frame=1, lag=0, stun=0, foe=None, foe_frame=1, foe_lag=0, damage=0, shots=(), box=()):
        self.percent += damage
        foe = foe if foe is not None else 88 if stun else 14
        self.t += 1
        p = player(FOX, action, action_frame=frame, hitlag_left=lag)
        q = player(FALCO, foe, False, x=self.x, y=5.0, action_frame=foe_frame, hitlag_left=foe_lag,
                   hitstun_frames_left=stun, percent=self.percent)
        self.trail.update(self.t / 60, [((1, 0), p, None, shots, None, 0), ((2, 0), q, None, (), None, 0)],
                          {}, {(1, 0): box})
        return self.trail.current(self.t / 60)

    def hit(self, action, frame=6, stun=20, fly=5):
        self.frame(action, 1, stun=max(self.left, 0), foe_frame=40)
        self.frame(action, frame, 3, stun, foe_frame=1, foe_lag=3, damage=5, box=BOX)
        for k in range(fly):
            self.x += 2
            self.frame(action, frame + 1 + k, 0, stun - k, foe_frame=2 + k)
        self.left = stun - fly
        return self.trail.current(self.t / 60)

    left = 0


def test_two_moves_in_hitstun_are_a_true_combo():
    g = Game()
    g.frame()
    assert g.hit(A.UPTILT.value) == []                                # one move is no combo yet
    combo, = g.hit(A.UAIR.value)
    assert [(h.number, h.name, h.port) for h in combo.hits] == [(1, "Up Tilt", 1), (2, "Up Air", 1)]
    assert all(h.circles == BOX for h in combo.hits)
    assert combo.hits[0].path[0] == (10.0, 5.0) and combo.hits[0].path[-1] == combo.hits[1].path[0] == (20.0, 5.0)


def test_it_stays_put_until_the_next_one():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    combo, = g.hit(A.UAIR.value)
    before = [(h.circles, list(h.path)) for h in combo.hits]
    for _ in range(600):
        g.x += 0.1
        g.left = 0
        assert g.frame() == [combo]
    assert [(h.circles, h.path) for h in combo.hits] == before
    assert g.trail.current(g.t / 60, keep=5) == [] and g.trail.current(g.t / 60, keep=60) == [combo]
    assert g.hit(A.UPTILT.value) == [combo]                           # one hit does not replace it
    new, = g.hit(A.UPSMASH.value)
    assert new is not combo and new.hits[1].name == "Up Smash"


def test_a_gap_is_not_a_true_combo():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    g.left = 0
    g.frame()                                                         # they could act here
    assert g.hit(A.UAIR.value) == []


def test_same_move_twice_counts_but_a_drill_does_not():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    assert len(g.hit(A.UPTILT.value)[0].moves) == 2
    g = Game()
    g.frame()
    for kick in (5, 8, 11, 14):
        assert g.frame(A.DAIR.value, kick, 3, 16, foe_frame=1, foe_lag=3, damage=2, box=BOX) == []
        assert g.frame(A.DAIR.value, kick + 1, 0, 15, foe_frame=2) == []


def test_a_shot_that_does_not_stun_is_ignored():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    for k in range(8):                                                # damage, but the stun just runs on
        assert g.frame(stun=15 - k, foe_frame=10 + k, damage=1) == []


def test_projectile_and_throw():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    g.frame(stun=14, foe_frame=8, shots=((g.x - 8, 8.0, 5.0, 0.0, 30, 1.0, 0.0),))
    combo, = g.frame(stun=12, foe_frame=1, foe_lag=2, damage=3)
    assert combo.hits[1].name == "Projectile" and combo.hits[1].circles == ((g.x - 8, 8.0, 1.0),)
    g.frame(A.GRAB.value, 8, foe=A.GRABBED.value)                     # grabbed out of the stun, then thrown
    g.frame(A.THROW_UP.value, 3, foe=A.THROWN_UP.value)
    combo, = g.frame(A.THROW_UP.value, 9, stun=30, damage=4)
    assert [h.name for h in combo.hits] == ["Up Tilt", "Projectile", "Up Throw"]


def test_losing_a_stock_ends_it():
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    g.percent = 0.0
    g.frame()
    assert g.hit(A.UAIR.value) == []


def test_reads_fighter_hitboxes():
    game = fake(fighters=((1, FOX, 10.0),))
    put = poke(game)
    fp = 0x80604000
    assert game.hitboxes(1) == () == game.hitboxes(2)
    for k, (state, x) in enumerate(((1, 18.0), (3, 22.0), (0, 20.0), (2, 900.0))):    # last one is nonsense
        at = fp + 0x914 + k * 0x138
        put(at, "I", state)
        put(at + 0x1C, "f", 4.0)
        put(at + 0x4C, "2f", x, 9.0)
    assert game.hitboxes(1) == ((18.0, 9.0, 4.0), (22.0, 9.0, 4.0))


def test_hitboxes_from_the_frame_data():
    up_tilt = trail.recorded(player(FOX, A.UPTILT.value, action_frame=5, x=50.0))
    assert up_tilt and all(abs(x - 50) < 25 and r > 0 for x, _, r in up_tilt)
    assert trail.recorded(player(FOX, A.UPTILT.value, action_frame=30)) == () == trail.recorded(player(FOX))


def show(monkeypatch, *options, eye=0.0):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    game = fake(fighters=((1, FOX, -90.0), (2, FALCO, 90.0)))
    cam = game.camera()._replace(eye=(eye, 20.0, 200.0), interest=(eye, 20.0, 0.0))
    monkeypatch.setattr(game, "camera", lambda: cam)
    s = overlay.Source(game, overlay.parse(["--delay", "0", "--display", "bubble", "--bubble", "time", "--di-opacity", "100", *options]))
    w = overlay.make_widget(s, s.args)
    w.resize(800, 600)
    w.frame = s.next()
    s.one.bubble = None
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    s.trail.done, s.trail.since = g.hit(A.UAIR.value)[0], 1e12
    img = QtGui.QImage(800, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    pink = [(i, j) for i in range(800) for j in range(100, 600)       # below the names in the corner
            if QtGui.QColor.fromRgba(img.pixel(i, j)).alpha() == 255]
    assert app
    return s, sum(i for i, _ in pink) / len(pink) if pink else None


def test_drawn_in_place_as_the_camera_moves(monkeypatch):
    _, still = show(monkeypatch, "--trail")
    _, moved = show(monkeypatch, "--trail", eye=20.0)
    assert still is not None and moved < still - 20                   # camera goes right, the spot goes left


def test_off_and_online(monkeypatch):
    s, _ = show(monkeypatch, "--trail")
    s.game = fake(0x08)
    assert s.next() is None and s.trail.done is None                  # nothing online
    s, _ = show(monkeypatch, "--trail")
    s.args.trail = False
    s.next()
    assert s.trail.done is None


def test_overlay_feeds_every_reading(monkeypatch):
    s = overlay.Source(fake(fighters=((1, FOX, 0.0), (2, FALCO, 10.0))), overlay.parse(["--trail", "--delay", "2"]))
    seen, clock = [], [100.0]
    monkeypatch.setattr(overlay.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(s.trail, "update", lambda now, players, launches, boxes: seen.append((now, set(boxes))))
    for _ in range(16):
        s.next()
        clock[0] += 1 / 120
    times = [t for t, _ in seen]
    assert times == sorted(set(times)) and len(times) >= 7 and seen[0][1] == {(1, 0), (2, 0)}


def test_panel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    box = panel.make_panel(args, lambda: None)
    box.show()
    box.findChild(QtWidgets.QToolButton, "di_group_head").setChecked(True)
    keep = box.findChild(QtWidgets.QDoubleSpinBox, "trail_keep")
    assert not args.trail and not keep.isVisible() and keep.value() == args.trail_keep == 1
    box.findChild(QtWidgets.QCheckBox, "trail").setChecked(True)
    keep.setValue(8)
    assert args.trail and keep.isVisible() and args.trail_keep == 8 and app
    keep.setValue(1)
    keep.stepDown()
    assert args.trail_keep == 0.5
    keep.stepDown()
    assert args.trail_keep == 0 and keep.text() == "Until Next"


def test_colour_follows_the_stun_left():
    import common
    assert [common.path_colour("path", n) for n in (0, 15, 30, 90)] == [
        (125, 75, 255), (255, 90, 200), (255, 225, 60), (255, 225, 60)]
    assert common.path_colour("max", 30) == common.path_colour("max", 0) == common.DI_COLOURS["max"]
    g = Game()
    g.frame()
    g.hit(A.UPTILT.value)
    first, second = g.hit(A.UAIR.value)[0].hits
    for hit in (first, second):
        assert len(hit.left) == len(hit.path)
        counted = [n for n in hit.left if n is not None]
        assert counted == sorted(counted, reverse=True) and min(counted) == 16      # hit again with 16 left


def test_strength_of_di():
    launch = launched(5.0).launch(1)                                  # flying up and to the right
    assert di.strength(launch, -0.7071, 0.7071) == pytest.approx(1, abs=1e-3)      # square to it
    assert di.strength(launch, 0.7071, 0.7071) == pytest.approx(0, abs=1e-3)       # along it
    assert di.strength(launch, 0.0, 1.0) == pytest.approx(0.5) and di.strength(launch, 0.0, 0.0) == 0


def test_di_is_the_stick_on_the_last_frame_of_hitlag():
    t = trail.Trail()
    foe = ((1, 0), player(FOX, A.UPTILT.value, action_frame=6, hitlag_left=3), None, (), None, 0)
    def see(now, lag, stick, percent=9.0, stun=20):
        hurt = player(FALCO, 88 if stun else 14, False, x=10.0, action_frame=1, hitlag_left=lag,
                      hitstun_frames_left=stun, percent=percent)
        launch = launched(5.0).launch(1)._replace(stick_x=stick[0], stick_y=stick[1])
        t.update(now, [foe, ((2, 0), hurt, None, (), None, 0)], {2: launch} if stun else {}, {(1, 0): BOX})
    see(0, 0, (0, 0), 0.0, 0)
    see(1, 3, (0.0, 0.0))
    hit, = t.latest([2])
    assert trail.di_words(hit) == "no DI" and t.latest([1]) == []
    see(2, 2, (1.0, 0.0))
    see(3, 1, (-0.7071, 0.7071))
    assert trail.di_words(hit) == "DI 100%"
    see(4, 0, (1.0, 0.0))                                             # too late to matter
    assert hit.stick == (-0.7071, 0.7071)
    see(5, 0, (0.0, 0.0), stun=0)
    assert t.latest([2]) == []                                        # gone once they can act
    hit.stick = None
    assert trail.di_words(hit) == ""


def test_stick_is_drawn_with_the_di_lines(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def picture(stick):
        s = overlay.Source(launched(5.0), overlay.parse(["--delay", "0", "--di-lines", "--alpha", "0"]))
        w = overlay.make_widget(s, s.args)
        w.resize(640, 480)
        w.frame = s.next()
        hit = trail.Hit(1, "Up Tilt", 1, (), (0.0, 20.0))
        hit.stick = stick
        monkeypatch.setattr(s.trail, "latest", lambda ports: [hit])
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return img
    assert picture(None) != picture((0.0, 0.0)) != picture((1.0, 0.0)) != picture((-1.0, 0.0)) and app


def test_no_di_path_and_heatmap_are_optional(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def picture(*options, combo=True):
        s = overlay.Source(fake(fighters=((1, FOX, 0.0),)), overlay.parse(["--delay", "0", "--trail", *options]))
        w = overlay.make_widget(s, s.args)
        w.resize(640, 480)
        w.frame = s.next()
        if combo:
            g = Game()
            g.frame()
            g.hit(A.UPTILT.value)
            s.trail.done, s.trail.since = g.hit(A.UAIR.value)[0], 1e12
            s.trail.done.hits[0].plain = [(-60.0, 10.0), (-60.0, 60.0)]      # well away from the heatmap
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return img
    drawn = lambda img: sum(QtGui.QColor.fromRgba(img.pixel(i, j)).alpha() > 0
                            for i in range(0, 640, 2) for j in range(80, 480, 2))
    assert drawn(picture("--trail-alone")) < drawn(picture()) / 2
    assert picture("--trail-alone", combo=False) == picture(combo=False)      # back once the combo has gone
    assert drawn(picture("--trail-alone")) > 0
    assert drawn(picture("--trail-alone", "--di-none")) > drawn(picture("--trail-alone")) and app


def ranged_combo(*options):
    """A source that has seen two hits, each with a launch of its own."""
    s = overlay.Source(launched(5.0), overlay.parse(["--delay", "0", "--trail", "--alpha", "0", *options]))
    launch, g = s.game.launch(1)._replace(floor=None), Game()
    s.trail, s.lifts = g.trail, {2: 7.0}
    g.frame()
    launches = [launch._replace(x=10.0, y=5.0), launch._replace(x=20.0, y=5.0, kbx=1.0, kby=3.5)]
    for k, (action, hit) in enumerate(zip((A.UPTILT, A.UAIR), launches)):
        s.ranges({2: hit}, 100 * k)
        g.hit(action.value)
        s.ranges({2: hit._replace(hitlag=0.0)}, 100 * k + 1)
    done, = s.trail.current(g.t / 60)
    return s, done, launches


def test_a_combo_can_keep_the_di_range_of_each_hit(monkeypatch):
    s, done, launches = ranged_combo("--trail-range")
    assert [hit.area for hit in done.hits] == [di.area(di.released(launch)) for launch in launches]
    assert s.ranges({2: launches[1]}, 500) == ([], [])             # not asked for while they fly
    s, done, _ = ranged_combo()
    assert not any(hit.area for hit in done.hits)

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def filled(*options, moves=2):
        s, done, _ = ranged_combo("--trail-range", *options)
        s.trail.victims, s.trail.done, s.trail.since = {}, done, 1e12
        for hit in done.hits[:2 - moves]:
            hit.area = None
        w = overlay.make_widget(s, s.args)
        w.resize(640, 480)
        kept, s.trail.update = s.trail, lambda *a: None
        w.frame = s.next()
        assert s.trail is kept
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return sum(QtGui.QColor.fromRgba(img.pixel(i, j)).alpha() > 0 for i in range(0, 640, 3) for j in range(80, 480, 3))
    assert filled("--range-opacity", "0") < filled(moves=1) < filled() and app


def test_nothing_is_cut_off_when_see_through(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    import numpy as np
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def picture(opacity, size, plain, many):
        s = overlay.Source(launched(5.0, stick=(-0.7, 0.7)), overlay.parse(
            ["--delay", "0", "--di-lines", "--di-none", "--trail", "--alpha", "0", "--di-opacity", str(opacity)]))
        w = overlay.make_widget(s, s.args)
        w.resize(*size)
        w.frame = s.next()
        g = Game()
        g.frame()
        for action in (A.UPTILT, A.UAIR, A.BAIR, A.NAIR)[:many]:
            done = g.hit(action.value)
        s.trail.done, s.trail.since = done[0], 1e12
        for hit in s.trail.done.hits:                          # the longest words there are, all in one place
            hit.name, hit.stick, hit.strength, hit.path[0] = "Forward Smash (Down)", (1.0, 0.0), 1.0, hit.path[0]
        s.trail.done.hits[0].plain = plain
        img = QtGui.QImage(*size, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return np.frombuffer(img.constBits(), np.uint8).reshape(size[1], size[0], 4).astype(int)
    for size in ((640, 480), (1540, 1270)):
        for plain in ([], [(-60.0, 10.0), (-60.0, 60.0)]):
            for many in (2, 4):
                off = abs(picture(99, size, plain, many) - picture(100, size, plain, many)).max(2)
                assert off.max() < 12 and app


def test_extra_settings_in_the_panel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    box = panel.make_panel(args, lambda: None)
    box.show()
    box.findChild(QtWidgets.QToolButton, "di_group_head").setChecked(True)
    ticks = [box.findChild(QtWidgets.QCheckBox, name) for name in ("trail_alone", "di_none", "trail_range")]
    assert not any(t.isChecked() for t in ticks) and not any(t.isVisible() for t in ticks)
    box.findChild(QtWidgets.QCheckBox, "trail").setChecked(True)
    for t in ticks:
        assert t.isVisible()
        t.setChecked(True)
    assert args.trail_alone and args.di_none and args.trail_range and app
