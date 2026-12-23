"""Draw the reach heatmap on top of the Slippi Dolphin window. Offline play only.

  python overlay.py --check     # print what is read from the game, draw nothing
  python overlay.py             # run the overlay (Ctrl+C in this terminal to quit)
"""
import argparse
import collections
import concurrent.futures
import os
import signal
import sys
import time

import numpy as np
import psutil

import align
import common
import di
import memory
import panel
import reach
import stats

CAMERA_ASPECT = 1.2173333          # the game camera's own aspect ratio


def project(cam, points, aspect):
    """World points (N, 3) to normalised screen coordinates, 0..1 from the top left."""
    eye = np.array(cam.eye)
    fwd = np.array(cam.interest) - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, (0, 1, 0))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    d = np.asarray(points) - eye
    half = (d @ fwd) * np.tan(np.radians(cam.fov) / 2)
    return np.stack([0.5 + (d @ right) / (half * aspect) / 2,
                     0.5 - (d @ up) / half / 2], 1)


def fit(width, height, aspect):
    """The game picture inside a window with black bars: x, y, w, h."""
    w, h = min(width, height * aspect), min(height, width / aspect)
    return (width - w) / 2, (height - h) / 2, w, h


def adjust(rect, args):
    """Apply the manual size and position corrections to the detected picture."""
    x, y, w, h = rect
    new_w, new_h = w * args.scale * args.stretch, h * args.scale
    return (x + (w - new_w) / 2 + w * args.shift_x / 100,
            y + (h - new_h) / 2 + h * args.shift_y / 100, new_w, new_h)


def window_rect(base, args):
    """The overlay window itself: the followed rectangle, resized about its centre and moved."""
    x, y, w, h = base
    new_w, new_h = w * args.window_width / 100, h * args.window_height / 100
    return (round(x + (w - new_w) / 2 + args.window_x), round(y + (h - new_h) / 2 + args.window_y),
            round(new_w), round(new_h))


def move_window(hwnd, rect):
    """Windows only: put a window on top at a rectangle in physical pixels. Returns success."""
    import ctypes
    from ctypes import wintypes
    set_pos = ctypes.WinDLL("user32", use_last_error=True).SetWindowPos
    # Declare the types: the "always on top" handle (-1) must be passed at full pointer width.
    set_pos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
    set_pos.restype = wintypes.BOOL
    if set_pos(hwnd, wintypes.HWND(-1), *rect, 0x0010):            # 0x0010: do not take focus
        return True
    print(f"Windows refused to move the overlay (error {ctypes.get_last_error()}).")
    return False


def screen_rect(near):
    """Windows only: the whole monitor that holds most of the rectangle `near`."""
    import ctypes
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32 = ctypes.windll.user32
    user32.MonitorFromRect.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    x, y, w, h = near
    area = wintypes.RECT(x, y, x + w, y + h)
    info = MonitorInfo(cbSize=ctypes.sizeof(MonitorInfo))
    user32.GetMonitorInfoW(user32.MonitorFromRect(ctypes.byref(area), 2), ctypes.byref(info))
    r = info.rcMonitor
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def corners(player):
    """World position of the heatmap's corners: top left, top right, bottom right, bottom left."""
    x0, x1 = reach.X_MIN, reach.X_MAX
    y0, y1 = reach.Y_MIN, reach.Y_MAX
    px, py = player.position.x, player.position.y
    return [(px + x, py + y, 0) for x, y in ((x0, y1), (x1, y1), (x1, y0), (x0, y0))]


def find_dolphin():
    """Process id and name of a running Dolphin (Slippi uses non-default names)."""
    for p in psutil.process_iter(["pid", "name"]):
        name = p.info["name"] or ""
        if "dolphin" in name.lower() and "launcher" not in name.lower():
            return p.info["pid"], name
    raise SystemExit("Dolphin is not running. Start Slippi Dolphin and a match first.")


