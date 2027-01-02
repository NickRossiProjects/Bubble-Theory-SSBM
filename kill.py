"""Whether a follow-up would KO: how hard each hit of a move sends them, and where that ends with every DI.

How strong the moves are is read from the running game (memory.Melee.strikes), not kept here. The rules follow the
doldecomp/melee decompilation: knockback, its angle, stale moves, spikes on the ground, and a hit during knockback.
An estimate: no SDI, platforms, walls, ceilings, or techs.
"""
from collections import namedtuple

import numpy as np

# One hitbox of a move: which state it belongs to, the frames it is out, its number, and how strong it is.
# fixed: knockback that does not depend on the damage taken, or 0. move: the game's number for the move, for stale moves.
Strike = namedtuple("Strike", "action start end box damage angle growth fixed base size move")

# What the game's shared constants are, in the order memory.Melee.rules() reads them.
Rules = namedtuple("Rules", "weight_scale weight_top again speed most per_percent per_damage fixed_damage scale plus "
                            "air_angle ground_angle flat_below full_from stun tumble spike_angle bounce meteor_from meteor_to")

# Whoever is hit: percent and body, and where the stage ends. kbx, kby: the knockback they have now. since: frames since that hit.
Victim = namedtuple("Victim", "percent weight gravity fall friction floor foot blast ko_speed decay di_degrees kbx kby since")

STALE = (.09, .08, .07, .06, .05, .04, .03, .02, .01)         # what each of the last nine hits takes off, newest first
SURE, MAYBE = "sure", "maybe"                                  # whatever the DI, or only with some
STICKS = np.radians(np.arange(0, 360, 20))
AFTER = 10                     # frames past the stun in which they still cannot get back from the side or the top
LONGEST = 170


def freshness(queue, move):
    """How much of its damage a move still does. queue: the moves that last hit, newest first."""
    return 1.0 if move <= 1 else 1.0 - sum(off for off, was in zip(STALE, queue) if was == move)


def knockback(strike, percent, weight, rules, fresh=1.0):
    """How strong a hit is, by the game's own formula. percent: before the hit."""
    w = weight * rules.weight_scale
    if strike.fixed:
        inner = rules.fixed_damage * rules.per_percent + rules.per_damage * rules.fixed_damage * strike.fixed
    else:
        total = int(percent) + strike.damage * fresh
        inner = rules.per_percent * total + rules.per_damage * strike.damage * total
    pull = rules.weight_top - w * rules.weight_top / (1 + w)
    return min(.01 * strike.growth * (rules.scale * pull * inner + rules.plus) + strike.base, rules.most)


def sent(strike, strength, grounded, rules):
    """(across, up) as they are hit, away from the attacker."""
    if strike.angle != 361:
        angle = np.radians(strike.angle)
    elif not grounded:
        angle = rules.air_angle
    elif strength < rules.flat_below:
        angle = 0.0
    else:
        share = (strength - rules.flat_below) / max(rules.full_from - rules.flat_below, 1e-6)
        angle = np.radians(min(rules.ground_angle * share + 1, rules.ground_angle))
    x, y = strength * rules.speed * np.cos(angle), strength * rules.speed * np.sin(angle)
    if grounded and y < 0:                          # into the ground: back up from it, if it is hard enough to tumble
        return (x, -y * rules.bounce) if strength * rules.stun >= rules.tumble else (x, 0.0)
    return x, y


def together(new, old):
    """The speed after a hit that comes while they are still flying from the last."""
    return tuple(b + a if a * b < 0 else a if abs(a) > abs(b) else b for a, b in zip(new, old))


