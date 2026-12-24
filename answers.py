"""Reaction or read? How long after an opponent's attack you picked something, in game frames.

A pick is an attack, grab, shield, jump or dodge; moving about is not one. Sooner than your quickest reaction,
you cannot have been answering what you saw: it was a read, or you had already decided. Later, it could be a
reaction. Matches `answers` in the SLP Analyzer's events.py.
"""
import collections

import numpy as np

import moves

SQUAT = 24                              # jumpsquat
AERIAL = 15                             # an aerial this soon after take-off was decided as you jumped
SPACIES = (1, 22)                       # Fox and Falco: their specials span many states
WINDOW, CLOSE = 45, 45                  # frames after their attack, and units away, that count
SKIP = 20                               # a jump in the frame count this large is a replay being moved
KEEP = 20                               # answers in the running count
SHOW = 2.0                              # seconds an answer stays on screen
FRESH = 3                               # an attack first seen later than this frame was not seen starting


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


class Answers:
    def __init__(self):
        self.reset()

    def reset(self):
        self.mine, self.theirs = Seen(), {}
        self.now = self.waiting = self.jumped = None
        self.last = None                      # (seconds, frames it took, move answered, what I did)
        self.recent = collections.deque(maxlen=KEEP)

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
            # moved within a replay, or a new game: keep only the running count
            self.mine, self.theirs, self.waiting, self.last = Seen(), {}, None, None
        elif self.now == now:
            return False                                       # paused, or read twice
        self.now = now
        picked, action = self.pick(now, me), me.action.value
        if action <= 13 or 75 <= action <= 91 or 223 <= action <= 232 or 239 <= action <= 243:
            self.waiting = None                                # hit, held or gone: nothing to answer any more
        found = False
        if (picked and picked[1] in ("attack", "grab") and self.waiting
                and picked[0] <= self.waiting[0] < self.mine.own):
            picked = self.mine.own, picked[1]                  # they attacked after I jumped, before my aerial
        if picked and self.waiting and 0 < picked[0] - self.waiting[0] <= WINDOW:
            took, move = picked[0] - self.waiting[0], self.waiting[1]
            self.last, self.waiting, found = (seconds, took, move, picked[1]), None, True
            self.recent.append(took)
        elif picked and self.last and picked[1] in ("attack", "grab") and self.last[3] == "jump" and picked[0] == self.jumped:
            self.last = (*self.last[:3], picked[1])            # the jump just counted was the start of this
        if picked and picked[1] == "jump":
            self.jumped = picked[0]
        busy = moves.move_key(me.character, [action]) or me.character.value in SPACIES and 341 <= action < 370
        free = not stuck(action) and not busy or 70 <= action <= 74
        for key, p in others.items():
            start = self.theirs.setdefault(key, Seen()).update(now, p)
            if start is None or attack_of(p) is None:
                continue
            near = np.hypot(p.position.x - me.position.x, p.position.y - me.position.y) <= CLOSE
            self.waiting = (now - max(int(p.action_frame) - 1, 0), attack_of(p)) if free and near else None
        self.theirs = {k: s for k, s in self.theirs.items() if k in others}
        return found

    def shown(self, seconds):
        """Whether the last answer should still be over my head."""
        return bool(self.last) and seconds - self.last[0] <= SHOW

    def early(self, quickest):
        """(answers too soon to be a reaction, answers counted)."""
        return sum(t < quickest for t in self.recent), len(self.recent)