# Vanilla, and UnclePunch's Training Mode and its Community Edition, which are patched 1.02.
GAME_IDS = (b"GALE01", b"GTME01")


def check_game(read):
    game, revision = read(0x80000000, 6), read(0x80000007, 1)[0]
    if game not in GAME_IDS or revision != 2:
        raise SystemExit("This needs Melee NTSC 1.02 or a Training Mode build of it. Running now: "
                         f"{game.decode('ascii', 'replace')}, revision {revision}.")


def connect():
    pid, name = find_dolphin()
    os.environ["DME_DOLPHIN_PROCESS_NAME"] = name      # must be set before hooking
    import dolphin_memory_engine as dme
    dme.hook()
    if not dme.is_hooked():
        raise SystemExit(f"Found {name} but could not read it. Is a game running? "
                         "Try running this terminal as administrator.")
    check_game(dme.read_bytes)
    return pid, memory.Melee(dme.read_bytes)


def use_real_pixels():
    """Windows only: stop display scaling from shrinking the sizes we are told."""
    import ctypes
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


def grab(rect):
    """The pixels of a screen rectangle, without the overlay itself."""
    from PIL import ImageGrab
    x, y, w, h = rect
    return np.asarray(ImageGrab.grab((x, y, x + w, y + h), all_screens=True))


