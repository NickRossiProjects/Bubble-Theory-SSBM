"""Synthetic native layouts and backend selection. No emulator or game files required."""
import hashlib
import struct
import sys
from types import SimpleNamespace

import pytest

import memory
import overlay
import unlocked
from unlocked_builds import BUILDS


def fixture_game():
    ram = {}
    def read(address, n):
        return bytes(ram.get(address + i, 0) for i in range(n))

    def put(address, fmt, *values):
        ram.update(enumerate(struct.pack(fmt, *values), address))

    game = unlocked.Melee(read, next(iter(BUILDS.values())), ['truewidescreen 1', 'truewsaspect 3'])
    put(game.SCENE, 'B', 2)
    put(game.FRAMES, '<I', 312)
    put(game.camera_base, '<Q', 0x80700000)
    put(game.camera_base + 24, '<3f', 0, 16, 0)
    put(game.camera_base + 48, '<3f', 0, 40, 239)
    put(game.camera_base + 72, '<f', 30)
    obj, fp = 0x81A01000, 0x81B00000
    put(game.SLOTS + 3744 + 176, '<Q', obj)
    put(obj + 72, '<Q', fp)
    put(fp, '<QI', obj, 1)    # Fox
    put(fp + 20, '<I', 14)
    put(fp + 196, '<2f', 12, 20)
    put(fp + 32 + 0x12C, '>f', 1.9)
    put(fp + 32 + 0x168, '>I', 2)
    put(fp + 8440, 'B', 1)
    put(fp + 2744, '<I', 1)
    put(fp + 2744 + 28, '<f', 4.5)
    put(fp + 2744 + 80, '<2f', 13, 22)
    return game, put


def test_native_frame():
    game, put = fixture_game()
    assert game.frames() == 312 and game.fit_window
    assert game.camera() == memory.Camera((0, 40, 239), (0, 16, 0), 30, True)
    player = game.player(2)
    assert player.character.name == 'FOX' and player.position.x == 12
    assert player.jumps_left == 1 and player.on_ground
    assert game.stats_at(game.fighter(2)).dash == pytest.approx(1.9)
    assert game.hitboxes(2) == ((13, 22, 4.5),)
    put(game.SLOTS + 3744 + 176, '<Q', 0x181A01000)
    assert game.player(2) is None    # do not truncate native pointers


@pytest.mark.parametrize('scene,flags', [(2, (1, 0, 0)), (14, (0, 1, 0)), (28, (0, 0, 1)),
                                         (8, (0, 0, 0)), (255, (0, 0, 0))])
def test_blocked_snapshot(scene, flags):
    game, put = fixture_game()
    put(game.SCENE, 'B', scene)
    put(game.online, '<III', *flags)
    source = overlay.Source(game, overlay.parse([]))
    try:
        assert source.snapshot() is None
    finally:
        source.close()


def test_transition_during_read(monkeypatch):
    game, put = fixture_game()
    original = game.camera

    def transition():
        put(game.online, '<I', 1)
        return original()

    source = overlay.Source(game, overlay.parse([]))
    try:
        assert source.snapshot() is not None
        monkeypatch.setattr(game, 'camera', transition)
        assert source.snapshot() is None
    finally:
        source.close()


def test_unknown_dll_never_opens_process(tmp_path, monkeypatch):
    (tmp_path / 'melee_game.dll').write_bytes(b'unknown')
    monkeypatch.setattr(unlocked, 'Reader', lambda pid: pytest.fail('unexpected attach'))
    with pytest.raises(SystemExit, match='Unsupported'):
        unlocked.attach(1, tmp_path)


def test_failed_attach_releases_reader(tmp_path, monkeypatch):
    data = b'MZ' + bytes(510)
    (tmp_path / 'melee_game.dll').write_bytes(data)
    monkeypatch.setitem(BUILDS, hashlib.sha256(data).hexdigest(), next(iter(BUILDS.values())))
    closed = []

    class WrongImage:
        def __call__(self, address, size):
            return bytes(size)

        def close(self):
            closed.append(True)

    monkeypatch.setattr(unlocked, 'Reader', lambda pid: WrongImage())
    with pytest.raises(RuntimeError):
        unlocked.attach(1, tmp_path)
    assert closed == [True]


def test_detection_and_explicit_choice(monkeypatch):
    monkeypatch.setattr(overlay, 'connect_dolphin', lambda: (1, 'dolphin'))
    monkeypatch.setattr(unlocked, 'connect', lambda window: (2, 'native'))
    assert overlay.connect() == (1, 'dolphin')
    assert overlay.connect('unlocked') == (2, 'native')

    def idle():
        raise SystemExit('idle')

    monkeypatch.setattr(overlay, 'connect_dolphin', idle)
    assert overlay.connect() == (2, 'native')
    with pytest.raises(SystemExit, match='idle'):
        overlay.connect('dolphin')


def test_disconnect_is_backend_specific(monkeypatch):
    closed = []
    monkeypatch.setitem(sys.modules, 'dolphin_memory_engine', SimpleNamespace(un_hook=lambda: closed.append('dme')))
    game, _ = fixture_game()
    game.read = SimpleNamespace(close=lambda: closed.append('native'))
    overlay.unhook(game)
    overlay.unhook(memory.Melee(None))
    assert closed == ['native', 'dme']
