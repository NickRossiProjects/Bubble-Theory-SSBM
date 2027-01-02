"""Tests with fake game memory. They cannot show that the addresses are right in a real game."""
import os
import struct

import melee
import numpy as np
import pytest

import common
import di
import memory
import moves
import overlay
import panel
import presets
import lasers
import reach
import stats


def fake(mode=0x02, fighters=((1, melee.Character.FOX, 10.0),), action=14):
    ram = bytearray(0x1800000)

    def put(a, fmt, *v):
        struct.pack_into(">" + fmt, ram, a - 0x80000000, *v)

    put(memory.SCENE, "B", mode)
    put(memory.CAMERA, "I", 0x80700000)
    put(memory.CAMERA + 0x14, "3f", 0, 10, 0)
    put(memory.CAMERA + 0x2C, "3f", 0, 10, 200)
    put(memory.CAMERA + 0x44, "f", 30)
    for port, char, x in fighters:
        gobj, fp = 0x80500000 + port * 0x100, 0x80600000 + port * 0x4000
        put(memory.SLOTS + memory.SLOT_SIZE * (port - 1) + 0xB0, "I", gobj)
        put(gobj + 0x2C, "I", fp)
        put(fp, "I", gobj)
        put(fp + 4, "I", char.value)
        put(fp + 0x10, "I", action)
        put(fp + 0x2C, "f", 1.0)
        put(fp + 0xB0, "2f", x, 0.0)
        put(fp + 0x2340, "f", 82.0)     # leftover value that must be ignored when not damaged
        s = stats.FALLBACK[char]
        for name, offset in memory.ATTRIBUTES.items():
            value = getattr(s, name)
            put(fp + offset, "I" if name == "max_jumps" else "f", value)
    return memory.Melee(lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n]))


def player(char, action=14, ground=True, x=0.0, y=0.0, **kw):
    values = dict(character=char, action=melee.Action(action), action_frame=1,
                  position=melee.gamestate.Position(x, y), on_ground=ground,
                  jumps_left=1, facing=True)
    values.update(kw)
    return melee.PlayerState(**values)


def area(p, window=25, **kw):
    return int((reach.compute(p, window, **kw) <= window).sum())


def test_reads_fighter_and_stats():
    game = fake()
    p = game.player(1)
    assert (p.character, p.position.x, p.facing, p.on_ground) == (melee.Character.FOX, 10, True, True)
    assert p.hitstun_frames_left == 0 and p.jumps_left == 2
    s = game.stats_at(game.fighter(1))
    assert s.squat == 3 and s.full_vy == pytest.approx(3.68)
    assert game.player(2) is None


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_every_character(char):
    assert area(player(char)) > area(player(char), enabled=()) > 0
    assert area(player(char, 29, False, y=30)) > 0
    for chain in moves.SPECIALS[char]["ground"] + moves.SPECIALS[char]["air"]:
        assert reach.chain_arrays(char, tuple(chain)) is not None, chain


@pytest.mark.parametrize("option, state", [
    ("dash", {}), ("wavedash", {}), ("specials", {}), ("doublejump", {}),
    ("fastfall", dict(action=29, ground=False, y=80, speed_y_self=-0.1, jumps_left=0)),
    ("platformdrop", dict(y=27.2)), ("ledge", dict(action=253, ground=False, x=-88, y=-10,
                                                    off_stage=True)),
])
def test_disabling_an_option_shrinks_reach(option, state):
    p = player(melee.Character.FOX, **state)
    with_it = reach.compute(p, 25)
    without = reach.compute(p, 25, enabled=reach.ALL - {option})
    assert not np.array_equal(with_it, without)


def test_shield_and_landing_lag_delay_attacks():
    fox = melee.Character.FOX
    for state, option in ((dict(action=179), "shield"), (dict(action=74), "landinglag")):
        p = player(fox, **state)
        assert area(p, 12) < area(p, 12, enabled=reach.ALL - {option})


def test_modes_and_ports():
    two = ((1, melee.Character.FOX, -20.0), (3, melee.Character.MARTH, 20.0))
    args = overlay.parse([])
    assert overlay.Source(fake(mode=0x08, fighters=two), args).next() is None
    assert [l[0] for l in overlay.Source(fake(fighters=two), args).next()[1]] == [(1, 0), (3, 0)]
    only = overlay.parse(["--ports", "3"])
    assert [l[0] for l in overlay.Source(fake(fighters=two), only).next()[1]] == [(3, 0)]


def test_contrast_styles():
    first_last = {}
    for style in ("normal", "high"):
        lut = common.colour_table(20, style).astype(int)
        first_last[style] = np.abs(lut[1] - lut[20]).sum()
        assert lut[0, 3] == 0 and lut[21, 3] == 0
    assert first_last["high"] > first_last["normal"]
    for port in (None, 1):
        bands = [tuple(c) for c in common.colour_table(30, "bands", port, react=(15, 20))]
        assert len(set(bands[1:16])) == len(set(bands[16:21])) == len(set(bands[21:31])) == 1
        assert len({bands[15], bands[20], bands[21]}) == 3 and bands[0] == bands[31] == (0, 0, 0, 0)


def test_projection():
    cam = fake().camera()
    mid, right, up = overlay.project(cam, [(0, 10, 0), (10, 10, 0), (0, 20, 0)], 1.2173)
    assert np.allclose(mid, (0.5, 0.5))
    assert right[0] > 0.5 and np.isclose(up[1], 0.5 - 10 / (200 * np.tan(np.radians(15))) / 2)


@pytest.mark.parametrize("style", ["normal", "high", "bands", "border"])
def test_widget_draws_at_the_right_place(style):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--delay", "0", "--contrast", style])
    game = fake(fighters=((1, melee.Character.FOX, -30.0), (2, melee.Character.MARTH, 30.0)))
    source = overlay.Source(game, args)
    w = overlay.make_widget(source, args)
    w.resize(730, 600)
    w.frame = source.next()
    img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    img.save(f"/tmp/claude-0/overlay_{style}.png")
    for x in (-27, 33):
        at = overlay.project(w.frame[0], [(x, 8, 0)], args.picture_aspect)[0] * (730, 600)
        assert img.pixelColor(int(at[0]), int(at[1])).alpha() > 0
    assert img.pixelColor(5, 595).alpha() == 0


def test_panel_changes_apply_live():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    two = ((1, melee.Character.FOX, -20.0), (2, melee.Character.MARTH, 20.0))
    args = overlay.parse(["--delay", "0"])
    source = overlay.Source(fake(fighters=two), args)
    controls = panel.make_panel(args, lambda: None)
    find = lambda kind, name: controls.findChild(kind, name)
    before = source.next()[1][0][1].copy()
    find(QtWidgets.QSpinBox, "window").setValue(35)
    assert args.window == 35 and not np.array_equal(source.next()[1][0][1], before)
    find(QtWidgets.QCheckBox, "dash").setChecked(False)
    assert "dash" not in common.enabled(args)
    find(QtWidgets.QCheckBox, "port1").setChecked(False)
    assert [layer[0] for layer in source.next()[1]] == [(2, 0)]
    find(QtWidgets.QCheckBox, "port2").setChecked(False)
    assert source.next() is None


