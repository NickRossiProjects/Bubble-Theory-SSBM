"""Which points could a character hit within the next N frames?

A 2D approximation: build movement paths (walk, dash, wavedash, jumps, ledge...), then from
each point on a path where an attack could start, paint that attack's recorded hitboxes.
"""
import copy
import math
from functools import lru_cache

import cv2
import numpy as np
import melee
from melee import Action as A, Character as C

import moves
import stats as stats_module
import hitdata
import lasers as laser_data

FD = melee.FrameData()
hitdata.install(FD.framedata)

OPTIONS = ("dash", "wavedash", "shorthop", "fullhop", "doublejump", "fastfall",
           "platformdrop", "ledge", "specials", "landinglag", "shield", "shieldstun", "float")
ALL = frozenset(OPTIONS)

X_MIN, X_MAX, Y_MIN, Y_MAX = -110.0, 110.0, -60.0, 100.0
CELL = 0.15                      # world units per heatmap pixel
NEVER = 65535

DAMAGED = range(75, 92)
SPECIAL_FALL = (35, 36, 37)
SHIELDING = range(178, 183)
SHIELD_STUN = 181
LEDGE = (252, 253)                # catching and hanging
CATCH_FRAMES = 7
LEDGE_GETUPS = range(254, 260)    # get up, attack and roll; even numbers are the 100%+ versions
LEDGE_JUMPS = (260, 262)          # the climb before a ledge jump leaves the ledge
# Frames before a ledge jump is airborne: (under 100%, 100% and over). Others are estimates.
LEDGE_JUMP_TIME = {C.FOX: (14, 19), C.FALCO: (14, 19), C.SHEIK: (14, 19), C.ZELDA: (14, 19), C.NESS: (14, 19),
                   C.CPTFALCON: (11, 18), C.GANONDORF: (11, 18), C.MARTH: (11, 18), C.ROY: (11, 18), C.DK: (11, 22),
                   C.MARIO: (15, 19), C.DOC: (15, 19), C.LUIGI: (15, 19), C.LINK: (15, 19), C.YLINK: (15, 19),
                   C.PEACH: (10, 19), C.JIGGLYPUFF: (14, 17), C.PIKACHU: (15, 26), C.PICHU: (15, 26),
                   C.YOSHI: (13, 19), C.POPO: (14, 19), C.NANA: (14, 19)}
DEAD = range(0, 11)
HELD = frozenset(range(223, 233)) | frozenset(range(239, 244))     # grabbed or being thrown
SHINE = range(360, 370)
LANDING_SPECIAL_LAG = 10        # after an air dodge
AIRDODGE_X = 2.96               # horizontal speed of a long wavedash
DASH_ATTACK_FROM = 4              # frames of a dash from standing before a dash attack can come out; until then
SMASH_UNTIL = 3                   # a forward smash can
RUN_FROM = 11                     # frames of dashing until it is a run, which can be stopped
STOPPING = 2                      # frames to stop a run: braking, then crouching
# Frames of double jump and air dodge in the quickest ledgedashes of the replays, where it takes longer than the height
# alone would have it.
LEDGEDASH_RISE = {C.FOX: 6, C.FALCO: 8, C.PIKACHU: 6, C.PICHU: 6, C.LUIGI: 10, C.MARIO: 10, C.DOC: 10}
LEDGE_SNAP = 2.3                  # how far below the edge an air dodge can still land on it
DIP = {C.JIGGLYPUFF: 0.0, C.PEACH: 2.5}   # how far below the floor their position gets before they land, as the legs are
DIP_MOST, DIP_USUAL = 8.0, 4.5             # pulled up. The most it can be, and what is usual for everyone else
SAMPLE = 4                      # how often (frames) to try a double jump, fast fall, etc.


def floor_under(p):
    """How high the main floor is from someone in the air, or None if they are not above it.

    Just before landing they are a little below it, and still about to land.
    """
    return None if p.off_stage or p.position.y < -DIP_MOST else -p.position.y


def axes(cell):
    return np.arange(X_MIN, X_MAX + 1e-6, cell), np.arange(Y_MIN, Y_MAX + 1e-6, cell)


def frames_of(char, action_id):
    if char == C.JIGGLYPUFF:
        action_id = moves.REST_ALIASES.get(action_id, action_id)
    try:
        return FD.framedata[char].get(A(action_id)) or {}
    except ValueError:
        return {}


@lru_cache(maxsize=None)
def move_arrays(char, action_id):
    """One game state as arrays: frame numbers, cumulative movement, hitboxes."""
    rows = frames_of(char, action_id)
    idx = sorted(rows)
    if not idx:
        return None
    get = lambda key: np.array([rows[i][key] for i in idx], float)
    hit = np.array([[rows[i][f"hitbox_{k}_status"] for k in range(1, 5)] for i in idx], bool)
    box = lambda name: np.stack([get(f"hitbox_{k}_{name}") for k in range(1, 5)], 1)
    boxes = [box("x"), box("y"), box("size"), hit]
    if action_id in moves.STANDARD_GRABS and char != C.PEACH:
        # The recorded grab boxes are a frame early (Peach's are right): push them back one.
        for a in boxes:
            a[1:] = a[:-1].copy()
            a[0] = 0
    across, up = get("locomotion_x"), get("locomotion_y")
    if char == C.JIGGLYPUFF and action_id == moves.POUND:           # recorded without it
        for k, (dx, dy) in enumerate(zip(moves.POUND_ACROSS, moves.POUND_UP)):
            at = np.array(idx) == moves.POUND_FROM + k
            across[at], up[at] = dx, dy
    return np.array(idx), np.cumsum(across), np.cumsum(up), *boxes


# Fire Fox and Fire Bird fly wherever they are aimed, and the body turns with them. Measured in the game: the speed on
# each frame, the point the body turns about, and the hitbox from there: (along the flight, to its left, radius).
# Fox's was measured along the ground, at 46 degrees and straight up. Falco's only straight up, so his point is Fox's.
FLIGHT_STATES = (355, 356)
FLIGHT = {C.FOX: ((3.8,) * 4 + tuple(3.7 - .1 * k for k in range(26)), (.035, 7.945), (3.775, -2.635, 3.9997)),
          C.FALCO: ((4.2,) * 3 + tuple(4.03 - .17 * k for k in range(19)), (.035, 7.945), (4.385, -1.325, 3.9997))}


def flight(p):
    """The rest of a Fire Fox or Fire Bird in the direction it is really going, like move_arrays, or None."""
    if p.character not in FLIGHT or p.action.value not in FLIGHT_STATES:
        return None
    along = np.array([1.0, 0.0])
    if p.action.value == 356:
        along = np.array([p.speed_air_x_self * (1 if p.facing else -1), p.speed_y_self], float)
        if np.hypot(*along) < .5:
            return None
        along /= np.hypot(*along)
    speeds, (px, py), (a, b, r) = FLIGHT[p.character]
    far, n = np.cumsum(speeds), len(speeds)
    x, y = px + a * along[0] - b * along[1], py + a * along[1] + b * along[0]
    only = lambda v: np.tile([v, 0.0, 0.0, 0.0], (n, 1))
    return (np.arange(1, n + 1), far * along[0], far * along[1], only(x), only(y), only(r),
            np.tile([True, False, False, False], (n, 1)))


@lru_cache(maxsize=None)
def chain_arrays(char, chain):
    """Join the states of a chain: time offsets (from 1), movement, hitboxes."""
    parts, t0, x0, y0 = [], 0, 0.0, 0.0
    for entry in chain:
        if isinstance(entry, tuple) and entry[0] == "wait":
            t0 += entry[1]
            continue
        action_id, last = entry if isinstance(entry, tuple) else (entry, 10_000)
        data = move_arrays(char, action_id)
        if data is None:
            continue
        idx, lx, ly, hx, hy, r, hit = data
        keep = idx <= last
        idx, lx, ly, hx, hy, r, hit = (a[keep] for a in (idx, lx, ly, hx, hy, r, hit))
        parts.append((t0 + idx - idx[0] + 1, x0 + lx, y0 + ly, hx, hy, r, hit))
        t0 += idx[-1] - idx[0] + 1
        x0, y0 = x0 + lx[-1], y0 + ly[-1]
    if not parts:
        return None
    out = tuple(np.concatenate([p[i] for p in parts]) for i in range(7))
    return out if out[6].any() else None


