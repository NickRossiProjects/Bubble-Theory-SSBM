"""Learns hitboxes from the game itself, for moves whose data is missing or estimated, and checks the rest.

Whenever a fighter uses such a move, its hitboxes are read frame by frame, relative to the fighter. Once every
frame of the move has been seen without a gap, it is saved and used from then on.
"""
import json
import math
from pathlib import Path

import melee

import hitdata
import lasers
import moves
import reach

FILE = Path.home() / ".bubble-theory" / "measured.json"
REPORT = FILE.with_name("hitbox-check.txt")
CLOSE = 1.0                    # a recorded circle this near the real one counts as right
FIRST_STATE = 44               # jab; everything before it is movement or being hit
NATURAL = {14, 29, 30, 31, 32, 33, 34, 35, 39, 40}    # standing, falling or crouching: the move ran its course
NOT_ATTACKS = range(70, 341)   # landings, damage, shields, grabs and throws: shared by everyone or not needed


def needed(char, action):
    """Whether the overlay has no hitboxes of its own for this state, or only an estimate."""
    data = reach.move_arrays(char, action)
    return (char, action) in hitdata.ESTIMATED or data is None or not data[6].any()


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
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            for name, states in saved.get("moves", {}).items():
                for action, frames in states.items():
                    self.use(melee.Character[name], int(action), {int(f): tuple(v) for f, v in frames.items()})
            for name, radius in saved.get("radii", {}).items():
                lasers.RADII[melee.Character[name]] = float(radius)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                       # nothing saved yet, or not readable: learn again

    def use(self, char, action, frames):
        old = reach.frames_of(char, action)
        new = rows(frames)
        for f, r in old.items():                       # keep when it can be interrupted, and any later frames
            if f in new:
                new[f]["iasa"] = r["iasa"]
            elif f > max(frames):
                new[f] = dict(r)
        reach.FD.framedata[char][melee.Action(action)] = new
        reach.move_arrays.cache_clear()
        reach.chain_arrays.cache_clear()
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
            if not wanted:
                self.using.pop(key, None)
            else:
                if old is None:
                    old = self.using[key] = {"char": p.character, "action": action, "frame": frame, "frames": {},
                                             "at": (p.position.x, p.position.y), "whole": frame <= 1, "check": check}
                self.watch(old, p, boxes.get(key, ()))
            self.see_shot(p, shots)

    def watch(self, use, p, circles):
        frame, face = p.action_frame, 1 if p.facing else -1
        if frame > use["frame"] + 1:
            use["whole"] = False                       # a frame went by unseen
        use["frame"] = max(use["frame"], frame)
        if frame in use["frames"]:                     # the same frame again, or frozen in hitlag
            return
        x, y = p.position.x, p.position.y
        if math.dist((x, y), use["at"]) > 80:
            use["whole"] = False
        use["frames"][frame] = (round((x - use["at"][0]) * face, 3), round(y - use["at"][1], 3),
                                [[round((cx - x) * face, 3), round(cy - y, 3), round(r, 4)] for cx, cy, r in circles])

    def finish(self, use, then):
        """A move has ended. then: the state that followed it."""
        char, action, frames = use["char"], use["action"], use["frames"]
        live = [f for f, (_, _, circles) in frames.items() if circles]
        if not live:
            return
        if use["check"]:
            self.compare(char, action, frames, live)
        last = hitdata.LAST_HIT.get((char, action))    # cut short, it would look as if the rest had no hitboxes
        complete = max(frames) > last if last else then in NATURAL and max(live) < max(frames)
        if use["whole"] and complete and needed(char, action) and action not in self.known.get(char, {}):
            self.use(char, action, frames)
            self.save()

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
        return "\n".join(lines) + "\n"

    def summary(self):
        left = [k for k in hitdata.LAST_HIT if k[1] not in self.known.get(k[0], {})]
        learned = sum(len(v) for v in self.known.values())
        text = f"{learned} learned from the game. " if learned else ""
        if left:
            names = ", ".join(f"{NAMES.get(c, c.name.title())} {'down air' if a == hitdata.DAIR else 'dash attack'}"
                              for c, a in left)
            text += f"Not exact yet: {names}. Use one once in training mode and it is learned"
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
