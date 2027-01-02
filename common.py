"""Command line options and colouring shared by the overlay and the replay viewer."""
import cv2
import numpy as np

import bubble
import moves
import reach

from version import VERSION                     # noqa: F401

# The earliest frames in --contrast high when several characters are on screen.
EARLY_COLOURS = {1: (255, 70, 200), 2: (40, 225, 240), 3: (255, 112, 20), 4: (190, 245, 50)}
# No DI, the two strongest DI choices, the stick as held now, and the path once DI is done.
DI_COLOURS = {"none": (255, 255, 255), "max": (150, 154, 164), "stick": (255, 240, 0),
              "path": (255, 90, 200),                  # pink
              "ko": (255, 30, 30)}                     # red: ends past a blast zone
# The path flown is coloured by the stun left: violet as it runs out, pink, then yellow for plenty.
STUN_COLOURS = ((0, (125, 75, 255)), (15, (255, 90, 200)), (30, (255, 225, 60)))
ECB_COLOUR = (60, 255, 120)
SHARED, SHARED_ALPHA = (72, 72, 72), 1.9      # where more than one player can hit: darker than any player's colour, or it
                                       # is lost next to the light ones. And how much denser than the rest
GRAB_COLOUR = (164, 88, 226)          # a soft purple, so it does not take over the picture
FINE_WINDOW = 8                       # longest look-ahead with the finest pixels
SMOOTH_WINDOW = 10                    # longest look-ahead with finer edges; a little beyond it they are softened
ALPHA = 110                            # the heatmap and the inside of the bubble at 100% opacity, 0-255
USUAL = {"alpha": 70, "di_opacity": 90, "range_opacity": 90, "bubble_opacity": 70}       # percent
PORT_COLOURS = {1: (235, 55, 55), 2: (60, 125, 255), 3: (245, 195, 30), 4: (45, 200, 90)}
# In teams: the team's own colour, then neighbours of it, so that who is with whom shows. A third is for three on one.
TEAM_COLOURS = {"red": ((235, 45, 55), (255, 112, 20), (255, 100, 130)),
                "blue": ((35, 130, 255), (115, 85, 255), (40, 205, 240)),
                "green": ((30, 185, 80), (155, 222, 35), (30, 190, 160))}
TEAM_EARLY = {"red": ((255, 105, 95), (255, 175, 50), (255, 170, 190)),
              "blue": ((40, 225, 240), (165, 150, 255), (150, 245, 255)),
              "green": ((90, 255, 150), (215, 255, 85), (120, 255, 225))}
HUES = {**PORT_COLOURS, **{(team, k): c for team, cs in TEAM_COLOURS.items() for k, c in enumerate(cs)}}
EARLY = {**EARLY_COLOURS, **{(team, k): c for team, cs in TEAM_EARLY.items() for k, c in enumerate(cs)}}


def hues(teams):
    """{port: its key in HUES}, from {port: team}: the port itself outside of teams."""
    out = {port: port for port in PORT_COLOURS}
    for team in TEAM_COLOURS:
        for k, port in enumerate(sorted(p for p, t in teams.items() if t == team)):
            out[port] = team, min(k, 2)
    return out


