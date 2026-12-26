"""Remembers true combos that really happened: the hitboxes that landed and the path the victim took.

Everything is kept in stage coordinates and drawn through the game's camera, so it stays where it was.
A hit belongs to the combo if the victim was still in hitstun, or held in a grab, when it landed.
"""
import math

import numpy as np

import combo
import di
import moves
import reach

HELD = {223, 224, 225, 226, 227, 228, 239, 240, 241, 242, 243}      # grabbed or being thrown
THROWS = {219: "Forward Throw", 220: "Back Throw", 221: "Up Throw", 222: "Down Throw"}
NAMES = {key: label for _, _, listed in moves.CATEGORIES for key, label in listed}
SETTLE = 6            # readings within which the damage and the new hitstun must both be seen
BODY = 7.0            # the middle of a body above its feet, where the game's own is not known
JUMP = 60.0           # moving further than this between readings is a respawn or a replay being skipped


class Hit:
    """One hit: whose it was, where the hitboxes were, and what the victim did until the next one."""

    def __init__(self, number, name, port, circles, spot):
        self.number, self.name, self.port, self.circles = number, name, port, circles
        self.path = [spot]            # where the victim really went
        self.left = [None]            # stun left at each point, hitlag not included
        self.plain = []               # where no DI would have taken them
        self.area = None              # everywhere DI could have: di.area()
        self.length = None            # hitstun as they start to fly, and how much of it has gone by
        self.flown = 0
        self.stick = None             # the victim's stick; the one on the last frame of hitlag is their DI
        self.strength = 0.0           # how much of the largest turn it gave
        self.combo = None


class Combo:
    def __init__(self):
        self.hits, self.moves = [], []
        self.lift = None              # how far above their feet to draw it all: the middle of the body as it began

    @property
    def real(self):
        """Hits of a single move, such as a drill, are not a combo."""
        return len(self.moves) >= 2


def recorded(p):
    """The attacker's hitboxes from the frame data, for when the game's own cannot be read."""
    data = reach.move_arrays(p.character, p.action.value)
    if data is None:
        return ()
    frames, _, _, hx, hy, r, on = data
    live = np.flatnonzero(on.any(1))
    if not live.size:
        return ()
    row = live[np.argmin(abs(frames[live] - p.action_frame))]
    if abs(frames[row] - p.action_frame) > 1:
        return ()
    face = 1 if p.facing else -1
    return tuple((p.position.x + face * hx[row, k], p.position.y + hy[row, k], r[row, k])
                 for k in np.flatnonzero(on[row]))


def gap(circles, spot):
    """How far the nearest circle is from the middle of a body."""
    return min((math.hypot(x - spot[0], y - spot[1] - BODY) - r for x, y, r in circles), default=math.inf)


def di_words(hit):
    """The victim's DI on a hit in words, or nothing if it cannot be told (throws, hits along the ground)."""
    if hit.stick is None:
        return ""
    return f"DI {hit.strength:.0%}" if any(hit.stick) else "no DI"


class Victim:
    def __init__(self):
        self.last = None              # (percent, stun left, held, action, frame, hitstun, position)
        self.combo = None
        self.hurt = self.stunned = 0  # readings left in which each half of a hit still counts
        self.linked = False           # was already stunned or held when this stun began


