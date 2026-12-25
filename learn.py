"""Learns hitboxes from the game itself, for moves whose data is missing or estimated, and checks the rest.

Whenever a fighter uses such a move, its hitboxes are read frame by frame, relative to the fighter. A reading now
and then comes too late for its frame, so what several uses of the move showed is put together. Once every frame
has been seen, the move is saved and used from then on.
"""
import json
import math
import statistics
from pathlib import Path

import melee

import hitdata
import lasers
import moves
import reach

FILE = Path.home() / ".bubble-theory" / "measured.json"
REPORT = FILE.with_name("hitbox-check.txt")
CHECKED = FILE.with_name("checked-moves.json")
AERIALS = range(65, 70)
CLOSE = 1.0                    # a recorded circle this near the real one counts as right
FIRST_STATE = 44               # jab; everything before it is movement or being hit
NATURAL = {14, 29, 30, 31, 32, 33, 34, 35, 39, 40}    # standing, falling or crouching: the move ran its course
NOT_ATTACKS = range(70, 341)   # landings, damage, shields, grabs and throws: shared by everyone or not needed


def needed(char, action):
    """Whether the overlay has no hitboxes of its own for this state, or only an estimate."""
    data = reach.move_arrays(char, action)
    return (char, action) in hitdata.ESTIMATED or data is None or not data[6].any()


def mend(frames):
    """Put right positions that were read before the game had moved the fighter on for that frame.

    frames: {frame: (x, y, circles relative to the fighter)}.
    """
    out = dict(frames)
    for f, (x, y, circles) in frames.items():
        if f - 1 not in frames or f + 1 not in frames:
            continue
        (x0, y0, old), (x1, y1, _) = frames[f - 1], frames[f + 1]
        if math.dist((x, y), (x0, y0)) > .001 or math.dist((x0, y0), (x1, y1)) < .2:
            continue
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        behind = len(circles) == len(old) and all(math.dist(c, o) < .01 for c, o in zip(circles, old))
        out[f] = mx, my, old if behind else [[cx + x - mx, cy + y - my, r] for cx, cy, r in circles]
    return {f: (round(x, 3), round(y, 3), [[round(v, 4) for v in c] for c in circles])
            for f, (x, y, circles) in out.items()}


def rows(frames):
    """{frame: (travelled x, y, circles)} as libmelee-style rows."""
    out, x0, y0 = {}, 0.0, 0.0
    for f in range(1, max(frames) + 1):
        x, y, circles = frames.get(f, (x0, y0, ()))
        out[f] = hitdata.row([tuple(c) for c in circles], x - x0, y - y0)
        x0, y0 = x, y
    return out


NAMES = {melee.Character.DK: "DK"}


