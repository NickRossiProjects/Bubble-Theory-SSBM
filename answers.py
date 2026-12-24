"""Reaction or read? How long after an opponent's attack you picked something, in game frames.

A pick is an attack, grab, shield, jump or dodge; moving about is not one. Sooner than your quickest reaction,
you cannot have been answering what you saw: it was a read, or you had already decided. Later, it could be a
reaction. Only attacks that threatened you count: their hitbox came within 10 units of where you were when it
began, so an answer is shown once that hitbox is out. Matches `answers` in the SLP Analyzer's events.py.
"""
import collections

import numpy as np

import moves
import reach

SQUAT = 24                              # jumpsquat
AERIAL = 15                             # an aerial this soon after take-off was decided as you jumped
SPACIES = (1, 22)                       # Fox and Falco: their specials span many states
WINDOW = 45                             # frames after their attack begins that count
THREAT = 10.0                           # units it may pass me by and still be a threat
LONGEST = 90                            # frames an attack is followed for, after that
BODY_R, BODY_H = 3.5, 10.0              # a body, as in the Analyzer
SKIP = 20                               # a jump in the frame count this large is a replay being moved
KEEP = 20                               # answers in the running count
SHOW = 2.0                              # seconds an answer stays on screen
FRESH = 3                               # an attack first seen later than this frame was not seen starting


def body_gap(hx, hy, r, x, y):
    """From a hitbox to the upright body of someone standing at x, y. Zero or less touches."""
    low, high = y + BODY_R, y + BODY_H - BODY_R + 1.5
    vy = low - hy if hy < low else high - hy if hy > high else 0.0
    return float(np.hypot(x - hx, vy)) - r - BODY_R


def stuck(action):
    """Dead, hit, held, on the floor or on the ledge: not free to pick."""
    return (action <= 13 or action == 38 or 75 <= action <= 91 or 183 <= action <= 204
            or 223 <= action <= 232 or 239 <= action <= 243 or 252 <= action <= 263)


def attack_of(p):
    """The attack someone is in. Projectiles, landing from an aerial and get-up attacks do not count."""
    if 70 <= p.action.value <= 74 or 183 <= p.action.value <= 204:
        return None
    key = moves.move_key(p.character, [p.action.value])
    return None if key == "neutralb" else key


class Seen:
    """What one character was doing at the last reading."""

    def __init__(self):
        self.key, self.frame, self.action = None, 0, None
        self.squat = self.left = None         # when their last jumpsquat began and ended
        self.own = None                       # when the last attack itself began, whatever led into it

    def update(self, now, p):
        """The frame on which they began an attack, if they have just begun one."""
        action, key, began = p.action.value, attack_of(p), None
        frame = max(int(p.action_frame), 1)
        first = self.action is None
        new = key and (key != self.key or frame < self.frame and p.hitlag_left <= 0)
        if action == SQUAT and self.action != SQUAT:
            self.squat, self.left = now - min(frame - 1, FRESH), None
        elif action != SQUAT and self.action == SQUAT:
            self.left = now
        if new and not first and frame <= FRESH + 1:
            began = self.own = now - (frame - 1)
            jumped = self.squat is not None and self.left is not None
            if jumped and 65 <= action <= 69 and began - self.left <= AERIAL or self.action == SQUAT:
                began = self.squat
        self.key, self.frame, self.action = key, frame, action
        return began


class Attack:
    """One of their attacks: how near its hitboxes come to where I was when it began, and what I did next."""

    def __init__(self, start, move, me, free):
        self.start, self.move, self.free = start, move, free
        self.x, self.y = me.position.x, me.position.y
        self.gap, self.over, self.lost = None, False, False       # lost: I was hit before I did anything
        self.state, self.frame, self.where = None, 0, None
        self.pick = self.did = None                               # the frame I picked something, and what
        self.settled = self.passed = False                        # passed: its last hitbox has gone

    def reach(self, frames, where):
        """Take in the hitboxes of these frames of the current state. where: (x, y, facing)."""
        data = reach.move_arrays(*self.state)
        if data is None:
            return
        numbers, _, _, hx, hy, r, on = data
        x, y, face = where
        live = np.flatnonzero(on.any(1))
        self.passed = bool(live.size) and frames[1] > numbers[live[-1]]
        for row in np.flatnonzero((numbers >= frames[0]) & (numbers <= frames[1])):
            for k in np.flatnonzero(on[row]):
                gap = body_gap(x + face * hx[row, k], y + hy[row, k], r[row, k], self.x, self.y)
                self.gap = gap if self.gap is None else min(self.gap, gap)

    def update(self, p, again):
        """again: they have begun another attack since."""
        if self.over:
            return
        action, frame = p.action.value, max(int(p.action_frame), 1)
        if again or attack_of(p) != self.move:
            if self.state and (75 <= action <= 91 or 223 <= action <= 232 or 239 <= action <= 243):
                self.reach((self.frame + 1, 9999), self.where)    # stopped: the rest of it would have come out here
            self.over = True
            return
        state = p.character, action
        since = self.frame + 1 if state == self.state and frame > self.frame else frame if state == self.state else 1
        self.state, self.frame = state, frame
        self.where = p.position.x, p.position.y, 1 if p.facing else -1
        self.reach((since, frame), self.where)

    @property
    def threat(self):
        """True or False once known, else None."""
        return True if self.gap is not None and self.gap <= THREAT else False if self.over else None

    def verdict(self):
        """Whether it would have hit me, once that is known."""
        return True if self.gap is not None and self.gap <= 0 else False if self.over or self.passed else None