class Trail:
    def __init__(self):
        self.reset()

    def reset(self):
        self.victims, self.using, self.shots = {}, {}, {}
        self.done, self.since = None, 0.0

    def current(self, now, keep=0):
        """Combos to draw: those under way, or else the last one. keep: seconds, 0 for until the next."""
        live = [v.combo for v in self.victims.values() if v.combo and v.combo.real]
        if live:
            return live
        return [self.done] if self.done and (not keep or now - self.since <= keep) else []

    def latest(self, ports):
        """The last hit on each of these ports' characters, while they are still stunned by it."""
        return [v.combo.hits[-1] for key, v in self.victims.items() if key[0] in ports and v.combo and v.combo.hits]

    def update(self, now, players, launches, boxes):
        """players: as in Source.snapshot. boxes: {character key: its live hitboxes in stage coordinates}."""
        for key, p, *_ in players:            # which use of a move this is: up tilt twice is two moves
            action, frame = p.action.value, p.action_frame
            old = self.using.get(key)
            if not old or old[0] != action or frame < old[1]:
                self.using[key] = action, frame, (old[2] if old else 0) + 1
            else:
                self.using[key] = action, frame, old[2]
        launches = {port: launch for port, launch in launches.items() if launch and not launch.ground}
        for key, p, _, shots, *_ in players:
            if key[1] == 0:
                self.follow(now, key, p, players, launches.get(key[0]), boxes)
        for key, p, _, shots, *_ in players:  # a projectile is gone once it hits, so remember it
            if shots:
                self.shots[key] = now, tuple((s[0] + p.position.x, s[1] + p.position.y, s[5]) for s in shots)
        gone = set(self.victims) - {key for key, *_ in players}
        for key in gone:
            self.finish(now, self.victims.pop(key))

    def follow(self, now, key, p, players, launch, boxes):
        v = self.victims.setdefault(key, Victim())
        spot = p.position.x, p.position.y
        left, kind = combo.stun(p)
        left = left if kind == "hit" else 0
        held, hitstun = p.action.value in HELD, p.hitstun_frames_left if left else 0
        old, v.last = v.last, (p.percent, left, held, p.action.value, p.action_frame, hitstun, spot)
        if old is None:
            return
        if p.percent < old[0] - 0.01 or math.dist(spot, old[6]) > JUMP:      # lost a stock, or skipped
            self.finish(now, v)
            v.hurt = v.stunned = 0
            return
        v.hurt, v.stunned = max(v.hurt - 1, 0), max(v.stunned - 1, 0)
        if p.percent > old[0] + 0.001:
            v.hurt = SETTLE
        if left and (not old[1] or old[3] != p.action.value or p.action_frame < old[4] or hitstun > old[5]):
            if not v.stunned:
                v.linked = bool(old[1] or old[2])
            v.stunned = SETTLE
        if v.hurt and v.stunned:              # a shot that does not stun never gets here
            v.hurt = v.stunned = 0
            self.hit(now, v, key, p, players, boxes)
        elif not left and not held and not v.stunned:
            self.finish(now, v)
        if not v.combo or not v.combo.hits:
            return
        hit = v.combo.hits[-1]
        if left and p.hitlag_left <= 0 and hit.length is None:
            hit.length = hitstun
        if left and hit.length is not None:
            hit.flown = max(hit.length - hitstun, hit.flown)
        if launch and v.combo.lift is None:
            v.combo.lift = di.middle(launch)
        if launch and p.hitlag_left > 0:
            hit.stick = launch.stick_x, launch.stick_y
            hit.strength = di.strength(launch, *hit.stick)
            hit.plain = hit.plain or di.fly(launch, launch.kbx, launch.kby)
        if math.dist(spot, hit.path[-1]) > 0.01:
            hit.path.append(spot)
            hit.left.append(hitstun if left else 0)

    def hit(self, now, v, key, p, players, boxes):
        if not v.linked:
            self.finish(now, v)
        self.close(v)
        v.combo = v.combo or Combo()
        if v.combo.hits:                      # the last path runs right up to this hit
            v.combo.hits[-1].path.append((p.position.x, p.position.y))
            v.combo.hits[-1].left.append(v.combo.hits[-1].left[-1])
        port, name, circles, move = self.blame(now, key, p, players, boxes)
        if move not in v.combo.moves:
            v.combo.moves.append(move)
        number = v.combo.moves.index(move) + 1
        v.combo.hits.append(Hit(number, name, port, circles, (p.position.x, p.position.y)))
        v.combo.hits[-1].combo = v.combo

    def blame(self, now, key, p, players, boxes):
        """(port, name of the move, its hitboxes, which use of it) for whoever landed the hit."""
        spot = p.position.x, p.position.y
        others = [(k, q) for k, q, *_ in players if k[0] != key[0]]
        swings, near = [], []
        for k, q in others:
            action = q.action.value
            if action in THROWS and math.dist(spot, (q.position.x, q.position.y)) < 40:
                return k[0], THROWS[action], (), (k, self.using[k][2])
            circles = boxes.get(k) or recorded(q)
            if circles and q.hitlag_left > 0 and not combo.stun(q)[0]:
                swings.append((gap(circles, spot), k, q, circles))
            when, shots = self.shots.get(k, (0, ()))
            if now - when < 0.1 and shots:
                near.append((gap(shots, spot), k, shots))
        if swings:
            _, k, q, circles = min(swings, key=lambda s: s[0])
            label = NAMES.get(moves.move_key(q.character, (q.action.value,)), "Hit")
            return k[0], label, circles, (k, self.using[k][2])
        if near and min(near, key=lambda s: s[0])[0] < 30:
            _, k, shots = min(near, key=lambda s: s[0])
            closest = min(shots, key=lambda c: gap((c,), spot))
            return k[0], "Projectile", (closest,), ("shot", now)
        k = min(others, key=lambda o: math.dist(spot, (o[1].position.x, o[1].position.y)))[0] if others else key
        return k[0], "Hit", (), (k, self.using[k][2])

    @staticmethod
    def close(v):
        """Cut the no-DI path to the frames the victim really spent flying."""
        if v.combo and v.combo.hits:
            hit = v.combo.hits[-1]
            hit.plain = hit.plain[:hit.flown + 1]

    def finish(self, now, v):
        if v.combo and v.combo.real:
            self.close(v)
            self.done, self.since = v.combo, now
        v.combo = None