@pytest.mark.parametrize("window", [(1600, 900), (800, 800), (730, 600)])
@pytest.mark.parametrize("shape", [73 / 60, 4 / 3, 16 / 9])
def test_picture_shape_is_detected(window, shape):
    import align
    width, height = window
    x, y, w, h = (int(round(v)) for v in overlay.fit(width, height, shape))
    pixels = np.zeros((height, width, 3), np.uint8)
    pixels[y:y + h, x:x + w] = 90
    assert align.detect_shape(pixels) == shape
    pixels[y:y + h, x:x + w // 3] = 0          # part dark or covered: do not guess
    assert align.detect_shape(pixels) is None


def test_contrast_high_has_no_white():
    for port in (None, 1, 2, 3, 4):
        lut = common.colour_table(20, "high", port)[1:8, :3].astype(int)     # earliest frames
        assert lut.min(axis=1).max() < 120


def test_strong_border_is_bright_inside_and_black_outside():
    grid = np.full((60, 60), reach.NEVER, np.uint16)
    grid[20:40, 20:40] = 3
    for port, show in ((None, "both"), (1, "fill"), (2, "outline"), (4, "both")):
        img = common.heat_rgba(grid, 7, "border", port, 110, show, 1).astype(int)
        assert img[30, 19, :3].max() == 0 and img[30, 19, 3] == 255 and not img[30, 18].any()
        assert img[30, 20, :3].max() > 200 and img[30, 20, :3].mean() > 100 and img[30, 20, 3] == 255
        cropped, x, y, *_ = common.heat_rgba(grid, 7, "border", port, 110, show, 1, crop_only=True)
        assert (cropped == img[y:y + cropped.shape[0], x:x + cropped.shape[1]]).all()
        assert (cropped[..., 3] > 0).sum() == (img[..., 3] > 0).sum()              # the dark edge is not cut off


def test_soft_outline_only_blends_the_edge():
    y, x = np.mgrid[:120, :120]
    away = np.hypot(x - 60, y - 60)
    grid = np.where(away <= 40, 3, reach.NEVER).astype(np.uint16)
    for style in ("normal", "border"):
        for port in (None, 2):
            hard, soft = (common.heat_rgba(grid, 11, style, port, 110, "both", 2, soft=s)[::-1].astype(int) for s in (False, True))
            far = (away < 35) | (away > 46)
            assert (hard[far] == soft[far]).all()                        # the fill keeps its colour, and nothing spills out
            ring = np.abs(away - 39.2) < .4
            assert np.abs(hard[ring] - soft[ring]).mean() < 45           # the line keeps its colour and strength
            opacity = lambda img: img[..., 3].sum()
            assert abs(opacity(soft) - opacity(hard)) < .02 * opacity(hard)
            steps = len(np.unique(soft[(away > 38) & (away < 45), 3]))
            assert steps > 10 > len(np.unique(hard[(away > 38) & (away < 45), 3]))
    assert [common.soft(w) for w in (7, 10, 11, 12, 13, 20)] == [False, False, True, True, False, False]


def test_circles_drawn_together_look_like_circles_drawn_one_by_one():
    import cv2
    rng = np.random.default_rng(5)
    canvas = reach.Canvas(11, 0.2)
    x, y = rng.uniform(-111, 111, 500), rng.uniform(-61, 101, 500)              # also over the edges
    r, t = rng.choice([0.2, 1.0, 2.6, 3.9, 5.1, 9.0], 500), rng.integers(1, 12, 500)
    canvas.add(x, y, r, t)
    want = np.full(canvas.shape, reach.NEVER, np.uint16)
    for i in np.argsort(-t, kind="stable"):
        px, py = int(np.rint((x[i] - reach.X_MIN) / 0.2)), int(np.rint((y[i] - reach.Y_MIN) / 0.2))
        if 0 <= px < want.shape[1] and 0 <= py < want.shape[0]:
            cv2.circle(want, (px * 16, py * 16), int(np.rint(r[i] / 0.2)) * 16, int(t[i]), -1, cv2.LINE_8, 4)
    assert (canvas.grid() == want)[1:-1, 1:-1].all()          # circles cut off by the very edge are rounded differently


def test_the_same_picture_is_not_drawn_again_at_once(monkeypatch):
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    source = overlay.Source(fake(), overlay.parse(["--delay", "0"]))
    w = overlay.make_widget(source, source.args)
    clock, drawn = [100.0], []
    monkeypatch.setattr(overlay.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(w, "update", lambda: drawn.append(clock[0]))
    source.drawn = still = [((1, 0), np.zeros((0, 0, 4), np.uint8), None, (0, 0, 0, 0))]
    monkeypatch.setattr(source, "render", lambda *_: source.drawn)
    for clock[0] in (100.0, 100.008, 100.016):
        w.tick()
    assert drawn == [100.0]
    source.drawn = list(still)                       # a new heatmap
    w.tick()
    assert len(drawn) == 2
    monkeypatch.setattr(source.game, "player", lambda port, follower=False: player(melee.Character.FOX, x=11.0) if port == 1 and not follower else None)
    w.tick()                                         # they moved
    assert len(drawn) == 3
    clock[0] += 0.05                                 # nothing new, but something may be fading
    w.tick()
    assert len(drawn) == 4 and app


def test_outline_is_only_the_border():
    grid = reach.compute(player(melee.Character.FOX), 20)
    fill, outline = (common.heat_rgba(grid, 20, "normal", show=s)[..., 3] > 0
                     for s in ("fill", "outline"))
    assert 0 < outline.sum() < fill.sum() / 3 and np.all(outline <= fill)
    thick = common.heat_rgba(grid, 20, "normal", show="outline", width=8)[..., 3] > 0
    assert thick.sum() > outline.sum()


def test_manual_alignment():
    args = overlay.parse([])
    assert overlay.adjust((0, 0, 100, 100), args) == (0, 0, 100, 100)
    args = overlay.parse(["--scale", "1.2", "--shift-x", "10", "--shift-y", "-5"])
    assert overlay.adjust((0, 0, 100, 100), args) == pytest.approx((0, -15, 120, 120))


def test_window_resizing():
    base = (100, 200, 800, 600)
    full = ["--window-height", "100", "--window-y", "0"]
    assert overlay.window_rect(base, overlay.parse(full)) == base
    args = overlay.parse(["--window-width", "150", "--window-height", "50", "--window-x", "10",
                          "--window-y", "0"])
    assert overlay.window_rect(base, args) == (-90, 350, 1200, 300)


def test_defaults():
    args = overlay.parse([])
    assert (args.contrast, args.show, args.outline_width, args.cell, args.window) == (
        "normal", "both", 1, 0.15, 7)


def test_delay_counts_game_frames():
    for delay in (0, 1, 2, 5):
        source = overlay.Source(fake(), overlay.parse(["--delay", str(delay)]))
        clock = [i * 0.008 + 0.003 * (i % 3) for i in range(200)]                # about one reading every 8 ms
        read = [(None, (), {}, {}, int(t * 60)) for t in clock]
        seen = [source.delayed(now, t)[4] for now, t in zip(read, clock)]
        steps = {b - a for a, b in zip(seen[20:], seen[21:])}
        assert steps <= {0, 1}                                                   # no frame skipped or gone back to
        assert {now[4] - s for now, s in zip(read[20:], seen[20:])} <= {delay, delay + 1 if delay else 0}
        still = [source.delayed(read[-1], clock[-1] + i * 0.008) for i in range(1, 20)]
        assert still[-1][4] == read[-1][4]                                       # paused: catches up


def test_a_heatmap_waits_for_its_own_frame(monkeypatch):
    from concurrent.futures import Future
    source = overlay.Source(fake(), overlay.parse(["--delay", "1"]), background=True)
    player_ = player(melee.Character.FOX)
    frame, clock, made = [0], [50.0], []
    monkeypatch.setattr(overlay.time, "monotonic", lambda: clock[0])
    cam = source.game.camera()
    monkeypatch.setattr(source, "snapshot", lambda: (cam, [((1, 0), player_, None, (), None, 0)], {}, {}, frame[0]))
    source.steady = False

    class Now:                                                                   # finishes at once
        def submit(self, work, *_):
            done = Future()
            made.append(frame[0])
            done.set_result([((1, 0), frame[0], player_, (0, 0, 0, 0))])
            return done

        def shutdown(self, **_):
            pass

    source.pool.shutdown()
    source.pool = Now()
    for step in range(40):
        frame[0], clock[0] = 100 + step // 2, 50 + step / 120
        source.next()
        if step > 6:
            assert source.drawn[0][1] == source.history[0][1][4]                 # the shape and the place agree
    frame[0] = 20                                                                # the replay was rewound
    for step in range(12):
        clock[0] += 1 / 120
        source.next()
    assert source.drawn[0][1] == 20 and made[-1] == 20
    source.close()


def test_heatmap_follows_the_newest_position():
    args = overlay.parse(["--delay", "0"])
    source = overlay.Source(fake(), args, background=True)
    while source.next() is None:
        pass
    source.game = fake(fighters=((1, melee.Character.FOX, 40.0),))
    assert source.next()[1][0][2].position.x == 40.0
    source.close()


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_grabs_are_separated(char):
    p = player(char)
    strikes, grabs = reach.compute(p, 20, split_grabs=True)
    assert (grabs <= 20).any()
    both = np.minimum(strikes, grabs)
    assert np.array_equal(both, reach.compute(p, 20))          # same total reach as before
    for show in ("fill", "outline", "both"):
        img = common.heat_rgba(strikes, 20, "normal", show=show, width=1, grabs=grabs)[::-1]
        purple = (img[..., :3] == common.GRAB_COLOUR).all(axis=2) & (img[..., 3] > 0)
        assert purple.any() and not (purple & (grabs > 20)).any()


# First active frame of (standing grab, dash grab).
GRAB_FRAMES = {"FOX": (7, 12), "FALCO": (7, 12), "MARTH": (7, 10), "SHEIK": (7, 8),
               "JIGGLYPUFF": (7, 11), "CPTFALCON": (7, 11), "PEACH": (7, 7),
               "LUIGI": (7, 11), "DOC": (7, 11),
               # Not checked against published frame data: recorded frame plus one, like the rest.
               "MARIO": (7, 11), "DK": (8, 10), "KIRBY": (7, 11), "BOWSER": (9, 10), "LINK": (11, 12),
               "YLINK": (11, 14), "NESS": (8, 10), "POPO": (7, 7), "NANA": (7, 7), "PIKACHU": (7, 11),
               "PICHU": (7, 11), "SAMUS": (18, 18), "YOSHI": (18, 11), "MEWTWO": (7, 9),
               "ZELDA": (13, 13), "GAMEANDWATCH": (7, 11), "GANONDORF": (7, 11), "ROY": (7, 10)}


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_grabs_start_on_the_right_frame(char):
    first = tuple(int(reach.chain_arrays(char, (a,))[0][reach.chain_arrays(char, (a,))[6].any(1)][0])
                  for a in moves.STANDARD_GRABS)
    assert first == GRAB_FRAMES[char.name]
    _, grabs = reach.compute(player(char), 6, split_grabs=True)
    assert not (grabs <= 6).any()


def test_the_ticks_choose_between_grabs_and_other_attacks():
    fox = player(melee.Character.FOX)
    strikes, grabs = reach.compute(fox, 18, split_grabs=True)
    def shown(*without, purple=True):
        pair = reach.compute(fox, 18, split_grabs=True, off=moves.expand(without))
        g, h = common.select(*pair, purple)
        return common.heat_rgba(g, 18, "normal", show="both", width=1, grabs=h)[::-1, :, 3] > 0
    others = [k for k in moves.CATEGORY_KEYS if k != "grabs"]
    assert np.array_equal(shown("grabs"), strikes <= 18)
    assert np.array_equal(shown(*others), grabs <= 18)
    assert np.array_equal(shown(*others, purple=False), grabs <= 18)
    assert np.array_equal(shown(), np.minimum(strikes, grabs) <= 18)


@pytest.mark.parametrize("show", ["outline", "both"])
def test_fine_outline_keeps_the_shape(show):
    strikes, grabs = reach.compute(player(melee.Character.MARTH), 12, split_grabs=True)
    coarse = common.heat_rgba(strikes, 12, "normal", show=show, width=1, grabs=grabs)
    fine = common.heat_rgba(strikes, 12, "normal", show=show, width=1, grabs=grabs, detail=2)
    assert fine.shape[:2] == (coarse.shape[0] * 2, coarse.shape[1] * 2)
    for image, k in ((coarse, 1), (fine, 2)):
        rows, cols = np.nonzero(image[..., 3])
        box = np.array([rows.min(), rows.max() + 1, cols.min(), cols.max() + 1]) / k
        if k == 1:
            expected = box
    assert np.abs(box - expected).max() <= 1


def test_hitboxes_are_round():
    canvas = reach.Canvas(10, 0.3)
    canvas.add(np.array([0.0]), np.array([20.0]), np.array([9.0]), np.array([3]))
    rows, cols = np.nonzero(canvas.grid() == 3)
    distance = np.hypot(rows - rows.mean(), cols - cols.mean())
    assert distance.max() <= 31.0                                  # an octagon reaches ~32
    assert abs(len(rows) - np.pi * 30 ** 2) < 0.04 * np.pi * 30 ** 2


@pytest.mark.parametrize("cell,detail", [(0.3, 1), (0.2, 2), (0.3, 3), (0.15, 1.5)])
def test_cropped_image_matches_the_whole_one(cell, detail):
    strikes, grabs = reach.compute(player(melee.Character.FOX), 7, cell=cell, split_grabs=True)
    args = (strikes, 7, "normal", None, 110, "both", 1, grabs, detail)
    whole = common.heat_rgba(*args)
    part, x, y, w, h = common.heat_rgba(*args, crop_only=True)
    assert whole.shape[:2] == (h, w) and part.size < whole.size / 4
    assert np.array_equal(whole[y:y + part.shape[0], x:x + part.shape[1]], part)
    assert part[..., 3].sum(dtype=np.int64) == whole[..., 3].sum(dtype=np.int64)


def launched(hitlag, stick=(0.0, 0.0), ground=False):
    """Fake memory with a Fox in hitstun, knocked up and to the right."""
    ram = bytearray(0x1800000)
    base = fake(action=88)
    ram[:] = base.read(0x80000000, len(ram))
    fp = 0x80604000
    for offset, values in ((0x80, (0.0, 0.0)), (0x8C, (2.0, 2.0)), (0xB0, (0.0, 20.0)),
                           (0x620, stick), (0x195C, (hitlag,)), (0x2340, (30.0,))):
        struct.pack_into(f">{len(values)}f", ram, fp + offset - 0x80000000, *values)
    struct.pack_into(">I", ram, fp + 0xE0 - 0x80000000, 0 if ground else 1)
    return memory.Melee(lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n]))


def test_knockback_physics():
    launch = launched(0.0).launch(1)
    (kind, points), = di.paths(launch)
    assert kind == "path" and len(points) == 31                       # 30 frames of hitstun
    step = 2.0 - launch.decay / np.sqrt(2)
    assert np.allclose(points[1], (step, 20 + step - launch.gravity))
    assert launched(0.0, ground=True).launch(1) is None
    assert fake().launch(1) is None                                   # not damaged


def test_di_turns_the_knockback():
    turned = di.influence(2.0, 0.0, 0.0, 1.0, 18.0)                   # stick square to it
    assert np.isclose(np.degrees(np.arctan2(turned[1], turned[0])), 18)
    assert np.isclose(np.hypot(*turned), 2)
    assert di.influence(2.0, 0.0, 1.0, 0.0, 18.0) == (2.0, 0.0)       # along it does nothing
    kinds = [kind for kind, _ in di.paths(launched(5.0, stick=(-1.0, 0.0)).launch(1))]
    assert kinds == ["none", "max", "max", "stick"]


def test_path_stops_on_the_stage():
    launch = launched(0.0).launch(1)._replace(floor=60.0, y=1.0, kbx=0.5, kby=-3.0)
    points = di.fly(launch, launch.kbx, launch.kby)
    assert len(points) == 2 and points[-1][1] == 0
    assert len(di.fly(launch._replace(x=100.0), launch.kbx, launch.kby)) > 2      # off stage


def test_di_lines_are_drawn_only_when_enabled():
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    for flags, expected in ((["--di-lines"], True), ([], False)):
        args = overlay.parse(flags + ["--alpha", "0"])
        source = overlay.Source(launched(5.0), args)
        w = overlay.make_widget(source, args)
        w.resize(640, 480)
        w.frame = source.next()
        w.frame = source.next()                                       # same result when paused
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        white = sum(QtGui.QColor(img.pixel(i, j)).getRgb()[:3] == (255, 255, 255)
                   for i in range(0, 640) for j in range(0, 480))
        assert bool(source.lines) is expected and (white > 20) is expected
        assert bool(source.marks) is expected


def test_collision_box():
    launch = launched(0.0).launch(1)._replace(ecb=((0, 16), (0, 4), (3, 10), (-3, 10)))
    assert di.box(launch) == [(0, 36), (3, 30), (0, 24), (-3, 30)]
    low = launch._replace(floor=60.0, y=1.0, kbx=0.0, kby=-3.0)
    end = di.fly(low._replace(y=-1.0), 0.0, -3.0)[-1]
    assert end == (0.0, -4)                        # lands when the box bottom meets the floor


def test_lines_that_ko_are_marked():
    launch = launched(0.0).launch(1)
    assert launch.blast is None                                   # no stage loaded
    zone = (-200.0, 200.0, 150.0, -100.0)
    kinds = lambda **kw: [k for k, _ in di.paths(launch._replace(blast=zone, **kw))]
    assert kinds() == ["path"]
    assert kinds(x=190.0) == ["ko"]                               # off the right side
    assert kinds(y=140.0, kby=4.0) == ["ko"]                      # off the top, still flying
    assert kinds(y=149.0, kby=1.0) == ["path"]                    # too slow to die up there
    # DI decides it: only the choices that carry far enough turn red.
    hit = launch._replace(blast=(-200.0, 50.0, 500.0, -100.0), hitlag=5.0)
    out = di.paths(hit)
    assert [k for k, _ in out].count("ko") in (1, 2)


def inside(outlines, x, y):
    import cv2
    return any(cv2.pointPolygonTest(np.float32(o), (float(x), float(y)), True) > -0.3 for o in outlines)


def test_di_area_holds_every_choice():
    launch = launched(5.0).launch(1)
    area = di.area(launch)
    assert area.ko == [] and area is di.area(launch._replace(stick_x=1.0, hitlag=2.0))      # worked out once per hit
    assert di.area(launch._replace(hitlag=0.0)) is None and di.area(launch._replace(kbx=0.0, kby=0.0)) is None
    rng, size = np.random.default_rng(2), np.hypot(launch.kbx, launch.kby)
    for angle in rng.uniform(0, 2 * np.pi, 40):
        kb = di.influence(launch.kbx, launch.kby, np.cos(angle), np.sin(angle), launch.di_degrees)
        points = di.fly(launch, *kb)
        assert all(inside(area.safe, *p) for p in points)
        for frame in (5, 20):                                                    # and the curves go through them
            line = np.array(area.marks[frame][0])
            assert np.hypot(*(line - points[frame]).T).min() < 2 * size
    for turn in (-24, 24):                                                       # more than DI can do
        a = np.arctan2(launch.kby, launch.kbx) + np.radians(turn)
        assert not inside(area.safe, *di.fly(launch, size * np.cos(a), size * np.sin(a))[6])