def add_arguments(ap):
    ap.add_argument("--window", type=int, default=7, help="frames to look ahead (default 7)")
    ap.add_argument("--stun", action="store_true",
                    help="show how many frames each stunned character has left before they can act")
    ap.add_argument("--combo-list", action="store_true",
                    help="while someone is in hitstun, list the moves that hit in time whatever their DI at the side of the picture")
    ap.add_argument("--combo-kos", action="store_true", help="list only those of them that KO or may KO")
    ap.add_argument("--neutral-kos", action="store_true",
                    help="while nobody is stunned, list the moves that would KO the opponent from where they are now, if they hit")
    ap.add_argument("--combo", action="store_true",
                    help="say whether the opponent can hit them before that runs out")
    ap.add_argument("--trail", action="store_true",
                    help="leave the hitboxes and the path of each true combo on screen, where it happened")
    ap.add_argument("--trail-keep", type=float, default=1.0,
                    help="seconds a finished combo stays (default 1), or 0 for until the next one")
    for name, what in (("di", "the DI lines and true combos"), ("range", "the full DI range"), ("bubble", "the player bubble")):
        ap.add_argument(f"--{name}-opacity", type=int, default=USUAL[f"{name}_opacity"],
                        help=f"opacity of {what} in percent (default %(default)s)")
    ap.add_argument("--di-none", action="store_true",
                    help="with --di-lines or --trail: also show where each hit would go without DI")
    ap.add_argument("--trail-range", action="store_true",
                    help="with --trail: also keep everywhere DI could have taken them, for each move")
    ap.add_argument("--trail-alone", action="store_true",
                    help="hide the reach heatmap while a true combo is on screen")
    ap.add_argument("--check-hitboxes", action="store_true",
                    help="compare the recorded hitboxes of every move used with the game's own")
    ap.add_argument("--display", choices=("heatmap", "bubble", "both"), default="heatmap",
                    help="the reach heatmap, your own bubble, or both")
    ap.add_argument("--region", choices=("all", "gray", "overlap", "exclusion"), default="all",
                    help="heatmap: everything, the same with what both can hit in gray, only where both characters can hit, or only where one can and the other cannot")
    ap.add_argument("--me", type=int, choices=(1, 2, 3, 4), default=1, help="port the bubble goes on (default 1)")
    ap.add_argument("--player", default="me",
                    help="whose data shapes the bubble: me, or a connect code whose replays were analyzed")
    ap.add_argument("--second", type=int, choices=(0, 1, 2, 3, 4), default=0,
                    help="port for a second bubble, 0 for none (default)")
    ap.add_argument("--player2",
                    help="whose data shapes the second bubble (default: the other player measured)")
    ap.add_argument("--react", type=int, default=bubble.TYPICAL, help="a typical reaction in frames (default 20)")
    ap.add_argument("--react-first", type=int, default=bubble.QUICK, help="a quick reaction in frames (default 15)")
    ap.add_argument("--bubble", choices=("habits", "payoff", "style", "time"), default="habits",
                    help="what it shows: your spacing habits, how you bring your attacks, or the distance needed to react")
    ap.add_argument("--no-radius", dest="radius", action="store_false", help="do not write the radius on the bubble's rings")
    ap.add_argument("--no-matchups", dest="matchups", action="store_false",
                    help="spacing habits: the same rings against everyone, even with enough games of a matchup")
    ap.add_argument("--ports", type=int, nargs="+", choices=(1, 2, 3, 4), default=[1, 2, 3, 4],
                    help="ports to draw, e.g. --ports 1 2 (default: all)")
    ap.add_argument("--disable", nargs="+", default=[], metavar="OPTION",
                    choices=reach.OPTIONS + ("all",),
                    help="turn off: " + " ".join(reach.OPTIONS) + " all")
    ap.add_argument("--colours", choices=("team", "port"), default="team",
                    help="in teams matches: a colour of their team for everyone (default), or their port's")
    ap.add_argument("--contrast", choices=("normal", "high", "bands", "border"), default="normal",
                    help="how strongly early and late frames differ; border: like high, with an edge that stands out on any stage; "
                         "bands: what comes too soon to react to, what a quick reaction is in time for, and the rest")
    ap.add_argument("--show", choices=("fill", "outline", "both"), default="both",
                    help="the heatmap, only the edge of the threat range, or both")
    ap.add_argument("--outline-width", type=int, default=1, help="edge thickness, 1-12")
    ap.add_argument("--di-lines", action="store_true",
                    help="draw the predicted path of characters in hitstun (also while paused)")
    ap.add_argument("--list-ports", type=int, nargs="+", choices=(1, 2, 3, 4), default=[1, 2, 3, 4],
                    help="whose moves --combo-list and --neutral-kos list (default: all)")
    ap.add_argument("--di-ports", type=int, nargs="+", choices=(1, 2, 3, 4), default=[1, 2, 3, 4],
                    help="whose DI lines and range to draw (default: all)")
    ap.add_argument("--di-range", action="store_true",
                    help="show everywhere that DI could take them, with or without --di-lines")
    ap.add_argument("--di-step", type=int, default=5,
                    help="mark and number DI lines every this many frames of flight, 0 for none")
    ap.add_argument("--disable-moves", nargs="+", default=[], metavar="MOVE",
                    choices=moves.CATEGORY_KEYS + moves.MOVE_KEYS,
                    help="leave out moves or whole categories: "
                         + " ".join(moves.CATEGORY_KEYS + moves.MOVE_KEYS))
    ap.add_argument("--no-grab-colour", dest="grab_colour", action="store_false",
                    help="colour grabs like other attacks instead of purple")
    ap.add_argument("--cell", type=float, default=reach.CELL,
                    help="heatmap pixel size in game units; smaller is sharper and slower")
    ap.add_argument("--outline-cell", type=float, default=0.1,
                    help="edge pixel size, 0.1-3; finer than --cell smooths the edges")


