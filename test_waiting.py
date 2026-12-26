"""Tests for the window shown until a game is running."""
import overlay
import waiting


def test_waits_until_there_is_a_game(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    tries = []

    def connect():
        tries.append(1)
        if len(tries) == 1:
            raise SystemExit("Dolphin is not running.")
        if len(tries) == 2:
            raise RuntimeError("cannot read yet")
        return "game"
    before = set(app.topLevelWidgets())
    assert waiting.wait_for_game(connect, "Test", every=5) == "game" and len(tries) == 3
    assert set(app.topLevelWidgets()) <= before               # gone, not left for another thread to clean up
    assert waiting.wait_for_game(lambda: "at once", "Test") == "at once"


def test_can_be_closed_while_waiting(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def connect():
        raise SystemExit("Dolphin is not running.")

    def leave():
        box = app.activeModalWidget()
        assert box.findChild(QtWidgets.QLabel, "status").text() == "Dolphin is not running."
        box.findChild(QtWidgets.QPushButton).click()
    QtCore.QTimer.singleShot(30, leave)
    assert waiting.wait_for_game(connect, "Test", every=5) is None


def test_errors_are_shown_and_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    shown = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical", lambda *a: shown.append(a[2]))
    monkeypatch.setattr(waiting, "LOG", tmp_path / "x" / "error.log")
    waiting.report(SystemExit("Pick another port."), "Test")
    assert shown == ["Pick another port."] and not waiting.LOG.exists()
    waiting.report(ValueError("odd"), "Test")
    assert "ValueError: odd" in shown[1] and "ValueError: odd" in waiting.LOG.read_text()


def test_self_test(monkeypatch, tmp_path):
    import sys
    import types
    out = tmp_path / "out.txt"
    if sys.platform == "win32":
        # Previous tests may have initialized Qt offscreen. Window discovery needs real HWNDs.
        import subprocess
        monkeypatch.setenv("QT_QPA_PLATFORM", "windows")
        subprocess.run([sys.executable, overlay.__file__, "--self-test", str(out)], check=True, timeout=60)
    else:
        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
        monkeypatch.setitem(sys.modules, "dolphin_memory_engine", types.SimpleNamespace(is_hooked=lambda: False))
        assert overlay.self_test(out)
    assert "FAILED" not in out.read_text() and "heatmap ok" in out.read_text()


def test_stays_open_between_games(monkeypatch):
    """Two games close by themselves, the settings carry over, and closing the settings window ends it."""
    import sys
    import types
    from PySide6 import QtCore, QtWidgets
    from test_overlay import fake
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    unhooked, games, seen, before = [], [], [], set(app.topLevelWidgets())
    monkeypatch.setitem(sys.modules, "dolphin_memory_engine", types.SimpleNamespace(un_hook=lambda: unhooked.append(1)))
    monkeypatch.setattr(overlay.sys, "argv", ["overlay.py", "--rect", "0,0,640,480"])
    real_wait = waiting.wait_for_game
    monkeypatch.setattr(waiting, "wait_for_game", lambda c, t, at_once=True: real_wait(c, t, 10, at_once))

    def connect():
        game = fake()
        games.append(game)
        settings = lambda: next(w for w in app.topLevelWidgets() if "Settings" in w.windowTitle() and w not in before)
        box = lambda: settings().findChild(QtWidgets.QSpinBox, "window")
        if len(games) < 3:
            def leave():
                seen.append(box().value())
                box().setValue(box().value() + 5)
                game.read = lambda a, n: (_ for _ in ()).throw(RuntimeError("closed"))
            QtCore.QTimer.singleShot(150, leave)
        else:
            QtCore.QTimer.singleShot(150, lambda: (seen.append(box().value()), settings().close()))
        return 1, game
    monkeypatch.setattr(overlay, "connect", connect)
    overlay.main()
    assert seen == [7, 12, 17] and len(games) == len(unhooked) == 3
    assert set(app.topLevelWidgets()) <= before


def test_quit_while_waiting_for_the_next_game(monkeypatch):
    import sys
    import types
    from PySide6 import QtCore, QtWidgets
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setitem(sys.modules, "dolphin_memory_engine", types.SimpleNamespace(un_hook=lambda: None))
    monkeypatch.setattr(overlay.sys, "argv", ["overlay.py", "--rect", "0,0,640,480"])
    runs = []
    monkeypatch.setattr(overlay, "connect", lambda: (1, None))
    monkeypatch.setattr(overlay, "run", lambda *a: runs.append(1) or True)
    QtCore.QTimer.singleShot(60, lambda: app.activeModalWidget().findChild(QtWidgets.QPushButton).click())
    overlay.main()
    assert runs == [1]