def test_di_area_is_red_where_it_kos():
    launch = launched(5.0).launch(1)._replace(blast=(-200.0, 38.0, 500.0, -100.0))
    area = di.area(launch)
    assert area.safe and area.ko
    size, base = np.hypot(launch.kbx, launch.kby), np.arctan2(launch.kby, launch.kbx)
    seen = set()
    for turn in np.arange(-17.5, 18):
        a = base + np.radians(turn)
        points, ko = di.trace(launch, size * np.cos(a), size * np.sin(a))
        seen.add(ko)
        assert not ko or inside(area.ko, *points[len(points) // 2])
    assert seen == {True, False}
    assert max(x for o in area.ko for x, _ in o) < 38.5                          # it stops at the blast zone


def test_di_stun_and_combos_share_one_section():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = panel.make_panel(overlay.parse([]), lambda: None)
    di_group = w.findChild(QtWidgets.QGroupBox, "di_group")
    for name in ("di_lines", "di_range", "trail", "trail_keep", "stun", "combo", "combo_note", "trail_alone", "di_none"):
        assert di_group.isAncestorOf(w.findChild(QtWidgets.QWidget, name))
    assert w.findChild(QtWidgets.QGroupBox, "stun_group") is None
    assert not w.findChild(QtWidgets.QCheckBox, "di_range").isChecked() and app


def test_full_di_range_can_be_switched_off():
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    source = overlay.Source(launched(5.0), overlay.parse(["--di-lines", "--di-range", "--alpha", "0", "--delay", "0", "--range-opacity", "100"]))
    w = overlay.make_widget(source, source.args)
    w.resize(640, 480)
    kinds, filled = [], []
    for source.args.di_range in (True, False):
        w.frame = source.next()
        kinds.append([k for k, *_ in source.lines])
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        filled.append((np.frombuffer(img.constBits(), np.uint8).reshape(480, 640, 4)[..., 3] == 100).sum())
    assert kinds == [["none"], ["none"]] and filled[0] > 1000 > filled[1] and app


def test_di_area_stays_until_the_stun_is_over(monkeypatch):
    source = overlay.Source(launched(5.0, stick=(-0.7, 0.7)), overlay.parse(["--di-lines", "--di-range", "--delay", "0"]))
    hit, frame, now = source.game.launch(1), [100], [None]
    real = source.snapshot()
    monkeypatch.setattr(source, "snapshot", lambda: (*real[:2], {1: now[0]} if now[0] else {}, {}, frame[0]))
    source.steady = False

    def step(launch, by=1):
        frame[0] += by
        now[0] = launch
        source.next()
        return source.areas
    (area, still, _), = step(hit)
    assert still and area is di.area(hit)
    points = dict(di.paths(hit))["stick"]                                      # what they really do, ASDI included
    flying = [hit._replace(hitlag=0.0, x=x, y=y, hitstun=30.0 - k) for k, (x, y) in enumerate(points[:29])]
    for launch in flying:
        (after, still, _), = step(launch)
        assert not still and inside(after.safe, launch.x, launch.y)            # their path stays inside it
    assert step(None) == [] and source.hits == {}                              # the stun is over
    assert step(flying[3]) == []                                               # started watching in mid-air
    step(hit)
    (second, still, _), = step(hit._replace(kbx=-2.0))                            # hit again: the new one at once
    assert still and second is di.area(hit._replace(kbx=-2.0))
    step(flying[0])
    assert step(flying[1], 500) == [] and source.hits == {}                    # the replay jumped
    step(hit)
    assert step(flying[0], -50) == []
    step(hit)
    source.args.di_range = False
    assert step(flying[0]) == []


def test_a_throw_is_worked_out_backwards():
    rng = np.random.default_rng(4)
    before = launched(5.0).launch(1)._replace(hitlag=1.0, ground=None)
    for frames in (1, 2, 5):
        for angle in rng.uniform(0, 2 * np.pi, 12):
            stick = np.cos(angle), np.sin(angle)
            start = before._replace(kbx=3 * np.cos(angle * 3), kby=3 * np.sin(angle * 3), floor=None)
            now = start._replace(hitlag=0.0)
            kbx, kby = di.influence(start.kbx, start.kby, *stick, start.di_degrees)
            size, x, y = np.hypot(kbx, kby), *di.trace(now, kbx, kby)[0][frames]
            keep = (size - frames * now.decay) / size
            now = now._replace(x=x, y=y, vy=-frames * now.gravity, kbx=kbx * keep, kby=kby * keep, hitstun=now.hitstun - frames)
            assert di.flown(now) == frames
            back = di.undone(now, frames, stick)
            assert np.allclose(back[:6], start[:6], atol=1e-6) and back.hitstun == start.hitstun
            assert di.released(back) is back                                     # throws have no ASDI
    assert not di.flown(now._replace(vy=-now.fall)) and not di.flown(now._replace(vy=0.0))
    assert not di.flown(now._replace(vy=-10 * now.gravity)) and not di.flown(now._replace(hitlag=2.0))


def test_full_di_range_shows_for_throws():
    stick = (-0.7, 0.7)
    source = overlay.Source(launched(0.0), overlay.parse(["--di-lines", "--di-range", "--di-none", "--delay", "0"]))
    game, ram = source.game, bytearray(source.game.read(0x80000000, 0x1800000))
    game.read = lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n])

    def put(address, *values):
        struct.pack_into(f">{len(values)}{'I' if isinstance(values[0], int) else 'f'}", ram, address - 0x80000000, *values)
    fp, start = 0x80604000, game.launch(1)
    put(memory.FRAMES, 100)
    put(fp + 0x10, 241)                                                          # being thrown
    source.next()
    assert source.areas == []
    kb = di.influence(start.kbx, start.kby, *stick, start.di_degrees)
    path, size = di.trace(start, *kb)[0], np.hypot(*kb)
    put(fp + 0x10, 88)
    for frame in range(1, 29):
        keep = (size - frame * start.decay) / size
        put(memory.FRAMES, 100 + frame)
        put(fp + 0xB0, *map(float, path[frame]))
        put(fp + 0x80, 0.0, -frame * start.gravity)
        put(fp + 0x8C, kb[0] * keep, kb[1] * keep)
        put(fp + 0x620, 1.0, 0.0, *(stick if frame == 1 else (1.0, 0.0)))        # they have let go of it since
        put(fp + 0x2340, 30.0 - frame)
        source.next()
        (area, still, _), = source.areas
        assert not still and inside(area.safe, *path[frame])
    plain, = source.plains                                                       # without DI: the throw itself
    assert np.allclose(plain[1][20], di.fly(start, start.kbx, start.kby)[20], atol=1e-3)


def test_full_di_range_shows_for_a_slide():
    game = launched(5.0, stick=(1.0, 0.0), ground=True)
    assert game.launch(1) is None                                                # only when asked for
    hit = game.launch(1, sliding=True)._replace(ground=(2.0, 0.1, -50.0, 200.0), y=0.0, floor=60.0)
    kinds = dict(di.paths(hit))
    assert kinds["stick"][0][0] == hit.x + hit.asdi and {y for _, y in kinds["none"]} == {0.0}
    assert np.isclose(kinds["none"][20][0], sum(2.0 - 0.1 * k for k in range(1, 21))) and len(kinds["none"]) == 31
    area = di.area(hit)
    end = kinds["none"][-1][0]
    assert inside(area.safe, end + 2.9, 0) and inside(area.safe, -2.9, 0) and di.released(hit) is hit
    assert not inside(area.safe, end + 6, 0) and not inside(area.safe, end, 4) and not area.ko
    assert di.area(hit._replace(ground=(0.0, 0.1, -50.0, 50.0), kbx=0.0, kby=0.0)).safe
    edge = di.area(hit._replace(ground=(2.0, 0.1, -50.0, 14.0)))                 # some go off the end, some do not
    low = np.concatenate([np.array(o) for o in edge.safe])
    assert low[:, 1].min() < -20 and not inside(edge.safe, 10.0, -8.0)
    fatal = di.area(hit._replace(ground=(2.0, 0.1, -50.0, 14.0), blast=(-80.0, 80.0, 500.0, -20.0)))
    assert fatal.ko

    for flags, shown in ((["--di-range"], 1), ([], 0)):
        source = overlay.Source(launched(5.0, ground=True), overlay.parse(["--di-lines", "--combo", "--delay", "0"] + flags))
        source.next()
        assert len(source.areas) == shown and bool(source.lines) == bool(shown)
        source.trail.update(0.0, *source.snapshot()[1:4])                        # a slide is no flight to them


def test_di_is_drawn_through_the_middle_of_the_body(monkeypatch):
    source = overlay.Source(launched(5.0), overlay.parse(["--di-lines", "--di-range", "--delay", "0"]))
    box = lambda top, bottom: ((0.0, top), (0.0, bottom), (3.0, 9.0), (-3.0, 9.0))
    hit, now = source.game.launch(1)._replace(ecb=box(16.0, 2.0), blast=(-200.0, 38.0, 500.0, -100.0)), [None]
    real = source.snapshot()
    monkeypatch.setattr(source, "snapshot", lambda: (*real[:2], {1: now[0]} if now[0] else {}, {}, 100))
    source.steady = False
    now[0] = hit
    source.next()
    (area, _, up), = source.areas
    assert up == 9 and source.marks[0][0] == (hit.x, hit.y + 9) and source.lines[0][1][0] == (hit.x, hit.y + 9)
    plain = di.paths(hit)
    assert [k for k, *_ in source.lines] == [k for k, _ in plain[:1] + plain[3:]]       # the same ones KO
    assert area is di.area(hit)                                                     # worked out as before: only drawn higher
    now[0] = hit._replace(hitlag=0.0, ecb=box(12.0, 4.0))                           # the body turns: the line keeps still
    source.next()
    assert source.lines[0][1][0] == (hit.x, hit.y + 9) and source.areas[0][2] == 9
    now[0] = None
    source.next()
    now[0] = hit._replace(ecb=box(12.0, 4.0))
    source.next()
    assert source.areas[0][2] == 8 and source.marks[0][1] == di.box(now[0])


def test_no_di_path_in_hitlag_and_in_flight(monkeypatch):
    source = overlay.Source(launched(5.0), overlay.parse(["--di-lines", "--delay", "0"]))
    hit, now, frame = source.game.launch(1), [None], [100]
    real = source.snapshot()
    monkeypatch.setattr(source, "snapshot", lambda: (*real[:2], {1: now[0]} if now[0] else {}, {}, frame[0]))
    source.steady = False

    def step(launch):
        now[0] = launch
        frame[0] += 1
        source.next()
        return [k for k, *_ in source.lines], source.plains
    held = hit._replace(stick_x=-0.7, stick_y=0.7)
    flying = hit._replace(hitlag=0.0, hitstun=29.0)
    assert step(hit) == (["none"], [])                         # nothing held: no DI is what they are doing
    assert step(held) == (["stick"], [])
    assert step(flying) == (["path"], [])
    source.args.di_none = True
    assert step(held) == (["none", "stick"], [])
    kinds, ((port, points, ko, up),) = step(flying)
    assert kinds == ["path"] and port == 1 and points == di.fly(held, held.kbx, held.kby) and up == di.middle(held)
    assert source.areas == [] and not ko
    out = dict(blast=(-200.0, 20.0, 500.0, -100.0))
    step(held._replace(**out))
    assert step(flying._replace(**out))[1][0][2] is True       # it would have KO'd
    source.args.di_ports = [2]
    assert step(flying) == ([], [])
    source.args.di_ports = [1]
    assert step(None) == ([], [])                              # the stun is over


def test_each_part_has_its_own_opacity():
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--di-lines", "--di-range", "--delay", "0", "--display", "both", "--bubble", "time", "--window", "45"])
    source = overlay.Source(launched(5.0), args)
    w = overlay.make_widget(source, args)
    w.resize(640, 480)
    window = panel.make_panel(args, lambda: None)
    boxes = {n: window.findChild(QtWidgets.QSpinBox, n) for n in ("alpha", "di_opacity", "range_opacity", "bubble_opacity")}
    assert [b.value() for b in boxes.values()] == [70, 90, 90, 70] == list(common.USUAL.values())
    for name in presets.SETTINGS:
        if name in boxes:                                      # unchanged until someone changes them
            assert round(getattr(args, name) / (1.1 if name == "alpha" else 1)) == common.USUAL[name]
    for box in boxes.values():
        box.setValue(100)
    ring = np.array([(30 * np.cos(a), 30 + 30 * np.sin(a)) for a in np.linspace(0, 6.28, 40)])

    def picture():
        w.frame = source.next()
        source.one.bubble, source.one.sizes = (ring, ring * 1.4, 2), []
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return np.frombuffer(img.constBits(), np.uint8).reshape(480, 640, 4)[..., 3].astype(int)
    full, parts = picture(), {}
    for name, box in boxes.items():
        for value in (0, 50):
            box.setValue(value)
            seen = picture()
            assert seen.sum() < full.sum(), name
            parts[name, value] = full.sum() - seen.sum()
        assert 0 < parts[name, 50] < parts[name, 0], name
        box.setValue(100)
        assert (picture() == full).all()                       # and back to what it was
    for box in boxes.values():
        box.setValue(0)
    assert picture()[60:].sum() == 0 and app                   # all gone, but for the words at the top
    for bad in (["--di-opacity", "120"], ["--range-opacity", "-1"], ["--bubble-opacity", "300"]):
        with pytest.raises(SystemExit):
            overlay.parse(bad)


