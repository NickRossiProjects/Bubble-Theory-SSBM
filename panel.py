"""A small window that changes the overlay's settings while it runs."""
from PySide6 import QtCore, QtWidgets

import moves
import reach

LABELS = {"dash": "Dash", "wavedash": "Wavedash", "shorthop": "Short hop",
          "fullhop": "Full hop", "shieldstun": "Shieldstun", "doublejump": "Double jump",
          "fastfall": "Fast fall", "platformdrop": "Platform drop", "ledge": "Ledge options",
          "specials": "Specials", "landinglag": "Landing lag", "shield": "Shield",
          "float": "Peach float"}


def make_panel(args, on_close):
    """Every control writes straight into `args`; the overlay reads it on its next tick."""

    class Panel(QtWidgets.QWidget):
        def closeEvent(self, event):
            on_close()
            event.accept()

    panel = Panel(None, QtCore.Qt.WindowStaysOnTopHint)
    panel.setWindowTitle("melee-reach settings")
    content = QtWidgets.QWidget()
    form = QtWidgets.QFormLayout(content)
    scroll = QtWidgets.QScrollArea()
    scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    scroll.setWidgetResizable(True)
    scroll.setWidget(content)
    outer = QtWidgets.QVBoxLayout(panel)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.addWidget(scroll)

    def fit_height():
        """As tall as the settings, but never taller than the screen."""
        content.layout().activate()
        size = content.sizeHint()
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        wide = size.width() + scroll.verticalScrollBar().sizeHint().width()
        panel.resize(wide, min(size.height(), screen.height() - 60))

    def number(label, name, low, high, step=1, form=form):
        box = QtWidgets.QDoubleSpinBox() if isinstance(step, float) else QtWidgets.QSpinBox()
        if name == "picture_aspect":
            box.setDecimals(3)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(getattr(args, name))
        box.setKeyboardTracking(False)
        box.valueChanged.connect(lambda v: setattr(args, name, v))
        box.setObjectName(name)
        form.addRow(label, box)

    def section(title, name, layout):
        """A heading that folds its settings away; closed to begin with."""
        head = QtWidgets.QToolButton()
        head.setObjectName(f"{name}_head")
        head.setText(title)
        head.setCheckable(True)
        head.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        head.setArrowType(QtCore.Qt.RightArrow)
        head.setAutoRaise(True)
        body = QtWidgets.QWidget()
        body.setObjectName(name)
        inside = layout(body)
        inside.setContentsMargins(18, 0, 0, 0)
        body.setVisible(False)

        def unfold(on):
            body.setVisible(on)
            head.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
            fit_height()                           # shrink back when folded

        head.toggled.connect(unfold)
        form.addRow(head)
        form.addRow(body)
        return inside

    number("Frames ahead", "window", 1, 60)

    ports = QtWidgets.QHBoxLayout()
    chosen = set(args.ports)

    def toggle_port(port, on):
        chosen.add(port) if on else chosen.discard(port)
        args.ports = sorted(chosen)

    for port in (1, 2, 3, 4):
        box = QtWidgets.QCheckBox(f"P{port}")
        box.setObjectName(f"port{port}")
        box.setChecked(port in chosen)
        box.toggled.connect(lambda on, p=port: toggle_port(p, on))
        ports.addWidget(box)
    form.addRow("Ports", ports)

    contrast = QtWidgets.QComboBox()
    contrast.setObjectName("contrast")
    contrast.addItems(["normal", "high", "bands"])
    contrast.setCurrentText(args.contrast)
    contrast.currentTextChanged.connect(lambda v: setattr(args, "contrast", v))
    form.addRow("Contrast", contrast)

    show = QtWidgets.QComboBox()
    show.setObjectName("show")
    show.addItems(["fill", "outline", "both"])
    show.setCurrentText(args.show)
    show.currentTextChanged.connect(lambda v: setattr(args, "show", v))
    form.addRow("Show", show)
    attacks = QtWidgets.QComboBox()
    attacks.setObjectName("attacks")
    for label, value in (("Both", "both"), ("Hitboxes", "hitboxes"), ("Grabs", "grabs")):
        attacks.addItem(label, value)
    attacks.setCurrentIndex(attacks.findData(args.attacks))
    attacks.currentIndexChanged.connect(
        lambda _: setattr(args, "attacks", attacks.currentData()))
    form.addRow("Attacks shown", attacks)
    grabs = QtWidgets.QCheckBox("Grabs in purple")
    grabs.setObjectName("grab_colour")
    grabs.setChecked(args.grab_colour)
    grabs.toggled.connect(lambda v: setattr(args, "grab_colour", v))
    form.addRow(grabs)

    lines = QtWidgets.QCheckBox("DI lines (in hitstun)")
    lines.setObjectName("di_lines")
    lines.setChecked(args.di_lines)
    lines.toggled.connect(lambda v: setattr(args, "di_lines", v))
    form.addRow(lines)
    number("DI marks every (frames)", "di_step", 0, 60)

    number("Opacity", "alpha", 0, 255, 10)
    number("Delay (frames)", "delay", 0, 10)
    detail = section("Outline and pixel size", "detail", QtWidgets.QFormLayout)
    number("Outline width", "outline_width", 1, 12, form=detail)
    number("Outline pixel size", "outline_cell", 0.1, 3.0, 0.05, form=detail)
    number("Pixel size", "cell", 0.15, 3.0, 0.05, form=detail)

    sizing = section("Window and scaling", "sizing", QtWidgets.QFormLayout)
    auto = QtWidgets.QCheckBox("Detect picture shape")
    auto.setObjectName("auto_shape")
    auto.setChecked(args.auto_shape)
    sizing.addRow(auto)
    number("Picture aspect", "picture_aspect", 1.0, 2.4, 0.001, form=sizing)
    aspect = panel.findChild(QtWidgets.QDoubleSpinBox, "picture_aspect")
    aspect.setDecimals(3)
    aspect.setValue(args.picture_aspect)

    def toggle_auto(on):
        args.auto_shape = on
        aspect.setEnabled(not on)
        if not on:
            aspect.setValue(args.picture_aspect)   # start from what was detected

    aspect.setEnabled(not args.auto_shape)
    auto.toggled.connect(toggle_auto)

    cover = QtWidgets.QComboBox()
    cover.setObjectName("cover")
    cover.addItems(["game", "screen"])
    cover.setCurrentText(args.cover)
    cover.currentTextChanged.connect(lambda v: setattr(args, "cover", v))
    sizing.addRow("Overlay covers", cover)
    number("Window width (%)", "window_width", 25.0, 300.0, 0.5, form=sizing)
    number("Window height (%)", "window_height", 25.0, 300.0, 0.5, form=sizing)
    number("Window right (px)", "window_x", -4000, 4000, form=sizing)
    number("Window down (px)", "window_y", -4000, 4000, form=sizing)
    replay = QtWidgets.QPushButton("Nick's Replay")
    replay.setObjectName("nicks_replay")

    def nicks_replay():
        for name, value in (("window_height", 90.6), ("window_y", -5)):
            sizing.parentWidget().findChild(QtWidgets.QAbstractSpinBox, name).setValue(value)

    replay.clicked.connect(lambda _=False: nicks_replay())
    sizing.addRow(replay)
    number("Drawing scale", "scale", 0.3, 3.0, 0.01, form=sizing)
    number("Drawing stretch", "stretch", 0.3, 3.0, 0.01, form=sizing)
    number("Drawing right (%)", "shift_x", -100.0, 100.0, 0.5, form=sizing)
    number("Drawing down (%)", "shift_y", -100.0, 100.0, 0.5, form=sizing)
    frame = QtWidgets.QCheckBox("Show alignment frame")
    frame.setObjectName("show_frame")
    frame.setChecked(args.show_frame)
    frame.toggled.connect(lambda v: setattr(args, "show_frame", v))
    sizing.addRow(frame)

    off = set(reach.OPTIONS) if "all" in args.disable else set(args.disable)
    skipped = set(args.disable_moves)
    if "specials" in off:                      # specials are switched in the Moves list
        off.discard("specials")
        skipped.add("specials")
    args.disable, args.disable_moves = sorted(off), sorted(skipped)

    def toggle_move(key, on):
        skipped.discard(key) if on else skipped.add(key)
        args.disable_moves = sorted(skipped)

    def checkbox(label, key):
        box = QtWidgets.QCheckBox(label)
        box.setObjectName(f"move_{key}")
        box.setChecked(key not in skipped)
        box.toggled.connect(lambda on, k=key: toggle_move(k, on))
        return box

    def category(into, key, label, entries):
        """A tick box for the whole category, and an arrow that unfolds its moves."""
        arrow = QtWidgets.QToolButton()
        arrow.setObjectName(f"{key}_head")
        arrow.setCheckable(True)
        arrow.setArrowType(QtCore.Qt.RightArrow)
        arrow.setAutoRaise(True)
        whole = checkbox(label, key)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(arrow)
        row.addWidget(whole)
        row.addStretch()
        body = QtWidgets.QWidget()
        body.setObjectName(f"{key}_moves")
        inside = QtWidgets.QVBoxLayout(body)
        inside.setContentsMargins(44, 0, 0, 0)
        for move, name in entries:
            inside.addWidget(checkbox(name, move))
        body.setVisible(False)
        body.setEnabled(whole.isChecked())       # greyed out, but each move keeps its tick
        whole.toggled.connect(body.setEnabled)

        def unfold(on):
            body.setVisible(on)
            arrow.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
            fit_height()

        arrow.toggled.connect(unfold)
        into.addLayout(row)
        into.addWidget(body)

    move_list = section("Moves", "movelist", QtWidgets.QVBoxLayout)
    for key, label, entries in moves.CATEGORIES:
        category(move_list, key, label, entries)

    def set_all(on):
        """Off unticks the categories only, so ticking one brings its moves straight back."""
        keys = moves.CATEGORY_KEYS + moves.MOVE_KEYS if on else moves.CATEGORY_KEYS
        for key in keys:
            panel.findChild(QtWidgets.QCheckBox, f"move_{key}").setChecked(on)

    both = QtWidgets.QHBoxLayout()
    for label, on in (("All on", True), ("All off", False)):
        button = QtWidgets.QPushButton(label)
        button.setObjectName("all_on" if on else "all_off")
        button.clicked.connect(lambda _=False, value=on: set_all(value))
        both.addWidget(button)
    both.addStretch()
    move_list.insertLayout(0, both)

    movement = section("Movement options", "movement", QtWidgets.QVBoxLayout)
    def toggle_option(option, on):
        off.discard(option) if on else off.add(option)
        args.disable = sorted(off)

    for option in (o for o in reach.OPTIONS if o != "specials"):
        box = QtWidgets.QCheckBox(LABELS[option])
        box.setObjectName(option)
        box.setChecked(option not in off)
        box.toggled.connect(lambda on, o=option: toggle_option(o, on))
        movement.addWidget(box)
    fit_height()
    return panel
