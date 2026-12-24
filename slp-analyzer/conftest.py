"""Windows a test leaves behind are cleaned up here, on the main thread: Qt can crash if a background thread does it."""
import gc
import sys

import pytest


@pytest.fixture(autouse=True)
def tidy_windows():
    yield
    if "PySide6.QtWidgets" in sys.modules:
        from PySide6 import QtWidgets
        if QtWidgets.QApplication.instance() and QtWidgets.QApplication.topLevelWidgets():
            gc.collect()
