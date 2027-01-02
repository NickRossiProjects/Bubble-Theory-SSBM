"""The numbers and rows on screen do not jump about with the estimates behind them."""
import steady


def run(raws, first=100):
    number, out = steady.Number(raws[0], first), [raws[0]]
    return out + [number.see(raw, first + i) for i, raw in enumerate(raws[1:], 1)]


def test_numbers_only_go_down():
    assert run([9, 8, 7, 6]) == [9, 8, 7, 6]                                   # follows a countdown at once
    assert run([6, 5, 6, 6, 5, 6]) == [6, 5, 5, 5, 5, 5]                       # no wobble
    assert run([9, 9, 3, 9, 9]) == [9, 9, 8, 8, 8]                             # a dip of one frame is not one
    assert run([9, 3, 3, 3]) == [9, 8, 3, 3]                                   # but this is
    assert run([2, 9, 9, 9, 9, 9]) == [2, 2, 2, 2, 2, 9]                       # up when there really is more


def test_values_have_to_last():
    value = steady.Value("KO")
    assert [value.see(v, at) for at, v in enumerate(["may", "KO", "may", "may", "may", "may", "may"])] == ["KO"] * 6 + ["may"]
    assert value.see("KO", 9, now=True) == "KO"


def see(rows, at, stun=20, **found):
    return [row[:2] for row in rows.see(stun, at, {m: (n, None) for m, n in found.items()}, sorted("abcd").index)]


def test_rows_keep_their_place():
    rows = steady.Rows()
    assert see(rows, 1, a=5, b=9, c=5) == [("b", 9), ("a", 5), ("c", 5)]
    assert see(rows, 2, a=5, b=4, c=3) == [("b", 8), ("a", 5), ("c", 4)]
    assert [m for m, _ in see(rows, 3, a=5, b=3, c=3)] == ["b", "a", "c"]      # although a has more now
    assert [m for m, _ in see(rows, 4, a=5, b=3, c=2, d=4)] == ["d", "b", "a", "c"]
    assert [m for m, _ in see(rows, 5)] == ["d", "b", "a", "c"]                # missed for a frame: no blink
    assert see(rows, 20, stun=25, c=1) == [("c", 1)]                           # a new hit starts over


def test_a_row_at_its_limit_goes_once():
    rows = steady.Rows()
    assert see(rows, 1, a=1) == [("a", 1)] and see(rows, 2, a=0) == [("a", 0)]
    assert see(rows, 3) == [] == see(rows, 4, a=0) == see(rows, 5, a=1)        # too late is too late
    assert see(rows, 6, a=4) == [("a", 4)]                                     # unless it clearly is not
    rows = steady.Rows()
    assert see(rows, 1, a=9) and [see(rows, at) for at in (2, 3, 4, 5)] == [[("a", 9)]] * 3 + [[]]


def test_a_replay_that_jumps_starts_over():
    rows = steady.Rows()
    see(rows, 100, a=2)
    assert see(rows, 50, stun=10, a=9) == [("a", 9)]
