"""Tests for named sets of settings."""
import json

import pytest

import overlay
import panel
import presets

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def window_of(args):
    window = panel.make_panel(args, lambda: None)
    window.show()
    return window, lambda kind, name: window.findChild(kind, name)


def choose(find, name):
    box = find(QtWidgets.QComboBox, "preset")
    assert box.findText(name) >= 0
    box.setCurrentText(name)
    box.activated.emit(box.currentIndex())


def test_save_switch_and_delete_in_the_window(app, monkeypatch):
    args = overlay.parse([])
    window, find = window_of(args)
    asked, answers = [], ["  Combo   Lab ", "combo lab", "default", "Neutral"]
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, text="", **k: (asked.append(text), (answers.pop(0), True))[1])
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.Yes)
    told = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: told.append(a[2]))
    find(QtWidgets.QSpinBox, "window").setValue(12)
    find(QtWidgets.QCheckBox, "di_lines").setChecked(True)
    find(QtWidgets.QCheckBox, "port2").setChecked(False)
    find(QtWidgets.QCheckBox, "move_jab").setChecked(False)
    find(QtWidgets.QSpinBox, "alpha").setValue(150)
    args.delay = 3
    lab = presets.current(args)
    find(QtWidgets.QPushButton, "preset_save").click()                        # Combo Lab
    find(QtWidgets.QSpinBox, "window").setValue(9)
    find(QtWidgets.QPushButton, "preset_save").click()                        # the same one, whatever its capitals
    find(QtWidgets.QPushButton, "preset_save").click()                        # refused
    assert list(presets.read()["presets"]) == ["Combo Lab"] and len(told) == 1 and asked[:2] == ["", "Combo Lab"]
    assert presets.read()["presets"]["Combo Lab"] == {**lab, "window": 9}

    find(QtWidgets.QToolButton, "opacities_group_head").setChecked(False)
    choose(find, "Default")
    assert presets.current(args) == args.usual and args.delay == 3            # the delay is not part of it
    assert find(QtWidgets.QSpinBox, "window").value() == 7 and find(QtWidgets.QCheckBox, "port2").isChecked()
    assert not find(QtWidgets.QToolButton, "opacities_group_head").isChecked()
    assert not find(QtWidgets.QPushButton, "preset_delete").isEnabled()
    find(QtWidgets.QPushButton, "preset_save").click()                        # Neutral, as by default
    choose(find, "Combo Lab")
    assert args.window == 9 and args.ports == [1, 3, 4] and args.di_lines and args.disable_moves == ["jab"]
    assert find(QtWidgets.QSpinBox, "alpha").value() == 150 and not find(QtWidgets.QCheckBox, "move_jab").isChecked()
    find(QtWidgets.QSpinBox, "window").setValue(20)                           # the new controls work, and
    assert args.window == 20
    choose(find, "Combo Lab")                                                 # choosing it again undoes changes
    assert args.window == 9 and len(window.findChildren(QtWidgets.QSpinBox, "window")) == 1

    find(QtWidgets.QPushButton, "preset_delete").click()
    assert list(presets.read()["presets"]) == ["Neutral"] and args.window == 9
    assert find(QtWidgets.QComboBox, "preset").currentText() == "Default" and app


def test_starts_with_the_preset_chosen_last():
    args = overlay.parse(["--window", "14", "--contrast", "border", "--ports", "2"])
    assert overlay.parse_with_preset([]).window == 7
    presets.save("Mine", args)
    again = overlay.parse_with_preset([])
    assert presets.current(again) == presets.current(args) and again.usual["window"] == 7
    assert overlay.parse_with_preset(["--window", "5"]).window == 5            # what is asked for wins
    presets.apply("Default", again)
    assert again.window == 7 and overlay.parse_with_preset([]).window == 7


def test_every_setting_is_in_a_preset_or_left_out_on_purpose():
    args = overlay.parse([])
    left_out = {"delay", "picture_aspect", "camera_aspect", "auto_shape", "scale", "stretch", "shift_x", "shift_y", "cover", "rect",
                "window_width", "window_height", "window_x", "window_y", "show_frame",
                "self_test", "check", "check_hitboxes", "no_panel", "usual", "choices"}
    assert set(vars(args)) == set(presets.SETTINGS) | left_out
    assert set(presets.LIMITS) == {k for k, v in args.usual.items() if type(v) in (int, float)}


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"presets": 3}', '{"presets": {"A": 1}, "chosen": "A"}', None])
def test_a_damaged_file_is_ignored(text):
    if text is not None:
        presets.FILE.parent.mkdir(parents=True)
        presets.FILE.write_text(text)
    assert presets.read() == {"chosen": "Default", "presets": {}}
    assert overlay.parse_with_preset([]).window == 7
    presets.save("New", overlay.parse([]))
    assert list(presets.read()["presets"]) == ["New"]


def test_a_preset_from_another_version():
    odd = {"window": 900, "contrast": "sepia", "di_lines": 1, "ports": [1, 9], "disable_moves": ["gone"], "player": "NOBODY#1",
           "react": 12, "react_first": 30, "removed": True, "alpha": "x", "stun": True, "trail_keep": 2}
    presets.FILE.parent.mkdir(parents=True)
    presets.FILE.write_text(json.dumps({"chosen": "Old", "presets": {"Old": odd}}))
    args = overlay.parse_with_preset([])
    assert presets.current(args) == {**args.usual, "react": 12, "react_first": 12, "stun": True, "trail_keep": 2.0}


def test_a_failed_save_is_told(app, monkeypatch):
    args, told = overlay.parse([]), []
    window, find = window_of(args)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Mine", True))
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a: told.append(a[2]))
    monkeypatch.setattr(presets, "write", lambda data: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    find(QtWidgets.QPushButton, "preset_save").click()
    assert "Permission denied" in told[0] and find(QtWidgets.QComboBox, "preset").currentText() == "Default" and window and app


def test_a_preset_leaves_the_window_as_it_was(app):
    args = overlay.parse([])
    presets.save("Heatmap", args)
    args.display, args.trail = "bubble", True
    presets.save("Bubble", args)
    window, find = window_of(args)
    window.show()
    tall = window.height()
    for name in ("counted_group_head", "di_group_head", "bubble_group_head"):
        find(QtWidgets.QToolButton, name).setChecked(True)
    window.resize(420, 500)
    app.processEvents()
    bar, box = window.findChild(QtWidgets.QScrollArea).verticalScrollBar(), find(QtWidgets.QComboBox, "preset")
    bar.setValue(90)
    for name in ("Heatmap", "Bubble", "Default"):
        box.setCurrentText(name)
        box.activated.emit(box.currentIndex())
        app.processEvents()
        assert (window.width(), window.height(), bar.value()) == (420, 500, 90)
        assert find(QtWidgets.QToolButton, "counted_group_head").isChecked()
    find(QtWidgets.QToolButton, "movelist_head").setChecked(False)          # folding still fits it to the settings
    assert window.height() > 500 and tall
