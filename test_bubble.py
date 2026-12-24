"""Tests for the reaction range, with fake game memory."""
import json

import melee
import numpy as np
import pytest

import answers
import bubble
import memory
import overlay
import reach
from test_overlay import fake, player

FOX, FALCO = melee.Character.FOX, melee.Character.FALCO


def threat(p, frames):
    return bubble.radii(reach.compute(p, frames, cell=bubble.CELL), frames)


def source(gap, *options, mode=0x02, action=14, first=1):
    args = overlay.parse(["--delay", "0", "--display", "bubble", "--bubble", "time",
                          "--react-first", "15",
                          "--react", "20", *options])
    s = overlay.Source(fake(mode, ((first, FOX, 0.0), (3 - first, FALCO, gap)), action), args)
    s.next()
    return s


@pytest.mark.parametrize("facing", [True, False])
@pytest.mark.parametrize("gap", [-70, -45, -25, 25, 45, 70])
def test_it_agrees_with_what_the_opponent_can_reach(gap, facing):
    """The turned-round shape must give the same answer as asking the heatmap directly."""
    them, me = player(FALCO, x=gap, facing=facing), player(FOX, x=0.0)
    r = threat(them, 20)
    here = bubble.contains(bubble.around_me(r, me), (gap, bubble.CHEST))
    theirs = np.array((gap, bubble.CHEST)) + bubble.RAYS * r[:, None]
    assert here == bubble.contains(theirs, (0.0, bubble.CHEST))


def test_three_states_by_distance():
    seen = [source(gap).one.bubble[2] for gap in range(8, 100, 4)]
    assert seen[0] == 0 and seen[-1] == 2 and 1 in seen
    assert seen == sorted(seen)                                   # red, then amber, then clear


def test_slower_reactions_make_it_bigger():
    span = lambda *o: np.ptp(source(90, *o).one.bubble[1][:, 0])
    assert span("--react", "14") < span("--react", "20") < span("--react", "28")


def test_it_is_about_me_and_not_my_character():
    s = source(30, "--me", "1")
    middle = s.one.bubble[1][:, 0].min() < 0 < s.one.bubble[1][:, 0].max()
    assert middle and set(s.one.threats) == {(2, 0)}                 # only the opponent's options matter
    assert set(source(30, "--me", "2").one.threats) == {(1, 0)}


def test_it_closes_while_they_are_stuck():
    assert threat(player(FALCO, 64), 15).max() < threat(player(FALCO), 15).max()
    assert not bubble.radii(np.full((50, 50), reach.NEVER), 10).any()


def test_nothing_online_or_alone():
    s = source(20, mode=0x08)
    assert s.next() is None and s.one.bubble is None
    assert source(20, "--display", "heatmap").one.bubble is None


def test_easing_does_not_depend_on_refresh_rate():
    old, new = np.zeros(72), np.full(72, 40.0)
    two = bubble.blend(bubble.blend(old, new, 1 / 60), new, 1 / 60)
    assert np.allclose(bubble.blend(old, new, 2 / 60), two) and 0 < two[0] < 40


def test_loading(tmp_path):
    f = tmp_path / "ranges.json"
    times = lambda: bubble.reactions(bubble.players([f])["me"])
    assert times() == (15, 20)
    for text in ("{broken", '{"react": null, "react_first": null}', "[]"):
        f.write_text(text)
        assert times() == (15, 20) and bubble.habits_in(bubble.players([f])["me"]) == {}
    f.write_text(json.dumps({"react": 18.4, "react_first": 13.6}))
    assert times() == (14, 18)
    f.write_text(json.dumps({"react": 22.0, "react_first": None}))
    assert times() == (17, 22)


