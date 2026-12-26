"""Read-only Melee Unlocked Source Port support for verified x64 game layouts."""
import ctypes as ct
import hashlib
import struct
import sys
from functools import lru_cache
from pathlib import Path

import psutil

import memory
from unlocked_builds import BUILDS


class Melee(memory.Melee):
    # x64 layout from the matching game debug types (Fighter, StaticPlayer,
    # HSD_GObj, HSD_JObj, CollData, Item and HitCapsule). See UNLOCKED.md.
    SLOT_SIZE = 3744
    FLOOR_LINE, HITBOXES, HITBOX_SIZE = 2508, 1936, 520
    FIGHTER_HITBOXES, FIGHTER_HITBOX_SIZE = 2744, 512
    ptr_size, line_stride, attr_shift = 8, 16, 32
    user_data, skeleton, sibling, child, joint_anim = 72, 64, 16, 32, 160
    hit_pos, owner, item_pos, item_vel, item_life = 80, 1680, 84, 72, 4768
    kind, motion, facing = 8, 20, 64
    position, velocity, knockback = 196, 148, 160
    ground_air, ground_speed, stick = 244, 256, 1928
    ecb, animation_frame, animation_rate = 2304, 2608, 2616
    percent, hitlag, jumps_used, hitstun = 8116, 8428, 8440, 11384

    def __init__(self, read, symbols, settings=()):
        super().__init__(read)
        self.SCENE = symbols['state_machine']
        self.FRAMES = symbols['gm_80479D58'] + 8
        self.online = symbols['mu_online']
        self.camera_base = symbols['game_camera']
        self.SLOTS = symbols['player_slots']
        self.STAGE_INFO = symbols['stage_info']
        self.STAGE_KIND = self.STAGE_INFO + 136
        self.ITEM_LISTS = symbols['HSD_GObjPLinkHead']
        self.STAGE_POINTS = symbols['groundCollVtx']
        self.STAGE_LINES = symbols['groundCollLine']
        self.COMMON = symbols['p_ftCommonData']
        self.wide = 'truewidescreen 1' in settings or 'widescreen 1' in settings
        self.fit_window = 'truewidescreen 1' in settings and 'truewsaspect 3' in settings

    def pointer(self, a):
        return struct.unpack('<Q', self.read(a, 8))[0]

    def u32(self, a):
        return struct.unpack('<I', self.read(a, 4))[0]

    def floats(self, a, n=1):
        return struct.unpack(f'<{n}f', self.read(a, n * 4))

    @staticmethod
    def valid(ptr):
        return 0x80000000 <= ptr < 0x82800000 - 0x3000

    def mode(self):
        # MuOnlineState begins with active, pending and test (three 32-bit ints).
        return 0 if any(self.read(self.online, 12)) else super().mode()

    def camera(self):
        base = self.camera_base
        if not self.valid(self.pointer(base)):
            return None
        ix, iy, iz = self.floats(base + 24, 3)
        ex, ey, ez = self.floats(base + 48, 3)
        fov, = self.floats(base + 72)
        tx, ty = self.floats(base + 136, 2)
        if 1 < fov < 170:
            return memory.Camera((ex + tx, ey + ty, ez), (ix + tx, iy + ty, iz), fov, self.wide)


class Reader:
    """Windows handle with PROCESS_VM_READ only. The game maps MEM1 and its DLL contiguously."""
    def __init__(self, pid):
        kernel = self.kernel = ct.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = ct.c_void_p
        kernel.ReadProcessMemory.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_size_t, ct.c_void_p]
        kernel.CloseHandle.argtypes = [ct.c_void_p]
        self.handle = kernel.OpenProcess(0x10, False, pid)
        if not self.handle:
            raise ct.WinError(ct.get_last_error())

    def __call__(self, address, size):
        if not 0 < size <= 4096 or not 0x80000000 <= address <= 0x84000000 - size:
            raise RuntimeError('Invalid game address')
        buf = ct.create_string_buffer(size)
        if not self.kernel.ReadProcessMemory(self.handle, address, buf, size, None):
            raise RuntimeError('Melee Unlocked closed or still loading')
        return buf.raw

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


@lru_cache(maxsize=8)
def identify(path, mtime_ns, size):
    """Cache both supported and unknown builds until the file changes."""
    with path.open('rb') as f:
        header = f.read(512)
        f.seek(0)
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    return BUILDS.get(digest), header


def attach(pid, folder):
    dll = folder / 'melee_game.dll'
    info = dll.stat()
    symbols, header = identify(dll, info.st_mtime_ns, info.st_size)
    if not symbols:
        raise SystemExit('Unsupported Melee Unlocked build. See the supported builds in the readme.')
    ini = folder / 'port-settings.ini'
    settings = ini.read_text(errors='replace').splitlines() if ini.exists() else ()
    reader = Reader(pid)
    try:
        if reader(0x82800000, len(header)) != header:
            raise RuntimeError('Waiting for the matching game DLL')
        game = Melee(reader, symbols, settings)
        game.mode()
        return game
    except Exception:
        reader.close()
        raise


def connect(window):
    if sys.platform != "win32":
        raise SystemExit("Melee Unlocked support requires Windows.")
    reason = 'Start an offline match in Melee Unlocked (Source Port).'
    for proc in psutil.process_iter(['name']):
        if (proc.info['name'] or '').lower() != 'melee_source.exe' or not window(proc.pid):
            continue
        try:
            return proc.pid, attach(proc.pid, Path(proc.exe()).parent)
        except SystemExit as error:
            reason = str(error)
        except (RuntimeError, OSError, psutil.Error):
            reason = 'Waiting for Melee Unlocked to finish loading.'
    raise SystemExit(reason)