CHARGE_STATES, CHARGE = (353, 354), 42       # Fire Fox and Fire Bird before they go, and how long that takes


def aimed(char, floor, up_only):
    """Every way a Fire Fox or Fire Bird could still go: hitboxes like hits_of, for someone facing right."""
    speeds, (px, py), (a, b, r) = FLIGHT[char]
    far, out = np.cumsum(speeds), []
    for angle in np.radians(range(0 if up_only else -90, 91, 10)):
        cos, sin = math.cos(angle), math.sin(angle)
        up = far * sin if floor is None else np.maximum(far * sin, floor)          # along the floor once it is reached
        out.append((np.arange(1, len(far) + 1), far * cos + px + a * cos - b * sin, up + py + a * sin + b * cos))
    frame, forward, up = (np.concatenate(v) for v in zip(*out))
    return frame, forward, up, np.full(len(frame), r), False


@lru_cache(maxsize=None)
def tilts(char, chain):
    """A move that can be tilted, at each angle, as hitboxes like hits_of. Any other move: just as it is."""
    states, _, degrees = moves.TILTED.get(char, ((), 0, ()))
    data = chain_arrays(char, chain)
    if data is None or chain[0] not in states:
        return () if data is None else (hits_of(data),)
    return tuple(hits_of(tilt(data, math.radians(d))) for d in degrees)


def tilt(data, angle):
    """The same move with the way up leaning forward."""
    return (data[0], data[1] + data[2] * math.sin(angle), data[2] * math.cos(angle), *data[3:])


GLIDE_TOP, GLIDE_FRAMES = 20, 60
RUSH = 4.5                      # units per frame that only a move itself can give


@lru_cache(maxsize=64)
def glide(friction, walk):
    """How far a speed along the ground carries: a row for every half unit per frame from -10 to 10, a column per frame."""
    v = np.arange(-GLIDE_TOP, GLIDE_TOP + 1) / 2
    out = np.zeros((len(v), GLIDE_FRAMES + 1))
    for k in range(1, GLIDE_FRAMES + 1):
        v = np.sign(v) * np.maximum(np.abs(v) - friction * np.where(np.abs(v) > walk, 2, 1), 0)
        out[:, k] = out[:, k - 1] + v
    return out


def still(data):
    """Whether a move's animation leaves them where they are."""
    return bool(max(np.abs(data[1]).max(), np.abs(data[2]).max()) < 0.5)


def hits_of(data):
    """The hitboxes of a move as one list each: frame, forward, up and radius. And whether it slides along the ground,
    which it does unless its animation moves it."""
    offset, lx, ly, hx, hy, r, hit = data
    frame, box = np.nonzero(hit)
    return (offset[frame], lx[frame] + hx[frame, box], ly[frame] + hy[frame, box], r[frame, box],
            still(data))


_spare = []          # cleared canvases kept for reuse: allocating them was most of the work
ROUND_WINDOW = 12    # up to this many frames ahead every circle is drawn truly round


class Canvas:
    """Earliest hit frame for every hitbox centre, one layer per hitbox radius."""

    source = None            # what is painted next: see Listed
    tell = None

    def __init__(self, window, cell):
        self.window, self.cell = window, cell
        self.xs, self.ys = axes(cell)
        self.shape = (len(self.ys), len(self.xs))
        self.max_r = int(round(18 / cell))
        self.round = window <= ROUND_WINDOW
        self.used, self.touched, self.waiting = set(), [], []
        self.box = [self.shape[0], 0, self.shape[1], 0]      # rows and columns painted
        self.layers = None
        if self.round:
            return
        size = (self.max_r + 1) * self.shape[0] * self.shape[1]
        try:
            self.layers = _spare.pop()
        except IndexError:
            self.layers = None
        if self.layers is None or self.layers.size != size:
            self.layers = np.full(size, NEVER, np.uint16)

    def add(self, x, y, r, t):
        if self.round:                      # put in place all together, in grid()
            self.waiting.append((x, y, r, t))
            return
        flat, px, py, pr, t = self.place(x, y, r, t)
        if not flat.size:
            return
        self.touched.append(flat)
        np.minimum.at(self.layers, flat, t)
        box = self.box
        self.box = [min(box[0], int(py.min())), max(box[1], int(py.max()) + 1),
                    min(box[2], int(px.min())), max(box[3], int(px.max()) + 1)]
        self.used.update(np.flatnonzero(np.bincount(pr, minlength=1)).tolist())

    def place(self, x, y, r, t):
        """Pixels for hitboxes in game units: (position in the layers, column, row, radius, frame), inside the canvas."""
        px = np.rint((x - X_MIN) / self.cell).astype(np.int64)
        py = np.rint((y - Y_MIN) / self.cell).astype(np.int64)
        pr = np.clip(np.rint(r / self.cell).astype(np.int64), 1, self.max_r)
        h, w = self.shape
        ok = (px >= 0) & (px < w) & (py >= 0) & (py < h)
        px, py, pr = px[ok], py[ok], pr[ok]
        return (pr * h + py) * w + px, px, py, pr, t[ok].astype(np.uint16)

    def grid(self):
        """Grow each centre to its radius, largest first, a pixel at a time.

        Only the painted part of the world is processed. The canvas is used up afterwards.
        """
        full = np.full(self.shape, NEVER, np.uint16)
        if self.round:
            if self.waiting:
                self._circles(full)
            return full
        top = max(self.used, default=0)
        if top:
            h, w = self.shape
            y0, y1, x0, x1 = self.box
            y0, y1 = max(y0 - top, 0), min(y1 + top, h)
            x0, x1 = max(x0 - top, 0), min(x1 + top, w)
            layers = self.layers.reshape((self.max_r + 1,) + self.shape)[:, y0:y1, x0:x1]
            kernels = (cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)),
                       cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)))
            out = np.full((y1 - y0, x1 - x0), NEVER, np.uint16)
            for r in range(top, 0, -1):
                if r in self.used:
                    np.minimum(out, layers[r], out=out)
                out = cv2.erode(out, kernels[r % 2], borderType=cv2.BORDER_CONSTANT,
                                borderValue=NEVER)
            full[y0:y1, x0:x1] = out
        for flat in self.touched:
            self.layers[flat] = NEVER
        _spare.append(self.layers)
        self.layers = None
        return full

    def _circles(self, out):
        """Paint a disc per hitbox, latest frame first so that earlier ones end up on top.

        All the discs of one size and frame go in one call. A call each was the slowest part, and
        with two characters worked out side by side the calls kept interrupting one another.
        """
        flat, *_, t = self.place(*(np.concatenate(v) for v in zip(*self.waiting)))
        if not flat.size:
            return
        order = np.lexsort((t, flat))                       # each disc once, at its earliest
        flat, t = flat[order], t[order]
        first = np.ones(len(flat), bool)
        first[1:] = flat[1:] != flat[:-1]
        flat, t = flat[first], t[first]
        r, y, x = np.unravel_index(flat, (self.max_r + 1,) + self.shape)
        top = int(r.max())
        y0, x0 = int(y.min()) - top, int(x.min()) - top
        small = np.full((int(y.max()) + top + 1 - y0, int(x.max()) + top + 1 - x0), 255, np.uint8)
        order = np.lexsort((-t.astype(int), r))
        r, t, x, y = r[order], t[order].astype(np.uint8), x[order] - x0, y[order] - y0
        dots = np.stack([x, y], 1).astype(np.int32).reshape(-1, 1, 1, 2)
        starts = np.flatnonzero(np.r_[True, (r[1:] != r[:-1]) | (t[1:] != t[:-1])])
        groups = [(int(t[i]), int(r[i]), i, j) for i, j in zip(starts, np.r_[starts[1:], len(r)])]
        for when, size, i, j in sorted(groups, key=lambda g: -g[0]):
            cv2.polylines(small, list(dots[i:j]), True, when, 2 * rim(size)[0])      # a thick dot is a disc
        # Those discs have flat sides with a point in the middle. The few pixels that make them look round:
        at, flat = y * small.shape[1] + x, small.ravel()
        for size in np.unique(r).tolist():
            i, j = np.searchsorted(r, (size, size + 1))
            _, dy, dx = rim(size)
            spots = at[i:j, None] + (dy * small.shape[1] + dx)
            when = np.broadcast_to(t[i:j, None], spots.shape)
            later = flat[spots] > when
            flat[spots[later]] = when[later]                    # latest first, so the earliest is what stays
        top, left = max(y0, 0), max(x0, 0)
        place = out[top:y0 + small.shape[0], left:x0 + small.shape[1]]
        small = small[top - y0:, left - x0:][:place.shape[0], :place.shape[1]]
        np.copyto(place, small, where=small < 255)


