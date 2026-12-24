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
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setitem(sys.modules, "dolphin_memory_engine", types.SimpleNamespace(is_hooked=lambda: False))
    out = tmp_path / "out.txt"
    assert overlay.self_test(out) and "FAILED" not in out.read_text() and "heatmap ok" in out.read_text()
