"""The small window shown until Slippi Dolphin is running a game, and a way to show errors without a console."""
import signal
import sys
import traceback
from datetime import datetime
from pathlib import Path

LOG = Path.home() / ".bubble-theory" / "error.log"


def wait_for_game(connect, title, every=1000, at_once=True):
    """Whatever connect() returns once it works, or None if the window is closed first.

    at_once: False right after a game has closed, to give Dolphin a moment to go.
    connect: raises SystemExit with a sentence for the user while there is nothing to connect to.
    """
    import shiboken6
    from PySide6 import QtCore, QtWidgets

    def attempt():
        try:
            return connect(), ""
        except SystemExit as e:
            return None, str(e)
        except (RuntimeError, OSError):            # Dolphin is still starting, or just closed
            return None, "Dolphin is open, but its game is not ready yet."

    found, why = attempt() if at_once else (None, "The last game closed.")
    if found:
        return found
    box = QtWidgets.QDialog()
    box.setWindowTitle(title)
    head = QtWidgets.QLabel("Waiting for Slippi Dolphin")
    font = head.font()
    font.setPointSizeF(font.pointSizeF() * 1.4)
    font.setBold(True)
    head.setFont(font)
    status = QtWidgets.QLabel(why)
    status.setObjectName("status")
    status.setWordWrap(True)
    status.setMinimumWidth(360)
    more = QtWidgets.QLabel("Start a match, a replay or training mode. The overlay then opens by itself.")
    more.setWordWrap(True)
    leave = QtWidgets.QPushButton("Quit")
    leave.clicked.connect(box.reject)
    column = QtWidgets.QVBoxLayout(box)
    column.setContentsMargins(20, 18, 20, 16)
    column.setSpacing(10)
    for part in (head, status, more):
        column.addWidget(part)
    column.addWidget(leave, 0, QtCore.Qt.AlignRight)
    result = []

    def again():
        found, why = attempt()
        if found:
            result.append(found)
            box.accept()
        else:
            status.setText(why)

    timer = QtCore.QTimer(box)
    timer.timeout.connect(again)
    timer.start(every)
    box.exec()
    timer.stop()
    shiboken6.delete(box)          # here and now: left to Python, a background thread might do it, which can crash Qt
    return result[0] if result else None


def wait_for_next(connect, window, every=500):
    """Like wait_for_game, after a game has closed: `window`, the settings, stays as it is and nothing pops up.

    Returns None if that window is closed, which must end the application's loop.
    """
    from PySide6 import QtCore, QtWidgets
    app, result, name = QtWidgets.QApplication.instance(), [], window.windowTitle()

    def again():
        try:
            result.append(connect())
        except (SystemExit, RuntimeError, OSError):          # not open yet, or still starting
            return
        timer.stop()
        app.exit()                                           # quit() would close the window too

    timer = QtCore.QTimer(window)
    timer.timeout.connect(again)
    timer.start(every)
    window.setWindowTitle(f"Waiting for a Game - {name}")
    previous = signal.signal(signal.SIGINT, lambda *_: app.exit())
    try:
        app.exec()
    finally:
        signal.signal(signal.SIGINT, previous)
        timer.stop()
        timer.deleteLater()
        window.setWindowTitle(name)
    return result[0] if result else None


def report(error, title):
    """Show an error in a window and keep the details in a file. Used when there is no console."""
    details = "".join(traceback.format_exception(error))
    if isinstance(error, SystemExit):
        text = str(error)
    else:
        text = f"{title} ran into a problem and has to close.\n\n{type(error).__name__}: {error}\n\nDetails: {LOG}"
        try:
            LOG.parent.mkdir(parents=True, exist_ok=True)
            LOG.write_text(f"{datetime.now():%Y-%m-%d %H:%M} {title}\n{details}", encoding="utf-8")
        except OSError:
            pass
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    QtWidgets.QMessageBox.critical(None, title, text)
    return app