@lru_cache(maxsize=None)
def rim(r):
    """The biggest thick dot that fits in a smoothly drawn circle, and offsets (y, x) of the pixels it leaves out."""
    good = np.zeros((2 * r + 5, 2 * r + 5), np.uint8)
    cv2.circle(good, ((r + 2) * 16, (r + 2) * 16), r * 16, 1, -1, cv2.LINE_8, 4)             # 1/16 pixel
    for size in range(r, 0, -1):
        dot = np.zeros_like(good)
        cv2.polylines(dot, [np.array([[[r + 2, r + 2]]], np.int32)], True, 1, 2 * size)
        if (dot <= good).all():
            break
    y, x = np.nonzero(good > dot)
    return size, y - r - 2, x - r - 2


class Planner:
    """Collects (start time, position, facing) for each kind of attack, then paints them."""

    def __init__(self, player, stats, window, enabled, canvas):
        self.p, self.s, self.window, self.on, self.canvas = player, stats, window, enabled, canvas
        self.grab_canvas = None
        self.stun = 0
        self.edges = None                   # (left, right) of the surface underfoot
        self.drops = set()                  # places already walked or slid off
        self.off = frozenset()              # moves switched off
        self.face = 1 if player.facing else -1
        # Long windows are sampled more coarsely to keep up with the game.
        self.sample = max(SAMPLE, window // 5)
        self.step = max(window // 5, 1)    # and the end of a double jump that is an animation
        self.snap = max(1.5, window / 12)          # start positions this close are merged
        self.ground = {}                   # kind -> {(x, y, face): earliest start}
        self.paths = []                    # positions on every frame of each way through the air
        self.spans = {}                    # kind -> [(path, first frame, end, face, floor)]
        self._air = {}                     # kind -> the starts worked out from those

    # -- movement ------------------------------------------------------------

    def midair_jump(self, jumps):
        """The speed of a midair jump on its first frame, with this many left. Jigglypuff's and Kirby's get weaker."""
        s = self.s
        if not s.air_jumps:
            return s.full_vy * s.dj_mult - s.gravity
        used = min(max(s.max_jumps - 1 - jumps, 0), len(s.air_jumps) - 1)
        return s.air_jumps[used] - s.gravity

    def fly(self, x, y, vx, vy, t0, drift, floor, fast_at=None, jump_at=None, floating=False, jump_speed=0.0,
            leaving=False, curve=(), broken=None):
        """Positions from frame t0 to the end of the window, and the landing frame.

        leaving: a jump off the ground, whose first frame has the full speed of the jump.
        curve: speeds up on each frame from jump_at on, for a jump that is an animation. broken: the frame after which an
        attack ends it.
        """
        s, W = self.s, self.window         # plain numbers in lists: this loop runs for every jump, on every frame
        accel, cap, rub = s.air_accel, s.air_speed, s.air_friction
        gravity, fall, fast_fall = s.gravity, -s.fall, -s.fast_fall
        path, landed, start = [(x, y)] * (min(t0, W) + 1), None, t0 + 1
        if leaving and start <= W:
            x, y, start = x + vx, y + vy, start + 1
            path.append((x, y))
        for t in range(start, W + 1):
            if jump_at == t:
                vx = drift * s.jump_x_air
            if drift and vx * drift < cap:
                vx = drift * min(vx * drift + accel, cap)
            else:                          # faster than drifting could make it, as after a dash: it wears off slowly
                least = cap if drift else 0.0
                vx = max(vx - rub, least) if vx > 0 else min(vx + rub, -least)
            if floating:
                vy = 0.0
            elif curve and jump_at <= t < jump_at + len(curve) and (broken is None or t <= broken):
                vy = curve[t - jump_at]
            elif jump_at == t:
                vy = jump_speed
            elif fast_at is not None and t >= fast_at and vy <= 0:
                vy = fast_fall
            else:
                vy = max(vy - gravity, fast_fall if vy < fall else fall)
            x, y = x + vx, y + vy
            if floor is not None and y <= floor and vy <= 0:
                path.append((x, max(y, floor - DIP.get(self.p.character, DIP_USUAL))))      # an attack still hits here
                path += [(x, floor)] * (W - t)
                landed = t
                break
            path.append((x, y))
        return np.array(path, float), landed

    # -- edges ---------------------------------------------------------------

    def off_edge(self, x):
        return self.edges is not None and not self.edges[0] <= x <= self.edges[1]

    def below(self):
        """What there is to land on under a platform: the main floor, at height 0."""
        return -self.p.position.y if self.p.position.y > 1 else None

    def fall_off(self, x, y, v, t, face):
        """Walked or slid off: airborne at once, lag gone, double jump kept."""
        key = (round(x / 4), t // 3, v > 0, face)
        if t >= self.window or key in self.drops:
            return
        self.drops.add(key)
        v = max(-self.s.air_speed, min(self.s.air_speed, v))       # unlike a jump, a fall keeps no more than this
        for drift in (-1, 0, 1):
            self.airborne(x, y, v, 0.0, t, self.below(), self.s.max_jumps - 1, face, drift)

    def rubbed(self, v):
        """A speed on the ground after another frame of friction."""
        return math.copysign(max(abs(v) - self.s.friction * (2 if abs(v) > self.s.walk else 1), 0.0), v)

    def slide(self, x, v, start, end):
        """A slide with friction. (frame, x, speed) where it leaves the surface, or None."""
        if self.edges is None:
            return None
        for t in range(start + 1, min(end, self.window) + 1):
            v = self.rubbed(v)
            if v == 0:
                return None
            x += v
            if self.off_edge(x):
                return t, x, v
        return None

    @staticmethod
    def after(speed):
        """The speed they go on with. Next to nothing is left of a rush such as Illusion once it is over."""
        return speed if abs(speed) <= RUSH else speed * 0.1

    def add_ground(self, kind, t, x, y, face, v=0.0):
        """v: the speed they still have along the ground, which most attacks go on sliding with."""
        if t >= self.window:
            return
        v = round(v * 2) / 2                   # nearly the same is drawn as one
        table = self.ground.setdefault(kind, {})
        key = (round(x / self.snap), round(y / self.snap), face, round(v / 2))
        if key not in table or t < table[key][0]:
            table[key] = (t, x, y, face, v)

    def add_air(self, kind, path, times, face, floor):
        if len(times):
            self.spans.setdefault(kind, []).append((len(self.paths), times[0], times[-1] + 1, face, floor))
            self.paths.append(path)

    def air(self, kind="air"):
        """Where in the air an attack could start: [(start, path, face, floor)], each place once, at its earliest.

        All the paths are gone through together, which is much quicker than frame by frame.
        """
        if kind not in self._air:
            self._air[kind] = self._starts(self.spans[kind]) if kind in self.spans else []
        return self._air[kind]

    def _starts(self, spans):
        index, first, end, face, floor = zip(*spans)
        index, face = np.array(index), np.array(face)
        ground = np.array([-np.inf if f is None else f for f in floor])[:, None]
        path = np.array([self.paths[i] for i in index])               # (spans, frames, 2)
        t = np.arange(self.window)
        first, end = np.array(first)[:, None], np.array(end)[:, None]
        used = (t >= first) & (t < end)
        if self.window > ROUND_WINDOW:      # long windows: every other take-off looks the same
            used &= (t - first) % 2 == 0
        here, step = path[:, :-1], np.diff(path, axis=1)
        # Landed (a jump leaving the floor is still rising).
        landed = used & (here[..., 1] <= ground) & (path[:, 1:, 1] <= here[..., 1]) & (t > 0)
        used &= ~np.logical_or.accumulate(landed, axis=1)
        n, t = np.nonzero(used)
        if not len(n):
            return []
        place = np.concatenate([np.rint(here[n, t] / self.snap), np.rint(step[n, t] * 2), face[n, None]], 1)
        order = np.lexsort((t, *place.T))                             # stable: ties keep the path found first
        place = place[order]
        new = np.r_[True, (place[1:] != place[:-1]).any(1)]
        keep = np.sort(order[new])
        n, t = n[keep], t[keep]
        return list(zip(t.tolist(), index[n].tolist(), face[n].tolist(), [floor[i] for i in n.tolist()]))

    def landing(self, move, landed):
        """Frames after touching down before anything can start. move: (action, frame) of the aerial in progress."""
        if "landinglag" not in self.on:
            return 0
        lag = self.s.land
        own = move and moves.landing_lag(self.p.character, move[0], move[1] + landed)
        if own:
            lag = getattr(self.s, own[0])
            lag = max(int(lag / 2), 1) if own[1] else lag            # assumes an L-cancel
        return max(int(lag) - 1, 0)                                  # touching down is the first of them

    def airborne(self, x, y, vx, vy, t0, floor, jumps, face, drift, act_from=None, move=None, jump_wait=1, leaving=False,
                 risen=0):
        """Everything from an airborne state: aerials, double jump, fast fall, landing.

        jump_wait: the first frame a midair jump can come out, if it is later than anything else.
        risen: frames already spent in a double jump that is an animation.
        """
        act_from = t0 if act_from is None else act_from
        W = self.window
        curve = moves.JUMP_ANIMATION.get(self.p.character, ())
        variants = self.rising(1 - risen, act_from, curve) if risen else [{}]
        if curve and "doublejump" in self.on and jumps > 0:
            for t in range(act_from + 1, W, self.sample):
                variants += self.rising(t, t, curve)
        elif "doublejump" in self.on and jumps > 0:
            speed = self.midair_jump(jumps)
            variants += [{"jump_at": t, "jump_speed": speed} for t in range(max(act_from + 1, jump_wait), W, self.sample)]
        if "fastfall" in self.on and not risen:
            variants += [{"fast_at": t} for t in range(t0 + 1, W, self.sample)]
        for extra in variants:
            path, landed = self.fly(x, y, vx, vy, t0, drift, floor, leaving=leaving, **extra)
            ground, own = floor, self.edges is not None and floor == 0.0
            if own and landed is not None and self.off_edge(path[landed][0]):
                ground, own = self.below(), False          # past the edge: keep falling
                path, landed = self.fly(x, y, vx, vy, t0, drift, ground, leaving=leaving, **extra)
            first, broken = max(act_from, extra.get("jump_at", act_from)), extra.get("broken")
            if broken is not None:                             # only for the attacks that end the jump there
                self.add_air("air", path, range(max(first, broken), min(broken + self.step, landed or W)), face, ground)
                continue
            if not extra.get("curve"):
                self.add_air("air", path, range(first, landed or W), face, ground)
            left = None
            if landed is not None:                                 # a double jump ends the aerial
                lag = self.landing(move if extra.get("jump_at", W) >= landed else None, landed)
            if own and landed is not None and landed > t0:         # the landing may slide off
                left = self.slide(path[landed][0], path[landed][0] - path[landed - 1][0],
                                  landed, landed + lag)
                if left:
                    self.fall_off(left[1], ground, left[2], left[0], face)
            if landed is not None and not left:
                x1, y1 = path[landed][0], ground
                v = x1 - path[landed - 1][0] if landed > t0 else 0.0
                for _ in range(min(lag, W - landed)):              # sliding all the while
                    v = self.rubbed(v)
                    x1 += v
                for turn, f in ((0, face), (1, -face)):
                    self.add_ground("stand", landed + lag + turn, x1, y1, f, v)
        if "float" in self.on and self.p.character == C.PEACH:
            path, _ = self.fly(x, y, vx, 0.0, t0, drift, None, floating=True)
            self.add_air("float", path, range(act_from, W), face, None)

    def rising(self, start, act_from, curve):
        """Ways through a double jump that is an animation: all of it, and ended by an attack at different points."""
        whole = {"jump_at": start, "curve": curve}
        out = [whole]
        for t in range(max(start, act_from), self.window, self.step):
            out.append({**whole, "broken": t})
            if "fastfall" in self.on and t >= start and t - start < len(curve) and curve[t - start] <= 0:
                out.append({**whole, "broken": t, "fast_at": t + 1})
        return out

    def carried_on(self, action, floor):
        """Where an aerial in progress can still go, drifting and fast falling: (starts, paths) for paint_aerial."""
        p, paths = self.p, []
        for drift in (-1, 0, 1):
            fly = lambda **more: paths.append(self.fly(0, 0, p.speed_air_x_self, p.speed_y_self, 0, drift, floor, **more)[0])
            fly()
            if "fastfall" in self.on:
                top = max(math.ceil(p.speed_y_self / self.s.gravity), 0) + 1        # not before the top of the jump
                for t in range(top, self.window, 2):
                    fly(fast_at=t)
            if p.character == C.PEACH and action in moves.FLOAT_AERIALS and "float" in self.on:
                fly(floating=True)
        return [(0, k, self.face, floor) for k in range(len(paths))], np.array(paths)

    def hops(self):
        """Upward speed of each kind of ground jump that is switched on."""
        return [vy for option, vy in (("shorthop", self.s.hop_vy), ("fullhop", self.s.full_vy))
                if option in self.on]

    def jumps_from_ground(self, x, y, vx, t0, floor, face, squat=None):
        """Jumpsquat starting at frame t0, sliding along, then a short or full hop. squat: what is left of it."""
        s = self.s
        leave = t0 + (s.squat if squat is None else squat)
        if leave >= self.window:
            return
        if squat is None:
            vx = max(-s.run, min(s.run, vx))
        for t in range(t0 + 1, leave + 1):
            vx = self.rubbed(vx)
            x += vx
            if self.off_edge(x):
                self.fall_off(x, y, vx, t, face)
                return
        for drift in (-1, 0, 1):
            speed = max(-s.jump_x_max, min(s.jump_x_max, vx * s.jump_carry + drift * s.jump_x))
            for vy in self.hops():
                self.airborne(x, y, speed, vy, leave, floor, s.max_jumps - 1, face, drift, leaving=True)

    def wavedash(self, x, y, t0, face, directions=(-1, -0.5, 0.5, 1), speed=0.0):
        """speed: what they have on the ground before it, for the slide during jumpsquat."""
        land = t0 + self.s.squat
        free = land + (LANDING_SPECIAL_LAG if "landinglag" in self.on else 1)
        speed = max(-self.s.run, min(self.s.run, speed))
        for _ in range(self.s.squat if speed else 0):
            speed = self.rubbed(speed)
            x += speed
        if self.off_edge(x):
            return
        for direction in directions:
            pos, v = x, AIRDODGE_X * direction
            for t in range(land + 1, self.window):
                v = self.rubbed(v)
                pos += v
                if self.off_edge(pos):
                    self.fall_off(pos, y, v, t, face)
                    break
                if t >= free:
                    for turn, f in ((0, face), (1, -face)):
                        self.add_ground("stand", t + turn, pos, y, f, v)

    def dash(self, x, y, t0, direction, floor=None, speed=None):
        """speed: what they already have that way if they are dashing or running, or None if it is a new dash."""
        s = self.s
        turn = 0 if direction == self.face else 1
        new = speed is None
        first = t0 + turn                      # a new dash does not move on its first frame, or do anything yet
        pos, v = x, s.dash if new else max(min(s.dash, s.run), speed)
        for t in range(first + new, self.window):
            done = t - first                   # frames of the dash so far
            if done > 1 or not new:
                if t > first:
                    v = min(s.run, v + s.dash_accel) if v < s.run else max(s.run, v - s.friction)
                    pos += v * direction
            if self.off_edge(pos):
                self.fall_off(pos, y, v * direction, t, direction)
                break
            self.add_ground("dash", t, pos, y, direction)
            age = done if new else done + self.p.action_frame + (99 if self.p.action == A.RUNNING else 0)
            if not new or turn or done >= DASH_ATTACK_FROM:
                self.add_ground("dashattack", t, pos, y, direction)
            if age <= SMASH_UNTIL and not turn:
                self.add_ground("fsmash", t, pos, y, direction)
            if age > RUN_FROM and (t - t0) % self.sample == 0 and t > t0:
                self.stop(t, pos, v * direction, y, direction, STOPPING)
            self.add_ground("shield", t + 1, pos + self.rubbed(v) * direction, y, direction,       # out of jumpsquat
                            self.rubbed(v) * direction)
            if (t - t0) % self.sample == 2:
                self.jumps_from_ground(pos, y, v * direction, t,
                                       y - self.p.position.y if floor is None else floor,
                                       direction)

    def walk(self, t0):
        """Standing still, or walking either way."""
        s = self.s
        for drift in (-1, 0, 1):
            x, v = 0.0, self.after(self.p.speed_ground_x_self)
            for t in range(self.window):
                if self.off_edge(x):
                    self.fall_off(x, 0.0, v, t, self.face)
                    break
                if t >= t0:
                    for turn, f in ((0, self.face), (1, -self.face)):
                        self.add_ground("stand", t + turn, x, 0, f, v)
                    self.add_ground("fsmash", t, x, 0, -self.face, v)
                if drift and v * drift < s.walk:                 # the game's own rule: slower the closer to full speed
                    ahead = v * drift
                    v = drift * min(ahead + s.walk_start * ((1 - ahead / s.walk) / 2 if ahead > 0 else 1), s.walk)
                else:
                    v = self.rubbed(v)
                x += v

    def stop(self, t0, x, v, y, face, wait):
        """What needs standing still, `wait` frames after starting to slow down on frame t0."""
        for t in range(t0 + 1, self.window):
            v = self.rubbed(v)
            x += v
            if self.off_edge(x):
                self.fall_off(x, y, v, t, face)
                break
            if t >= t0 + wait:
                self.add_ground("stand", t, x, y, face, v)
                self.add_ground("fsmash", t, x, y, -face, v)

    def on_ground(self, t0, shielding):
        p, s = self.p, self.s
        floor = 0.0
        speed = self.after(p.speed_ground_x_self)
        going, running = p.action in (A.DASHING, A.RUNNING), p.action == A.RUNNING
        if shielding:
            self.add_ground("shield", t0, 0, 0, self.face)
            release = t0 + 15
            for turn, f in ((0, self.face), (1, -self.face)):
                self.add_ground("stand", release + turn, 0, 0, f)
        else:
            if going:
                self.stop(t0, 0.0, speed, 0.0, self.face, STOPPING + (0 if running else max(RUN_FROM - p.action_frame, 0)))
                if not running:                                   # turned around, and then let go of the stick
                    self.stop(t0, 0.0, speed, 0.0, -self.face, 1)
            else:
                self.walk(t0)
            if going and "dash" not in self.on:                   # only what comes out right now
                for kind in ("dash", "dashattack"):
                    self.add_ground(kind, t0, 0.0, 0.0, self.face)
            elif "dash" in self.on:
                for direction in (self.face, -self.face):
                    ahead = direction == self.face
                    if running and not ahead:                     # a run has to be stopped before turning back
                        continue
                    self.dash(0.0, 0.0, t0, direction, None if self.edges is None else 0.0,
                              max(speed * direction, 0.0) if going and ahead else None)
        self.jumps_from_ground(0.0, 0.0, speed, t0, floor, self.face)
        if "wavedash" in self.on:
            self.wavedash(0.0, 0.0, t0, self.face, speed=speed)
        if "platformdrop" in self.on and p.position.y > 1:
            for drift in (-1, 0, 1):
                self.airborne(0.0, -1.0, speed, -0.5, t0 + 1, -p.position.y,
                              s.max_jumps - 1, self.face, drift, act_from=t0 + 2)

    def after_ledge(self, t, x, y):
        """Everything from standing on the stage once a ledge option has finished."""
        for turn, f in ((0, self.face), (1, -self.face)):
            self.add_ground("stand", t + turn, x, y, f)
        if t >= self.window:
            return
        self.jumps_from_ground(x, y, 0.0, t, y, self.face)
        if "wavedash" in self.on:
            self.wavedash(x, y, t, self.face)
        if "dash" in self.on:
            for direction in (-1, 1):
                self.dash(x, y, t, direction, floor=y)

    def ledge_jump(self, leave):
        """Airborne from just inside the ledge, where the climb ends. Stage ledges are at height 0."""
        s, f = self.s, self.face
        top = max(-self.p.position.y, 0.0)
        for drift in (-1, 0, 1):
            self.airborne(f * 1.3, top - 1.0, f * s.ledge_vx, s.ledge_vy, leave, top,
                          s.max_jumps - 1, f, drift, leaving=True)

    def ledgedash(self, t0):
        """Let go, double jump, air dodge onto the stage and slide. Checked against a thousand of them in replays."""
        s = self.s
        top = max(-self.p.position.y, 0.0)
        curve = moves.JUMP_ANIMATION.get(self.p.character)
        height, vy, frames = -s.gravity, self.midair_jump(s.max_jumps - 1), 0
        while height < top - LEDGE_SNAP:
            if frames == len(curve) if curve else vy <= 0:
                return                     # the double jump alone does not clear the ledge
            height, vy, frames = height + (curve[frames] if curve else vy), vy - s.gravity, frames + 1
        land = t0 + 1 + max(frames + 1, LEDGEDASH_RISE.get(self.p.character, 0))      # and a frame of the air dodge
        free = land + (LANDING_SPECIAL_LAG if "landinglag" in self.on else 1)
        # Short, middling and long, and one that rose a little longer and got further in.
        for x, v, late in ((3.0, 0.0, 0), (5.0, 1.0, 0), (7.0, 2.0, 0), (10.0, 2.0, 4)):
            for t in range(land + late + 1, self.window):
                v = self.rubbed(v)
                x += v
                if t >= free + late:
                    for turn, f in ((0, self.face), (1, -self.face)):
                        self.add_ground("stand", t + turn, x * self.face, top, f, v * self.face)

    def on_ledge(self, t0):
        p, s, f = self.p, self.s, self.face
        slow = p.percent >= 100
        attack = chain_arrays(p.character, (256 if slow else 257,))
        if attack is not None and self.allows((256,)):
            self.paint_fixed(attack, [(t0, 0.0, 0.0, f)])
            idx, lx, ly = attack[:3]
            self.after_ledge(t0 + int(idx[-1]), f * lx[-1], ly[-1])
        for action_id in ((254, 258) if slow else (255, 259)):      # get up, roll
            data = move_arrays(p.character, action_id)
            if data is not None:
                idx, lx, ly = data[:3]
                self.after_ledge(t0 + len(idx), f * lx[-1], ly[-1])
        # Let go (and fall a frame), ledge jump, or ledgedash.
        for drift in (-1, 0, 1):
            self.airborne(0.0, -s.gravity, 0.0, -s.gravity, t0 + 1, None, s.max_jumps - 1, f, drift)
        self.ledge_jump(t0 + self.ledge_jump_time())
        if "wavedash" in self.on and "doublejump" in self.on:
            self.ledgedash(t0)

    def ledge_jump_time(self):
        return LEDGE_JUMP_TIME.get(self.p.character, (14, 19))[self.p.percent >= 100]

    def finish_getup(self):
        """Already getting up: what follows from where the animation ends."""
        p = self.p
        data = move_arrays(p.character, p.action.value)
        if data is None:
            return 0
        idx, lx, ly = data[:3]
        done = max(int(np.searchsorted(idx, p.action_frame, side="right")) - 1, 0)
        wait = max(int(idx[-1]) - p.action_frame, 0)
        self.after_ledge(wait, self.face * (lx[-1] - lx[done]), ly[-1] - ly[done])
        return wait

    # -- lasers --------------------------------------------------------------

    def blaster_in_progress(self):
        """For a blaster under way: (frames until free, frames until the next shot or None)."""
        p = self.p
        gun = laser_data.BLASTERS.get(p.character)
        action = p.action.value
        air = action in laser_data.AIR
        states = laser_data.AIR if air else laser_data.GROUND
        if gun is None or action not in states:
            return None
        start, loop, end = (len(frames_of(p.character, a)) for a in states)
        fire = (gun.air_fire if air else gun.ground_fire) - start    # frame of the loop
        now, part = p.action_frame, states.index(action)
        if part == 0:
            return start - now + loop + end, start - now + fire
        if part == 1:                      # pressing again repeats the loop
            return loop - now + end, fire - now if now < fire else loop - now + fire
        return end - now, None

    def blaster_shots(self, current):
        """Shots that could still be fired: (frame, x, y, vx, vy, lifetime)."""
        p = self.p
        gun = laser_data.BLASTERS.get(p.character)
        if gun is None or "specials" not in self.on or not self.allows((341,)):
            return []
        shots = []

        def shot(t, x, y, face, muzzle):
            shots.append((t, x + face * muzzle[0], y + muzzle[1], face * gun.speed, 0.0,
                          gun.lifetime, laser_data.RADII.get(p.character, laser_data.RADIUS), 0.0))

        for t, x, y, face, _ in self.ground.get("stand", {}).values():
            if t + gun.ground_fire <= self.window:
                shot(t + gun.ground_fire, x, y, face, gun.ground_muzzle)
        for t, i, face, floor in self.air():
            fire = t + gun.air_fire
            if fire <= self.window:
                if floor is None or self.paths[i][fire][1] > floor:      # landing cancels it
                    shot(fire, *self.paths[i][fire - 1], face, gun.air_muzzle)
        if current is not None and current[1] is not None and 0 < current[1] <= self.window:
            fire = current[1]
            if p.on_ground:
                shot(fire, 0.0, 0.0, self.face, gun.ground_muzzle)
            else:
                floor = floor_under(p)
                path, landed = self.fly(0, 0, p.speed_air_x_self, p.speed_y_self, 0, 0, floor)
                if landed is None or landed > fire:
                    shot(fire, *path[fire - 1], self.face, gun.air_muzzle)
        return shots

    def thrown_shots(self):
        """The same for everyone else whose projectile has been measured."""
        p = self.p
        kind = laser_data.THROWN.get(p.character)
        if kind is None or "specials" not in self.on or kind.key in self.off:
            return []
        kind = kind._replace(radius=laser_data.RADII.get(p.character, kind.radius))
        shots, back = [], int(kind.before)

        def add(t, at, face, air, floor):
            forward, up = kind.air_muzzle if air else kind.ground_muzzle
            if t <= self.window:
                shots.extend(s for s in laser_data.flight(kind, t, at[0] + face * forward, at[1] + up, face, air, floor)
                             if s[0] <= self.window)

        soon = laser_data.fire_frame(kind, False)
        for t, x, y, face, _ in self.ground.get("stand", {}).values():
            add(t + soon, (x, y), face, False, y)
        soon = laser_data.fire_frame(kind, True)
        for t, i, face, floor in self.air():
            fire = t + soon
            if fire <= self.window and (floor is None or self.paths[i][fire][1] > floor):
                add(fire, self.paths[i][fire - back], face, True, floor)
        left = laser_data.frames_left(kind, p.action.value, p.action_frame)
        if left is not None and 0 < left <= self.window:
            if p.on_ground:
                add(left, (0.0, 0.0), self.face, False, 0.0)
            else:
                floor = floor_under(p)
                path, landed = self.fly(0, 0, p.speed_air_x_self, p.speed_y_self, 0, 0, floor)
                if landed is None or landed > left:
                    add(left, path[left - back], self.face, True, floor)
        return shots

    def paint_shots(self, shots):
        """Sweep projectiles forward.

        shots: (frame fired or 0, x, y, vx, vy, frames of life, radius, vertical acceleration).
        """
        if not shots:
            return
        a = np.unique(np.round(np.array(shots, float), 2), axis=0)
        t0, x, y, vx, vy, life, r, ay = (c[:, None] for c in a.T)
        fastest = float(np.hypot(vx, vy).max())
        spacing = max(1.0, float(r.min()) / 2)               # close enough to look solid
        steps = int(np.clip(np.ceil(fastest / spacing), 1, 8))   # circles per frame of flight
        tau = np.arange(self.window * steps + 1)[None, :] / steps
        frames = np.clip(np.minimum(self.window - t0, life), 0, None)
        t = np.maximum(np.ceil(t0 + tau - 1e-6), 1)
        keep = (tau <= frames + 1e-6) & (t <= self.window)
        px = x + vx * tau
        py = y + vy * tau + ay * tau * (tau + 1) / 2
        self.canvas.add(px[keep], py[keep], np.broadcast_to(r, keep.shape)[keep], t[keep])

    def plan(self):
        p, on = self.p, self.on
        action = p.action.value
        wait = 0                           # hitlag is seen to by compute()
        if action in DAMAGED:              # the game reuses this field elsewhere
            wait = max(p.hitstun_frames_left - 1, 0)       # free on the frame it runs out
        if "landinglag" in on:
            lags = {42: self.s.land, 43: LANDING_SPECIAL_LAG,
                    70: self.s.nair // 2, 71: self.s.fair // 2, 72: self.s.bair // 2,
                    73: self.s.uair // 2, 74: self.s.dair // 2}     # assumes an L-cancel
            left = getattr(p, "lag_left", None)            # as the game has it, L-cancelled or not
            if action in moves.LAGGY_LANDINGS and left is None:
                left = round(lags[action] * (1 - (p.action_frame - 1) / moves.LANDING_FRAMES))
            elif action in lags and left is None:
                left = lags[action] + 1 - p.action_frame
            if action in lags:
                wait = max(wait, left - 1)
        shine = (p.character in (C.FOX, C.FALCO) and action in SHINE)
        ledge = action in LEDGE
        if action == SHIELD_STUN and "shieldstun" in on:
            wait += self.stun
        if action in DEAD or action in HELD:
            return self.window
        if action in LEDGE_GETUPS:
            return self.finish_getup() if "ledge" in on else self.window
        if action in LEDGE_JUMPS:
            left = max(self.ledge_jump_time() - p.action_frame, 0)
            if "ledge" in on:
                self.ledge_jump(left)
            return left
        if action == LEDGE[0]:             # cannot act until the catch is over
            wait = max(wait, CATCH_FRAMES - p.action_frame)
        blaster = self.blaster_in_progress()
        if blaster is not None:
            wait = max(wait, blaster[0])
        rows = frames_of(p.character, action)
        jumping = p.character in moves.MULTIJUMPERS and action in moves.MULTIJUMP
        if rows and action != SHIELD_STUN and not jumping and not shine and not ledge and blaster is None and action != 42 and action not in moves.LAGGY_LANDINGS:
            now = p.action_frame
            free = next((i for i in sorted(rows) if i > now and rows[i]["iasa"]), max(rows) + 1)
            wait = max(wait, free - now - 1)
        if action in moves.THROWS:
            left = getattr(p, "lag_left", None)
            wait = max(wait, (moves.throw_left(p.character, action, p.action_frame) if left is None else left) - 1)

        if action in SPECIAL_FALL:
            return wait
        if ledge:
            if "ledge" in on:
                self.on_ledge(wait)
        elif action == A.KNEE_BEND.value:
            left = max(self.s.squat - p.action_frame, 0)
            self.jumps_from_ground(0.0, 0.0, p.speed_ground_x_self, 0, 0.0, self.face, squat=left)
        elif p.on_ground:
            if "landinglag" in on and (action in (42, 43) or 70 <= action <= 74):
                left = self.slide(0.0, p.speed_ground_x_self, 0, wait)
                if left:                   # edge cancel: the rest of the lag never happens
                    self.fall_off(left[1], 0.0, left[2], left[0], self.face)
                    return left[0]
            if shine:                      # shine can be jump-cancelled
                self.jumps_from_ground(0, 0, 0, wait, 0.0, self.face)
                return wait
            shielding = "shield" in on and action in SHIELDING
            self.on_ground(wait, shielding)
        else:
            floor = floor_under(p)
            vy, again = p.speed_y_self, 1
            if jumping:
                again = getattr(p, "jump_wait", None)
                again = max(moves.JUMP_AGAIN - p.action_frame, 1) if again is None else again
            risen = 0
            if p.character in moves.JUMP_ANIMATION and action in moves.DOUBLE_JUMPING:
                risen = getattr(p, "jump_frames", None) or max(p.action_frame, 1)
            for drift in (-1, 0, 1):
                self.airborne(0, 0, self.after(p.speed_air_x_self), vy, 0, floor, p.jumps_left, self.face,
                              drift, act_from=wait, move=(action, p.action_frame), jump_wait=again, risen=risen)
        return wait

    # -- painting ------------------------------------------------------------

    def paint_fixed(self, data, starts, canvas=None):
        """Attacks whose movement comes from the animation, or that slide. starts: [(t, x, y, face, speed)]."""
        if starts:
            self.paint_hits(hits_of(data), self.columns(starts), canvas or self.canvas)

    def next_jabs(self):
        """The rest of a string of jabs, for one that has started it."""
        table, action, now, t = moves.NEXT_JAB.get(self.p.character, {}), self.p.action.value, self.p.action_frame, 0
        while action in table and t < self.window:
            following, first = table[action]
            t += max(first - now, 0)
            data = move_arrays(self.p.character, following)
            if data is not None and data[6].any():
                self.canvas.source = (following,), -t
                self.paint_fixed((data[0] + t, *data[1:]), [(0, 0.0, 0.0, self.face)])
            action, now = following, 0

    def take_off(self):
        """A Fire Fox or Fire Bird that is about to go, whichever way that will be."""
        p = self.p
        left = max(CHARGE - p.action_frame, 0)
        if p.character not in FLIGHT or left >= self.window:
            return
        floor = 0.0 if p.on_ground else floor_under(p)
        x, y = (0.0, 0.0) if p.on_ground else (p.speed_air_x_self * left, p.speed_y_self * left)
        self.canvas.source = (356,), 0
        hits = aimed(p.character, None if floor is None else min(floor - y, 0.0), p.on_ground)
        self.paint_hits(hits, self.columns([(left, x, y, face) for face in (1, -1)]), self.canvas)

    def under_way(self, rest, data):
        """The rest of a special in progress in the air, whose own movement is on record: each way it can still go."""
        p, now = self.p, self.p.action_frame
        moving = np.flatnonzero((np.abs(np.diff(data[1], prepend=0)) > .01) | (np.abs(np.diff(data[2], prepend=0)) > .01))
        start = int(data[0][moving[0]]) if len(moving) else 0
        if start - 1 > now:                # still winding up, and drifting on until it goes
            drift = np.minimum(rest[0], start - 1 - now)
            rest = (rest[0], rest[1] + drift * self.after(p.speed_air_x_self) * self.face, rest[2] + drift * p.speed_y_self,
                    *rest[3:])
        states, free, degrees = moves.TILTED.get(p.character, ((), 0, ()))
        if p.action.value not in states:
            return [(rest, self.face)]
        if now < free:                     # can also be turned round
            return [(tilt(rest, math.radians(d)), face) for d in degrees for face in (self.face, -self.face)]
        return [(tilt(rest, math.atan2(p.speed_air_x_self * self.face, max(p.speed_y_self, .5))), self.face)] \
            if p.speed_y_self > .5 else [(rest, self.face)]

    def sliding(self, rest, data):
        """The rest of a move in progress on the ground, with the speed they still have."""
        v, x, far = self.p.speed_ground_x_self, 0.0, [0.0]
        if not still(data) or not v:
            return rest
        for _ in range(int(rest[0].max())):
            v = self.rubbed(v)
            x += v
            far.append(x * self.face)
        return (rest[0], rest[1] + np.array(far)[rest[0].astype(int)], *rest[2:])

    @staticmethod
    def columns(starts):
        return [np.array(v, float)[:, None] for v in zip(*starts)]

    def paint_hits(self, hits, starts, canvas):
        offset, forward, up, r, slides = hits
        t0, x0, y0, face, *speed = starts
        t = t0 + offset
        ok = t <= self.window
        if ok.any():
            if slides and speed and speed[0].any():
                table = glide(round(float(self.s.friction), 4), round(float(self.s.walk), 4))
                row = np.clip(np.rint(speed[0] * 2).astype(int), -GLIDE_TOP, GLIDE_TOP) + GLIDE_TOP
                x0 = x0 + table[row, np.minimum(offset.astype(int), GLIDE_FRAMES)]
            if canvas.tell:
                canvas.tell(np.broadcast_to(offset, t.shape)[ok], np.broadcast_to(x0, t.shape)[ok])
            canvas.add((x0 + face * forward)[ok], (y0 + up)[ok], np.broadcast_to(r, t.shape)[ok], t[ok])

    def paint_aerial(self, data, starts, paths):
        """Aerials keep the path's momentum and stop on landing."""
        offset, _, _, hx, hy, r, hit = data
        if not starts:
            return
        t0 = np.array([s[0] for s in starts])
        path = np.array([s[1] for s in starts])
        face = np.array([s[2] for s in starts], float)
        floor = np.array([-1e9 if s[3] is None else s[3] for s in starts])
        t = t0[:, None] + offset                               # (starts, frames)
        tc = np.minimum(t, self.window).astype(int)
        x, y = paths[path[:, None], tc, 0], paths[path[:, None], tc, 1]
        alive = (t <= self.window) & (y != floor[:, None])           # fly() leaves them on the floor once they land
        frame, box = np.nonzero(hit)
        ok = alive[:, frame]
        if self.canvas.tell:
            self.canvas.tell(np.broadcast_to(offset[frame], ok.shape)[ok], x[:, frame][ok])
        self.canvas.add((x[:, frame] + face[:, None] * hx[frame, box])[ok],
                        (y[:, frame] + hy[frame, box])[ok],
                        np.broadcast_to(r[frame, box], ok.shape)[ok], t[:, frame][ok])

    def allows(self, chain):
        key = self.canvas.key = moves.move_key(self.p.character, chain)     # what is painted next
        self.canvas.source = tuple(chain), None
        return key not in self.off if key else not self.off      # no tick of its own: only when all are on

    def target(self, chain):
        """Which canvas a move belongs on: grabs can be kept apart from strikes."""
        if self.grab_canvas is not None and moves.is_grab(self.p.character, chain):
            return self.grab_canvas
        return self.canvas

    def paint(self):
        char = self.p.character
        specials = moves.SPECIALS[char] if "specials" in self.on else {}
        ground = moves.GROUND + moves.EXTRA_GROUND.get(char, [])
        kinds = {
            "stand": ground + specials.get("ground", []),
            # Straight out of a dash or run. Everything else needs a stop, or a jump that is cancelled ("shield").
            "dash": [[214]] + [c for c in specials.get("ground", []) if moves.move_key(char, c) in ("sideb", None)],
            "dashattack": [[50]] + moves.EXTRA_DASH.get(char, []),
            # Has starts of its own: early in a dash, and turned around on the spot.
            "fsmash": [c for c in ground if moves.move_key(char, c) == "fsmash"],
            "shield": moves.OUT_OF_SHIELD + specials.get("up", []),
        }
        for kind, table in self.ground.items():
            if not table:
                continue
            starts = self.columns(table.values())
            for chain in kinds[kind]:
                for hits in tilts(char, tuple(chain)) if self.allows(chain) else ():
                    self.paint_hits(hits, starts, self.target(chain))
        if not self.paths:
            return
        paths = np.array(self.paths)
        for kind in self.spans:
            starts = self.air(kind)
            ids = moves.FLOAT_AERIALS if kind == "float" else moves.aerials(char)
            for action_id in ids:
                data = chain_arrays(char, (action_id,)) if self.allows((action_id,)) else None
                if data is not None:
                    self.paint_aerial(data, starts, paths)
            if kind == "air" and starts:
                fixed = self.columns([(t, *paths[i][t], f) for t, i, f, _ in starts])
                for chain in specials.get("air", []):
                    for hits in tilts(char, tuple(chain)) if self.allows(chain) else ():
                        self.paint_hits(hits, fixed, self.target(chain))


def frozen(p):
    """Frames of hitlag still to come. The game's counter includes the one being shown."""
    return max(int(p.hitlag_left) - 1, 0)


def spent_until(data, spent):
    """Last frame of the hit that connected on frame `spent` of a move.

    A hitbox touches the same character once. Only after a gap (each kick of a drill) is it a new hit.
    """
    if spent is None:
        return -1
    live = {int(f) for f, on in zip(data[0], data[6]) if on.any()}
    end = next((f for f in sorted(live) if f >= spent), spent)
    while end + 1 in live:
        end += 1
    return end


def work_out(planner, spent):
    """Everything they can do from here, painted on the planner's canvas. Returns the projectiles they could send off."""
    p, window = planner.p, planner.window
    # The move already in progress.
    action = p.action.value
    data = flight(p) or move_arrays(p.character, action)
    if data is not None and data[6].any() and planner.allows((action,)):
        planner.canvas.source = (action,), p.action_frame
        idx, lx, ly = data[0], data[1], data[2]
        left = idx > max(p.action_frame, spent_until(data, spent))
        if left.any():
            done = np.searchsorted(idx, p.action_frame, side="right") - 1
            x0, y0 = (lx[done], ly[done]) if done >= 0 else (0.0, 0.0)
            rest = (idx[left] - p.action_frame, lx[left] - x0, ly[left] - y0,
                    *(a[left] for a in data[3:]))
            floating = p.character == C.PEACH and action in moves.FLOAT_AERIALS
            if action in moves.aerials(p.character) or floating:
                floor = floor_under(p)
                planner.paint_aerial(rest, *planner.carried_on(action, floor))
            elif not p.on_ground and still(data):
                # A special with no movement of its own on record goes on as fast as it is going.
                path = np.arange(window + 1)[:, None] * (p.speed_air_x_self, p.speed_y_self)
                planner.paint_aerial(rest, [(0, 0, planner.face, None)], path[None])
            elif p.on_ground:
                planner.paint_fixed(planner.sliding(rest, data), [(0, 0.0, 0.0, planner.face)], planner.target((action,)))
            else:
                for way, face in planner.under_way(rest, data):
                    planner.paint_fixed(way, [(0, 0.0, 0.0, face)], planner.target((action,)))
    if planner.allows((action,)):
        planner.next_jabs()
        if action in CHARGE_STATES:
            planner.take_off()

    planner.plan()
    planner.paint()
    return planner.blaster_shots(planner.blaster_in_progress()) + planner.thrown_shots()


STATE = 1000


@lru_cache(maxsize=None)
def frames_in(char, chain):
    """For each frame of a chain, as chain_arrays counts them: STATE x the state it is in, and the frame of that."""
    out = [-1]
    for entry in chain:
        if isinstance(entry, tuple) and entry[0] == "wait":
            out += [-1] * entry[1]
            continue
        action_id, last = entry if isinstance(entry, tuple) else (entry, 10_000)
        data = move_arrays(char, action_id)
        if data is not None:
            idx = data[0][data[0] <= last].astype(int)
            out += [-1] * (idx[-1] - idx[0] + 1)
            for i in idx:
                out[i - idx[-1] - 1] = STATE * action_id + i
    return np.array(out)


class Listed:
    """In place of a canvas: keeps the hitboxes, by the move they belong to.

    source: (the chain of states they come from, None), or (one state, how much later than now its frames count from).
    """

    def __init__(self, char=None):
        self.key, self.hitboxes, self.char, self.source, self.told = None, {}, char, None, None

    def tell(self, offset, at):
        """Before add(): how far into the move each hitbox is, and where the attacker is then."""
        (first, *_), since = chain, _ = self.source
        if since is None:
            table = frames_in(self.char, chain)
            self.told = table[np.minimum(offset.astype(int), len(table) - 1)], at
        else:
            self.told = STATE * first + offset + since, at

    def add(self, x, y, r, t):
        if len(x):
            which = self.told or (np.full(len(x), -1), np.zeros(len(x)))
            self.hitboxes.setdefault(self.key, []).append(np.stack([x, y, r, t, *which]).astype(np.float32))
        self.told = None


def by_move(p, window, stats=None, enabled=ALL, off=frozenset(), projectiles=(), edges=None, stun=0, spent=None):
    """{move key: hitboxes}, for the same as compute(). 6 rows: forward, up, radius, frame, which state and frame of the move
    it is (see frames_in, -1 if not known), and how far forward the attacker is then."""
    stats = stats or stats_module.FALLBACK[p.character]
    lag, listed = frozen(p), Listed(p.character)
    if lag < window:
        free = copy.copy(p)
        free.hitlag_left = 0
        planner = Planner(free, stats, window - lag, frozenset(enabled), listed)
        planner.off, planner.stun, planner.edges = frozenset(off), stun, edges if p.on_ground else None
        shots = work_out(planner, spent)
        listed.key = "neutralb"
        planner.paint_shots(shots)
    out = {key: np.concatenate(v, 1) for key, v in listed.hitboxes.items() if key}
    for hitboxes in out.values():
        hitboxes[3] += lag
    if projectiles and "projectile" not in off:
        sky = Listed()
        Planner(p, stats, window, frozenset(enabled), sky).paint_shots([(0, *shot) for shot in projectiles])
        out.update({"projectile": np.concatenate(v, 1) for v in sky.hitboxes.values()})
    return out


def compute(p, window, stats=None, enabled=ALL, cell=CELL, split_grabs=False, off=frozenset(),
            projectiles=(), edges=None, stun=0, spent=None):
    """Earliest frame (1..window) each cell can be hit, NEVER if it cannot. Row 0 is the bottom.

    Cells are relative to the character's position.
    projectiles: this character's, already in flight:
    (dx, dy, vx, vy, frames of life, radius, vertical acceleration).
    edges: (left, right) of the surface underfoot, relative to the character.
    stun: frames of shieldstun still to run, after any hitlag.
    spent: the frame of the current move that already connected. That hit cannot land twice.
    With split_grabs, returns (strikes, grabs) as two grids instead of one.
    """
    stats = stats or stats_module.FALLBACK[p.character]
    lag = frozen(p)
    if lag:                                # frozen until hitlag is over, and then all of it as usual. Not projectiles
        free = copy.copy(p)
        free.hitlag_left = 0
        out = [np.full(Canvas(1, cell).shape, NEVER, np.uint16) for _ in range(1 + split_grabs)]
        if lag < window:
            out = compute(free, window - lag, stats, enabled, cell, split_grabs, off, (), edges, stun, spent)
            out = [cv2.add(grid, lag) for grid in (out if split_grabs else [out])]    # NEVER stays
        if projectiles and "projectile" not in off:
            sky = Canvas(window, cell)
            Planner(p, stats, window, frozenset(enabled), sky).paint_shots([(0, *shot) for shot in projectiles])
            out[0] = np.minimum(out[0], sky.grid())
        return tuple(out) if split_grabs else out[0]
    canvas = Canvas(window, cell)
    planner = Planner(p, stats, window, frozenset(enabled), canvas)
    planner.off = frozenset(off)
    planner.stun = stun
    planner.edges = edges if p.on_ground else None
    if split_grabs:
        planner.grab_canvas = Canvas(window, cell)

    shots = work_out(planner, spent)
    if "projectile" not in planner.off:
        shots += [(0, *shot) for shot in projectiles]
    planner.paint_shots(shots)
    if split_grabs:
        return canvas.grid(), planner.grab_canvas.grid()
    return canvas.grid()
