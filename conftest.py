"""Windows a test leaves behind are cleaned up here, on the main thread: Qt can crash if a background thread does it."""
import gc
import sys

import pytest


@pytest.fixture(autouse=True)
def own_folder(monkeypatch, tmp_path):
    """Keep what the overlay learns during a test out of the real settings folder."""
    import lasers
    import learn
    import presets
    monkeypatch.setattr(learn, "FILE", tmp_path / "measured.json")
    monkeypatch.setattr(learn, "REPORT", tmp_path / "hitbox-check.txt")
    monkeypatch.setattr(learn, "CHECKED", tmp_path / "checked-moves.json")
    monkeypatch.setattr(lasers, "RADII", {})
    monkeypatch.setattr(presets, "FILE", tmp_path / "home" / "presets.json")


@pytest.fixture(autouse=True)
def tidy_windows():
    yield
    if "PySide6.QtWidgets" in sys.modules:
        from PySide6 import QtWidgets
        if QtWidgets.QApplication.instance() and QtWidgets.QApplication.topLevelWidgets():
            gc.collect()