class Answers:
    def __init__(self):
        self.reset()

    def reset(self):
        self.recent = collections.deque(maxlen=KEEP)
        self.now = None
        self.forget()

    def forget(self):
        self.mine, self.theirs, self.attacks = Seen(), {}, []
        self.last = self.jumped = None        # last: (seconds, frames it took, their attack)

    def pick(self, now, me):
        """(frame it began, what) if I have just picked something. A jump that turns into an attack counts from the jump."""
        was, action = self.mine.action, me.action.value
        began = self.mine.update(now, me)
        if began is not None:
            return began, "grab" if self.mine.key in ("grab", "dashgrab") else "attack"
        if was is None or action == was:
            return None
        back = min(max(int(me.action_frame), 1) - 1, FRESH)
        if action == SQUAT:
            return now - back, "jump"
        if action in (178, 179) and not 178 <= was <= 182:
            return now - back, "shield"
        return (now - back, "dodge") if action in (233, 234, 235) else None

    def update(self, seconds, now, me, others):
        """now: the game's own frame count. others: {key: player}. True when there is a new answer."""
        if self.now is not None and not 0 <= now - self.now <= SKIP:
            self.forget()                                      # moved within a replay, or a new game: keep the count
        elif self.now == now:
            return False                                       # paused, or read twice
        self.now = now
        picked, action = self.pick(now, me), me.action.value
        hurt = action <= 13 or 75 <= action <= 91 or 223 <= action <= 232 or 239 <= action <= 243
        for a in self.attacks:
            if a.pick is None and hurt:
                a.lost = True                                  # hit, held or gone: nothing to answer any more
            if picked and a.did == "jump" and a.pick == picked[0] and picked[1] in ("attack", "grab"):
                a.did = picked[1]                              # the jump already counted was the start of this
            if picked and a.pick is None and not a.lost:
                frame = picked[0]
                if frame <= a.start and picked[1] in ("attack", "grab"):
                    frame = self.mine.own                      # they attacked after I jumped, before my aerial
                if 0 < frame - a.start <= WINDOW:
                    a.pick, a.did = frame, picked[1]
        busy = moves.move_key(me.character, [action]) or me.character.value in SPACIES and 341 <= action < 370
        free = not stuck(action) and not busy or 70 <= action <= 74
        for key, p in others.items():
            seen = self.theirs.setdefault(key, Seen())
            began = seen.update(now, p) is not None
            for a in self.attacks:
                if a.key == key:
                    a.update(p, began)
            if began and attack_of(p):
                new = Attack(seen.own, attack_of(p), me, free)
                new.key = key
                new.update(p, False)
                self.attacks.append(new)
        self.theirs = {k: s for k, s in self.theirs.items() if k in others}
        for a in self.attacks:
            a.over = a.over or a.key not in others
        found = self.settle(seconds)
        self.attacks = [a for a in self.attacks if now - a.start <= WINDOW + LONGEST]
        return found

    def settle(self, seconds):
        """Count each answer once it is known which attack threatened me. A pick answers the latest one that did."""
        found = False
        for a in self.attacks:
            if a.settled or a.pick is None or not a.threat:
                continue
            later = [b.threat for b in self.attacks if a.start < b.start < a.pick]
            if True in later or None not in later:
                a.settled = True
                if True not in later and a.free:
                    self.last, found = (seconds, a.pick - a.start, a), True
                    self.recent.append(a.pick - a.start)
        return found

    def shown(self, seconds):
        """Whether the last answer should still be over my head."""
        return bool(self.last) and seconds - self.last[0] <= SHOW

    def early(self, quickest):
        """(answers too soon to be a reaction, answers counted)."""
        return sum(t < quickest for t in self.recent), len(self.recent)