def path_colour(kind, left):
    """Colour of a DI line where `left` frames of stun remain. Choices are one plain colour."""
    if kind != "path":
        return DI_COLOURS[kind]
    frames = [f for f, _ in STUN_COLOURS]
    return tuple(int(np.interp(left, frames, [c[i] for _, c in STUN_COLOURS])) for i in range(3))


def moves_off(args):
    return moves.expand(args.disable_moves)


def cell(args):
    """Pixel size to compute with: longer windows are coarsened to stay within a game frame."""
    floor = 0.15 if args.window <= FINE_WINDOW else 0.2 if args.window <= reach.ROUND_WINDOW else 0.3
    return max(args.cell, floor)


def detail(args):
    """How many outline pixels fit across one heatmap pixel."""
    if args.window > SMOOTH_WINDOW:              # no time to spare for that: heat_rgba's `soft` is used instead
        return 1
    return max(1, min(4, int(np.ceil(2 * cell(args) / args.outline_cell - 0.02)) / 2))


def soft(window):
    """Whether to soften the outline instead. Even longer windows have no time for that either."""
    return SMOOTH_WINDOW < window <= reach.ROUND_WINDOW


def line_width(args):
    """Outline width in heatmap pixels, so a width of 1 stays 0.3 game units thick."""
    return max(1, min(12, args.outline_width)) * max(1, round(0.3 / cell(args)))


def enabled(args):
    return frozenset() if "all" in args.disable else reach.ALL - set(args.disable)


def _moved(grid, dx, dy):
    """A grid as seen from someone standing dx cells to the left and dy below."""
    height, width = grid.shape
    out = np.full_like(grid, reach.NEVER)
    rows, cols = slice(max(dy, 0), min(height + dy, height)), slice(max(dx, 0), min(width + dx, width))
    if rows.start < rows.stop and cols.start < cols.stop:
        out[rows, cols] = grid[rows.start - dy:rows.stop - dy, cols.start - dx:cols.stop - dx]
    return out


def contested(reaches, k, window, cell):
    """Where another player can also hit within the window, on the grid of the k-th one. reaches: as for overlap."""
    mine, x0, y0, grid = reaches[k]
    out = np.zeros(grid.shape, bool)
    for port, x, y, other in reaches:
        if port != mine:
            out |= _moved(other, round((x - x0) / cell), round((y - y0) / cell)) <= window
    return out