def ends(x, y, kbx, kby, stun, victim):
    """Which of these flights end past a blast zone. Each argument up to `stun`: one value for each."""
    x, y, kbx, kby = (np.array(v, float) for v in np.broadcast_arrays(x, y, kbx, kby))
    left, right, top, bottom = victim.blast
    vy, out, landed = np.zeros(x.shape), np.zeros(x.shape, bool), np.zeros(x.shape, bool)
    last = np.minimum(np.broadcast_to(stun, x.shape) + AFTER, LONGEST)
    for frame in range(1, int(last.max(initial=0)) + 1):
        vy = np.maximum(vy - victim.gravity, -victim.fall)
        size = np.hypot(kbx, kby)
        keep = np.maximum(size - victim.decay, 0) / np.maximum(size, 1e-9)
        kbx, kby = kbx * keep, kby * keep
        nx, ny = x + kbx, y + vy + kby
        flying = ~out & ~landed & (frame <= last)
        if not flying.any():
            break
        if victim.floor is not None:                # back on the stage: they can tech
            landed |= flying & (y + victim.foot >= -.01) & (ny + victim.foot < 0) & (abs(nx) <= victim.floor)
        x, y = nx, ny
        # Once they can act again they may still come back from below.
        gone = (x < left) | (x > right) | (y > top) & (kby > victim.ko_speed) | (y < bottom) & (frame <= last - AFTER)
        out |= flying & ~landed & gone
    return out


def judge(hits, victim, rules, queue=()):
    """[SURE, MAYBE or None] for each hit: (strike, x, y, side it sends them to, frames from now, on the ground)."""
    if not hits:
        return []
    flights, spans, meteors = [], [], []
    for strike, x, y, side, later, grounded in hits:
        strength = knockback(strike, victim.percent, victim.weight, rules, freshness(queue, strike.move))
        across, up = sent(strike, strength, grounded, rules)
        speed = across * side, up
        size = np.hypot(victim.kbx, victim.kby)
        if size and victim.since + later >= rules.again:
            keep = max(size - victim.decay * later, 0) / size
            speed = together(speed, (victim.kbx * keep, victim.kby * keep))
        size, way = np.hypot(*speed), np.arctan2(speed[1], speed[0])
        across = np.sin(STICKS - way)               # how much of the stick is square to the knockback
        turn = np.radians(victim.di_degrees) * np.sign(across) * across ** 2
        ways = way + np.append(turn, 0.0)
        flights.append((np.full(len(ways), x), np.full(len(ways), y), size * np.cos(ways), size * np.sin(ways),
                        np.full(len(ways), int(strength * rules.stun))))
        spans.append(len(ways))
        # A meteor can be cancelled out of, unlike a spike: never sure.
        meteors.append(not grounded and strike.angle != 361 and rules.meteor_from <= strike.angle <= rules.meteor_to)
    gone = ends(*(np.concatenate(v) for v in zip(*flights)), victim)
    parts = np.split(gone, np.cumsum(spans)[:-1])
    return [SURE if part.all() and not meteor else MAYBE if part.any() else None for part, meteor in zip(parts, meteors)]


def verdict(contacts, strikes, victim, rules, queue=(), chancy=()):
    """{move: SURE or MAYBE} for the moves that could KO.

    contacts: {move: [the hits that connect, for each DI they may choose now]}, each (action, frame, radius, x, y, side,
    frames from now, on the ground). strikes: {action: its hitboxes}, from memory.Melee.charged().
    chancy: the moves whose part is up to chance, so that all of them have to KO.
    """
    asked, hits, seen = [], [], set()               # asked: (move, which DI, which part of the move) of each hit
    for move, paths in contacts.items():
        for path, touching in enumerate(paths):
            for action, frame, radius, *where in touching:
                for strike in out_on(strikes.get(action, ()), frame, radius):
                    part = action, strike.start
                    alike = move, path, part, strike[4:9]
                    if alike in seen:               # the same hit a few frames later: they come in order
                        continue
                    seen.add(alike)
                    asked.append((move, path, part))
                    hits.append((strike, *where))
    found = {}
    for (move, path, part), fate in zip(asked, judge(hits, victim, rules, queue)):
        found.setdefault(move, {}).setdefault(path, {}).setdefault(part, []).append(fate)
    out = {}
    for move, paths in found.items():
        enough = all if move in chancy else any
        # Sure: whichever way they go now, some part of the move KOs, with each of its hitboxes that gets there.
        if len(paths) == len(contacts[move]) and all(
                enough(all(f == SURE for f in fates) for fates in parts.values()) for parts in paths.values()):
            out[move] = SURE
        elif any(f for parts in paths.values() for fates in parts.values() for f in fates):
            out[move] = MAYBE
    return out


