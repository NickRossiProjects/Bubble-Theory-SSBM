"""Whether follow-ups kill, and reading how strong moves are from the game."""
import struct

import numpy as np
import pytest

import kill
import memory
import moves
import overlay
from melee import Character
from test_overlay import fake, player

FOX, FALCO = Character.FOX, Character.FALCO

RULES = kill.Rules(.01, 2.0, 10, .03, 2500.0, .1, .05, 10.0, 1.4, 18.0, np.radians(44), 44.0, 32.0, 32.1, .4, 32.0, 0.0, .8, 260, 280)
VICTIM = kill.Victim(100.0, 75.0, .23, 2.8, .02, 85.57, 2.0, (-246, 246, 188, -140), 2.4, .051, 18.0, 0.0, 0.0, 99)
UPSMASH = kill.Strike(63, 7, 10, 0, 18, 80, 112, 0, 30, 3.0, 12)



@pytest.fixture(scope="module", autouse=True)
def app():
    from PySide6 import QtWidgets
    yield QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def words(*hits, end=0):
    """A script with one hitbox after the other: (first frame, last, damage, angle, growth, fixed, base, size)."""
    out = []
    for first, last, damage, angle, growth, fixed, base, size in hits:
        out += [2 << 26 | first, 11 << 26 | damage, int(size * 256) << 16, 0, angle << 23 | growth << 14 | fixed << 5, base << 23,
                2 << 26 | last + 1, 16 << 26]
    return out + [end]


def reading(script, at=0x80001000):
    kept = {at + 4 * i: w for i, w in enumerate(script)}
    return lambda a: kept[a]


def test_knockback_by_hand():
    # 100% and 18 more: 118 / 10 + 118 * 18 / 20 = 118, times 200 / (75 + 100) * 1.4, and 18: 206.8. Times 1.12, and 30.
    assert kill.knockback(UPSMASH, 100.9, 75, RULES) == pytest.approx(206.8 * 1.12 + 30)
    assert kill.knockback(UPSMASH, 100, 75, RULES, .91) < kill.knockback(UPSMASH, 100, 75, RULES)
    fixed = UPSMASH._replace(fixed=90, growth=100, base=0)
    assert kill.knockback(fixed, 0, 75, RULES) == kill.knockback(fixed, 150, 75, RULES) == pytest.approx((1 + 45) * 1.6 + 18)


def test_stale_moves():
    assert kill.freshness((), 12) == 1 and kill.freshness((5, 12, 12), 12) == pytest.approx(1 - .08 - .07)
    assert kill.freshness((1, 1), 1) == 1


def test_angles():
    flat = UPSMASH._replace(angle=361)
    assert kill.sent(flat, 30, True, RULES)[1] == 0 and kill.sent(flat, 30, False, RULES)[1] > 0
    assert kill.sent(flat, 100, True, RULES) == pytest.approx(kill.sent(flat, 100, False, RULES))
    spike = UPSMASH._replace(angle=270)
    assert kill.sent(spike, 100, False, RULES)[1] == pytest.approx(-3)
    assert kill.sent(spike, 100, True, RULES)[1] == pytest.approx(2.4)        # bounces off the ground
    assert kill.together((1, 2), (-3, 1)) == (-2, 2)


def fate(strike, percent=100, x=0.0, y=0.0, side=1, grounded=False, **other):
    return kill.judge([(strike, x, y, side, 5, grounded)], VICTIM._replace(percent=percent, **other), RULES)[0]


def test_what_kills():
    assert fate(UPSMASH, 20) is None and fate(UPSMASH, 160) == kill.SURE
    between = [fate(UPSMASH, p) for p in range(20, 160, 5)]
    assert kill.MAYBE in between and between == sorted(between, key=[None, kill.MAYBE, kill.SURE].index)      # only ever more
    assert fate(UPSMASH, 95, y=90) == kill.SURE != fate(UPSMASH, 95)          # closer to the top
    side = UPSMASH._replace(angle=20)
    assert fate(side, 90, x=200, side=1) == kill.SURE and fate(side, 90, x=200, side=-1) != kill.SURE
    spike = UPSMASH._replace(angle=290)
    assert fate(spike, 100, x=150, y=-20) == kill.SURE and fate(spike, 100, y=5) is None     # offstage, and onto the stage
    assert fate(spike._replace(angle=270), 100, x=150, y=-20) == kill.MAYBE                  # a meteor can be cancelled
    assert kill.judge([], VICTIM, RULES) == []