def test_see_through_lines_are_only_drawn_again_when_they_change():
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    source = overlay.Source(launched(5.0), overlay.parse(["--di-lines", "--di-range", "--di-none", "--delay", "0"]))
    hit, now = source.game.launch(1), [None]
    source.game.launch = lambda port, sliding=False: now[0] if port == 1 else None

    def picture(w):
        img = QtGui.QImage(640, 480, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
        return img

    def fresh():
        w = overlay.make_widget(source, source.args)
        w.resize(640, 480)
        return w
    kept, before, seen = fresh(), None, []
    flying = hit._replace(hitlag=0.0)
    for launch, step in ((hit, 5), (hit._replace(stick_x=1.0), 5), (flying, 5), (flying._replace(x=3.0), 5), (flying._replace(x=3.0), 10)):
        now[0], source.args.di_step = launch, step
        kept.frame = source.next()
        assert picture(kept) == picture(kept)
        assert kept.sheet is not before                        # something changed: drawn again, and once only
        before = kept.sheet
        kept.frame = source.next()
        seen.append(picture(kept))
        assert kept.sheet is before
        new = fresh()
        new.frame = kept.frame
        assert picture(new) == seen[-1]
    assert all(a != b for a, b in zip(seen, seen[1:])) and app


def test_reads_blast_zone():
    ram = bytearray(0x1800000)
    struct.pack_into(">2f", ram, memory.STAGE_INFO + 0x10 - 0x80000000, 1.0, 2.0)
    struct.pack_into(">4f", ram, memory.STAGE_INFO + 0x74 - 0x80000000, -224, 224, 200, -109)
    game = memory.Melee(lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n]))
    assert game.blast_zone() == (-223, 225, 202, -107)


def test_frame_marks():
    points = [(0, 0)] * 31
    assert list(di.ticks(points, 5)) == [5, 10, 15, 20, 25, 30]
    assert list(di.ticks(points, 0)) == [] and list(di.ticks(points[:4], 5)) == []
    assert overlay.parse([]).di_step == 5


def test_panel_sections_fold():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = panel.make_panel(overlay.parse(["--display", "both"]), lambda: None)
    w.show()
    head = lambda name: w.findChild(QtWidgets.QToolButton, name + "_head")
    seen = lambda name: w.findChild(QtWidgets.QWidget, name).isVisible()
    large = ("bubble_group", "heatmap_group", "counted_group", "di_group", "opacities_group")
    assert [name for name in large if head(name).isChecked()] == ["heatmap_group", "opacities_group"]
    assert all(map(seen, large)) and seen("window") and seen("alpha")
    assert not any(map(seen, ("bubble", "move_aerials", "dash", "di_lines")))
    head("counted_group").setChecked(True)
    assert seen("move_aerials") and not seen("dash") and not seen("move_fair")      # Moves is open inside it, Movement Options not
    height = lambda name: (box := w.findChild(QtWidgets.QWidget, name)).mapTo(w, box.rect().topLeft()).y()
    app.processEvents()
    assert height("port1") < height("window") < height("region")
    for name in large:
        head(name).setChecked(False)
    app.processEvents()
    closed, wide = w.height(), w.width()
    for name, inside in (("bubble_group", "bubble"), ("heatmap_group", "window"), ("counted_group", "move_aerials"),
                         ("di_group", "di_lines"), ("opacities_group", "alpha")):
        head(name).setChecked(True)
        assert seen(inside) and w.height() > closed and w.width() == wide, name    # only the height changes
        head(name).setChecked(False)
        app.processEvents()
        assert not seen(inside) and w.height() <= closed + 2
    w.close()


def test_what_is_no_longer_in_the_panel_still_works_as_an_option():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--delay", "3", "--outline-width", "4", "--window-y", "-5"])
    w = panel.make_panel(args, lambda: None)
    for name in ("delay", "outline_width", "outline_cell", "cell", "scale", "window_y", "auto_shape", "cover", "detail_head", "sizing_head"):
        assert w.findChild(QtWidgets.QWidget, name) is None, name
    assert (args.delay, args.outline_width, args.window_y, args.auto_shape) == (3, 4, -5, True) and app


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_every_move_can_be_switched_off(char):
    everything = [c for c in moves.CATEGORY_KEYS]
    for state in (dict(), dict(ground=False, y=30.0), dict(action=253)):
        strikes, grabs = reach.compute(player(char, **state), 30, split_grabs=True,
                                       off=moves.expand(everything))
        assert not (strikes <= 30).any() and not (grabs <= 30).any()
    for chains in moves.SPECIALS[char].values():               # every special has a name
        assert all(moves.move_key(char, chain) in ("neutralb", "sideb", "upb", "downb", "grab")
                   for chain in chains)


def test_switching_off_moves():
    p = player(melee.Character.MARTH)
    full = reach.compute(p, 20) <= 20
    for key in ("fsmash", "aerials", "grabs", "specials"):
        part = reach.compute(p, 20, off=moves.expand([key])) <= 20
        assert not (part & ~full).any(), key
    _, grabs = reach.compute(p, 20, split_grabs=True, off=moves.expand(["grabs"]))
    assert not (grabs <= 20).any()
    assert moves.expand(["grabs", "nair"]) == {"grab", "dashgrab", "nair"}
    assert common.moves_off(overlay.parse(["--disable-moves", "smashes"])) == {
        "fsmash", "usmash", "dsmash"}


def test_move_menu():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--disable", "specials", "--disable-moves", "nair"])
    w = panel.make_panel(args, lambda: None)
    w.show()
    find = lambda kind, name: w.findChild(kind, name)
    box = lambda key: find(QtWidgets.QCheckBox, f"move_{key}")
    assert not box("specials").isChecked() and not box("nair").isChecked()
    assert find(QtWidgets.QCheckBox, "specials") is None            # only one Specials switch
    find(QtWidgets.QToolButton, "counted_group_head").setChecked(True)
    assert box("aerials").isVisible() and not box("fair").isVisible()
    find(QtWidgets.QToolButton, "aerials_head").setChecked(True)
    assert box("fair").isVisible()
    box("fair").setChecked(False)
    box("aerials").setChecked(False)
    assert not box("fair").isEnabled()
    assert {"nair", "fair", "uair", "upb"} <= common.moves_off(args)
    box("aerials").setChecked(True)
    box("specials").setChecked(True)
    assert common.moves_off(args) == {"nair", "fair"} and "specials" in common.enabled(args)
    for button in w.findChildren(QtWidgets.QToolButton):
        button.setChecked(True)
    app.processEvents()
    assert w.height() <= app.primaryScreen().availableGeometry().height()
    w.close()


def test_moves_under_way_are_recognised():
    C = melee.Character
    for char, action, key in ((C.FOX, 348, "sideb"), (C.FALCO, 356, "upb"), (C.MARTH, 350, "sideb"),
                              (C.PEACH, 360, "sideb"), (C.LUIGI, 351, "sideb"), (C.FOX, 45, "jab")):
        assert moves.move_key(char, (action,)) == key


def test_all_moves_on_and_off():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--disable-moves", "nair"])
    w = panel.make_panel(args, lambda: None)
    press = lambda name: w.findChild(QtWidgets.QPushButton, name).click()
    press("all_off")
    assert common.moves_off(args) == set(moves.MOVE_KEYS)
    w.findChild(QtWidgets.QCheckBox, "move_aerials").setChecked(True)      # just aerials back
    assert common.moves_off(args) == set(moves.MOVE_KEYS) - {"fair", "bair", "uair", "dair"}
    press("all_on")
    assert not common.moves_off(args)
    assert all(w.findChild(QtWidgets.QCheckBox, f"move_{k}").isChecked()
               for k in moves.CATEGORY_KEYS + moves.MOVE_KEYS)


# -- lasers, Rest and the ledge ----------------------------------------------

def reached(grid, x, y, window):
    col = int(round((x - reach.X_MIN) / reach.CELL))
    row = int(round((y - reach.Y_MIN) / reach.CELL))
    return int(grid[row, col]) if grid[row, col] <= window else None


@pytest.mark.parametrize("char,fire,speed", [(melee.Character.FOX, 6, 7), (melee.Character.FALCO, 17, 5)])
def test_laser_from_firing_loop(char, fire, speed):
    p = player(char, 342, action_frame=1)
    window = fire + 6
    grid = reach.compute(p, window, enabled={"specials"})
    gun = lasers.BLASTERS[char]
    x0, y = gun.ground_muzzle
    assert reached(grid, x0, y, window) == fire - 1
    assert reached(grid, x0 + 4 * speed, y, window) == fire + 3
    assert reached(grid, x0 + 10 * speed, y, window) is None
    off = reach.compute(p, window, enabled={"specials"}, off=moves.expand(["neutralb"]))
    assert reached(off, x0 + 4 * speed, y, window) is None


def test_short_hop_laser_needs_a_long_enough_window():
    p = player(melee.Character.FOX)
    assert not (reach.compute(p, 7, enabled={"specials"})[:, -200:] <= 7).any()
    wide = reach.compute(p, 30, enabled={"specials"})
    assert (wide <= 30)[:, int((80 - reach.X_MIN) / reach.CELL)].any()


def test_laser_in_flight_is_swept_forward():
    p = player(melee.Character.FALCO)
    grid = reach.compute(p, 7, enabled=(), projectiles=[(30.0, 50.0, -5.0, 0.0, 40, 1.0, 0.0)])
    assert reached(grid, 30, 50, 7) == 1
    assert reached(grid, 30 - 20, 50, 7) == 4
    assert reached(grid, 30 - 40, 50, 7) is None
    short = reach.compute(p, 7, enabled=(), projectiles=[(30.0, 50.0, -5.0, 0.0, 2, 1.0, 0.0)])
    assert reached(short, 30 - 20, 50, 7) is None


def poke(game):
    """Make a fake game writable."""
    ram, base_read = {}, game.read

    def put(a, fmt, *v):
        for i, b in enumerate(struct.pack(">" + fmt, *v)):
            ram[a + i] = b

    game.read = lambda a, n: bytes(ram.get(a + i, base_read(a + i, 1)[0]) for i in range(n))
    return put


def add_item(put, owner=0x80500100, state=1, x=20.0, y=8.0, vx=7.0, vy=0.0):
    item = 0x80802000
    put(memory.ITEM_LISTS, "I", 0x80800000)
    put(0x80800000 + 4 * memory.ITEM_LIST, "I", 0x80801000)
    put(0x80801000 + 0x2C, "I", item)
    put(item + 0x518, "I", owner)
    put(item + 0x40, "2f", vx, vy)
    put(item + 0x4C, "2f", x, y)
    put(item + 0xD44, "f", 30.0)
    box = item + memory.HITBOXES + memory.HITBOX_SIZE      # the second of the four
    put(box, "I", state)
    put(box + 0x1C, "f", 2.5)
    put(box + 0x4C, "2f", x + 1, y)


def test_reads_own_projectiles_from_memory():
    game = fake(fighters=((1, melee.Character.SHEIK, 10.0),))
    put = poke(game)
    assert game.projectiles(1) == []
    add_item(put)
    assert game.projectiles(1) == [(0x80801000, 20.0, 8.0, 7.0, 0.0, 30.0, ((21.0, 8.0, 2.5),))]
    assert game.projectiles(2) == []
    add_item(put, state=0)                        # hitbox switched off
    assert game.projectiles(1) == []
    add_item(put, owner=0x80501234)               # somebody else's
    assert game.projectiles(1) == []