def test_other_players(tmp_path, monkeypatch):
    mine = tmp_path / "ranges.json"
    mine.write_text(json.dumps({"react": 20, "react_first": 15, "habits": {"1": HABITS}}))
    (tmp_path / "players").mkdir()
    theirs = {"code": "ABCD#123", "react": 24, "react_first": 18, "habits": {"22": {**HABITS, "commit": 30.0}}}
    (tmp_path / "players" / "ABCD-123.json").write_text(json.dumps(theirs))
    monkeypatch.setattr(bubble.players, "__defaults__", ((mine,),))
    assert list(bubble.players()) == ["me", "ABCD#123"]
    args = overlay.parse(["--player", "ABCD#123"])
    assert (args.react_first, args.react) == (18, 24)
    s = overlay.Source(fake(0x02, ((1, FOX, 0.0), (2, FALCO, 28.0)), 178), overlay.parse(
        ["--display", "bubble", "--delay", "0", "--player", "ABCD#123", "--me", "2"]))
    s.one.were = {(1, 0): 14}
    s.next()
    assert s.one.bubble[2] == 0 and np.ptp(s.one.bubble[0][:, 0]) == pytest.approx(60)
    assert s.one.notes[1] == "FOX shields: they usually attack more"
    s.args.player, s.args.me = "me", 1                          # changed while running
    s.next()
    assert np.ptp(s.one.bubble[0][:, 0]) == pytest.approx(48)
    with pytest.raises(SystemExit):
        overlay.parse(["--player", "NOBODY#1"])

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    box = panel.make_panel(args, lambda: None)
    box.findChild(QtWidgets.QComboBox, "player").setCurrentIndex(1)
    assert (args.player, args.react, args.react_first) == ("ABCD#123", 24, 18) and app


def test_background_mode():
    s = source(20)
    s = overlay.Source(s.game, s.args, background=True)
    try:
        for _ in range(300):
            s.next()
            if s.one.bubble:
                break
            overlay.time.sleep(.01)
        assert s.one.bubble
    finally:
        s.close()