def test_which_moves_kill():
    weak = UPSMASH._replace(box=1, damage=3, growth=20, size=2.0)
    strikes = {63: (UPSMASH, weak), 65: (weak._replace(action=65),)}
    hit = lambda action, r, frame=8: (action, frame, r, 0.0, 0.0, 1, 5, False)
    victim = VICTIM._replace(percent=160)
    ask = lambda paths: kill.verdict({"usmash": paths}, strikes, victim, RULES)
    assert ask([[hit(63, 3.0)], [hit(63, 3.0)]]) == {"usmash": kill.SURE}
    assert ask([[hit(63, 3.0), hit(63, 2.0)]]) == {"usmash": kill.MAYBE}      # the weak part might hit instead
    assert ask([[hit(63, 3.0)], [hit(63, 2.0)]]) == {"usmash": kill.MAYBE}    # only if they go that way
    assert ask([[hit(65, 2.0)]]) == ask([[hit(63, 3.0, frame=30)]]) == ask([[hit(99, 3.0)]]) == ask([[]]) == {}


def test_reading_a_script():
    at = 0x80001000
    early, late = kill.read_script(reading(words((7, 9, 18, 80, 112, 0, 30, 3.5), (10, 17, 13, 361, 100, 7, 10, 2.5))), at, 63, 12)
    assert early == (63, 7, 10, 0, 18, 80, 112, 0, 30, 3.5, 12) and late == (63, 10, 18, 0, 13, 361, 100, 7, 10, 2.5, 12)
    # Three times round: a hitbox for 2 frames, and 1 without. Other commands are stepped over, and a part is called.
    hitbox = [11 << 26 | 1 << 23 | 4, 3 << 24, 0, 30 << 23 | 50 << 14, 5 << 23]
    script = [1 << 26 | 5, 10 << 26, 1 << 27, 2, 3, 4, 3 << 26 | 3, 5 << 26, at + 4 * 15, 1 << 26 | 2, 15 << 26 | 1, 1 << 26 | 1, 4 << 26,
              0, 0, *hitbox, 6 << 26]
    hits = kill.read_script(reading(script), at, 69, 1)
    assert [(h.start, h.end, h.box, h.damage) for h in hits] == [(5, 7, 1, 4), (8, 10, 1, 4), (11, 13, 1, 4)]
    changed = [*hitbox, 1 << 26 | 3, 12 << 26 | 1 << 23 | 9, 0]                # stronger from the third frame on
    assert [(h.start, h.end, h.damage) for h in kill.read_script(reading(changed), at, 1, 1)] == [(0, 3, 4), (3, kill.FOREVER, 9)]
    endless = [7 << 26, at]
    assert kill.read_script(reading(endless), at, 1, 1) == () == kill.read_script(reading([]), 0, 1, 1)


def game(strong=True):
    """Fox next to a Falco in hitstun, with the moves of both in memory."""
    g = fake(0x02, ((1, FOX, 0.0), (2, FALCO, 10.0)))
    ram = dict()
    real = g.read

    def read(a, n):
        return b"".join(ram.get(a + i, real(a + i, 1)) for i in range(n))

    def put(a, fmt, *v):
        for i, b in enumerate(struct.pack(">" + fmt, *v)):
            ram[a + i] = bytes([b])

    g.read = read
    c = 0x807A0000
    put(memory.COMMON, "I", c)
    for where, fmt, *v in ((0xF4, "2f", .01, 2), (0xFC, "I", 10), (0x100, "f", .03), (0x108, "f", 2500), (0x110, "5f", .1, .05, 10, 1.4, 18),
                           (0x144, "4f", np.radians(44), 44, 32, 32.1), (0x154, "f", .4), (0x160, "f", 32), (0x1E8, "2f", 0, .8),
                           (0x7E8, "2I", 260, 280), (0x204, "f", .051), (0x1A8, "f", 18), (0x4F0, "f", 2.4)):
        put(c + where, fmt, *v)
    put(memory.STAGE_KIND, "I", 0x25)
    put(memory.STAGE_INFO + 0x74, "4f", -246, 246, 188, -140)
    shared, scripts, free = 0x80900000, 0x80910000, 0x80920000
    for n, state in enumerate(sorted({*moves.states_of(FOX), *moves.states_of(FALCO)})):
        put(shared + 0x20 * state, "I", n)
        put(shared + 0x20 * state + 8, "B", 2 + n)
        put(scripts + 0x18 * n + 0x0C, "I", free)
        script = words((1, 40, 18 if strong else 2, 80, 112 if strong else 10, 0, 30 if strong else 1, 3.0))
        put(free, f"{len(script)}I", *script)
        free += 4 * len(script)
    for port in (1, 2):
        fp = 0x80600000 + port * 0x4000
        put(fp + 0x18, "4I", 341, shared, shared + 0x20 * 341, scripts)
        put(fp + 0x198, "f", 75.0)
        put(fp + 0x1830, "f", 200.0)
    table = memory.SLOTS + 0xBC
    put(table, "I", 2)
    put(table + 4, "4H", 7, 1, 9, 2)
    return g, put