def test_gravity_is_measured_from_successive_reads(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(overlay.time, "monotonic", lambda: clock[0])
    source = overlay.Source(fake(), overlay.parse([]))
    p = player(melee.Character.PEACH)
    item = lambda vy: [(1, 0.0, 30.0, 2.0, vy, None, ((0.0, 30.0, 3.0),))]
    live = {}
    assert source.flying(item(1.0), p, live)[0][-1] == 0
    source.falling = live
    clock[0] += 2 / 60
    assert source.flying(item(0.8), p, {})[0][-1] == pytest.approx(-0.1)


def test_falling_projectile_curves_down():
    p = player(melee.Character.PEACH)
    grid = reach.compute(p, 10, enabled=(), projectiles=[(0.0, 60.0, 3.0, 0.0, 99, 2.0, -0.2)])
    assert reached(grid, 30, 60 - 0.2 * 55, 10) == 10
    assert reached(grid, 30, 60, 10) is None
    off = reach.compute(p, 10, enabled=(), off={"projectile"},
                        projectiles=[(0.0, 60.0, 3.0, 0.0, 99, 2.0, -0.2)])
    assert reached(off, 30, 60 - 0.2 * 55, 10) is None


def test_nana_is_drawn_with_popo():
    game = fake(fighters=((1, melee.Character.POPO, 10.0),))
    put = poke(game)
    assert game.player(1, follower=True) is None
    gobj, fp = 0x80510000, 0x80700100 + 0x100000
    put(memory.SLOTS + 0xB4, "I", gobj)
    put(gobj + 0x2C, "I", fp)
    put(fp, "I", gobj)
    put(fp + 4, "I", melee.Character.NANA.value)
    put(fp + 0x10, "I", 14)
    for name, offset in memory.ATTRIBUTES.items():
        put(fp + offset, "I" if name == "max_jumps" else "f",
            getattr(stats.FALLBACK[melee.Character.NANA], name))
    assert game.player(1, follower=True).character == melee.Character.NANA
    shown = overlay.Source(game, overlay.parse(["--ports", "1"])).next()[1]
    assert [s[0] for s in shown] == [(1, 0), (1, 1)]


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_every_listed_special_has_data_and_a_toggle(char):
    specials = moves.SPECIALS[char]
    for chain in specials["ground"] + specials["air"]:
        assert reach.chain_arrays(char, tuple(chain)) is not None, chain
        assert moves.move_key(char, chain) in moves.MOVE_KEYS, chain


def test_the_picture_is_found_inside_dolphins_window():
    window = (100, 50, 1200, 1000)
    toolbar, game, seek = (100, 50, 1200, 45), (100, 95, 1200, 880), (100, 975, 1200, 75)
    assert overlay.picture_panel(window, [toolbar, game, seek]) == game
    assert overlay.picture_panel(window, []) == window                # the plain game window has no parts
    assert overlay.picture_panel(window, [toolbar, seek]) == window
    assert overlay.picture_panel(window, [game, (110, 100, 300, 200)]) == game


def test_stretched_picture_and_the_cameras_view():
    import align
    pixels = np.full((500, 1100, 3), 120, np.uint8)
    assert align.detect_shape(pixels) == 2.2                          # no bars: stretched to the window
    pixels[:, :40] = pixels[:, -40:] = 0                            # bars, but no known shape
    assert align.detect_shape(pixels) is None
    usual = memory.Camera((0, 0, 100), (0, 0, 0), 30)
    assert overlay.view_aspect(usual) == overlay.CAMERA_ASPECT             # whatever the window's shape
    assert abs(overlay.view_aspect(usual._replace(wide=True)) - 16 / 9) < 0.002


def test_widescreen_is_read_from_the_game():
    ram = {memory.CAMERA: struct.pack(">I", 0x80500000), memory.CAMERA + 0x14: struct.pack(">3f", 0, 0, 0),
           memory.CAMERA + 0x2C: struct.pack(">3f", 0, 0, 100), memory.CAMERA + 0x44: struct.pack(">f", 30),
           memory.CAMERA + 0x84: struct.pack(">2f", 0, 0), memory.CAMERA_SETUP: struct.pack(">I", 0xC03F0034)}
    game = memory.Melee(lambda address, size: ram[address])
    assert not game.camera().wide
    ram[memory.CAMERA_SETUP] = struct.pack(">I", 0x4BC97B58)              # the code's jump
    assert game.camera().wide


def test_replay_controls_over_the_black_bars_do_not_change_the_shape():
    import align
    for shape in (73 / 60, 4 / 3):
        pixels = np.zeros((900, 1600, 3), np.uint8)
        x, y, w, h = (int(round(v)) for v in overlay.fit(1600, 900, shape))
        pixels[y:y + h, x:x + w] = 90
        pixels[820:890] = 255                                             # right across the bottom
        pixels[:40] = 255                                                 # and a toolbar along the top
        assert align.detect_shape(pixels) == shape


def test_a_window_on_top_is_not_taken_for_a_wide_picture():
    import align
    pixels = np.zeros((900, 1600, 3), np.uint8)
    x, y, w, h = (int(round(v)) for v in overlay.fit(1600, 900, 73 / 60))
    pixels[y:y + h, x:x + w] = 90
    pixels[200:500] = 255                                                 # a white window right across
    assert align.detect_shape(pixels) == 1600 / 900                       # which is what went wrong
    seen = overlay.hide_covered(pixels, lambda x, y: not 200 <= y < 500)
    assert align.detect_shape(seen) == 73 / 60
    assert overlay.hide_covered(pixels, lambda x, y: True) is pixels


@pytest.mark.parametrize("state", [369, 370, 371, 372])
def test_rest_states(state):
    puff = melee.Character.JIGGLYPUFF
    asleep = player(puff, state, action_frame=30)
    assert area(asleep, 25) == 0
    starting = player(puff, state, action_frame=0)
    assert 0 < area(starting, 25) < area(player(puff), 25) / 10


def test_no_threat_while_dead_or_held():
    for state in (0, 223, 239):
        assert area(player(melee.Character.FOX, state)) == 0


def ledge_player(char, state=253, **kw):
    return player(char, state, False, x=-70.0, y=-14.0, off_stage=True, **kw)


def test_ledge_jump_clears_the_ledge():
    p = ledge_player(melee.Character.FOX)
    canvas = reach.Canvas(25, reach.CELL)
    planner = reach.Planner(p, stats.FALLBACK[p.character], 25, frozenset({"ledge"}), canvas)
    planner.ledge_jump(14)
    assert planner.paths and min(path[20][1] for path in planner.paths) > 14


def test_ledgedash_reaches_the_stage():
    fox = ledge_player(melee.Character.FOX)
    on = reach.ALL
    full = reach.compute(fox, 30, enabled=on)
    none = reach.compute(fox, 30, enabled=on - {"wavedash"})
    assert (full < none).any()


def test_cannot_act_during_the_catch():
    catching = ledge_player(melee.Character.MARTH, 252, action_frame=1)
    assert area(catching, 6) == 0
    assert area(ledge_player(melee.Character.MARTH), 6) > 0


@pytest.mark.parametrize("state", [254, 255, 256, 257, 258, 259, 260, 262])
@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_ledge_options_under_way(char, state):
    p = ledge_player(char, state, action_frame=3)
    reach.compute(p, 25)
    assert area(ledge_player(char, state, action_frame=1), 7) <= area(player(char), 25)


# -- edge cancels -------------------------------------------------------------

def landing(speed=2.0, **kw):
    """Fox in aerial landing lag on a platform, moving right."""
    return player(melee.Character.FOX, 72, y=27.0, speed_ground_x_self=speed, **kw)


def test_edge_cancel_frees_the_character_early():
    p = landing()
    stuck = reach.compute(p, 7, edges=(-20.0, 20.0))        # edge too far away
    cancelled = reach.compute(p, 7, edges=(-20.0, 3.0))
    assert not (stuck <= 7).any()
    assert (cancelled <= 7).any()


def test_no_edge_cancel_when_sliding_the_other_way_or_without_edges():
    assert area(landing(), 7) == 0
    assert area(landing(-2.0), 7, edges=(-40.0, 3.0)) == 0


def test_wavedash_off_a_platform_drops():
    p = player(melee.Character.FOX, y=27.0)
    flat = reach.compute(p, 25, enabled={"wavedash", "landinglag"})
    edge = reach.compute(p, 25, enabled={"wavedash", "landinglag"}, edges=(-4.0, 4.0))
    low = slice(0, int((-15 - reach.Y_MIN) / reach.CELL))     # well below the platform
    assert (edge[low] <= 25).sum() > (flat[low] <= 25).sum()


def test_reads_floor_edges_across_joined_lines():
    game = fake()
    put = poke(game)
    assert game.floor_edges(1) is None
    fp = game.fighter(1)
    points, lines, data = 0x80900000, 0x80901000, 0x80902000
    put(memory.STAGE_POINTS, "I", points)
    put(memory.STAGE_LINES, "I", lines)
    put(fp + memory.FLOOR_LINE, "I", 0)
    for i, x in enumerate((-60.0, 0.0, 60.0, 60.0)):
        put(points + 0x18 * i + 8, "2f", x, 0.0 if i < 3 else -20.0)
    # two floor lines end to end, then a wall going down
    for i, (v0, v1, prev, nxt, kind) in enumerate(((0, 1, -1, 1, 1), (1, 2, 0, 2, 1),
                                                   (2, 3, 1, -1, 4))):
        put(data + 0x10 * i, "2H4h", v0, v1, prev, nxt, -1, -1)
        put(lines + 8 * i, "2I", data + 0x10 * i, memory.LINE_ENABLED | kind)
    assert game.floor_edges(1) == (-60.0, 60.0)
    put(fp + 0xE0, "I", 1)                                    # airborne
    assert game.floor_edges(1) is None


# -- hop heights and shieldstun -------------------------------------------------

def test_short_and_full_hop_switch_separately():
    p = player(melee.Character.FOX, 179)
    def height(enabled):
        grid = reach.compute(p, 20, enabled=enabled, off=moves.expand(["specials", "grabs"]))
        return np.flatnonzero((grid <= 20).any(axis=1)).max()
    both = {"shorthop", "fullhop", "shield"}
    assert height(both) == height(both - {"shorthop"}) > height(both - {"fullhop"})
    assert height(both - {"fullhop"}) > height({"shield"})


def test_shieldstun_delays_everything_out_of_shield():
    p = player(melee.Character.FOX, 181)
    free = reach.compute(p, 20)
    stuck = reach.compute(p, 20, stun=6)
    assert stuck.min() == free.min() + 6
    assert np.array_equal(reach.compute(p, 20, enabled=reach.ALL - {"shieldstun"}, stun=6), free)


def test_reads_shieldstun_from_the_animation():
    game = fake(action=181)
    put = poke(game)
    fp = game.fighter(1)
    assert game.shield_stun(1) == 0
    gobj = game.u32(fp)
    put(gobj + 0x28, "I", 0x80A00000)                        # root joint
    put(0x80A00000 + 0x10, "I", 0x80A00100)                  # its child holds the animation
    put(0x80A00100 + 0x7C, "I", 0x80A00200)
    put(0x80A00200 + 0x0C, "f", 19.0)                        # length
    put(fp + 0x89C, "f", 19.1 / 8)                           # sped up to last 8 frames
    assert game.shield_stun(1) == 8
    put(fp + 0x894, "f", 3 * 19.1 / 8)
    assert game.shield_stun(1) == 5
    put(fp + 0x10, "I", 179)
    assert game.shield_stun(1) == 0


@pytest.mark.parametrize("char", stats.CHARACTERS)
def test_aerials_from_a_plain_hop_are_drawn(char):
    only_aerials = moves.expand(["ground", "smashes", "grabs", "specials", "other"])
    for hop in ("shorthop", "fullhop"):
        grid = reach.compute(player(char), 25, enabled={hop}, off=only_aerials)
        assert (grid <= 25).any(), hop


def test_accepts_vanilla_and_training_mode_only():
    def disc(game, revision=2):
        header = game + b"\x00" + bytes([revision])
        return lambda address, size: header[address - 0x80000000:][:size]

    for game in (b"GALE01", b"GTME01"):
        overlay.check_game(disc(game))
    for bad in (disc(b"GALJ01"), disc(b"GALE01", 0)):
        with pytest.raises(SystemExit):
            overlay.check_game(bad)


def test_menu_choices_are_capitalized_and_still_set_the_option():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--contrast", "bands"])
    w = panel.make_panel(args, lambda: None)
    find = lambda name: w.findChild(QtWidgets.QComboBox, name)
    assert find("contrast").currentText() == "Reaction Time"
    for name, choices in (("contrast", ("normal", "high", "bands", "border")), ("region", ("all", "gray", "overlap", "exclusion")),
                          ("show", ("fill", "outline", "both")),
                          ("display", ("heatmap", "bubble", "both")),
                          ("bubble", ("habits", "payoff", "style", "time")),):
        box = find(name)
        assert all(word[0].isupper() or word == "or" for i in range(box.count()) for word in box.itemText(i).split())
        seen = []
        for i in reversed(range(box.count())):
            box.setCurrentIndex(i)
            seen.append(getattr(args, name))
        assert sorted(seen) == sorted(choices) and app


def test_overlap_is_where_both_can_hit():
    never = reach.NEVER
    a, b = np.full((40, 60), never, np.uint16), np.full((40, 60), never, np.uint16)
    a[10:20, 20:40], b[10:20, 20:40] = 3, 5
    both = common.overlap([(1, 0.0, 0.0, a), (2, 10.0, 2.0, b)], 1.0)            # port 2 stands 10 right and 2 up
    want = np.full_like(a, never)
    want[12:20, 30:40] = 5                                                       # the later of the two
    assert (both == want).all()
    assert (common.overlap([(1, 0.0, 0.0, a), (1, 0.0, 0.0, b)], 1.0) == never).all()          # Ice Climbers: one player
    assert (common.overlap([(1, 0.0, 0.0, a), (2, 500.0, 0.0, b)], 1.0) == never).all()        # far apart
    three = common.overlap([(1, 0.0, 0.0, a), (2, 0.0, 0.0, b), (3, 0.0, 0.0, b + 1 * (b < never))], 1.0)
    assert three[15, 30] == 5                                                    # the first two to get there


def overlapping(gap, *options):
    fox, falco = melee.Character.FOX, melee.Character.FALCO
    s = overlay.Source(fake(0x02, ((1, fox, 0.0), (2, falco, float(gap)))), overlay.parse(
        ["--delay", "0", "--region", "overlap", "--window", "12", *options]))
    return s, s.next()


def test_overlap_display():
    s, (_, layers) = overlapping(30)
    assert [bool(image.size) for _, image, *_ in layers] == [True, False] and s.overlapping is True
    alone = overlay.Source(fake(0x02, ((1, melee.Character.FOX, 0.0), (2, melee.Character.FALCO, 30.0))),
                           overlay.parse(["--delay", "0", "--window", "12"])).next()[1]
    drawn = lambda layer: np.count_nonzero(layer[1][..., 3])
    assert 0 < drawn(layers[0]) < min(map(drawn, alone))                         # smaller than either reach
    far, (_, none) = overlapping(200)
    assert not any(image.size for _, image, *_ in none) and far.overlapping is False
    one, _ = overlapping(30, "--ports", "1")
    assert one.overlapping is False


def test_overlap_follows_when_only_the_second_player_moves():
    s, (_, before) = overlapping(30)
    s.game = fake(0x02, ((1, melee.Character.FOX, 0.0), (2, melee.Character.FALCO, 36.0)))
    after = s.next()[1]
    assert np.count_nonzero(after[0][1][..., 3]) < np.count_nonzero(before[0][1][..., 3])


def test_exclusion_is_where_only_one_can_hit():
    never = reach.NEVER
    a, b = np.full((40, 60), never, np.uint16), np.full((40, 60), never, np.uint16)
    a[10:20, 20:40], b[10:20, 20:40] = 3, 9
    reaches = [(1, 0.0, 0.0, a), (2, 10.0, 0.0, b)]
    mine, theirs = (common.contested(reaches, k, 10, 1.0) for k in (0, 1))
    assert np.argwhere(mine).min(0).tolist() == [10, 30] and np.argwhere(mine).max(0).tolist() == [19, 49]
    assert (mine & (a <= 10)).sum() == (theirs & (b <= 10)).sum() == 100        # the same shared patch, from each side
    assert not common.contested(reaches, 0, 8, 1.0).any()                       # the other needs 9 frames
    assert not common.contested([(1, 0.0, 0.0, a), (1, 0.0, 0.0, b)], 0, 10, 1.0).any()       # Ice Climbers


def test_all_is_overlap_and_exclusion_together():
    """Nothing is lost or counted twice: what each can hit is the shared part plus their own."""
    drawn = lambda layer: np.count_nonzero(layer[1][..., 3])
    area = {}
    for region in ("all", "overlap", "exclusion"):
        s, (_, layers) = overlapping(30, "--region", region, "--show", "fill", "--no-grab-colour", "--outline-cell", "3")
        area[region] = [drawn(l) for l in layers]
        assert s.overlapping is (None if region == "all" else True)
    for whole, own in zip(area["all"], area["exclusion"]):
        assert 0 < own < whole and abs(whole - own - area["overlap"][0]) < .03 * whole
    far, (_, layers) = overlapping(200, "--region", "exclusion")
    assert all(image.size for _, image, *_ in layers)                           # too far apart: all of it is their own


def test_region_choice_goes_with_the_bubble():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    s, (_, layers) = overlapping(30, "--display", "both", "--bubble", "time")
    assert s.overlapping and s.one.bubble and sum(bool(image.size) for _, image, *_ in layers) == 1
    box = panel.make_panel(s.args, lambda: None)
    pick = box.findChild(QtWidgets.QComboBox, "region")
    assert pick.currentText() == "Show Overlap Only" and box.findChild(QtWidgets.QGroupBox, "heatmap_group").isAncestorOf(pick)
    pick.setCurrentIndex(0)
    _, layers = s.next()
    assert s.overlapping is None and all(image.size for _, image, *_ in layers)          # both heatmaps are back
    pick.setCurrentIndex(pick.findData("exclusion"))
    _, layers = s.next()
    assert s.overlapping and all(image.size for _, image, *_ in layers)
    s.args.display = "bubble"
    s.next()
    assert not s.overlapping and app


def headline(text):
    """Whether every significant word is capitalized. Units in brackets, such as (px), are left alone."""
    small = {"a", "an", "the", "and", "or", "but", "of", "in", "on", "for", "to", "at", "by", "as"}
    words = [w for w in text.replace("-", " ").split() if w not in ("(px)", "(%)")]
    words = [w.strip("()?:,") for w in words]
    return all(w[0].isupper() or w[0].isdigit() or w in small and 0 < i < len(words) - 1 for i, w in enumerate(words) if w)


def test_every_setting_has_headline_capitals():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert headline("Keep For (Seconds)") and headline("Show Trajectory for No DI") and headline("Window Down (px)")
    assert not headline("Frames ahead") and not headline("Frames Of stun")
    box = panel.make_panel(overlay.parse([]), lambda: None)
    texts = [w.text() for w in box.findChildren(QtWidgets.QAbstractButton)]
    texts += [w.title() for w in box.findChildren(QtWidgets.QGroupBox)]
    texts += [w.text() for w in box.findChildren(QtWidgets.QLabel) if w.objectName() != "combo_note"]
    for combo_box in box.findChildren(QtWidgets.QComboBox):
        texts += [combo_box.itemText(i) for i in range(combo_box.count()) if "#" not in combo_box.itemText(i)]
    texts = [t for t in texts if t and not t.endswith(".")]
    assert len(texts) > 90 and [t for t in texts if not headline(t)] == [] and app


def test_where_the_sections_live():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    box = panel.make_panel(overlay.parse(["--display", "bubble"]), lambda: None)
    box.show()
    head = lambda name: box.findChild(QtWidgets.QToolButton, f"{name}_head")
    assert head("opacities_group").text() == "Overlay Opacities" and head("opacities") is None
    assert head("opacities_group").isVisible() and head("data_group") is None
    assert box.findChild(QtWidgets.QCheckBox, "stun").text() == "Frames of Stun Remaining" and app


def weak_hit(monkeypatch, *options):
    """Luigi's weak up B: a hit that hardly moves them."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    game = fake(fighters=((1, melee.Character.LUIGI, -5.0), (2, melee.Character.FOX, 20.0)))
    launch = di.Launch(x=20.0, y=0.5, vx=0.0, vy=0.0, kbx=0.0, kby=0.03, stick_x=0.0, stick_y=0.0, hitlag=3.0, hitstun=1.0,
                       gravity=0.17, fall=2.6, friction=0.08, decay=0.051, di_degrees=18.0, min_stick=0.29, asdi=3.0, floor=60.0,
                       ecb=((0, 14.0), (0, 2.0), (3.5, 8.0), (-3.5, 8.0)))
    game.launch = lambda port, sliding=False: launch if port == 2 else None
    args = overlay.parse(["--delay", "0", "--rect", "0,0,640,480", "--di-lines", *options])
    source = overlay.Source(game, args)
    w = overlay.make_widget(source, args)
    w.resize(640, 480)
    w.frame = source.next()
    return app, source, w, launch


def test_a_hit_with_hardly_any_knockback(monkeypatch):
    _, source, w, launch = weak_hit(monkeypatch, "--di-range")
    assert di.area(launch) is None and not source.areas and source.lines
    w.grab()
    assert not w.failed


def test_an_error_while_drawing_ends_there(monkeypatch, tmp_path):
    """Qt would crash, or stop clearing the last picture, if a painter were left at work."""
    import waiting
    monkeypatch.setattr(waiting, "LOG", tmp_path / "error.log")
    _, source, w, _ = weak_hit(monkeypatch)
    lines, source.lines = source.lines, [("max", None, 1.0)]
    for _ in range(3):
        w.grab()
    assert w.failed and not any(p.isActive() for p in w.at_work) and "while drawing" in waiting.LOG.read_text()
    source.lines, w.failed = lines, False                   # and the next frame is drawn as usual
    w.grab()
    assert not w.failed and w.sheet


def in_teams(teams, on=1):
    """A match with these teams by port: 0 red, 1 blue, 2 green."""
    chars = melee.Character.FOX, melee.Character.MARTH, melee.Character.SHEIK, melee.Character.LUIGI
    game = fake(fighters=[(port, chars[port - 1], port * 30.0 - 75) for port in teams])
    read, spots = game.read, {game.fighter(port) + 0x61B: team for port, team in teams.items()}
    game.read = lambda a, n: bytes([on]) if a == memory.TEAMS else bytes([spots[a]]) if a in spots and n == 1 else read(a, n)
    return game


def test_teams_are_read():
    assert in_teams({1: 1, 2: 0, 4: 2}).teams((1, 2, 3, 4)) == {1: "blue", 2: "red", 4: "green"}
    assert in_teams({1: 1, 2: 0}, on=0).teams((1, 2)) == {}
    assert in_teams({1: 1, 2: 9}).teams((1, 2)) == {}               # not something that could be a team


def test_teammates_get_neighbouring_colours():
    assert common.hues({}) == {1: 1, 2: 2, 3: 3, 4: 4}
    assert common.hues({1: "blue", 2: "red", 3: "blue", 4: "red"}) == {
        1: ("blue", 0), 2: ("red", 0), 3: ("blue", 1), 4: ("red", 1)}
    assert common.hues({1: "green", 2: "green", 3: "red", 4: "green"})[4] == ("green", 2)
    assert set(common.EARLY) == set(common.HUES)


@pytest.mark.parametrize("contrast", ["normal", "high", "bands", "border"])
@pytest.mark.parametrize("region", ["all", "gray", "exclusion"])
def test_the_heatmap_is_in_team_colours(contrast, region):
    args = overlay.parse(["--delay", "0", "--contrast", contrast, "--region", region, "--no-grab-colour", "--window", "4"])
    game = in_teams({1: 1, 2: 0, 3: 1, 4: 0})
    source = overlay.Source(game, args)
    pictures = {port[0]: image for port, image, *_ in source.next()[1]}
    mean = {port: i[i[..., 3] > 0][:, :3].mean(0) for port, i in pictures.items()}
    for blue, red in ((1, 2), (3, 4)):
        assert mean[blue].argmax() == 2 and mean[red].argmax() == 0
    for one, other in ((1, 3), (2, 4)):                                              # and teammates differ
        assert np.linalg.norm(mean[one] - mean[other]) > 20
    game.teams = lambda ports: {}                                                    # a new match without teams
    port, image, *_ = source.next()[1][2]
    assert image[image[..., 3] > 0][:, :3].mean(0).argmin() == 2                     # port 3 is yellow again


def test_a_teammate_keeps_their_colour():
    game, now = in_teams({1: 1, 2: 0, 3: 1, 4: 0}), [500]
    teams, game.frames = game.teams, lambda: now[0]
    source = overlay.Source(game, overlay.parse(["--delay", "0", "--ports", "3"]))
    source.next()
    assert source.hues[3] == ("blue", 1)                                             # even with port 1 unticked
    game.teams = lambda ports: {p: t for p, t in teams(ports).items() if p != 1}     # port 1 is out of stocks
    now[0] = 600
    source.next()
    assert source.hues[3] == ("blue", 1)
    now[0] = 10                                                                      # the next match, without them
    source.next()
    assert source.hues[3] == ("blue", 0)


def test_team_colours_are_a_choice(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--delay", "0"])
    source = overlay.Source(in_teams({1: 1, 2: 0, 3: 1, 4: 0}), args)
    source.next()
    assert app and source.hues[3] == ("blue", 1)
    settings = panel.make_panel(args, lambda: None)
    box = settings.findChild(QtWidgets.QComboBox, "colours")
    box.setCurrentText("Port Colors")
    source.next()
    assert source.hues == common.hues({}) and "colours" in presets.current(args)
    box.setCurrentText("Team Colors")
    source.next()
    assert source.hues[3] == ("blue", 1)


PUFF = melee.Character.JIGGLYPUFF


def test_midair_jumps_get_weaker():
    """The rise on the first frame of each, as measured in replays."""
    planner = reach.Planner(player(PUFF, 29, False, y=30), stats.FALLBACK[PUFF], 5, reach.ALL, reach.Canvas(5, 1.0))
    assert [round(planner.midair_jump(left), 3) for left in (5, 4, 3, 2, 1)] == [1.586, 1.526, 1.406, 1.296, 1.186]
    tops = [np.flatnonzero((reach.compute(player(PUFF, 29, False, y=30, jumps_left=left), 7) <= 7).any(1)).max()
            for left in (0, 1, 2, 3, 4, 5)]
    assert tops == sorted(tops) and tops[1] > tops[0] and tops[5] > tops[1] + 2


def test_the_next_midair_jump_has_to_wait():
    def shape(frame, left=3, **more):
        p = memory.Fighter(character=PUFF, action=melee.Action(342), action_frame=frame, facing=True, on_ground=False,
                           position=melee.gamestate.Position(0.0, 30.0), jumps_left=left, speed_y_self=0.5)
        for name, value in more.items():
            setattr(p, name, value)
        return reach.compute(p, 7) <= 7
    assert (shape(5) == shape(5, left=0)).all()                      # none for now
    assert shape(27).sum() > shape(27, left=0).sum()                 # and then on the very next frame
    assert (shape(25, jump_wait=1) == shape(27)).all()               # the game's own word goes first
    assert (shape(25, jump_wait=20) == shape(25, left=0)).all()


def test_midair_jumps_are_read_from_the_game():
    game = fake(fighters=((1, melee.Character.KIRBY, 0.0), (2, melee.Character.FOX, 20.0)), action=341)
    fp, read, ready = game.fighter(1), game.read, [0]
    table = {0x80700100 + 0x14 + 4 * k: struct.pack(">f", v) for k, v in enumerate((2.0, 1.5, 1.0, 0.75, 0.5))}

    def patched(a, n):
        if a == fp + 0x2D0:
            return struct.pack(">I", 0x80700100)
        if a == 0x80700114 and n == 20:
            return b"".join(table.values())
        if a == fp + 0x2200:
            return struct.pack(">I", ready[0])
        if a == fp + 0x894:
            return struct.pack(">3f", 10.0, 0.0, 1.0)
        return read(a, n)
    game.read = patched
    assert game.stats_at(fp).air_jumps == (2.0, 1.5, 1.0, 0.75, 0.5) and game.stats_at(game.fighter(2)).air_jumps == ()
    assert game.player(1).jump_wait == 18 and game.player(2).jump_wait is None
    ready[0] = 1
    assert game.player(1).jump_wait == 1


def planner(char, window=12, edges=None, **more):
    out = reach.Planner(player(char, **more), stats.FALLBACK[char], window, reach.ALL, reach.Canvas(window, 1.0))
    out.edges = edges
    return out


def steps(path):
    return np.diff(path[:, 0]).round(2).tolist()


def test_a_jump_out_of_a_run_keeps_its_speed():
    """Frame by frame as in a replay: Fox running at 2.2, jumping with the stick forward."""
    p = planner(melee.Character.FOX, 7)
    p.jumps_from_ground(0.0, 0.0, 2.2, 0, 0.0, True)
    forward = max(p.paths, key=lambda path: path[-1, 0])
    assert forward[3, 0] == pytest.approx(2.04 + 1.88 + 1.72) and steps(forward)[3:] == [1.7, 1.68, 1.66, 1.64]
    assert [1.43, 1.41, 1.39, 1.37] in [steps(path)[3:] for path in p.paths]         # stick let go: 0.83 of it
    p = planner(melee.Character.FALCO, 7)
    p.jumps_from_ground(0.0, 0.0, 1.9, 0, 0.0, True)
    assert p.paths[0][5, 0] == pytest.approx(1.34 + 1.26 + 1.18 + 1.1 + 1.02)        # no faster than his run


def test_speed_in_the_air():
    fox = planner(melee.Character.FOX, 6)
    assert steps(fox.fly(0, 0, 1.7, 3.0, 0, 1, None)[0]) == [1.68, 1.66, 1.64, 1.62, 1.6, 1.58]
    assert steps(fox.fly(0, 0, 1.7, 3.0, 0, -1, None)[0])[:3] == [1.62, 1.54, 1.46]
    assert steps(fox.fly(0, 0, 0.8, 3.0, 0, 1, None)[0])[:3] == [0.83, 0.83, 0.83]
    assert steps(fox.fly(0, 0, -0.03, 3.0, 0, 0, None)[0])[:3] == [-0.01, 0.0, 0.0]
    jumped = fox.fly(0, 0, 1.7, 0.0, 0, -1, None, jump_at=2, jump_speed=fox.midair_jump(1))[0]
    assert steps(jumped)[1] == -0.88 and np.diff(jumped[:, 1])[1] == pytest.approx(4.186)      # starts afresh
    assert all(len(fox.fly(0, 0, 1.0, 1.0, t0, 1, None)[0]) == 7 for t0 in (0, 5, 6, 9))


def test_running_off_an_edge_before_the_jump():
    p = planner(melee.Character.FOX, 8, edges=(-50.0, 3.0))
    p.jumps_from_ground(0.0, 0.0, 2.2, 0, 0.0, True)
    assert max(path[-1, 1] for path in p.paths) < 40 and p.drops             # it falls, and no more than drifts
    assert max(steps(path)[-1] for path in p.paths) <= 0.9


def test_someone_dashing_reaches_further_ahead():
    def farthest(action, speed):
        grid = reach.compute(player(melee.Character.FOX, action, speed_ground_x_self=speed), 7, enabled=frozenset(("shorthop",))) <= 7
        return np.flatnonzero(grid.any(0)).max()
    assert farthest(21, 2.2) > farthest(14, 0.0) + 3


def ground(p, kind):
    """{frame: the places it can start from}"""
    out = {}
    for t, x, _, face, _ in p.ground.get(kind, {}).values():
        out.setdefault(t, set()).add((round(x, 2), face))
    return out


def test_a_new_dash_takes_a_frame_to_move():
    p = planner(melee.Character.FOX, 8)
    p.dash(0.0, 0.0, 0, 1)
    dash = {t: max(x for x, _ in spots) for t, spots in ground(p, "dash").items()}
    assert dash == {1: 0.0, 2: 2.02, 3: 4.16, 4: 6.36, 5: 8.56, 6: 10.76, 7: 12.96}        # as in replays
    assert min(ground(p, "dashattack")) == 4 and max(ground(p, "fsmash")) == 3
    p = planner(melee.Character.FOX, 8)
    p.dash(0.0, 0.0, 0, -1)
    assert min(ground(p, "dash")) == min(ground(p, "dashattack")) == 2                     # turned around: at once
    p = planner(melee.Character.FOX, 8, action=21)
    p.dash(0.0, 0.0, 0, 1, speed=2.2)
    assert ground(p, "dash")[0] == {(0.0, 1)} and ground(p, "dash")[1] == {(2.2, 1)}       # already on the way


def test_a_run_has_to_be_stopped():
    def planned(action, **more):
        p = planner(melee.Character.FOX, 7, action=action, **more)
        p.plan()
        return p
    run = planned(21, speed_ground_x_self=2.2)
    assert min(ground(run, "stand")) == 2 and {f for spots in ground(run, "stand").values() for _, f in spots} == {1}
    assert {f for spots in ground(run, "dash").values() for _, f in spots} == {1}          # no dashing back
    assert min(ground(run, "shield")) == 1                                                 # jump-cancelled
    dash = planned(20, speed_ground_x_self=1.9, action_frame=5)
    assert {f for _, f in ground(dash, "stand")[1]} == {-1} and any(f == -1 for s in ground(dash, "dash").values() for _, f in s)
    standing = planned(14)
    assert ground(standing, "stand")[0] == {(0.0, 1)} and (0.0, -1) in ground(standing, "fsmash")[0]
    held = reach.compute(player(melee.Character.FOX, 21, speed_ground_x_self=2.2), 6, enabled=frozenset()) <= 6
    assert held.any()                                                                      # dash attack, with every option off


def test_walking_builds_up_speed():
    p = planner(melee.Character.PEACH, 8)
    p.snap = 0.01
    p.walk(0)
    ahead = [max(x for x, _ in ground(p, "stand")[t]) for t in range(1, 6)]
    assert np.diff(ahead).round(2).tolist() == pytest.approx([0.4, 0.48, 0.54, 0.6], abs=0.02)     # as in replays


def test_a_wavedash_slides_first():
    def farthest(speed):
        p = planner(melee.Character.FOX, 15)
        p.wavedash(0.0, 0.0, 0, 1, speed=speed)
        stand = ground(p, "stand")
        assert min(stand) == 13
        return max(x for x, _ in stand[13])
    assert farthest(0.0) == pytest.approx(20.9, abs=0.3) and farthest(2.2) == pytest.approx(farthest(0.0) + 5.64, abs=0.1)


def test_ledge_jumps_take_as_long_as_the_characters_do():
    times = {c: planner(c).ledge_jump_time() for c in (melee.Character.SHEIK, melee.Character.MARIO, melee.Character.PEACH)}
    assert list(times.values()) == [14, 15, 10] and planner(melee.Character.SHEIK, percent=120).ledge_jump_time() == 19


def test_double_jumps_that_are_animations():
    """Peach dips first, and an attack ends the rise: heights and speeds from replays."""
    peach = melee.Character.PEACH
    p = planner(peach, 15)
    curve = reach.moves.JUMP_ANIMATION[peach]
    path, _ = p.fly(0, 0, 0, 1.0, 0, 0, None, jump_at=1, curve=curve)
    assert path[7, 1] == pytest.approx(-3.1, abs=0.1) and path[15, 1] == pytest.approx(3.3, abs=0.6)
    path, _ = p.fly(0, 0, 0, 1.0, 0, 0, None, jump_at=1, curve=curve, broken=12)
    assert np.diff(path[:, 1])[11:14].round(2).tolist() == [0.84, 0.76, 0.68]                # then only gravity
    path, _ = p.fly(0, 0, 0, 0.5, 0, 0, None, jump_at=-10, curve=curve)
    assert np.diff(path[:, 1])[:2].round(2).tolist() == [curve[11], curve[12]]               # eleven frames in


def test_peach_does_not_shoot_up():
    def top(char, **more):
        on = frozenset(("doublejump",))
        grid = reach.compute(player(char, 29, False, y=60, **more), 7, enabled=on) <= 7
        return np.flatnonzero(grid.any(1)).max() * reach.CELL
    peach = melee.Character.PEACH
    assert top(peach, jumps_left=1) <= top(peach, jumps_left=0) + 1
    assert top(melee.Character.FOX, jumps_left=1) > top(melee.Character.FOX, jumps_left=0) + 10


def test_during_a_double_jump_that_is_an_animation():
    peach = melee.Character.PEACH
    def shape(frames):
        p = memory.Fighter(character=peach, action=melee.Action(27), action_frame=frames, facing=True, on_ground=False,
                           position=melee.gamestate.Position(0.0, 60.0), jumps_left=0, speed_y_self=1.0)
        p.jump_frames = frames
        return np.flatnonzero((reach.compute(p, 15, enabled=frozenset()) <= 15).any(1)).max() * reach.CELL
    assert shape(12) > shape(1) + 3
    game = fake(fighters=((1, peach, 0.0), (2, melee.Character.FOX, 20.0)), action=27)
    assert game.player(1).jump_frames >= 1 and game.player(2).jump_frames is None


def test_an_aerial_in_progress_drifts_and_falls_fast():
    """The spot of a real hit: Fox in the middle of a neutral air, falling fast, drifting ahead."""
    p = player(melee.Character.FOX, 65, False, y=40, action_frame=8)
    still, both = (reach.compute(p, 7, enabled=frozenset(on)) <= 7 for on in ((), ("fastfall",)))
    assert (both | still == both).all()
    lowest = lambda g: np.flatnonzero(g.any(1)).min() * reach.CELL
    assert lowest(both) < lowest(still) - 8


def test_attacks_slide_with_the_speed_they_started_with():
    fox = melee.Character.FOX
    ahead = lambda **more: np.flatnonzero((reach.compute(player(fox, 63, action_frame=1, **more), 7) <= 7).any(0)).max() * reach.CELL
    assert ahead(speed_ground_x_self=1.5) == pytest.approx(ahead() + 8.26, abs=0.5)           # an up smash out of a dash
    smash = lambda speed: ahead(speed_ground_x_self=speed)
    assert smash(1.0) < smash(1.5)
    table = reach.glide(0.08, 1.6)
    assert table[reach.GLIDE_TOP + 4, 3] == pytest.approx(1.84 + 1.68 + 1.52) and table[reach.GLIDE_TOP, 9] == 0
    assert table[reach.GLIDE_TOP - 4, 3] == -table[reach.GLIDE_TOP + 4, 3]


def test_specials_and_float_aerials_in_progress_keep_moving():
    def ahead(char, action, frame, speed):
        g = reach.compute(player(char, action, False, y=60, action_frame=frame, speed_air_x_self=speed), 8, enabled=frozenset()) <= 8
        return np.flatnonzero(g.any(0)).max() * reach.CELL
    peach = melee.Character.PEACH
    assert ahead(peach, 345, 9, 1.0) > ahead(peach, 345, 9, 0.0) + 5
    x = reach.move_arrays(PUFF, 364)[1]
    assert x[10] == 0 and x[-1] > 15                                                          # Pound's push


def test_ledgedashes_take_as_long_as_the_quickest_real_ones():
    for char, y, frames in ((melee.Character.FOX, -14.4, 17), (melee.Character.FALCO, -16.5, 19),
                            (melee.Character.SHEIK, -19.88, 19), (melee.Character.LUIGI, -13.4, 21)):
        p = planner(char, 30, action=253, on_ground=False, y=y)
        p.ledgedash(0)
        stand = ground(p, "stand")
        assert min(stand) == frames and 12 < max(x for x, _ in stand[frames]) < 25, char


def test_ledge_jumps_start_where_the_climb_ends():
    p = planner(melee.Character.FOX, 10, action=253, on_ground=False, y=-14.4)
    p.ledge_jump(0)
    assert p.paths[0][1:5, 1].tolist() == pytest.approx([17.4, 21.17, 24.71, 28.02], abs=0.1)         # 17.0 to 27.6 in replays


def test_a_rush_does_not_carry_on():
    """Illusion goes 18.7 a frame, and a tenth of that the moment it is over. It used to be looked up past a table's end."""
    fox = melee.Character.FOX
    for action, frame, window in ((351, 3, 11), (348, 3, 11), (351, 1, 25), (29, 1, 11)):
        for y in (0.0, 5.0, 18.5):
            p = player(fox, action, False, y=y, action_frame=frame, speed_air_x_self=-18.7)
            reach.compute(p, window, split_grabs=True)
    p = planner(fox, 11, action=29, on_ground=False, y=40, speed_air_x_self=18.7)
    p.plan()
    assert max(path[-1, 0] for path in p.paths) < 25
    assert reach.Planner.after(2.2) == 2.2 and reach.Planner.after(-18.7) == pytest.approx(-1.87)
    out = reach.compute(player(fox, 14, speed_ground_x_self=30.0), 11)                 # whatever the speed
    assert out.shape


@pytest.mark.parametrize("background", [False, True])
def test_one_bad_frame_does_not_stop_the_overlay(monkeypatch, tmp_path, background):
    import waiting
    monkeypatch.setattr(waiting, "LOG", tmp_path / "error.log")
    good, broken = reach.compute, [True]

    def compute(*a, **k):
        if broken[0]:
            raise IndexError("a bad frame")
        return good(*a, **k)
    monkeypatch.setattr(reach, "compute", compute)
    game, count = fake(), [100]
    game.frames = lambda: count[0]
    source = overlay.Source(game, overlay.parse(["--delay", "0"]), background=background)

    def go_on():
        for _ in range(12):
            count[0] += 1
            out = source.next()
            if source.job:
                source.job[1].result()
        return out
    assert go_on() is None and "a bad frame" in waiting.LOG.read_text() and "heatmap" in waiting.LOG.read_text()
    broken[0] = False
    assert go_on() is not None                                                          # and it is back


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 1e30, -1e30])
def test_impossible_readings_draw_nothing(value):
    """The game's memory holds leftovers while a match loads. None of it may raise or be drawn."""
    clean = bytes(launched(4).read(0x80000000, 0x1800000))
    fp = memory.Melee(lambda a, n: clean[a - 0x80000000:a - 0x80000000 + n]).fighter(1)
    ram = bytearray(clean)
    game = memory.Melee(lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n]))
    assert game.player(1) and game.launch(1) and game.camera()
    for offset in (0xB0, 0xB4, 0x80, 0x84, 0xEC, 0x894, 0x195C, 0x1830, *memory.ATTRIBUTES.values()):
        ram[:] = clean
        struct.pack_into(">f", ram, fp + offset - 0x80000000, value)
        assert game.player(1) is None, hex(offset)
    for offset in (0x8C, 0x90):
        ram[:] = clean
        struct.pack_into(">f", ram, fp + offset - 0x80000000, value)
        assert game.launch(1) is None
    for offset in (0x14, 0x2C, 0x34, 0x44):
        ram[:] = clean
        struct.pack_into(">f", ram, memory.CAMERA + offset - 0x80000000, value)
        assert game.camera() is None


