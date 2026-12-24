"""pytest test_app.py: the analyzer's window, with the analysis itself replaced."""
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

import analyze
import app


@pytest.fixture
def window(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(app, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(app, "LOG", tmp_path / "error.log")
    qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = app.Window()
    w.folder.setText(str(tmp_path))
    w.opened = []
    monkeypatch.setattr(w, "open_report", lambda: w.opened.append(w.report))

    def wait():
        end = time.time() + 10
        while w.work and time.time() < end:
            qt.processEvents()
            time.sleep(.005)
        assert w.work is None
    w.wait = wait
    return w


def test_options(window):
    args = window.options()
    assert args.code is args.look is args.character is args.vs is args.since is None and args.no_open
    window.who.setCurrentIndex(1)
    assert window.options() == "Type the connect code."
    window.name.setText(" abcd#123 ")
    window.vs.setCurrentIndex(window.vs.findText("Fox"))
    window.since.setText("2026-10-01")
    args = window.options()
    assert (args.code, args.look, args.vs, args.since) == ("abcd#123", None, "Fox", "2026-10-01")
    window.until.setText("yesterday")
    assert "2026-12-24" in window.options()
    window.until.clear()
    window.folder.clear()
    assert "folder" in window.options()


def test_success_opens_the_report(window, monkeypatch, tmp_path):
    def analyse(args, say, progress, cancelled, reports):
        say("Reading 2 replays")
        progress(2, 2, 0.0)
        return reports / "report.html"
    monkeypatch.setattr(analyze, "analyse", analyse)
    window.start_or_stop()
    assert window.go.text() == "Stop" and not window.form.isEnabled()
    window.wait()
    assert window.opened == [tmp_path / "reports" / "report.html"] and window.go.text() == "Analyze"
    assert "Reading 2 replays" in window.log.toPlainText() and window.open.isEnabled()


def test_problems_are_shown(window, monkeypatch, tmp_path):
    def missing(*_):
        raise SystemExit("No .slp files found")
    monkeypatch.setattr(analyze, "analyse", missing)
    window.start_or_stop()
    window.wait()
    assert "No .slp files found" in window.log.toPlainText() and not window.opened
    monkeypatch.setattr(analyze, "analyse", lambda *_: 1 / 0)
    window.start_or_stop()
    window.wait()
    assert "ZeroDivisionError" in window.log.toPlainText() and "ZeroDivisionError" in app.LOG.read_text()


def test_stop(window, monkeypatch):
    def analyse(args, say, progress, cancelled, reports):
        while not cancelled():
            time.sleep(.005)
        raise SystemExit("Stopped.")
    monkeypatch.setattr(analyze, "analyse", analyse)
    window.start_or_stop()
    window.start_or_stop()
    window.wait()
    assert "Stopped." in window.log.toPlainText()


def test_command_line_still_works(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("sys.argv", ["analyze.py", str(tmp_path)])
    with pytest.raises(SystemExit, match="No .slp files"):
        analyze.main()