def test_reading_strengths_from_the_game():
    g, put = game()
    assert g.rules() == pytest.approx(RULES)
    victim = g.victim(2)
    assert (victim.percent, victim.weight, victim.floor, victim.blast) == (200, 75, 85.57, (-246, 246, 188, -140))
    assert g.stale(1) == (9, 7)
    strikes = g.strikes(1)
    assert set(strikes) == set(moves.states_of(FOX)) and strikes[63][0][1:10] == (1, 41, 0, 18, 80, 112, 0, 30, 3.0)
    assert g.strikes(1) is strikes                                            # only once
    put(memory.COMMON, "I", 0)
    assert g.rules() is None and g.victim(2) is None
    plain = fake()
    assert plain.rules() is None and plain.victim(1) is None and plain.strikes(1) == {} and plain.stale(1) == ()


@pytest.mark.parametrize("strong", [True, False])
def test_the_list_marks_the_moves_that_kill(monkeypatch, strong):
    g, put = game(strong)
    s = overlay.Source(g, overlay.parse(["--delay", "0", "--combo-list"]))
    real = g.player
    monkeypatch.setattr(g, "player", lambda port, follower=False: real(port, follower) and (
        player(FALCO, 88, x=10.0, hitstun_frames_left=20) if port == 2 else real(port, follower)))
    monkeypatch.setattr(g, "launch", lambda port, sliding=False: None)
    w = overlay.make_widget(s, s.args)
    w.resize(960, 720)
    w.frame = s.next()
    picture = w.grab().toImage()
    red = sum(picture.pixelColor(x, y).getRgb()[:3] == overlay.KILLS[kill.SURE][1] for x in range(700, 960) for y in range(150, 600))
    (_, rows), = s.follow_ups
    fates = {move: how for move, _, how in rows}
    assert fates.pop("grab") is None and not s.failures
    fates.pop("dashgrab", None)
    fates.pop("projectile", None)
    assert fates and set(fates.values()) == ({kill.SURE} if strong else {None}) and bool(red) == strong
    s.args.combo_kos = True
    s.next()
    (_, only), = s.follow_ups                                                # None, when no move does
    assert only == [row for row in rows if row[2]] and bool(only) == strong


def test_strengths_are_compared_with_the_game(monkeypatch):
    g, put = game()
    s = overlay.Source(g, overlay.parse(["--combo-list"]))
    fp, kept = 0x80604000, []
    monkeypatch.setattr(overlay.waiting, "keep", lambda error, title: kept.append(str(error)))
    put(fp + 0x10, "I", 63)
    box = fp + memory.FIGHTER_HITBOXES
    put(box, "I", 1)
    put(box + 0x20, "4I", 80, 112, 0, 30)
    s.check_strengths([((1, 0), g.player(1))])
    assert s.compared == 1 and not kept
    put(box + 0x20, "4I", 80, 112, 0, 31)
    s.check_strengths([((1, 0), g.player(1))])
    s.check_strengths([((1, 0), g.player(1))])
    assert len(kept) == 1 and "FOX state 63" in kept[0]


@pytest.mark.parametrize("background", [False, True])
def test_ko_moves_in_neutral(monkeypatch, background):
    import time
    g, put = game()
    s = overlay.Source(g, overlay.parse(["--delay", "0", "--neutral-kos", "--list-ports", "1"]), background=background)
    s.args.ports = []                                                         # has nothing to do with the heatmap
    frame = [100]

    def look(step=overlay.NEUTRAL):
        for _ in range(40 if background else 1):
            frame[0] += step
            put(memory.FRAMES, "I", frame[0])
            s.next()
            time.sleep(.005 if background else 0)
        return s.follow_ups

    (by, rows), = look()
    assert by == (1, 0) and {"usmash", "nair"} <= {row[0] for row in rows}     # only whoever is ticked
    assert {row[1:] for row in rows} == {(None, kill.SURE)} and not {"grab", "ledgeattack"} & {row[0] for row in rows}
    w = overlay.make_widget(s, s.args)
    w.resize(960, 720)
    w.frame = s.next()
    w.grab()
    s.args.disable_moves = sorted(set(moves.MOVE_KEYS) - {"usmash"})
    assert [row[0] for row in look()[0][1]] == ["usmash"]
    put(0x80600000 + 2 * 0x4000 + 0x1830, "f", 5.0)                           # too early for that
    assert look() == []
    put(0x80600000 + 2 * 0x4000 + 0x1830, "f", 200.0)
    assert look()
    real = g.player
    monkeypatch.setattr(g, "player", lambda port, follower=False: real(port, follower) and (
        player(FALCO, 88, x=10.0, hitstun_frames_left=20) if port == 2 else real(port, follower)))
    monkeypatch.setattr(g, "launch", lambda port, sliding=False: None)
    assert look() == []                                                      # that is not neutral
    s.args.combo_list = True
    assert look(0)[0][1][0][1] is not None                                   # the other list has its own, which runs out
    s.args.list_ports = [2]
    assert look(0) == []
    s.args.neutral_kos = False
    look()
    assert not s.threats and not s.failures
    s.close()