@pytest.mark.parametrize("name, value", [("react", 25), ("react_first", 12), ("me", 2)])
def test_panel_changes_settings(name, value, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse([])
    box = panel.make_panel(args, lambda: None)
    box.findChild(QtWidgets.QSpinBox, name).setValue(value)
    box.findChild(QtWidgets.QComboBox, "display").setCurrentIndex(2)
    assert getattr(args, name) == value and args.display == "bubble" and app


def test_it_is_drawn(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    s = source(15)
    w = overlay.make_widget(s, s.args)
    w.resize(730, 600)
    w.frame = s.next()
    img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    at = overlay.project(w.frame[0], [(6, 9, 0)], s.args.picture_aspect)[0] * (730, 600)
    c = img.pixelColor(*map(int, at))
    assert c.alpha() > 40 and c.red() > c.green() and app


HABITS = {"step": 5, "commit": 24.0, "mixed": 37.0,
          "bands": [[["attack", .7], ["shield", .1]]] * 5 + [[["dash in", .5], ["jump", .2]]] * 10,
          "responses": [["shield", 0, 90, 133, ["attack more"]], ["jump", 0, 90, 254, []],
                        ["attack", 0, 90, 699, ["attack less"]], ["attack", 0, 20, 170, ["shield more"]]]}


def habit_source(gap, *options):
    s = source(gap, "--bubble", "habits", *options)
    s.one.habits = {FOX.value: HABITS}
    s.next()
    return s


def test_rings_sit_at_my_distances():
    assert [habit_source(gap).one.bubble[2] for gap in (10, 23, 25, 36, 38, 80)] == [0, 0, 1, 1, 2, 2]
    inner, outer, _ = habit_source(50).one.bubble
    assert inner[:, 0].max() == pytest.approx(24) and outer[:, 0].min() == pytest.approx(-37)
    assert habit_source(12).one.notes == ["12 units, usually: attack 70%, shield 10%"]
    assert "too few" in habit_source(100).one.notes[0]


def test_response_is_shown_when_they_act():
    s = habit_source(12)
    for action, text in ((178, "FALCO shields: you usually attack more"),
                         (24, "FALCO jumps: no clear response"),
                         (65, "FALCO attacks: you usually shield more"),     # the closest match wins
                         (212, "FALCO grabs: too few examples")):
        s.game = fake(0x02, ((1, FOX, 0.0), (2, FALCO, 12)), action)
        s.next()
        assert s.one.notes[1] == text
    s.next()                                                     # holding it is not a new option
    s.one.said = s.one.said[0] - 2, s.one.said[1]
    s.next()
    assert len(s.one.notes) == 1


@pytest.mark.parametrize("kind", ["habits", "time"])
@pytest.mark.parametrize("ports", [["1"], ["2"], ["3"]])
def test_port_ticks_do_not_affect_the_bubble(kind, ports):
    every, some = (source(20, "--bubble", kind, "--me", "2", *o) for o in ((), ("--ports", *ports)))
    for s in (every, some):
        s.one.habits = {FALCO.value: HABITS}
        s.next()
        s.next()
    assert some.one.kind == kind and some.one.bubble[2] == every.one.bubble[2]
    assert np.allclose(some.one.bubble[1], every.one.bubble[1], atol=3)


def test_port_ticks_still_choose_the_heatmaps():
    s = source(20, "--display", "both", "--ports", "2")
    assert [bool(image.size) for _, image, *_ in s.next()[1]] == [False, True]


def test_rings_stay_without_an_opponent(monkeypatch):
    s = habit_source(12)
    s.game = fake(0x02, ((1, FOX, 0.0),))
    frame = s.next()
    assert s.one.bubble[2] is None and np.ptp(s.one.bubble[0][:, 0]) == pytest.approx(48) and s.one.notes == []
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = overlay.make_widget(s, s.args)
    w.resize(730, 600)
    w.frame = frame
    img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    at = overlay.project(frame[0], [(0, 12, 0)], s.args.picture_aspect)[0] * (730, 600)
    assert img.pixelColor(*map(int, at)).alpha() > 20 and app


@pytest.mark.parametrize("kind", ["habits", "time"])
def test_two_bubbles_match_each_on_its_own(kind):
    def run(*o):
        s = source(20, "--bubble", kind, *o)
        for b in (s.one, s.two):
            b.habits = {FOX.value: HABITS, FALCO.value: {**HABITS, "commit": 30.0}}
        for _ in range(3):
            s.next()
        return s
    both, alone = run("--second", "2"), run("--me", "2")
    assert run().two.bubble is None and run("--second", "1").two.bubble is None      # off, or same port
    assert both.one.kind == both.two.kind == kind
    assert both.two.bubble[2] == alone.one.bubble[2]
    if kind == "habits":
        widths = [np.ptp(b.bubble[0][:, 0]) for b in (both.one, both.two)]
        assert widths == [pytest.approx(48), pytest.approx(60)]
    else:                                        # each is shaped by the other player
        assert set(both.one.threats) == {(2, 0)} and set(both.two.threats) == {(1, 0)}


def test_two_are_drawn_in_port_colours(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    s = source(60, "--bubble", "habits", "--second", "2")
    s.one.habits = s.two.habits = {FOX.value: HABITS, FALCO.value: HABITS}
    w = overlay.make_widget(s, s.args)
    w.resize(730, 600)
    w.frame = s.next()
    img = QtGui.QImage(730, 600, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    w.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag(0))
    at = overlay.project(w.frame[0], [(-6, 9, 0)], s.args.picture_aspect) * (730, 600)
    c = img.pixelColor(*map(int, at[0]))
    assert c.red() > c.blue() and app


def test_dash_direction():
    toward = player(FALCO, 20, x=30.0, facing=False)
    assert bubble.option(toward, 14, player(FOX)) == "dash in"
    assert bubble.option(player(FALCO, 20, x=30.0), 14, player(FOX)) == "dash away"
    assert bubble.option(toward, 20, player(FOX)) is None


def test_other_characters_keep_the_same_kind_of_bubble():
    """My port on a character without saved habits must not switch to the changing shape."""
    s = habit_source(30, "--me", "2")                            # port 2 is Falco, only Fox is saved
    assert s.one.kind == "habits" and "using FOX habits" in s.one.notes[-1]
    width = np.ptp(s.one.bubble[0][:, 0])
    s.game = fake(0x02, ((1, FOX, 0.0), (2, FALCO, 60)), 65)
    s.next()
    assert np.ptp(s.one.bubble[0][:, 0]) == pytest.approx(width) == pytest.approx(48)
    more = {**HABITS, "responses": [["shield", 0, 90, 900, []]]}
    assert bubble.habits_for({1: HABITS, 15: more}, 22)[1] == 1
    assert bubble.habits_for({1: HABITS, 15: more}, 15) == (more, None)


def test_without_any_habits_it_shows_reaction_time():
    s = source(20, "--bubble", "habits")
    s.one.habits = {}
    s.next()
    s.next()
    assert s.one.kind == "time" and s.one.bubble and "No spacing habits" in s.one.notes[0]



def test_label_without_an_outer_ring():
    assert bubble.label("habits", 2) == "movement range"
    assert bubble.label("habits", 2, False) == "outside commit range"
    assert bubble.label("time", 2, False) == "time to react" and bubble.label("habits", 0, False) == "commit range"


def test_panel_shows_only_what_matters(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    args = overlay.parse(["--display", "bubble"])
    box = panel.make_panel(args, lambda: None)
    box.show()
    seen = lambda name: box.findChild(QtWidgets.QWidget, name).isVisible()
    pick = lambda name, k: box.findChild(QtWidgets.QComboBox, name).setCurrentIndex(k)
    assert seen("bubble_group") and not any(map(seen, ("heatmap_group", "counted_group", "react", "player2")))
    pick("bubble", 1)                                            # reaction or read
    assert seen("times1") and not seen("react") and not seen("counted_group")
    pick("bubble", 3)                                            # reaction time
    box.findChild(QtWidgets.QSpinBox, "second").setValue(2)
    assert all(map(seen, ("counted_group", "times1", "other_times", "player2", "times2"))) and not seen("react")
    pick("display", 0)                                           # heatmap
    assert seen("heatmap_group") and seen("counted_group") and not seen("bubble_group")
    pick("display", 1)                                           # overlap
    assert seen("heatmap_group") and seen("counted_group") and not seen("bubble_group")
    pick("display", 3)
    assert seen("heatmap_group") and seen("bubble_group") and app


def test_move_names():
    assert bubble.move_name(FALCO, "downb") == "shine" and bubble.move_name(melee.Character.JIGGLYPUFF, "downb") == "Rest"
    assert bubble.move_name(FOX, "nair") == "neutral air"


def story(steps, gap=16.0, start=100, facing=False):
    """Play (frames, my action, their action) steps, then let everything finish; what the tracker recorded."""
    a, now, was = answers.Answers(), start, [None, None]
    frame = [0, 0]
    for length, *acts in [*steps, (30, None, None)]:
        for _ in range(length):
            now += 1
            for i, act in enumerate(acts):
                act = was[i] if act is None else act
                frame[i] = frame[i] + 1 if act == was[i] else 1
                was[i] = act
            me, foe = (player(c, act, x=x, action_frame=f, ground=not 65 <= act <= 69, facing=face)
                       for c, act, x, f, face in ((FOX, was[0], 0.0, frame[0], True), (FALCO, was[1], gap, frame[1], facing)))
            a.update(now / 60, now, me, {(2, 0): foe})
    return a


def test_answers_are_timed():
    stand, tilt, squat, nair = 14, 57, 24, 65
    read = story([(20, stand, stand), (4, stand, tilt), (10, tilt, tilt)])
    assert list(read.recent) == [4] and (read.last[2].move, read.last[2].did) == ("dtilt", "attack")
    assert read.shown(read.last[0] + 1) and not read.shown(9999)
    assert list(story([(20, stand, stand), (18, stand, tilt), (10, tilt, tilt)]).recent) == [18]
    # an aerial counts from the jump, because that is when it was decided
    assert list(story([(20, stand, stand), (16, stand, tilt), (3, squat, tilt), (5, nair, tilt)]).recent) == [16]
    assert read.early(15) == (1, 1) and read.early(3) == (0, 1)


def test_every_kind_of_answer_counts():
    for act, did in ((179, "shield"), (24, "jump"), (212, "grab"), (235, "dodge")):
        a = story([(20, 14, 14), (6, 14, 57), (3, act, 57)])
        assert list(a.recent) == [6] and a.last[2].did == did
    into = story([(20, 14, 14), (6, 14, 57), (3, 24, 57), (3, 65, 57)])
    assert list(into.recent) == [6] and into.last[2].did == "attack"      # one answer, not a jump and an attack
    # they attack while I am already in the air: the aerial counts from its own start
    assert list(story([(20, 14, 14), (3, 24, 14), (4, 25, 14), (5, 25, 57), (5, 65, 57)]).recent) == [5]


def test_only_attacks_that_threaten_count():
    steps = [(20, 14, 14), (4, 14, 57), (9, 57, 57)]
    hit, near, far, away = (story(steps, **kw) for kw in ({"gap": 14}, {"gap": 28}, {"gap": 45}, {"gap": 28, "facing": True}))
    assert hit.last[2].verdict() is True and list(hit.recent) == [4]
    assert near.last[2].verdict() is False and 0 < near.last[2].gap <= 10
    assert not far.recent and not away.recent                                 # out of reach, and facing the other way


def test_an_attack_i_stopped_still_threatened():
    """Hit out of it before the hitbox came out: the rest of the move counts from there."""
    a = story([(20, 14, 14), (2, 14, 57), (2, 57, 57), (20, 57, 76)], gap=14)
    assert list(a.recent) == [2] and a.last[2].verdict() is True
    assert not story([(20, 14, 14), (2, 14, 57), (2, 57, 57), (20, 57, 14)], gap=14).recent       # gone, nothing came of it


def test_the_label_waits_for_the_hitbox():
    a = answers.Answers()
    said = []
    for f in range(1, 40):
        me = player(FOX, 179 if f >= 14 else 14, action_frame=max(f - 13, 1))
        foe = player(FALCO, 57 if f >= 11 else 14, x=14.0, action_frame=max(f - 10, 1), facing=False)
        said.append(a.update(f / 60, 200 + f, me, {(2, 0): foe}))
    first = answers.reach.move_arrays(FALCO, 57)
    out = int(first[0][first[6].any(1)][0])                                    # the frame their hitbox comes out
    assert said.count(True) == 1 and said.index(True) + 1 == 10 + out and list(a.recent) == [3]


def test_what_is_not_an_answer():
    stand, tilt, hurt, dash, laser = 14, 57, 76, 20, 341
    calm = (20, stand, stand)
    assert story([calm, (4, stand, tilt), (9, tilt, tilt)]).recent
    assert not story([calm, (4, stand, tilt), (3, hurt, tilt), (9, tilt, tilt)]).recent         # I was hit first
    assert not story([calm, (3, tilt, stand), (9, tilt, tilt), (5, stand, tilt)]).recent         # I was already attacking
    assert not story([calm, (20, stand, tilt), (40, dash, stand), (9, tilt, stand)]).recent      # only moved about, then far too late
    assert not story([calm, (4, stand, laser), (9, tilt, laser)]).recent                        # a projectile


def test_landing_from_an_aerial_is_not_a_second_attack():
    a = story([(20, 14, 14), (12, 14, 65), (6, 14, 70), (10, 57, 70)], gap=8)
    assert list(a.recent) == [18]                      # from the neutral air itself


def test_moving_around_a_replay_does_not_make_an_answer():
    a = answers.Answers()
    for f in range(1, 12):
        a.update(f / 60, f, player(FOX), {(2, 0): player(FALCO, 57 if f > 2 else 14, x=14.0, action_frame=max(f - 2, 1), facing=False)})
    a.update(5, 5000, player(FOX, 57), {(2, 0): player(FALCO, 57, x=14.0, action_frame=12, facing=False)})
    assert not a.recent and not a.attacks


def test_missed_readings_do_not_change_the_count():
    """The attack is first seen on its third frame, and mine on its second. Hitboxes between readings still count."""
    a, foe = answers.Answers(), lambda act, f: {(2, 0): player(FALCO, act, x=14.0, action_frame=f, facing=False)}
    a.update(1, 100, player(FOX), foe(14, 1))
    a.update(1, 103, player(FOX), foe(57, 3))                                   # began on 101
    a.update(1, 112, player(FOX, 57, action_frame=2), foe(57, 12))
    assert list(a.recent) == [10]


def test_answers_on_screen(monkeypatch):
    s = source(20, "--bubble", "answers")
    s.next()
    assert s.one.kind == "answers" and s.one.bubble is None and "Waiting" in s.one.notes[0]
    s.one.usual = {"n": 498, "early": .64}                           # saved by 1.11, which counted less
    s.next()
    assert not any("usual" in n for n in s.one.notes)
    s.one.usual = {"n": 3300, "early": .59, "threats": .54}
    tick = iter(range(100, 200))
    monkeypatch.setattr(memory.Melee, "frames", lambda self: next(tick))
    for mine, theirs, frame in [(14, 14, 1)] * 3 + [(14, 57, f) for f in range(1, 6)] + [(57, 57, f) for f in range(6, 15)]:
        me, foe = player(FOX, mine, action_frame=max(frame - 5, 1)), player(FALCO, theirs, x=14.0, action_frame=frame, facing=False)
        monkeypatch.setattr(s.game, "player", lambda port, follower=False, me=me, foe=foe: None if follower else
                            {1: me, 2: foe}.get(port), raising=False)
        s.next()
    assert s.one.flash == (5, False, "attack", True) and s.one.me is me
    assert s.one.notes == ["Attacked 5f after their down tilt: too soon to be a reaction. It would have hit",
                           "Last 1: 1 too soon to be a reaction, 0 could be",
                           "Your usual: 59% too soon to be a reaction"]


def test_foxs_laser_is_nothing_to_react_to():
    """It does not stun. It used to push the outer ring from about 58 to 71 units."""
    s = overlay.Source(fake(0x02, ((1, FALCO, 0.0), (2, FOX, 60.0))), overlay.parse(
        ["--delay", "0", "--display", "bubble", "--bubble", "time", "--react-first", "15", "--react", "20"]))
    s.next()
    along = [0, len(bubble.RAYS) // 2]                                # along the ground, both ways
    assert s.one.threats[2, 0][1][along].max() < 62 < 68 < threat(player(FOX), 20)[along].max()


def test_the_panel_says_whose_reaction_times_these_are(monkeypatch):
    from PySide6 import QtWidgets
    import panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(bubble, "players", lambda *a: {"me": {"react": 18.4, "react_first": 13.6, "games": 140}, "ABCD#123": {}})
    args = overlay.parse(["--display", "bubble", "--bubble", "time"])
    box = panel.make_panel(args, lambda: None)
    box.show()
    find = lambda kind, name: box.findChild(kind, name)
    said, tick, react = find(QtWidgets.QLabel, "times1"), find(QtWidgets.QCheckBox, "other_times"), find(QtWidgets.QSpinBox, "react")
    assert said.text() == "14f quickest, 18f typical\nMeasured from 140 games." and not tick.isChecked()
    assert not react.isVisible()
    tick.setChecked(True)
    react.setValue(30)
    assert react.isVisible() and args.react == 30
    tick.setChecked(False)
    assert not react.isVisible() and (args.react_first, args.react) == (14, 18)       # back to what was measured
    find(QtWidgets.QComboBox, "player").setCurrentIndex(1)
    assert "Estimates" in said.text() and (args.react_first, args.react) == (15, 20) and app