def test_nothing_is_drawn_unreasonably_far_away():
    cam = memory.Camera((0.0, 10.0, 1e-40), (0.0, 10.0, 0.0), 30.0, wide=False)
    assert np.abs(overlay.project(cam, [(30.0, 0.0, 0.0)], 1.2)).max() <= overlay.FAR
    ram = bytearray(fake().read(0x80000000, 0x1800000))
    struct.pack_into(">f", ram, memory.CAMERA + 0x34 - 0x80000000, 1e-40)     # level with the players
    assert memory.Melee(lambda a, n: bytes(ram[a - 0x80000000:a - 0x80000000 + n])).camera() is None


@pytest.mark.parametrize("width", [13, 24, 40])
def test_thick_outlines_look_the_same_the_quick_way(width):
    import cv2
    area = np.zeros((260, 300), np.uint8)
    cv2.circle(area, (110, 130), 70, 255, -1)
    cv2.circle(area, (200, 120), 60, 255, -1)
    for quick, slow in ((common.shrunk, cv2.erode), (common.grown, cv2.dilate)):
        exact = slow(area, common._round(width), borderType=cv2.BORDER_CONSTANT, borderValue=0)
        assert (quick(area, width) != exact).sum() < 0.02 * (exact != area).sum()
    assert not common.grown(np.zeros_like(area), width).any()