class Learner:
    def __init__(self, path=None):
        path = path or FILE
        self.path, self.known, self.using, self.checked = Path(path), {}, {}, {}
        self.parts = {}                                # (character, state) -> the frames seen so far, over several uses
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            for name, states in saved.get("moves", {}).items():
                for action, frames in states.items():
                    if needed(melee.Character[name], int(action)):         # it may have been built in since
                        self.use(melee.Character[name], int(action), {int(f): tuple(v) for f, v in frames.items()})
            for name, radius in saved.get("radii", {}).items():
                lasers.RADII[melee.Character[name]] = float(radius)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                       # nothing saved yet, or not readable: learn again

    def use(self, char, action, frames):
        frames = mend(frames)
        if action in AERIALS:                          # how they drifted is not part of the move
            frames = {f: (0.0, 0.0, circles) for f, (_, _, circles) in frames.items()}
        old = reach.frames_of(char, action)
        new = rows(frames)
        for f, r in old.items():                       # keep how far it travels, when it can be interrupted,
            if f in new:                               # and any later frames
                new[f].update({k: r[k] for k in ("iasa", "locomotion_x", "locomotion_y")})
            elif f > max(frames):
                new[f] = dict(r)
        reach.FD.framedata[char][melee.Action(action)] = new
        reach.move_arrays.cache_clear()
        reach.chain_arrays.cache_clear()
        reach.chain_hits.cache_clear()
        self.known.setdefault(char, {})[action] = frames

    def save(self):
        out = {"moves": {c.name: {str(a): {str(f): v for f, v in frames.items()} for a, frames in states.items()}
                         for c, states in self.known.items()},
               "radii": {c.name: r for c, r in lasers.RADII.items()}}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(out), encoding="utf-8")
        except OSError:
            pass

    def see(self, players, boxes, check=False):
        """players: as in Source.snapshot. boxes: {character key: live hitboxes in stage coordinates}."""
        for key, p, _, shots, *_ in players:
            action, frame = p.action.value, p.action_frame
            old = self.using.get(key)
            if old and (old["action"] != action or old["char"] != p.character or frame < old["frame"]):
                self.finish(old, action)
                old = None
            wanted = action >= FIRST_STATE and action not in NOT_ATTACKS and isinstance(p.action, melee.Action)
            if p.character in reach.FLIGHT and action in reach.FLIGHT_STATES:
                wanted = False                         # worked out from its direction instead
            if not wanted:
                self.using.pop(key, None)
            else:
                if old is None:
                    old = self.using[key] = {"char": p.character, "action": action, "frame": frame, "frames": {},
                                             "at": (p.position.x, p.position.y), "check": check, "jumped": False}
                self.watch(old, p, boxes.get(key, ()))
            self.see_shot(p, shots)

    def watch(self, use, p, circles):
        frame, face = p.action_frame, 1 if p.facing else -1
        use["frame"] = max(use["frame"], frame)
        if frame < 1 or p.hitlag_left > 0 and frame in use["frames"]:
            return
        x, y = p.position.x, p.position.y
        if math.dist((x, y), use["at"]) > 80:
            use["jumped"] = True
        # The last reading of a frame is the safest: the first may come before the game has moved everything.
        use["frames"][frame] = (round((x - use["at"][0]) * face, 3), round(y - use["at"][1], 3),
                                [[round((cx - x) * face, 3), round(cy - y, 3), round(r, 4)] for cx, cy, r in circles])

    def finish(self, use, then):
        """A move has ended. then: the state that followed it."""
        char, action, frames = use["char"], use["action"], use["frames"]
        live = [f for f, (_, _, circles) in frames.items() if circles]
        if use["jumped"]:
            return
        if use["check"] and live:
            self.compare(char, action, mend(frames), live)
        if not (use["check"] or needed(char, action)) or action in self.known.get(char, {}) and not use["check"]:
            return
        part = self.parts.setdefault((char, action), {"frames": {}, "end": None})
        shared = part["frames"].keys() & frames.keys()
        if part["frames"] and not shared:
            return                                     # nothing to line the two uses up by
        if shared:                                     # each use is measured from where it was first seen
            dx, dy = (statistics.median(part["frames"][f][k] - frames[f][k] for f in shared) for k in (0, 1))
            frames = {f: (x + dx, y + dy, circles) for f, (x, y, circles) in frames.items()}
        part["frames"] = {**mend(frames), **part["frames"]}
        if then in NATURAL:                            # it ran its course
            part["end"] = max(part["end"] or 0, max(frames))
        self.settle(char, action, part)
        if use["check"]:
            self.save_checked()

    def missing(self, char, action):
        """Frames of a move not seen yet, or None while it is not known how long it is."""
        part = self.parts.get((char, action))
        last = hitdata.LAST_HIT.get((char, action))
        end = last + 1 if last else part and part["end"]
        return [f for f in range(2, end + 1) if not part or f not in part["frames"]] if end else None

    def settle(self, char, action, part):
        """Take a move into use once all of it has been seen."""
        frames, end = part["frames"], part["end"]
        live = [f for f, (_, _, circles) in frames.items() if circles]
        if not live or self.missing(char, action) != [] or not needed(char, action) or action in self.known.get(char, {}):
            return
        if (char, action) not in hitdata.LAST_HIT and max(live) >= end:
            return
        self.use(char, action, frames)
        self.save()

    def save_checked(self):
        """Everything measured while checking, so that a move that differs need not be done again."""
        out = {}
        for (char, action), part in self.parts.items():
            if any(circles for _, _, circles in part["frames"].values()):
                out.setdefault(char.name, {})[str(action)] = {"ran its course": part["end"], "frames": {
                    str(f): part["frames"][f] for f in sorted(part["frames"])}}
        try:
            CHECKED.parent.mkdir(parents=True, exist_ok=True)
            CHECKED.write_text(json.dumps(out), encoding="utf-8")
        except OSError:
            pass

    def compare(self, char, action, frames, live):
        """How far the recorded hitboxes are from the real ones on each frame they are out."""
        data = reach.move_arrays(char, action)
        there = {int(f): i for i, f in enumerate(data[0])} if data else {}
        worst, missing = 0.0, 0
        for f in live:
            i = there.get(f)
            ours = [] if i is None else [(data[3][i][k], data[4][i][k], data[5][i][k]) for k in range(4) if data[6][i][k]]
            if not ours:
                missing += 1
                continue
            for x, y, r in frames[f][2]:
                worst = max(worst, min(math.dist((x, y), o[:2]) + abs(r - o[2]) for o in ours))
        self.checked[char, action] = (len(live), missing, round(worst, 2))
        try:
            REPORT.parent.mkdir(parents=True, exist_ok=True)
            REPORT.write_text(self.report(), encoding="utf-8")
        except OSError:
            pass

    def wrong(self):
        return [k for k, (_, missing, worst) in self.checked.items() if missing or worst > CLOSE]

    def report(self):
        lines = ["Recorded hitboxes compared with the game's own. Distances are in game units."]
        for (char, action), (n, missing, worst) in sorted(self.checked.items(), key=lambda k: (k[0][0].name, k[0][1])):
            label = moves.move_key(char, (action,)) or melee.Action(action).name.lower()
            state = "ok" if not missing and worst <= CLOSE else "DIFFERS"
            lines.append(f"{state:8}{char.name:13}{label:14}state {action:<5}{n} frames, {missing} not recorded, "
                         f"furthest apart {worst}")
        return "\n".join([*lines, self.summary()]) + "\n"

    def summary(self):
        left = [k for k in hitdata.LAST_HIT if k[1] not in self.known.get(k[0], {})]
        learned = sum(len(v) for v in self.known.values())
        text = f"{learned} learned from the game. " if learned else ""
        if left:
            def name(char, action):
                label = f"{NAMES.get(char, char.name.title())} {'down air' if action == hitdata.DAIR else 'dash attack'}"
                gaps = self.missing(char, action) if (char, action) in self.parts else None
                return label + (f" ({len(gaps)} frames to go)" if gaps else "")

            names = ", ".join(name(c, a) for c, a in left)
            text += f"Not exact yet: {names}. Use each a few times in training mode until it leaves this list"
        else:
            text += "No gaps left that are known"
        if self.checked:
            text += f". {len(self.checked)} checked, {len(self.wrong())} different"
        return text

    def see_shot(self, p, shots):
        """The real size of a projectile that is predicted before it is fired."""
        kind, gun = lasers.THROWN.get(p.character), lasers.BLASTERS.get(p.character)
        if not shots or not (kind or gun):
            return
        speeds = [(gun.speed, 0.0)] if gun else [kind.ground_speed, kind.air_speed]
        for _, _, vx, vy, _, radius, _ in shots:
            if any(abs(abs(vx) - sx) < .02 and (abs(vy - sy) < .02 or (kind and kind.fall)) for sx, sy in speeds):
                if abs(lasers.RADII.get(p.character, 0) - radius) > .01:
                    lasers.RADII[p.character] = round(float(radius), 4)
                    self.save()
                return