def in_gray(layers, alpha):
    """The pictures with gray where the reach of different players meets.

    layers: (port, picture, x, y, area, edge), with the picture's top left corner in pixels and masks (0 or 255) of what
    it covers and of its outline, which stays on top. Each shared spot is gray in the first picture there, and empty in
    the others.
    """
    gray, out = _packed(SHARED, min(255, round(alpha * SHARED_ALPHA))), []
    for k, (port, image, x, y, area, edge) in enumerate(layers):
        high, wide = area.shape
        shared, taken = None, None
        for j, (other, _, ox, oy, theirs, _) in enumerate(layers):
            top, left = max(y, oy), max(x, ox)
            bottom, right = min(y + high, oy + theirs.shape[0]), min(x + wide, ox + theirs.shape[1])
            if j == k or top >= bottom or left >= right or other == port and j > k:
                continue
            at = slice(top - y, bottom - y), slice(left - x, right - x)
            both = cv2.bitwise_and(area[at], theirs[top - oy:bottom - oy, left - ox:right - ox])
            if other != port:
                shared = np.zeros_like(area) if shared is None else shared
                shared[at] |= both
            if j < k:
                taken = np.zeros_like(area) if taken is None else taken
                taken[at] |= both
        if shared is not None and shared.any():
            image = image.copy()
            pixels = image.view(np.uint32)[..., 0]
            shared &= ~edge
            np.putmask(pixels, shared, gray)
            if taken is not None:
                np.putmask(pixels, shared & taken, np.uint32(0))
        out.append(image)
    return out


def overlap(reaches, cell):
    """The frame by which at least two players can hit each point, on the first one's grid.

    reaches: (port, x, y, grid of the earliest frame each point can be hit). Ice Climbers share a port.
    """
    _, x0, y0, first = reaches[0]
    ports = {}
    for port, x, y, grid in reaches:
        moved = _moved(grid, round((x - x0) / cell), round((y - y0) / cell))
        ports[port] = np.minimum(ports[port], moved) if port in ports else moved
    soonest = second = np.full_like(first, reach.NEVER)
    for grid in ports.values():
        soonest, second = np.minimum(soonest, grid), np.minimum(second, np.maximum(soonest, grid))
    return second


def select(strikes, grabs, purple):
    """The (grid, grabs) pair that heat_rgba should draw for these settings."""
    if not purple:
        return np.minimum(strikes, grabs), None
    return strikes, grabs


def _ramp(t, stops):
    pos = np.linspace(0, 1, len(stops))
    return np.stack([np.interp(t, pos, [s[i] for s in stops]) for i in range(len(stops[0]))], 1)


def colour_table(window, style, port=None, alpha=110, react=(bubble.QUICK, bubble.TYPICAL)):
    """RGBA for each frame 1..window. port: a key of HUES, or None if only one character is on screen.

    react: a quick and a typical reaction in frames, for the "bands" style: too soon to react to, only with a quick
    reaction, and time to react.
    """
    t = np.linspace(0, 1, window)
    a = float(alpha)
    if port is None:
        if style == "normal":
            stops = [(255, 30, 30, a), (255, 230, 30, a)]
        else:          # hot and solid early, cool and faint late
            stops = [(255, 0, 0, a * 1.5), (255, 140, 0, a * 1.25),
                     (255, 245, 60, a), (40, 110, 255, a * .7)]
    else:
        base = np.array(HUES[port], float)
        light, dark = base + (255 - base) * .6, base * .45
        if style == "normal":
            stops = [(*base, a * 1.2), (*light, a * .8)]
        else:
            stops = [(*EARLY[port], a * 1.5), (*base, a * 1.35), (*base, a * .8),
                     (*dark, a * .5)]
    lut = np.zeros((window + 2, 4), np.uint8)          # ends stay transparent
    if style == "bands":
        if port is None:                               # the colours of the Reaction Time bubble
            stops = [(*c, a * s) for c, s in zip(bubble.COLOURS, (1.3, 1.0, .7))]
        else:
            stops = [(*base, a * 1.5), (*base, a * .85), (*dark, a * .55)]
        ramp = np.array(stops)[np.searchsorted(sorted(react), np.arange(1, window + 1))]
    else:
        ramp = _ramp(t, stops)
    lut[1:window + 1] = np.clip(ramp, 0, 255).astype(np.uint8)
    return lut