@pytest.mark.parametrize("port", [None, 1])
def test_reaction_colours_have_no_lines(port):
    grid = np.minimum(np.add.outer(np.arange(60), np.arange(60)) // 8 + 1, 40).astype(np.uint16)
    picture = common.heat_rgba(grid, 14, "bands", port, react=(4, 9)).reshape(-1, 4)
    assert len({tuple(c) for c in picture if c[3]}) == 3


def test_reaction_contrast_has_its_settings_at_hand():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--window", "11"])
    settings = panel.make_panel(args, lambda: None)
    find = lambda name: settings.findChild(QtWidgets.QWidget, name)
    shown = lambda name: not find(name).isHidden()
    assert not shown("heat_react") and not shown("too_short")
    find("contrast").setCurrentIndex(find("contrast").findData("bands"))
    assert shown("heat_react") and shown("too_short") and "above 20" in find("too_short").text()
    find("window").setValue(25)
    assert not shown("too_short")
    find("heat_react").setValue(26)
    assert args.react == 26 and find("react").value() == 26 and shown("too_short")
    find("display").setCurrentIndex(find("display").findData("both"))
    find("bubble").setCurrentIndex(find("bubble").findData("time"))
    assert not shown("heat_react") and shown("react")           # one place at a time
    settings.close()


@pytest.mark.parametrize("contrast", ["normal", "high", "bands", "border"])
@pytest.mark.parametrize("cell", ["1", "3"])
def test_the_shared_part_is_gray_and_drawn_once(contrast, cell):
    look = "--show", "fill", "--outline-cell", cell, "--contrast", "normal"
    gray = lambda image: (image[..., 3] > 0) & (image[..., :3] == common.SHARED).all(-1)
    s, (_, layers) = overlapping(30, "--region", "gray", *look)
    _, (_, whole) = overlapping(30, "--region", "all", *look)
    _, (_, both) = overlapping(30, "--region", "overlap", *look)
    drawn = lambda layer: np.count_nonzero(layer[1][..., 3])
    size = drawn(both[0])
    assert s.overlapping is None
    assert abs(gray(layers[0][1]).sum() - size) < .05 * size and not gray(layers[1][1]).any()
    assert drawn(layers[0]) == drawn(whole[0]) and abs(drawn(whole[1]) - drawn(layers[1]) - size) < .05 * size
    _, (_, far) = overlapping(200, "--region", "gray", "--contrast", contrast)
    _, (_, plain) = overlapping(200, "--region", "all", "--contrast", contrast)
    assert all(np.array_equal(a[1], b[1]) for a, b in zip(far, plain))           # nothing shared: as always


def test_a_spot_that_three_share_is_gray_once():
    area = np.full((10, 20), 255, np.uint8)
    picture = np.full((10, 20, 4), 90, np.uint8)
    layers = [(port, picture, 5, 5, area, area * 0) for port in (1, 1, 2, 3)]    # port 1: Ice Climbers
    out = common.in_gray(layers, 110)
    assert (out[0][..., :3] == common.SHARED).all() and not any(image.any() for image in out[1:])
    assert (picture == 90).all()                                                 # the next frame needs them as they were


def test_the_gray_is_where_they_are_now():
    """The shapes are worked out a little ahead of being drawn. Where they meet has to be as they are drawn."""
    s, (_, before) = overlapping(30, "--region", "gray", "--show", "fill", "--no-grab-colour", "--outline-cell", "1")
    fresh, (_, now) = overlapping(12, "--region", "gray", "--show", "fill", "--no-grab-colour", "--outline-cell", "1")
    old = s.drawn                                                                # still those of 30 apart
    moved = {port: p for port, _, p, _ in now}
    late = s.meet([(port, image, moved[port], place) for port, image, _, place in old])
    assert all(np.array_equal(a[1], b[1]) for a, b in zip(late, now))
    assert not np.array_equal(before[0][1], now[0][1])


def test_the_gray_of_a_teams_match_stands_out():
    """Against the fill of every colour, on a dark, a medium and a bright stage."""
    on = lambda rgba, stage: (np.float32(rgba[:3]) * rgba[3] + np.float32(stage) * (255 - rgba[3])) / 255
    alpha = overlay.parse([]).alpha
    gray = *common.SHARED, min(255, round(alpha * common.SHARED_ALPHA))
    for hue in common.HUES:
        for fill in common.colour_table(7, "normal", hue, alpha)[1:8]:
            for stage, least in (((22, 20, 34), 12), ((90, 84, 110), 40), ((150, 190, 215), 60)):
                assert np.abs(on(gray, stage) - on(fill, stage)).max() > least, (hue, stage)


def test_di_stun_and_combos_is_divided():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    w = panel.make_panel(args, lambda: None)
    w.show()
    find = lambda name: w.findChild(QtWidgets.QWidget, name)
    shown = lambda: {n for n in ("di_none", "combo_note", "combo_kos", "list_port1", "trail_keep", "trail_range", "trail_alone")
                     if find(n).isVisible()}
    find("di_group_head").setChecked(True)
    find("trail").setChecked(True)
    app.processEvents()
    order = ["di_port1", "di_range", "di_lines", "di_none", "di_step", "stun", "combo", "combo_list", "neutral_kos", "trail"]
    assert sorted(order, key=lambda n: find(n).mapTo(w, find(n).rect().topLeft()).y()) == order
    find("trail").setChecked(False)
    assert [d.text() for d in w.findChildren(QtWidgets.QLabel, "divider")] == ["DI", "Stun", "True Combos"]
    app.processEvents()
    wide = w.width()
    for name, more in (("di_lines", {"di_none"}), ("di_range", set()), ("combo", {"combo_note"}),
                       ("combo_list", {"combo_note", "combo_kos", "list_port1"}), ("neutral_kos", {"combo_note", "list_port1"}),
                       ("trail", {"di_none", "trail_keep", "trail_range", "trail_alone"})):   # what each one needs
        assert not shown()
        find(name).setChecked(True)
        app.processEvents()
        assert getattr(args, name) and shown() == more and w.width() == wide
        find(name).setChecked(False)
    w.close()


def test_scrolling_over_a_setting_scrolls_the_settings():
    from PySide6 import QtCore, QtTest, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    w = panel.make_panel(args, lambda: None)
    w.show()
    w.resize(w.width(), 300)
    app.processEvents()
    bar, before = w.findChild(QtWidgets.QScrollArea).verticalScrollBar(), dict(vars(args))
    def scroll(box):
        spot = w.mapFromGlobal(box.mapToGlobal(QtCore.QPointF(box.rect().center())))
        QtTest.QTest.wheelEvent(w.windowHandle(), spot, QtCore.QPoint(0, -120))      # to the window, as the system does
        app.processEvents()
    for box in (*w.findChildren(panel.Dropdown), *w.findChildren(panel.Number)):
        if not box.isVisible():
            continue
        bar.setValue(0)
        if box.objectName() != "preset":
            w.findChild(QtWidgets.QScrollArea).ensureWidgetVisible(box)
        app.processEvents()
        box.setFocus()
        value = lambda: box.value() if isinstance(box, panel.Number) else box.currentIndex()
        now, was = value(), bar.value()
        scroll(box)
        assert value() == now, box.objectName()
        assert bar.value() > was or was == bar.maximum() or box.objectName() == "preset"                 # that one is above what scrolls
    assert vars(args) == before
    w.findChild(QtWidgets.QComboBox, "region").setCurrentIndex(1)                # choosing still works
    assert args.region == "gray"
    w.close()


def test_every_dropdown_and_number_ignores_the_wheel():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = panel.make_panel(overlay.parse([]), lambda: None)
    boxes = w.findChildren(QtWidgets.QComboBox) + w.findChildren(QtWidgets.QAbstractSpinBox)
    assert len(boxes) > 15 and all(isinstance(box, panel.Still) for box in boxes) and app


@pytest.mark.parametrize("hitlag", [5.0, 0.0])
def test_the_full_di_range_works_without_the_lines(hitlag):
    both = overlay.Source(launched(hitlag), overlay.parse(["--di-lines", "--di-range", "--delay", "0"]))
    alone = overlay.Source(launched(hitlag), overlay.parse(["--di-range", "--delay", "0"]))
    both.next(), alone.next()
    shape = lambda source: [(area.safe, area.ko, still, up) for area, still, up in source.areas]
    assert str(shape(alone)) == str(shape(both)) and bool(alone.areas) == (hitlag > 0)
    assert both.lines or hitlag == 0
    assert not alone.lines and not alone.marks and not alone.plains
    alone.args.di_ports = []                                       # its ports are those of the lines
    alone.next()
    assert not alone.areas
    alone.args.di_range = False
    alone.next()
    assert not alone.areas
