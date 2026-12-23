"""Fox and Falco's Blaster. The shot is a separate object, so it has no recorded hitbox.

Speeds and fire frames were checked against replays. The hit radius is an estimate, and so
is the height of Fox's grounded shot (no replay had one).
"""
from collections import namedtuple

from melee import Character as C

# Fire frames count from the button press. Muzzles are (forward, up) from the character.
Blaster = namedtuple("Blaster", "speed lifetime ground_fire air_fire ground_muzzle air_muzzle")
BLASTERS = {
    C.FOX: Blaster(7.0, 34, 12, 10, (12.0, 8.0), (16.3, 12.4)),
    C.FALCO: Blaster(5.0, 99, 23, 13, (10.6, 8.1), (14.6, 12.8)),
}
RADIUS = 1.0

# Game states: start-up, firing loop, ending.
GROUND = (341, 342, 343)
AIR = (344, 345, 346)