def test_charge_counts():
    from melee import Character as C
    g, put = game()
    fp, own = 0x80604000, 0x80750000
    damage = lambda state: {s.damage for s in g.charged(1).get(state, ())}

    def be(char, state, *held, at=0x2340):
        put(fp + 4, "I", char.value)
        put(fp + 0x10, "I", state)
        put(fp + at, f"{len(held)}i", *held)

    put(fp + 0x2D4, "I", own)
    be(C.FOX, 63)
    assert damage(63) == damage(64) == {18}
    put(fp + 0x2114, "I3f", 2, 30.0, 60.0, 1.367)                             # half charged
    assert damage(63) == {21} and damage(64) == {18}                          # only the one that is charging
    be(C.FOX, 14)
    assert damage(63) == {18}
    put(own, "3i", 4, 7, 5)                                                   # Shield Breaker: four loops, 7% and 5% for each
    be(C.MARTH, 14, 90)                                                       # left over from something else
    assert damage(343) == damage(347) == {7} and not damage(344)
    be(C.MARTH, 342, 29)
    assert damage(343) == {7}
    be(C.MARTH, 346, 95)
    assert damage(343) == {22} and not damage(348)
    be(C.MARTH, 342, 121)                                                     # all the way: the other one comes out
    assert not damage(343) and damage(344) == damage(348) == {18}
    put(own + 0x2C, "2i", 10, 2)
    be(C.DK, 14, 4, at=0x222C)                                                # saved up, while doing something else
    assert damage(372) == damage(377) == {26} and not damage(373)
    be(C.DK, 14, 10, at=0x222C)
    assert not damage(372) and damage(373) == {18}
    be(C.DK, 372, 0, at=0x222C)
    put(fp + 0x234C, "i", 3)                                                  # punching: how many it had
    assert damage(372) == {24}
    put(own + 0x10, "2f", 5.0, .5)
    be(C.LUIGI, 344, 40)
    assert damage(351) == {25}
    be(C.LUIGI, 14, 40)
    assert damage(351) == {5}
    be(C.JIGGLYPUFF, 14)
    assert not damage(350)                                                    # as strong as it is fast
    be(C.JIGGLYPUFF, 350)
    put(fp + memory.FIGHTER_HITBOXES, "3I", 1, 0, 14)
    assert damage(350) == {14}


def test_moves_that_are_up_to_chance():
    weak = UPSMASH._replace(action=350, damage=3, growth=20)
    strikes, keys = {349: (UPSMASH._replace(action=349),), 350: (weak,)}, {349: "fsmash", 350: "fsmash"}
    ask = lambda chancy: kill.anywhere(strikes, keys, VICTIM._replace(percent=160), RULES, (), 0, 0, 1, False, chancy)
    assert ask(()) == {"fsmash": kill.SURE} and ask({"fsmash"}) == {"fsmash": kill.MAYBE}


def test_the_list_is_always_as_wide():
    g, put = game()
    s = overlay.Source(g, overlay.parse(["--delay", "0", "--combo-list", "--ports", "1"]))
    w = overlay.make_widget(s, s.args)
    w.resize(960, 720)
    w.frame = s.next()

    def panel(rows):
        """The columns the list covers."""
        s.follow_ups = [((1, 0), rows)] if rows is not None else []
        picture = w.grab().toImage()
        return {x for x in range(480, 960) for y in (181, 185) if picture.pixelColor(x, y).alpha() > 200}

    assert not panel(None)
    widths = [panel(rows) for rows in ([], [("jab", 1, None)], [("projectile", 33, kill.MAYBE), ("jab", 2, None)],
                                       [("neutralb", 60, kill.MAYBE)], [("uair", None, kill.SURE)], [("fsmash", None, kill.MAYBE)])]
    assert all(width == widths[0] for width in widths) and 150 < len(widths[0]) < 330
