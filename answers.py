"""Reaction or read? How long after an opponent's attack you attacked back, in game frames.

Sooner than your quickest reaction, you cannot have been answering what you saw: it was a read, or you had
already decided. Later, it could be a reaction. Matches `answers` in the SLP Analyzer's events.py.
"""
import collections

import numpy as np

import moves

FREE = (*range(14, 22), 39, 40, 41)     # standing, walking, dashing, crouching
SQUAT = 24                              # jumpsquat
AERIAL = 15                             # an aerial this soon after take-off was decided as you jumped
WINDOW, CLOSE = 45, 45                  # frames after their attack, and units away, that count
SKIP = 20                               # a jump in the frame count this large is a replay being moved
KEEP = 20                               # answers in the running count
SHOW = 2.0                              # seconds an answer stays on screen
FRESH = 3                               # an attack first seen later than this frame was not seen starting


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
            began = now - (frame - 1)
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
        self.now = self.waiting = None
        self.last = None                      # (seconds, frames it took, move answered)
        self.recent = collections.deque(maxlen=KEEP)

    def update(self, seconds, now, me, others):
        """now: the game's own frame count. others: {key: player}. True when there is a new answer."""
        if self.now is not None and not 0 <= now - self.now <= SKIP:
            # moved within a replay, or a new game: keep only the running count
            self.mine, self.theirs, self.waiting, self.last = Seen(), {}, None, None
        elif self.now == now:
            return False                                       # paused, or read twice
        self.now = now
        began, action = self.mine.update(now, me), me.action.value
        free = action in FREE and me.on_ground
        if 75 <= action <= 91 or 223 <= action <= 232 or 239 <= action <= 243 or action <= 13:
            self.waiting = None                                # hit, held or gone: nothing to answer any more
        found = False
        if began is not None and self.waiting and 0 < began - self.waiting[0] <= WINDOW:
            took, move = began - self.waiting[0], self.waiting[1]
            self.last, self.waiting, found = (seconds, took, move), None, True
            self.recent.append(took)
        for key, p in others.items():
            start = self.theirs.setdefault(key, Seen()).update(now, p)
            if start is None or attack_of(p) is None:
                continue
            near = np.hypot(p.position.x - me.position.x, p.position.y - me.position.y) <= CLOSE
            self.waiting = (now - max(int(p.action_frame) - 1, 0), attack_of(p)) if free and near else None
        self.theirs = {k: s for k, s in self.theirs.items() if k in others}
        return found

    def shown(self, seconds):
        """The last answer while it is still on screen: (frames, move answered)."""
        return self.last[1:] if self.last and seconds - self.last[0] <= SHOW else None

    def early(self, quickest):
        """(answers too soon to be a reaction, answers counted)."""
        return sum(t < quickest for t in self.recent), len(self.recent)