def game_window_rect(pid):
    """Windows only: screen rectangle (physical pixels) of Dolphin's game window."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            r, origin = wintypes.RECT(), wintypes.POINT(0, 0)
            user32.GetClientRect(hwnd, ctypes.byref(r))
            user32.ClientToScreen(hwnd, ctypes.byref(origin))
            if r.right > 200 and r.bottom > 150:
                # The render window's title has "|" separators; prefer it.
                found.append(("|" in title.value, r.right * r.bottom,
                              (origin.x, origin.y, r.right, r.bottom)))
        return True

    user32.EnumWindows(visit, 0)
    return max(found)[2] if found else None


class Source:
    """Turns game memory into (camera, [(port, image, player)]), or None to draw nothing.

    With background=True the maths runs on a worker thread, so the overlay keeps following
    the camera while a new heatmap is being worked out.
    """

    def __init__(self, game, args, background=False):
        self.game, self.args = game, args
        self.history = collections.deque()      # (time read, snapshot)
        self.pool = concurrent.futures.ThreadPoolExecutor(1) if background else None
        self.workers = concurrent.futures.ThreadPoolExecutor(min(4, os.cpu_count() or 1))
        self.job, self.drawn, self.cache = None, [], {}
        self.falling = {}                       # projectile -> (time, speed, gravity)
        self.lines = []                         # DI paths: [(kind, world points)]
        self.marks = []                         # (position, collision box) in hitstun

    def close(self):
        if self.pool:
            self.pool.shutdown(cancel_futures=True)
        self.workers.shutdown(cancel_futures=True)

    def snapshot(self):
        g = self.game
        if g.mode() not in memory.OFFLINE_MODES:
            return None
        cam = g.camera()
        players, launches = [], []
        live = {}
        for port in sorted(set(self.args.ports)):
            p = g.player(port)
            if p and p.character in stats.CHARACTERS:
                values = g.stats_at(g.fighter(port))
                players.append(((port, 0), p, values,
                                self.flying(g.projectiles(port), p, live),
                                self.edges(port, p), g.shield_stun(port)))
                nana = g.player(port, follower=True)
                if nana:
                    values = g.stats_at(g.fighter(port, follower=True))
                    players.append(((port, 1), nana, values, (), self.edges(port, nana, True),
                                    g.shield_stun(port, True)))
                launch = g.launch(port) if self.args.di_lines else None
                if launch:
                    launches.append(launch)
        self.falling = live
        return (cam, players, launches) if cam and players else None

    def edges(self, port, p, follower=False):
        """The surface underfoot, relative to the character."""
        ends = self.game.floor_edges(port, follower)
        return ends and tuple(end - p.position.x for end in ends)

    def flying(self, items, p, live):
        """Projectiles relative to their owner, one entry per hitbox.

        Gravity is not stored in one place, so it is measured from how the speed changes.
        """
        now = time.monotonic()
        out = []
        for ident, x, y, vx, vy, life, boxes in items:
            then, old_vy, fall = self.falling.get(ident, (now, vy, 0.0))
            frames = round((now - then) * 60)
            if frames >= 1:
                change = (vy - old_vy) / frames
                fall = change if -0.5 <= change <= 0 else 0.0      # a bounce is not gravity
                then, old_vy = now, vy
            live[ident] = (then, old_vy, fall)
            out += [(bx - p.position.x, by - p.position.y, vx, vy, 99 if life is None else life,
                     radius, fall) for bx, by, radius in boxes]
        return tuple(out)

    def settings(self):
        a = self.args
        return (a.window, common.enabled(a), common.cell(a), a.contrast, a.alpha, a.show,
                common.line_width(a), a.grab_colour, a.attacks, common.moves_off(a),
                common.detail(a))

    def render(self, players, settings):
        window, enabled, cell, contrast, alpha, show, width, purple, attacks, off, detail = settings
        several = len({k[0] for k, *_ in players}) > 1

        def one(player):
            port, p, values, shots, edges, stun = player
            key = (p.character, p.action.value, p.action_frame, round(p.position.x, 1),
                   round(p.position.y, 1), p.facing, p.on_ground, p.jumps_left, several,
                   tuple(tuple(round(v, 1) for v in s) for s in shots), stun,
                   edges and tuple(round(e, 1) for e in edges), settings)
            cached = self.cache.get(port)
            if not cached or cached[0] != key:
                grid, grabs = reach.compute(p, window, values, enabled, cell, split_grabs=True,
                                            off=off, projectiles=shots, edges=edges, stun=stun)
                grid, grabs = common.select(grid, grabs, attacks, purple)
                image, *place = common.heat_rgba(grid, window, contrast,
                                                 port[0] if several else None, alpha,
                                                 show, width, grabs, detail, crop_only=True)
                cached = self.cache[port] = (key, image, place)
            return port, cached[1], p, cached[2]

        # Several characters are worked out side by side.
        return list(self.workers.map(one, players) if len(players) > 1 else map(one, players))

    def delayed(self, now, read_at):
        """The newest reading that is at least `delay` game frames old."""
        self.history.append((read_at, now))
        cutoff = read_at - self.args.delay / 60
        while len(self.history) > 1 and self.history[1][0] <= cutoff:
            self.history.popleft()
        return self.history[0][1]

    def next(self):
        now = self.snapshot()
        if now is None:                      # never leave a heatmap up in a blocked mode
            self.history.clear()
            self.drawn, self.job, self.lines, self.marks = [], None, [], []
            return None
        cam, players, launches = self.delayed(now, time.monotonic())
        self.lines = [line for launch in launches for line in di.paths(launch)]
        self.marks = [((l.x, l.y), di.box(l)) for l in launches]
        if self.pool is None:
            self.drawn = self.render(players, self.settings())
        else:
            if self.job and self.job.done():
                self.drawn = self.job.result()
                self.job = None
            if self.job is None:
                self.job = self.pool.submit(self.render, players, self.settings())
        # The shape may be a few milliseconds old, but it is placed where the character is now.
        current = {port: p for port, p, *_ in players}
        shown = [(port, image, current[port], place)
                 for port, image, _, place in self.drawn if port in current]
        return (cam, shown) if shown else None


def make_widget(source, args, pid=None):
    from PySide6 import QtCore, QtGui, QtWidgets

    class Overlay(QtWidgets.QWidget):
        frame = None
        seen = None                        # last picture shape detected
        placed = None                      # last window rectangle reported
        looking, looked = None, 0.0        # screen grab in progress, and when it started
        watcher = concurrent.futures.ThreadPoolExecutor(1)

        def __init__(self):
            flags = (QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
                     | QtCore.Qt.Tool | QtCore.Qt.WindowTransparentForInput)
            super().__init__(None, flags)
            self.setAttribute(QtCore.Qt.WA_TranslucentBackground)

        def tick(self):
            try:
                self.frame = source.next()
            except RuntimeError:           # game closed
                QtWidgets.QApplication.quit()
            self.update()

        def follow(self):
            if args.rect:
                self.setGeometry(*window_rect(args.rect, args))
                return
            base = game_window_rect(pid)
            if base and args.cover == "screen":
                base = screen_rect(base)
            if not base:
                if self.placed is None:
                    print("Dolphin's game window was not found yet.")
                    self.placed = ()
                return
            target = window_rect(base, args)
            if not move_window(int(self.winId()), target):
                return
            if target != self.placed:
                print(f"Game area {base}, overlay window {target} (x, y, width, height)")
                self.placed = target
            if args.auto_shape:
                self.check_shape(base)

        def check_shape(self, base):
            """Screen grabs are slow, so take one a second, away from the drawing thread."""
            if self.looking and self.looking.done():
                self.match_shape(self.looking.result())
                self.looking = None
            if self.looking is None and time.monotonic() - self.looked >= 1:
                self.looked = time.monotonic()
                self.looking = self.watcher.submit(grab, base)

        def match_shape(self, pixels):
            shape = align.detect_shape(pixels)
            if shape and shape == self.seen:       # twice in a row, to skip odd frames
                args.picture_aspect = shape
            self.seen = shape

        def paintEvent(self, _):
            if args.show_frame:            # yellow: the overlay window itself
                edge = QtGui.QPainter(self)
                edge.setPen(QtGui.QPen(QtGui.QColor(255, 230, 0), 3))
                edge.drawRect(self.rect().adjusted(1, 1, -2, -2))
                edge.end()
            if self.frame is None:
                return
            cam, layers = self.frame
            x, y, pw, ph = adjust(fit(self.width(), self.height(), args.picture_aspect), args)
            camera_aspect = args.camera_aspect or args.picture_aspect
            if not args.camera_aspect and abs(args.picture_aspect - 4 / 3) < 0.01:
                camera_aspect = CAMERA_ASPECT          # 4:3 is the same view, stretched
            painter = QtGui.QPainter(self)
            if args.show_frame:            # where the overlay thinks the game picture is
                painter.setPen(QtGui.QPen(QtGui.QColor(0, 255, 0), 3))
                painter.drawRect(QtCore.QRectF(x, y, pw, ph).adjusted(1, 1, -2, -2))
            painter.setClipRect(QtCore.QRectF(x, y, pw, ph))
            painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            for port, image, player, (left, top, w, h) in layers:
                if not image.size:
                    continue
                pts = project(cam, corners(player), camera_aspect) * (pw, ph) + (x, y)
                src = QtGui.QPolygonF([QtCore.QPointF(*c)
                                       for c in ((0, 0), (w, 0), (w, h), (0, h))])
                dst = QtGui.QPolygonF([QtCore.QPointF(*c) for c in pts])
                transform = QtGui.QTransform()
                if not QtGui.QTransform.quadToQuad(src, dst, transform):
                    continue
                painter.setTransform(transform)
                high, wide = image.shape[:2]   # only the used part of the picture is sent
                painter.drawImage(QtCore.QPointF(left, top), QtGui.QImage(
                    image.data, wide, high, 4 * wide, QtGui.QImage.Format_RGBA8888))
            painter.resetTransform()           # key: which ports are being drawn
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            for kind, points in source.lines:
                world = [(px, py, 0) for px, py in points]
                flat = project(cam, world, camera_aspect) * (pw, ph) + (x, y)
                line = QtGui.QPolygonF([QtCore.QPointF(*c) for c in flat])
                for colour, thick in (((0, 0, 0), 5), (common.DI_COLOURS[kind], 2)):
                    painter.setPen(QtGui.QPen(QtGui.QColor(*colour), thick))
                    painter.drawPolyline(line)
                    painter.drawEllipse(line[line.size() - 1], 3, 3)    # where hitstun ends
                for i in di.ticks(points, args.di_step):
                    at, before = line[i], line[i - 1]
                    dx, dy = at.x() - before.x(), at.y() - before.y()
                    size = max((dx * dx + dy * dy) ** 0.5, 1e-6)
                    across = QtCore.QPointF(-dy / size * 6, dx / size * 6)
                    for colour, thick in (((0, 0, 0), 4), (common.DI_COLOURS[kind], 2)):
                        painter.setPen(QtGui.QPen(QtGui.QColor(*colour), thick))
                        painter.drawLine(at - across, at + across)
                    text = at + QtCore.QPointF(5, -5)
                    painter.setPen(QtGui.QColor(0, 0, 0))
                    painter.drawText(text + QtCore.QPointF(1, 1), str(i))
                    painter.setPen(QtGui.QColor(*common.DI_COLOURS[kind]))
                    painter.drawText(text, str(i))
            for spot, ecb in source.marks:      # on top: the ECB and the point DI moves
                world = [(px, py, 0) for px, py in ecb + [spot]]
                flat = project(cam, world, camera_aspect) * (pw, ph) + (x, y)
                *corner, dot = [QtCore.QPointF(*c) for c in flat]
                painter.setBrush(QtCore.Qt.NoBrush)
                for colour, thick in (((0, 0, 0), 4), (common.ECB_COLOUR, 2)):
                    painter.setPen(QtGui.QPen(QtGui.QColor(*colour), thick))
                    painter.drawPolygon(QtGui.QPolygonF(corner))
                painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 2))
                painter.setBrush(QtGui.QColor(255, 255, 255))
                painter.drawEllipse(dot, 4.5, 4.5)
                painter.setBrush(QtCore.Qt.NoBrush)
            for row, ((port, _), _, player, _) in enumerate(layers):
                text = f"P{port} {player.character.name}  {args.window}f"
                at = QtCore.QPointF(x + 10, y + 22 + 18 * row)
                painter.setPen(QtGui.QColor(0, 0, 0))
                painter.drawText(at + QtCore.QPointF(1, 1), text)
                painter.setPen(QtGui.QColor(*common.PORT_COLOURS[port]))
                painter.drawText(at, text)

    return Overlay()


def parse(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="print readings instead of drawing")
    common.add_arguments(ap)
    ap.add_argument("--no-panel", action="store_true", help="do not show the settings window")
    ap.add_argument("--delay", type=int, default=1, help="frames to lag, to match the picture")
    ap.add_argument("--alpha", type=int, default=110, help="opacity 0-255")
    ap.add_argument("--picture-aspect", type=float,
                    help="shape of the game picture (default: detected from the window)")
    ap.add_argument("--camera-aspect", type=float, help="set 1.2173 if you stretch to 4:3")
    ap.add_argument("--scale", type=float, default=1.0, help="resize the drawing, e.g. 1.05")
    ap.add_argument("--stretch", type=float, default=1.0, help="widen or narrow the drawing only")
    ap.add_argument("--shift-x", type=float, default=0.0, help="move right, percent of width")
    ap.add_argument("--shift-y", type=float, default=0.0, help="move down, percent of height")
    ap.add_argument("--show-frame", action="store_true", help="outline the assumed game picture")
    ap.add_argument("--cover", choices=("game", "screen"), default="game",
                    help="size the overlay to Dolphin's window, or to the whole monitor")
    ap.add_argument("--window-width", type=float, default=100, help="overlay width, percent")
    ap.add_argument("--window-height", type=float, default=100, help="overlay height, percent")
    ap.add_argument("--window-x", type=int, default=0, help="move the overlay right, pixels")
    ap.add_argument("--window-y", type=int, default=0, help="move the overlay down, pixels")
    ap.add_argument("--rect", type=lambda s: [int(v) for v in s.split(",")],
                    help="x,y,width,height of the game picture (needed outside Windows)")
    args = ap.parse_args(argv)
    if args.window < 1 or args.window > 60 or not 0.15 <= args.cell <= 3:
        ap.error("--window must be 1-60 and --cell 0.15-3")
    if not 0 <= args.di_step <= 60:
        ap.error("--di-step must be 0-60")
    if not 0.1 <= args.outline_cell <= 3:
        ap.error("--outline-cell must be 0.1-3")
    if not (1 <= args.outline_width <= 12 and 0.3 <= args.scale <= 3 and 0.3 <= args.stretch <= 3):
        ap.error("--outline-width must be 1-12, --scale and --stretch 0.3-3")
    if not all(25 <= v <= 300 for v in (args.window_width, args.window_height)):
        ap.error("--window-width and --window-height must be 25-300")
    args.auto_shape = args.picture_aspect is None
    args.picture_aspect = args.picture_aspect or 73 / 60
    return args


def g_values(game, port):
    s = game.stats_at(game.fighter(port))
    return (f"dash {s.dash:.2f} jumpsquat {s.squat} full/short hop {s.full_vy:.2f}/{s.hop_vy:.2f} "
            f"gravity {s.gravity:.3f} fastfall {s.fast_fall:.2f} landing {s.land}")


def check(game, args, pid):
    while True:
        if sys.platform == "win32":
            r = game_window_rect(pid)
            if r:
                shape = align.detect_shape(grab(r))
                print(f"window x,y,w,h {r} picture shape {shape and round(shape, 3)}")
            else:
                print("game window not found")
        mode = game.mode()
        print(f"mode {mode:#04x} ({memory.OFFLINE_MODES.get(mode, 'blocked')})")
        if mode in memory.OFFLINE_MODES:
            cam = game.camera()
            print("  camera", cam and tuple(np.round(cam.eye, 1)), "fov", cam and round(cam.fov, 1))
            for port in (1, 2, 3, 4):
                p = game.player(port)
                if p:
                    print(f"  P{port} {p.character.name} {p.action.name} frame {p.action_frame} "
                          f"x {p.position.x:.1f} y {p.position.y:.1f} "
                          f"{'right' if p.facing else 'left'} "
                          f"{'ground' if p.on_ground else 'air'} jumps {p.jumps_left} "
                          f"{p.percent:.0f}%")
                    print("     ", g_values(game, port))
        time.sleep(1)


def main():
    args = parse()
    if sys.platform != "win32" and not (args.rect or args.check):
        raise SystemExit("Outside Windows, pass --rect x,y,width,height")
    if sys.platform == "win32":
        use_real_pixels()
    pid, game = connect()
    try:
        if args.check:
            check(game, args, pid)
        else:
            run(game, args, pid)
    except KeyboardInterrupt:
        pass
    finally:
        import dolphin_memory_engine as dme
        dme.un_hook()
    print("Closed.")


def run(game, args, pid):
    """Show the overlay until Ctrl+C or the game closes."""
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication(sys.argv[:1])
    source = Source(game, args, background=True)
    widget = make_widget(source, args, pid)
    widget.show()
    widget.follow()
    controls = None
    if not args.no_panel:
        controls = panel.make_panel(args, app.quit)
        controls.show()
    for interval, fn in ((8, widget.tick), (300, widget.follow)):
        timer = QtCore.QTimer(widget)
        timer.setTimerType(QtCore.Qt.PreciseTimer)
        timer.timeout.connect(fn)
        timer.start(interval)
    # Ask Qt to stop on Ctrl+C. The frequent timer above lets Python notice the signal.
    previous = signal.signal(signal.SIGINT, lambda *_: app.quit())
    try:
        app.exec()
    finally:
        signal.signal(signal.SIGINT, previous)
        widget.close()
        if controls:
            controls.hide()
        source.close()

if __name__ == "__main__":
    main()