def anywhere(strikes, keys, victim, rules, queue, x, y, side, grounded, chancy=()):
    """{move: SURE or MAYBE} for the moves that would KO someone at (x, y) if they hit right now, however far away they are.

    keys: {state: the move it belongs to}, of the moves to look at."""
    contacts = {}
    for state, made in strikes.items():
        if state in keys:
            contacts.setdefault(keys[state], [[]])[0].extend(
                (state, s.start, s.size, x, y, side, 0, grounded) for s in made)
    return verdict(contacts, strikes, victim, rules, queue, chancy)


def out_on(strikes, frame, radius):
    """The hitboxes of a state that are out on a frame and of this size. More than one only if they differ in strength."""
    for near in (0, 1, -1):                         # the frames of some moves are counted from 0
        live = [s for s in strikes if s.start <= frame + near < s.end]
        if live:
            break
    else:
        return []
    off = [abs(s.size - radius) for s in live]
    alike = [s for s, d in zip(live, off) if d <= min(off) + .02]
    return list({(s.damage, s.angle, s.growth, s.fixed, s.base): s for s in alike}.values())


# How many words each command of a move's script takes, from the 10th on.
WORDS = (5, 5, 1, 1, 1, 1, 1, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 1, 1, 1, 7, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
         1, 1, 1, 1, 3, 3, 2, 1, 4)
FOREVER = 10_000


def read_script(word, at, action, move):
    """The hitboxes a move's script makes. word: reads 4 bytes as a number. at: where the script starts."""
    frame, back, live, done = 0, [], {}, []

    def close(box):
        if box in live:
            hit = live.pop(box)
            if hit.start < frame:
                done.append(hit._replace(end=frame))

    for _ in range(600):
        if not 0x80000000 <= at < 0x81800000 or at % 4:
            break
        first = word(at)
        command, rest = first >> 26, first & 0x3FFFFFF
        if command in (0, 8):                       # the end, or wait for the animation to start over
            break
        if command == 1:
            frame += rest
        elif command == 2:
            frame = max(frame, rest)
        elif command == 3:
            back.append([at + 4, rest])
        elif command == 4:
            if not back or len(back[-1]) < 2:
                break
            back[-1][1] -= 1
            if back[-1][1] > 0:
                at = back[-1][0]
                continue
            back.pop()
        elif command in (5, 7):
            if command == 5:
                back.append([at + 8])
            at = word(at + 4)
            continue
        elif command == 6:
            if not back:
                break
            at = back.pop()[0]
            continue
        elif command >= 10:
            if command - 10 >= len(WORDS):
                break
            box = rest >> 23
            if command == 11:
                size, _, knock, base = (word(at + 4 * k) for k in range(1, 5))
                close(box)
                live[box] = Strike(action, frame, FOREVER, box, rest & 0x3FF, knock >> 23, knock >> 14 & 0x1FF,
                                   knock >> 5 & 0x1FF, base >> 23, (size >> 16) / 256, move)
            elif command == 12 and box in live:     # another strength from here on
                hit = live[box]
                close(box)
                live[box] = hit._replace(start=frame, damage=rest & 0x7FFFFF)
            elif command == 13 and box in live:
                hit = live[box]
                close(box)
                live[box] = hit._replace(start=frame, size=(rest & 0x7FFFFF) / 256)
            elif command == 15:
                close(rest)
            elif command == 16:
                for box in list(live):
                    close(box)
            at += 4 * (WORDS[command - 10] - 1)
        at += 4
    return tuple(sorted(done + list(live.values()), key=lambda s: (s.start, s.box)))
