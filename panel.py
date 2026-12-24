"""A small window that changes the overlay's settings while it runs."""
from PySide6 import QtCore, QtWidgets

import bubble
import common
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
    panel.setWindowTitle(f"Bubble Theory v{common.VERSION} settings")
    content = QtWidgets.QWidget()
    column = QtWidgets.QVBoxLayout(content)
    column.setSpacing(10)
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
        # Frames inside frames: each must forget its old size, innermost first.
        for inner in reversed(content.findChildren(QtWidgets.QLayout)):
            inner.invalidate()
            inner.activate()
        column.invalidate()
        column.activate()
        size = content.sizeHint()
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        wide = size.width() + scroll.verticalScrollBar().sizeHint().width()
        panel.resize(max(wide, 340), min(size.height(), screen.height() - 60))

    def group(title, name, into=None):
        """A titled frame for settings that belong together; returns the layout for its rows."""
        frame = QtWidgets.QGroupBox(title)
        frame.setObjectName(name)
        inside = QtWidgets.QFormLayout(frame)
        column.addWidget(frame) if into is None else into.addRow(frame)
        return inside

    def number(label, name, low, high, step=1, form=None):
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

    def section(title, name, layout, form):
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

    def choice(label, name, options, form):
        box = QtWidgets.QComboBox()
        box.setObjectName(name)
        for text, value in options:
            box.addItem(text, value)
        box.setCurrentIndex(box.findData(getattr(args, name)))
        box.currentIndexChanged.connect(lambda _: setattr(args, name, box.currentData()))
        form.addRow(label, box)

    top = QtWidgets.QFormLayout()
    column.addLayout(top)
    choice("Display", "display", (("Reach Heatmap", "heatmap"), ("Player Bubble", "bubble"),
                                  ("Both", "both")), top)

    # -- player bubble ---------------------------------------------------------
    ring = group("Player Bubble", "bubble_group")
    choice("Shows", "bubble", (("Spacing Habits", "habits"), ("Reaction or Read?", "answers"),
                               ("Play Style", "style"),
                               ("Reaction Time", "time")), ring)
    known = bubble.players()
    names = [("Me" if k == bubble.ME else k, k) for k in known]
    first = group("First Player", "first_group", ring)
    number("Port", "me", 1, 4, form=first)
    choice("Player", "player", names, first)
    mine = QtWidgets.QLabel()                      # what was measured, so it is clear whose numbers these are
    mine.setObjectName("times1")
    first.addRow("Reactions", mine)
    other = QtWidgets.QCheckBox("Try Other Reaction Times")
    other.setObjectName("other_times")
    other.setChecked((args.react_first, args.react) != bubble.reactions(known[args.player]))
    first.addRow(other)
    number("Typical reaction (frames)", "react", 1, 60, form=first)
    number("Quickest reactions (frames)", "react_first", 1, 60, form=first)
    second = group("Second Player", "second_group", ring)
    number("Port", "second", 0, 4, form=second)
    content.findChild(QtWidgets.QSpinBox, "second").setSpecialValueText("Off")
    choice("Player", "player2", names, second)
    times = QtWidgets.QLabel()                     # the second player's are only shown
    times.setObjectName("times2")
    second.addRow("Reactions", times)

    def use_times():
        """Each player brings their own reaction times."""
        quick, typical = bubble.reactions(known[args.player])
        for name, value in (("react", typical), ("react_first", quick)):
            content.findChild(QtWidgets.QSpinBox, name).setValue(value)

    def follow_player(_):
        other.setChecked(False)
        use_times()

    content.findChild(QtWidgets.QComboBox, "player").currentIndexChanged.connect(follow_player)
    other.toggled.connect(lambda on: None if on else use_times())      # back to what was measured

    # -- heatmap ---------------------------------------------------------------
    heat = group("Heatmap", "heatmap_group")
    number("Frames ahead", "window", 1, 60, form=heat)

    def port_ticks(name, prefix, form):
        """One tick box per port, kept in a setting that lists the ticked ones."""
        row, chosen = QtWidgets.QHBoxLayout(), set(getattr(args, name))

        def toggle(port, on):
            chosen.add(port) if on else chosen.discard(port)
            setattr(args, name, sorted(chosen))

        for port in (1, 2, 3, 4):
            box = QtWidgets.QCheckBox(f"P{port}")
            box.setObjectName(f"{prefix}{port}")
            box.setChecked(port in chosen)
            box.toggled.connect(lambda on, p=port: toggle(p, on))
            row.addWidget(box)
        form.addRow("Ports", row)

    port_ticks("ports", "port", heat)

    choice("Reach", "region", (("Show All", "all"), ("Show Overlap Only", "overlap"),
                               ("Show Exclusion Only", "exclusion")), heat)
    content.findChild(QtWidgets.QComboBox, "region").setToolTip(
        "Overlap: where both characters can hit. Exclusion: where one can and the other cannot.")

    choice("Contrast", "contrast", (("Normal", "normal"), ("High", "high"), ("Bands", "bands")), heat)

    choice("Show", "show", (("Fill", "fill"), ("Outline", "outline"), ("Both", "both")), heat)
    attacks = QtWidgets.QComboBox()
    attacks.setObjectName("attacks")
    for label, value in (("Both", "both"), ("Hitboxes", "hitboxes"), ("Grabs", "grabs")):
        attacks.addItem(label, value)
    attacks.setCurrentIndex(attacks.findData(args.attacks))
    attacks.currentIndexChanged.connect(
        lambda _: setattr(args, "attacks", attacks.currentData()))
    grabs = QtWidgets.QCheckBox("Grabs in purple")
    grabs.setObjectName("grab_colour")
    grabs.setChecked(args.grab_colour)
    grabs.toggled.connect(lambda v: setattr(args, "grab_colour", v))
    heat.addRow(grabs)
    detail = section("Outline and Pixel Size", "detail", QtWidgets.QFormLayout, heat)
    number("Outline width", "outline_width", 1, 12, form=detail)
    number("Outline pixel size", "outline_cell", 0.1, 3.0, 0.05, form=detail)
    number("Pixel size", "cell", 0.15, 3.0, 0.05, form=detail)

    # -- what counts as reach, for the heatmap and the reaction time bubble ------
    counted = group("Moves Counted", "counted_group")
    counted.addRow("Attacks", attacks)

    # -- DI lines ----------------------------------------------------------------
    di_group = group("DI Lines", "di_group")

    lines = QtWidgets.QCheckBox("Show in hitstun")
    lines.setObjectName("di_lines")
    lines.setChecked(args.di_lines)
    lines.toggled.connect(lambda v: setattr(args, "di_lines", v))
    di_group.addRow(lines)
    port_ticks("di_ports", "di_port", di_group)
    number("Mark every (frames)", "di_step", 0, 60, form=di_group)

    # -- stun --------------------------------------------------------------------
    stunned = group("Stun and Combos", "stun_group")
    for name, text in (("stun", "Frames of stun left"), ("combo", "Can a follow-up hit in time?")):
        tick = QtWidgets.QCheckBox(text)
        tick.setObjectName(name)
        tick.setChecked(getattr(args, name))
        tick.toggled.connect(lambda v, name=name: setattr(args, name, v))
        stunned.addRow(tick)
    note = QtWidgets.QLabel("Follow-ups use the moves ticked in Moves Counted.")
    note.setObjectName("combo_note")
    note.setWordWrap(True)
    stunned.addRow(note)

    tick = QtWidgets.QCheckBox("Leave true combos on screen")
    tick.setObjectName("trail")
    tick.setChecked(args.trail)
    tick.toggled.connect(lambda v: setattr(args, "trail", v))
    stunned.addRow(tick)
    number("Keep for (seconds)", "trail_keep", 0.0, 600.0, 0.5, form=stunned)
    keep = content.findChild(QtWidgets.QDoubleSpinBox, "trail_keep")
    keep.setDecimals(1)
    keep.setSpecialValueText("Until Next")
    extras = []
    for name, text in (("trail_hitboxes", "Show Successful Hitboxes"),
                       ("trail_alone", "Hide the heatmap while a combo is shown"),
                       ("trail_no_di", "Show trajectory for No DI")):
        tick = QtWidgets.QCheckBox(text)
        tick.setObjectName(name)
        tick.setChecked(getattr(args, name))
        tick.toggled.connect(lambda v, name=name: setattr(args, name, v))
        stunned.addRow(tick)
        extras.append(tick)

    # -- picture -----------------------------------------------------------------
    picture = group("Picture", "picture_group")
    number("Opacity", "alpha", 0, 255, 10, form=picture)
    number("Delay (frames)", "delay", 0, 10, form=picture)
    sizing = section("Window and Scaling", "sizing", QtWidgets.QFormLayout, picture)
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

    choice("Overlay covers", "cover", (("Game", "game"), ("Dolphin Window", "window"), ("Screen", "screen")), sizing)
    number("Window width (%)", "window_width", 25.0, 300.0, 0.5, form=sizing)
    number("Window height (%)", "window_height", 25.0, 300.0, 0.5, form=sizing)
    number("Window right (px)", "window_x", -4000, 4000, form=sizing)
    number("Window down (px)", "window_y", -4000, 4000, form=sizing)
    number("Drawing scale", "scale", 0.3, 3.0, 0.01, form=sizing)
    number("Drawing stretch", "stretch", 0.3, 3.0, 0.01, form=sizing)
    number("Drawing right (%)", "shift_x", -100.0, 100.0, 0.5, form=sizing)
    number("Drawing down (%)", "shift_y", -100.0, 100.0, 0.5, form=sizing)
    reset = QtWidgets.QPushButton("Reset Alignment")
    reset.setObjectName("reset_alignment")
    reset.setToolTip("Follows the game picture by itself again")

    def reset_alignment():
        for name, value in (("window_width", 100), ("window_height", 100), ("window_x", 0), ("window_y", 0),
                            ("scale", 1), ("stretch", 1), ("shift_x", 0), ("shift_y", 0)):
            panel.findChild(QtWidgets.QAbstractSpinBox, name).setValue(value)
        panel.findChild(QtWidgets.QComboBox, "cover").setCurrentIndex(0)
        auto.setChecked(True)

    reset.clicked.connect(lambda _=False: reset_alignment())
    sizing.addRow(reset)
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

    move_list = section("Moves", "movelist", QtWidgets.QVBoxLayout, counted)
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

    movement = section("Movement Options", "movement", QtWidgets.QVBoxLayout, counted)
    def toggle_option(option, on):
        off.discard(option) if on else off.add(option)
        args.disable = sorted(off)

    for option in (o for o in reach.OPTIONS if o != "specials"):
        box = QtWidgets.QCheckBox(LABELS[option])
        box.setObjectName(option)
        box.setChecked(option not in off)
        box.toggled.connect(lambda on, o=option: toggle_option(o, on))
        movement.addWidget(box)

    # -- hitbox data -------------------------------------------------------------
    data_group = group("Hitbox Data", "data_group")
    note2 = QtWidgets.QLabel()
    note2.setObjectName("hitbox_note")
    note2.setWordWrap(True)
    data_group.addRow(note2)
    tick = QtWidgets.QCheckBox("Check moves against the game")
    tick.setObjectName("check_hitboxes")
    tick.setToolTip("Writes hitbox-check.txt in the .bubble-theory folder in your user folder")
    tick.setChecked(args.check_hitboxes)
    tick.toggled.connect(lambda v: setattr(args, "check_hitboxes", v))
    data_group.addRow(tick)

    def refresh_note():
        text = getattr(args, "hitbox_note", "") or "Shown once a game is running."
        if note2.text() != text:
            note2.setText(text)

    refresh_note()
    timer = QtCore.QTimer(panel)
    timer.timeout.connect(refresh_note)
    timer.start(1000)
    column.addStretch()
    panel.findChild(QtWidgets.QToolButton, "movelist_head").setChecked(True)      # starts open

    def show_relevant(*_):
        """Only settings that do something in the current mode."""
        bubbles, timed = args.display != "heatmap", args.bubble == "time"
        timing = args.bubble in ("time", "answers")
        named = lambda kind, name: content.findChild(kind, name)
        named(QtWidgets.QGroupBox, "bubble_group").setVisible(bubbles)
        named(QtWidgets.QGroupBox, "heatmap_group").setVisible(args.display != "bubble")
        named(QtWidgets.QGroupBox, "counted_group").setVisible(args.display != "bubble" or timed or args.combo)
        stunned.setRowVisible(note, args.combo)
        for row in (keep, *extras):
            stunned.setRowVisible(row, args.trail)
        for name in ("react", "react_first"):
            first.setRowVisible(named(QtWidgets.QSpinBox, name), timing and other.isChecked())
        first.setRowVisible(mine, timing)
        first.setRowVisible(other, timing)
        mine.setText(bubble.measured(known[args.player]))
        on = args.second not in (0, args.me)
        second.setRowVisible(named(QtWidgets.QComboBox, "player2"), on)
        second.setRowVisible(times, on and timing)
        times.setText(bubble.measured(known[args.player2]))
        fit_height()

    for name in ("display", "bubble", "player", "player2"):
        content.findChild(QtWidgets.QComboBox, name).currentIndexChanged.connect(show_relevant)
    for name in ("combo", "trail", "other_times"):
        content.findChild(QtWidgets.QCheckBox, name).toggled.connect(show_relevant)
    for name in ("me", "second"):
        content.findChild(QtWidgets.QSpinBox, name).valueChanged.connect(show_relevant)
    show_relevant()
    return panel