def heat_rgba(grid, window, style, port=None, alpha=110, show="fill", width=3, grabs=None,
              detail=1, crop_only=False, soft=False, react=(bubble.QUICK, bubble.TYPICAL), masks=False):
    """Grid (row 0 = bottom) to an RGBA image (row 0 = top).

    With `grabs` given, `grid` holds strikes only and the grab range is drawn in purple on top.
    With `detail` above 1 the image is that many times finer than the grid, and the outlines are
    smoothed and drawn at the finer size.
    With `soft`, the outlines blend into what is beside them, which hides the stair steps without the cost of `detail`.
    With `crop_only`, returns (image, x, y, width, height): just the used part, where it goes and
    the size of the whole picture, which is much quicker at fine sizes. With `masks` too, also what in_gray() needs.
    """
    reachable = grid if grabs is None else np.minimum(grid, grabs)
    k = detail
    strong = style == "border"
    spare = 2 + 2 * width * strong                         # room around it, also for the dark edge
    full_h, full_w = round(grid.shape[0] * k), round(grid.shape[1] * k)
    hit = reachable <= window
    rows, cols = np.flatnonzero(hit.any(axis=1)), np.flatnonzero(hit.any(axis=0))
    if not rows.size:
        if crop_only:
            nothing = (np.zeros((0, 0), np.uint8),) * 2 if masks else ()
            return np.zeros((0, 0, 4), np.uint8), 0, 0, full_w, full_h, *nothing
        return np.zeros((full_h, full_w, 4), np.uint8)
    top, left = max(rows[0] - spare, 0) // 2 * 2, max(cols[0] - spare, 0) // 2 * 2    # even: k may be 1.5
    crop = (slice(top, rows[-1] + spare + 1), slice(left, cols[-1] + spare + 1))
    grid, reachable = grid[crop], reachable[crop]                # ignore the empty world
    grabs = None if grabs is None else grabs[crop]

    # One 32-bit number per pixel is several times quicker to fill than four bytes.
    img = np.zeros(grid.shape, np.uint32)
    edges = []                                             # (area, colour) of each outline
    if show != "outline":
        table = np.ascontiguousarray(colour_table(window, style, port, alpha, react)).view(np.uint32).ravel()
        img = table.take(cv2.min(grid, window + 1))
        if grabs is not None:
            held = grabs <= window
            fade = 1.3 - 0.5 * (grabs[held] - 1.0) / max(window - 1, 1)     # early = stronger
            rgba = np.empty((len(fade), 4), np.uint8)
            rgba[:, :3] = GRAB_COLOUR
            rgba[:, 3] = np.clip(alpha * fade, 0, 255).astype(np.uint8)
            img[held] = rgba.view(np.uint32).ravel()
    if k > 1:
        size = (round(img.shape[1] * k), round(img.shape[0] * k))
        img = cv2.resize(_bytes(img), size, interpolation=cv2.INTER_NEAREST)
        img = img.view(np.uint32).reshape(size[1], size[0])
    area = _finer(reachable <= window, k)
    if k > 1:
        img = cv2.copyTo(_bytes(img), area).view(np.uint32)[..., 0]       # trim the stair steps off the fill
    if show != "fill" or strong:
        edges.append((area, (255, 60, 40) if port is None else HUES[port]))
        if grabs is not None:
            edges.append((_finer(grabs <= window, k), GRAB_COLOUR))
    width = round(width * k)                              # width counts grid pixels
    for area_, colour in edges:
        (_strong_edge if strong else _draw_edge)(img, area_, colour, alpha, width, soft and k == 1)
    y, x = round(top * k), round(left * k)
    img = _bytes(img[:full_h - y, :full_w - x])
    if crop_only:                       # row 0 goes to the top, so y counts down from there
        place = x, full_h - y - img.shape[0], full_w, full_h
        if masks:
            edge = cv2.bitwise_xor(area, shrunk(area, width + (soft and k == 1))) if show != "fill" or strong else area * 0
            place += tuple(cv2.flip(np.ascontiguousarray(m[:img.shape[0], :img.shape[1]]), 0) for m in (area, edge))
        return (cv2.flip(img, 0), *place)
    out = np.zeros((full_h, full_w, 4), np.uint8)
    out[y:y + img.shape[0], x:x + img.shape[1]] = img
    return np.ascontiguousarray(out[::-1])


