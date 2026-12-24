"""Projectiles before they are fired: when, where and how fast each one comes out.

A shot is a separate object, so it has no recorded hitbox. Everything here except the hit radius was measured
from replays: the frame, spawn point, speed and fall repeat exactly. Radii marked "about" are estimates, used
until the game shows the real one (see learn.py).
"""
from collections import namedtuple

from melee import Character as C

# Fire frames count from the button press. Muzzles are (forward, up) from the character. In the air the shot
# starts from where the character was one frame earlier.
Blaster = namedtuple("Blaster", "speed lifetime ground_fire air_fire ground_muzzle air_muzzle")
BLASTERS = {
    C.FOX: Blaster(7.0, 34, 12, 10, (16.47, 7.68), (16.40, 9.59)),
    C.FALCO: Blaster(5.0, 99, 23, 13, (10.58, 8.13), (14.62, 9.32)),
}
RADIUS = 1.0                                   # about
RADII = {}                                     # real ones seen in the game: character -> radius

# Game states: start-up, firing loop, ending.
GROUND = (341, 342, 343)
AIR = (344, 345, 346)

# key: the move's tick. ground, air: (states up to the shot, frames in the last of them). before: starts from
# where the character was a frame earlier. bounce: what it does on the floor.
Thrown = namedtuple("Thrown", "key ground air ground_muzzle air_muzzle ground_speed air_speed fall life radius "
                              "before bounce", defaults=(False, None))
THROWN = {
    C.MARIO: Thrown("neutralb", ((343,), 14), ((344,), 14), (11.70, 7.30), (9.47, 7.23), (1.477, -.296),
                    (1.477, -.296), -.036, 75, 2.4, bounce="ball"),            # radius: about
    C.DOC: Thrown("neutralb", ((343,), 14), ((344,), 14), (11.24, 6.65), (9.04, 6.58), (1.072, -.94),
                  (1.072, -.94), -.04, 75, 3.12, bounce="ball"),
    C.LUIGI: Thrown("neutralb", ((341,), 17), ((342,), 17), (10.84, 6.46), (8.39, 7.82), (1.2, 0.0),
                    (1.2, 0.0), 0.0, 50, 2.0),                                 # radius: about
    C.PIKACHU: Thrown("neutralb", ((341,), 18), ((342,), 18), (7.15, 1.04), (4.15, 1.04), (1.149, -.964),
                      (1.149, -.964), 0.0, 99, 2.3, before=True, bounce="crawl"),    # radius: about
    C.PICHU: Thrown("neutralb", ((341,), 18), ((342,), 18), (7.15, 1.04), (4.15, 1.04), (1.149, -.964),
                    (1.149, -.964), 0.0, 99, 2.3, before=True, bounce="crawl"),      # radius: about
    C.NESS: Thrown("sideb", ((356,), 20), ((357,), 20), (12.02, 3.84), (7.59, -.08), (1.996, -.126),
                   (1.970, -1.539), 0.0, 20, 2.0),                             # radius: about
    # A needle leaves on frame 11 if the button is let go at once. Its height varies by up to 2 units.
    C.SHEIK: Thrown("neutralb", ((341, 342, 344), 4), ((345, 346, 348), 4), (8.0, 8.0), (6.9, 6.2), (4.0, 0.0),
                    (2.828, -2.828), 0.0, 30, 1.2),                            # radius: about
}
WIND_UP = {341: 7, 345: 7}                     # Sheik: frames before the needles can be let go
FASTEST = 1.66                                 # a pill or fireball falls no faster
KEEP = 0.85                                    # speed left after a bounce, both ways
# A Thunder Jolt hops along the floor: its movement on each frame of a hop, which then repeats.
HOP = ((-.35, 2.71), (1.05, 2.52), (1.66, 2.17), (2.17, 1.66), (2.52, 1.05), (2.71, .35), (2.71, -.35),
       (2.52, -1.05), (2.17, -1.66), (1.66, -2.17), (1.05, -2.52), (.35, -2.71), (0.0, 0.0))

# Every projectile these characters have comes from their neutral special.
ONLY_NEUTRAL = {C.FOX, C.FALCO, C.MARIO, C.DOC, C.LUIGI}


def fire_frame(shot, air):
    states, last = shot.air if air else shot.ground
    return sum(WIND_UP.get(s, 0) for s in states[:-1]) + last


def frames_left(shot, action, frame):
    """Frames until a throw already under way lets go, or None if it has, or is another move."""
    for states, last in (shot.ground, shot.air):
        if action == states[-1]:
            return last - frame if frame < last else None
        if action in states[:-1]:
            return max(WIND_UP.get(action, 0) - frame, 1) + last
    return None


def flight(shot, t, x, y, face, air, floor):
    """The shot's path as pieces for Planner.paint_shots. floor: its height, or None over nothing."""
    vx, vy = shot.air_speed if air else shot.ground_speed
    life, pieces = shot.life, []
    while life > 0 and len(pieces) < 120:
        fall = shot.fall if vy > -FASTEST + .001 else 0.0
        n = min(life, max(int((FASTEST + vy) / -fall), 1)) if fall else life     # until it falls at full speed
        landed = False
        if floor is not None and shot.bounce:
            low = floor + (1.5 if shot.bounce == "ball" else 0)
            hit = next((k for k in range(1, n + 1)
                        if y + vy * k + fall * k * (k + 1) / 2 <= low and vy + fall * k < 0), None)
            n, landed = hit or n, bool(hit)
        pieces.append((t, x, y, face * vx, vy, n, shot.radius, fall))
        x, y, vy = x + face * vx * n, y + vy * n + fall * n * (n + 1) / 2, vy + fall * n
        t, life = t + n, life - n
        if life <= 0:
            break
        if not landed:
            vy = max(vy, -FASTEST) if fall else vy
            if fall and vy < -FASTEST + 1.5 * abs(fall):
                vy = -FASTEST
            continue
        if shot.bounce == "ball":
            vx, vy = vx * KEEP, -vy * KEEP
            continue
        for k in range(life):                  # a jolt, from here along the floor
            hx, hy = HOP[k % len(HOP)]
            pieces.append((t + k, x, y, face * hx, hy, 1, shot.radius, 0.0))
            x, y = x + face * hx, y + hy
        break
    return pieces
