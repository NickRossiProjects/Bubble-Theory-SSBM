"""Keeps the lists and numbers on screen readable: the estimates behind them are made again every frame, and wobble.

Nothing here makes a number look better than it is. Going down it follows at once, and going up it waits to be sure.
"""
JUMP = 3                       # frames more to spare that are worth going back up for
SURE = 4                       # frames something has to last before it is believed
GAP = 3                        # frames a move may be missing for before its row goes


class Number:
    """Frames to spare that count down, and only go back up when there really are more."""

    def __init__(self, raw, at):
        self.shown, self.raw, self.at, self.since = raw, raw, at, None

    def see(self, raw, at):
        passed = max(at - self.at, 0)
        best = max(raw, self.raw - passed) if passed else raw       # a dip of a single frame is not one
        if best >= self.shown + JUMP:
            self.since = at if self.since is None else self.since
            if at - self.since >= SURE:
                self.shown, self.since = best, None
        else:
            self.shown, self.since = min(self.shown, best), None
        self.raw, self.at = raw, at
        return self.shown


class Value:
    """Something that only changes once the new value has lasted."""

    def __init__(self, value):
        self.shown, self.other, self.since = value, None, None

    def see(self, value, at, now=False):
        """now: believe it at once."""
        if value == self.shown:
            self.since = None
        elif now:
            self.shown, self.since = value, None
        elif self.since is None or value != self.other:
            self.other, self.since = value, at
        elif at - self.since >= SURE:
            self.shown, self.since = value, None
        return self.shown


class Rows:
    """The moves listed during one stun. Each keeps its place, whatever the numbers do."""

    def __init__(self):
        self.stun, self.at, self.order, self.kept, self.gone = 0, None, [], {}, set()

    def see(self, stun, at, found, rank):
        """[(move, frames to spare, mark)] to show. found: {move: (frames to spare, mark)}. rank: which goes first of equals."""
        if self.at is None or stun > self.stun or not 0 <= at - self.at <= 30:              # a new hit
            self.order, self.kept, self.gone = [], {}, set()
        self.stun, self.at = stun, at
        for move in list(self.order):
            number, _, seen = self.kept[move]
            # Gone at once if its time was up, and a moment later if it was not: then it may only have been missed.
            if move not in found and (number.shown - (at - seen) < 1 or at - seen > GAP):
                self.order.remove(move)
                self.gone.add(move)
                del self.kept[move]
        for move in sorted(found, key=lambda m: (-found[m][0], rank(m))):
            spare, mark = found[move]
            if move in self.kept:
                number, value, _ = self.kept[move]
                number.see(spare, at)
                value.see(mark, at)
                self.kept[move] = number, value, at
            elif spare >= 2 or move not in self.gone:                   # back only if it is clearly in time again
                place = next((i for i, m in enumerate(self.order) if self.kept[m][0].shown < spare), len(self.order))
                self.order.insert(place, move)
                self.kept[move] = Number(spare, at), Value(mark), at
        return [(m, self.kept[m][0].shown, self.kept[m][1].shown) for m in self.order]