def _bytes(img):
    """The packed picture as height x width x RGBA."""
    img = np.ascontiguousarray(img)
    return img.view(np.uint8).reshape(img.shape + (4,))


def _packed(colour, alpha):
    return np.array([(*colour, alpha)], np.uint8).view(np.uint32)[0, 0]


def _finer(mask, k):
    """The mask (as bytes, 0 or 255) at k times the resolution, with the stair steps smoothed off."""
    big = mask.view(np.uint8) * np.uint8(255)
    if k == 1:
        return big
    big = cv2.resize(big, (round(mask.shape[1] * k), round(mask.shape[0] * k)), interpolation=cv2.INTER_LINEAR)
    blur = 2 * int(k) + 1
    return cv2.threshold(cv2.GaussianBlur(big, (blur, blur), 0), 127, 255, cv2.THRESH_BINARY)[1]


def shrunk(area, width):
    """The mask without what is within `width` pixels of its border."""
    if width <= FEW:
        return cv2.erode(area, _round(width), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    # Checking every neighbour takes four times as long at twice the width. Measuring how far the border is does not.
    area = cv2.copyMakeBorder(area, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    away = cv2.distanceTransform(area, cv2.DIST_L2, 5)[1:-1, 1:-1]
    return cv2.compare(away, width + .25, cv2.CMP_GT)


def grown(area, width):
    """The mask with `width` more pixels all around."""
    if width <= FEW:
        return cv2.dilate(area, _round(width), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    if not area.any():
        return area
    return cv2.compare(cv2.distanceTransform(cv2.bitwise_not(area), cv2.DIST_L2, 5), width + .25, cv2.CMP_LE)


FEW = 12                               # pixels up to which looking at every neighbour is the quicker way


def _round(width):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * width + 1, 2 * width + 1))


def _draw_edge(img, area, colour, alpha, width, soft=False):
    """A band just inside the border of an area."""
    inner = shrunk(area, width)
    _band(img, area, inner, colour, min(255, alpha * 2), soft)


def _band(img, outer, inner, colour, alpha, soft):
    """Colour what is in `outer` and not in `inner`."""
    if not soft:
        np.putmask(img, outer != inner, _packed(colour, alpha))
        return
    share = cv2.subtract(_covered(outer), _covered(inner))         # how much of each pixel is in the band
    at = np.flatnonzero(share)
    pixels = img.reshape(-1)[at].view(np.uint8).reshape(-1, 4).astype(np.float32)
    share = share.ravel()[at].astype(np.float32) / 255
    old, new = pixels[:, 3] * (1 - share), alpha * share           # opacity from each of the two
    total = old + new
    mixed = np.empty((len(at), 4), np.float32)
    mixed[:, :3] = (pixels[:, :3] * old[:, None] + np.float32(colour) * new[:, None]) / np.maximum(total, 1e-6)[:, None]
    mixed[:, 3] = total
    img.reshape(-1)[at] = (mixed + .5).astype(np.uint8).view(np.uint32).ravel()


def _covered(area):
    """How much of each pixel an area covers once its stair steps are smoothed, 0-255. The edge fades over one pixel."""
    blurred = cv2.GaussianBlur(area, (5, 5), 0)
    return cv2.addWeighted(blurred, 2.75, blurred, 0, -223)


def _strong_edge(img, area, colour, alpha, width, soft=False):
    """A bright band inside the border and a black one outside, so that one of them shows up on any stage."""
    solid = min(255, alpha * 3)
    outer = grown(area, width)
    _band(img, outer, area, (0, 0, 0), solid, soft)
    _draw_edge(img, area, tuple(round(c + (255 - c) * .45) for c in colour), solid, width, soft)
