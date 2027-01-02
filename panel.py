"""A small window that changes the overlay's settings while it runs."""
from PySide6 import QtCore, QtWidgets

import bubble
import common
import moves
import presets
import reach

LABELS = {"dash": "Dash", "wavedash": "Wavedash", "shorthop": "Short Hop",
          "fullhop": "Full Hop", "shieldstun": "Shieldstun", "doublejump": "Double Jump",
          "fastfall": "Fast Fall", "platformdrop": "Platform Drop", "ledge": "Ledge Options",
          "specials": "Specials", "landinglag": "Landing Lag", "shield": "Shield",
          "float": "Peach Float"}


class Still:
    """Scrolling over it scrolls the settings, and does not change it."""

    def wheelEvent(self, event):
        event.ignore()


class Dropdown(Still, QtWidgets.QComboBox):
    pass


class Number(Still, QtWidgets.QSpinBox):
    pass


class Decimal(Still, QtWidgets.QDoubleSpinBox):
    pass


def make_panel(args, on_close, tool=None):
    """Every control writes straight into `args`; the overlay reads it on its next tick.

    tool: called by the Analyze Replays button.
    """

    class Panel(QtWidgets.QWidget):
        def closeEvent(self, event):
            on_close()
            event.accept()

    panel = Panel(None, QtCore.Qt.WindowStaysOnTopHint)
    panel.tool = tool
    panel.fits = True                              # whether it follows the height of the settings
    panel.setWindowTitle(f"Bubble Theory v{common.VERSION} Settings")
    scroll = QtWidgets.QScrollArea()
    scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    scroll.setWidgetResizable(True)
    outer = QtWidgets.QVBoxLayout(panel)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    def refill():
        """Show the settings as they are now, with the same sections open."""
        heads = {h.objectName(): h.isChecked() for h in scroll.findChildren(QtWidgets.QToolButton)}
        down = scroll.verticalScrollBar().value()
        panel.fits = False                         # the window stays as large as they have made it
        fill(panel, scroll, args)
        for name, on in heads.items():
            head = scroll.findChild(QtWidgets.QToolButton, name)
            if head:
                head.setChecked(on)
        panel.fits = True
        scroll.verticalScrollBar().setValue(down)

    panel.refill = refill                          # also for when there are new players to choose from
    outer.addWidget(preset_bar(panel, args, refill))
    outer.addWidget(scroll)
    fill(panel, scroll, args)
    return panel


def preset_bar(panel, args, refill):
    """Choose, save and delete presets. Choosing one again undoes the changes made since."""
    bar = QtWidgets.QWidget()
    bar.setObjectName("preset_bar")
    row = QtWidgets.QHBoxLayout(bar)
    row.setContentsMargins(11, 9, 11, 4)
    row.addWidget(QtWidgets.QLabel("Preset"))
    box = Dropdown()
    box.setObjectName("preset")
    box.setToolTip("All the settings below. The one chosen here is used again next time")
    row.addWidget(box, 1)
    save, delete = QtWidgets.QPushButton("Save"), QtWidgets.QPushButton("Delete")
    for button, name in ((save, "preset_save"), (delete, "preset_delete")):
        button.setObjectName(name)
        row.addWidget(button)

    def show():
        data = presets.read()
        box.clear()
        box.addItems([presets.DEFAULT, *sorted(data["presets"], key=str.casefold)])
        box.setCurrentText(data["chosen"])
        delete.setEnabled(data["chosen"] != presets.DEFAULT)

    def attempt(what, *values):
        try:
            what(*values)
        except OSError as e:
            QtWidgets.QMessageBox.warning(panel, "Presets", f"The presets could not be saved: {e.strerror or e}")
        show()

    def choose(_):
        attempt(presets.apply, box.currentText(), args)
        refill()

    def ask_name():
        now = "" if box.currentText() == presets.DEFAULT else box.currentText()
        name, ok = QtWidgets.QInputDialog.getText(panel, "Save Preset", "Name", text=now)
        name = " ".join(name.split())[:40]
        if not ok or not name:
            return
        if name.casefold() == presets.DEFAULT.casefold():
            QtWidgets.QMessageBox.information(panel, "Save Preset", "Default always stays as it is. Choose another name.")
            return
        known = {k.casefold(): k for k in presets.read()["presets"]}
        name = known.get(name.casefold(), name)
        if name != now and name.casefold() in known and QtWidgets.QMessageBox.question(
                panel, "Save Preset", f"Replace {name}?") != QtWidgets.QMessageBox.Yes:
            return
        attempt(presets.save, name, args)

    def ask_delete():
        name = box.currentText()
        if QtWidgets.QMessageBox.question(panel, "Delete Preset", f"Delete {name}?") == QtWidgets.QMessageBox.Yes:
            attempt(presets.delete, name)                 # the settings themselves stay as they are

    box.activated.connect(choose)
    save.clicked.connect(lambda _=False: ask_name())
    delete.clicked.connect(lambda _=False: ask_delete())
    show()
    return bar


def fill(panel, scroll, args):
    """The settings themselves, in place of any that are there."""
    content = QtWidgets.QWidget()
    column = QtWidgets.QVBoxLayout(content)
    column.setSpacing(10)
    scroll.setWidget(content)
    content.hide()                                 # shown once it is whole: until then its height is measured wrong

    def fit_height():
        """As tall as the settings, but never taller than the screen."""
        # Frames inside frames: each must forget its old size, innermost first.
        for inner in reversed(content.findChildren(QtWidgets.QLayout)):
            inner.invalidate()
            inner.activate()
        column.invalidate()
        column.activate()
        size = content.sizeHint().expandedTo(QtCore.QSize(max(widest(), everything), 0))      # as wide with less to see
        if not panel.fits:
            content.resize(scroll.viewport().width(), max(size.height(), scroll.viewport().height()))
            return
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        wide = size.width() + scroll.verticalScrollBar().sizeHint().width()
        panel.resize(max(wide, 340), min(size.height() + panel.findChild(QtWidgets.QWidget, "preset_bar").sizeHint().height(), screen.height() - 60))

    bodies, everything = [], 0                     # how wide it is with every setting there

    def widest():
        sides = column.contentsMargins().left() + column.contentsMargins().right() + 2
        edge = lambda frame: frame.minimumSizeHint().width() - frame.layout().minimumSize().width()
        return max((edge(body.parentWidget()) + 2 * body.parentWidget().layout().contentsMargins().left()
                    + body.sizeHint().width() for body in bodies), default=0) + sides

    def part(title, name):
        """One of the large parts of the settings: a frame with a heading that folds it away."""
        frame = QtWidgets.QGroupBox()
        frame.setObjectName(name)
        rows = QtWidgets.QVBoxLayout(frame)
        rows.setContentsMargins(6, 4, 6, 4)
        head, body = foldable(title, name)
        large = head.font()
        large.setBold(True)
        head.setFont(large)
        head.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)      # all of it can be clicked
        rows.addWidget(head)
        rows.addWidget(body)
        column.addWidget(frame)
        bodies.append(body)
        inside = QtWidgets.QFormLayout(body)
        inside.setContentsMargins(6, 2, 6, 6)
        return inside

    def group(title, name, into):
        """A titled frame for settings that belong together; returns the layout for its rows."""
        frame = QtWidgets.QGroupBox(title)
        frame.setObjectName(name)
        into.addRow(frame)
        return QtWidgets.QFormLayout(frame)

    def number(label, name, low, high, step=1, form=None):
        box = Decimal() if isinstance(step, float) else Number()
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(getattr(args, name))
        box.setKeyboardTracking(False)
        box.valueChanged.connect(lambda v: setattr(args, name, v))
        box.setObjectName(name)
        form.addRow(label, box)

    def foldable(title, name):
        """A heading and what it folds away; closed to begin with."""
        head = QtWidgets.QToolButton()
        head.setObjectName(f"{name}_head")
        head.setText(title)
        head.setCheckable(True)
        head.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        head.setArrowType(QtCore.Qt.RightArrow)
        head.setAutoRaise(True)
        body = QtWidgets.QWidget()
        body.setObjectName(f"{name}_body" if name.endswith("_group") else name)
        body.setVisible(False)

        def unfold(on):
            body.setVisible(on)
            head.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
            fit_height()                           # shrink back when folded

        head.toggled.connect(unfold)
        return head, body

    def section(title, name, layout, form):
        """A part of a part, which folds away too."""
        head, body = foldable(title, name)
        inside = layout(body)
        inside.setContentsMargins(18, 0, 0, 0)
        form.addRow(head)
        form.addRow(body)
        return inside

    def choice(label, name, options, form):
        box = Dropdown()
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
    ring = part("Player Bubble", "bubble_group")
    choice("Shows", "bubble", (("Spacing Habits", "habits"), ("Where Attacks Pay Off", "payoff"), ("Play Style", "style"), ("Reaction Time", "time")), ring)
    matchups = QtWidgets.QCheckBox("Separate Rings for Each Matchup")
    matchups.setObjectName("matchups")
    matchups.setToolTip("Needs 10 games against that character. Otherwise the rings are from all your games")
    matchups.setChecked(args.matchups)
    matchups.toggled.connect(lambda v: setattr(args, "matchups", v))
    ring.addRow(matchups)
    radius = QtWidgets.QCheckBox("Show Radius")
    radius.setObjectName("radius")
    radius.setToolTip("How far each ring is from you, in game units. For Reaction Time: on the opponent's side")
    radius.setChecked(args.radius)
    radius.toggled.connect(lambda v: setattr(args, "radius", v))
    ring.addRow(radius)
    number("Quick Reaction (Frames)", "react_first", 1, 60, form=ring)       # the same for both players
    number("Typical Reaction (Frames)", "react", 1, 60, form=ring)
    names = [("Me" if k == bubble.ME else k, k) for k in bubble.players()]
    first = group("First Player", "first_group", ring)
    number("Port", "me", 1, 4, form=first)
    choice("Player", "player", names, first)
    second = group("Second Player", "second_group", ring)
    number("Port", "second", 0, 4, form=second)
    content.findChild(QtWidgets.QSpinBox, "second").setSpecialValueText("Off")
    choice("Player", "player2", names, second)

    reading = QtWidgets.QPushButton("Analyze Replays")
    reading.setObjectName("analyze")
    reading.setToolTip("Reads your saved replays for Spacing Habits, Where Attacks Pay Off and Play Style, "
                       "or adds another player to choose from")
    reading.clicked.connect(lambda _=False: panel.tool and panel.tool())
    ring.addRow(reading)

    # -- heatmap ---------------------------------------------------------------
    heat = part("Heatmap", "heatmap_group")

    def port_ticks(name, prefix, form, label="Ports"):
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
        form.addRow(label, row)

    port_ticks("ports", "port", heat)
    number("Frames Ahead", "window", 1, 60, form=heat)

    choice("Reach", "region", (("Show All", "all"), ("Show All, Gray Overlap", "gray"),
                               ("Show Overlap Only", "overlap"),
                               ("Show Exclusion Only", "exclusion")), heat)
    content.findChild(QtWidgets.QComboBox, "region").setToolTip(
        "Gray Overlap: each in their own colors, and gray where both can hit\n"
        "Overlap: where both characters can hit. Exclusion: where one can and the other cannot.")

    choice("Colors", "colours", (("Team Colors", "team"), ("Port Colors", "port")), heat)
    content.findChild(QtWidgets.QComboBox, "colours").setToolTip(
        "Team Colors: in a teams match, everyone gets a color of their team. Other matches always use port colors")

    choice("Contrast", "contrast", (("Normal", "normal"), ("High", "high"), ("Reaction Time", "bands"),
                                    ("Border-High", "border")), heat)

    content.findChild(QtWidgets.QComboBox, "contrast").setToolTip(
        "Reaction Time: too soon to react to, only in time with a quick reaction, or time to react\n"
        "Border-High: like High, with a bright and black edge that stands out on any stage")
    number("Quick Reaction (Frames)", "react_first", 1, 60, form=heat)       # the bubble's, for when that is not shown
    number("Typical Reaction (Frames)", "react", 1, 60, form=heat)
    reactions = [heat.itemAt(row, QtWidgets.QFormLayout.FieldRole).widget() for row in (heat.rowCount() - 2, heat.rowCount() - 1)]
    for box in reactions:
        box.setObjectName("heat_" + box.objectName())
    too_short = QtWidgets.QLabel()
    too_short.setObjectName("too_short")
    too_short.setWordWrap(True)
    heat.addRow(too_short)

    choice("Outline/Fill", "show", (("Fill", "fill"), ("Outline", "outline"), ("Both", "both")), heat)
    grabs = QtWidgets.QCheckBox("Grabs in Purple")
    grabs.setObjectName("grab_colour")
    grabs.setChecked(args.grab_colour)
    grabs.toggled.connect(lambda v: setattr(args, "grab_colour", v))
    heat.addRow(grabs)


    # -- what counts as reach, for the heatmap and the reaction time bubble ------
    counted = part("Moves Counted", "counted_group")

    # -- DI, stun and combos ------------------------------------------------------
    di_group = part("DI, Stun and Combos", "di_group")

    def divider(title, form):
        """A line across with the name of what comes below it."""
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 8 if form.rowCount() else 0, 0, 0)
        name = QtWidgets.QLabel(title)
        name.setObjectName("divider")
        bold = name.font()
        bold.setBold(True)
        name.setFont(bold)
        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.HLine)
        line.setFrameShadow(QtWidgets.QFrame.Sunken)
        row.addWidget(name)
        row.addWidget(line, 1)
        form.addRow(row)

    def tick(text, name, form, tip=""):
        box = QtWidgets.QCheckBox(text)
        box.setObjectName(name)
        box.setToolTip(tip)
        box.setChecked(getattr(args, name))
        box.toggled.connect(lambda v: setattr(args, name, v))
        form.addRow(box)

    def details(name, form):
        """Set in, for what belongs to the setting above it."""
        body = QtWidgets.QWidget()
        body.setObjectName(name)
        inside = QtWidgets.QFormLayout(body)
        inside.setContentsMargins(20, 0, 0, 0)
        form.addRow(body)
        return body, inside

    divider("DI", di_group)
    port_ticks("di_ports", "di_port", di_group, "DI Ports")                # for the lines and the range
    tick("Show Full DI Range", "di_range", di_group, "Everywhere DI could take them, until the stun is over. Red where it would KO")
    tick("Show DI Lines in Hitstun", "di_lines", di_group)
    di_more, di_rows = details("di_more", di_group)
    tick("Show Trajectory for No DI", "di_none", di_rows,
         "Where the hit would send them without DI, in hitlag, in flight and in true combos")
    number("Mark Every (Frames)", "di_step", 0, 60, form=di_group)

    divider("Stun", di_group)
    tick("Frames of Stun Remaining", "stun", di_group)
    tick("Can a Follow-Up Hit in Time?", "combo", di_group)
    tick("List Moves That True Combo", "combo_list", di_group,
         "While someone is in hitstun, the moves that hit in time whatever their DI, at the right of the screen, with how many frames each has to spare "
         "and whether it would KO")
    list_more, list_rows = details("list_more", di_group)
    tick("List Only KO Moves", "combo_kos", list_rows, "Only the moves marked KO or may KO")
    tick("List KO Moves in Neutral", "neutral_kos", di_group,
         "While nobody is in hitstun, each move that would KO the opponent if it hit them where they are now.")
    ports_more, ports_rows = details("ports_more", di_group)
    port_ticks("list_ports", "list_port", ports_rows, "List Ports")                # for both lists
    combo_more, combo_rows = details("combo_more", di_group)
    note = QtWidgets.QLabel("Follow-ups and KO moves consider the moves ticked in Moves Counted.")
    note.setObjectName("combo_note")
    note.setWordWrap(True)
    combo_rows.addRow(note)

    divider("True Combos", di_group)
    tick("Leave True Combos on Screen", "trail", di_group)
    trail_more, trail_rows = details("trail_more", di_group)
    number("Keep For (Seconds)", "trail_keep", 0.0, 600.0, 0.5, form=trail_rows)
    keep = content.findChild(QtWidgets.QDoubleSpinBox, "trail_keep")
    keep.setDecimals(1)
    keep.setSpecialValueText("Until Next")
    tick("Keep the Full DI Range Too", "trail_range", trail_rows)
    tick("Hide the Heatmap While a Combo Is Shown", "trail_alone", trail_rows)

    # -- opacities ---------------------------------------------------------------
    clear = part("Overlay Opacities", "opacities_group")
    for label, name, most, tip in (
            ("Heatmap", "alpha", 200, ""),
            ("DI Lines", "di_opacity", 100, "Also true combos"),
            ("Full DI Range", "range_opacity", 200, ""),
            ("Player Bubble", "bubble_opacity", 200, "")):
        box = Number()
        box.setObjectName(name)
        box.setRange(0, most)
        box.setSingleStep(10)
        box.setSuffix("%")
        box.setKeyboardTracking(False)
        box.setToolTip(" ".join(filter(None, (f"Usually {common.USUAL[name]}%.", tip))))
        unit = common.ALPHA / 100 if name == "alpha" else 1        # the heatmap's is kept as 0-255
        box.setValue(round(getattr(args, name) / unit))
        box.valueChanged.connect(lambda v, name=name, unit=unit: setattr(args, name, round(v * unit)))
        clear.addRow(label, box)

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
    for label, on in (("All On", True), ("All Off", False)):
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

    column.addStretch()
    content.show()
    for name in ("heatmap_group_head", "opacities_group_head", "movelist_head"):         # these start open
        panel.findChild(QtWidgets.QToolButton, name).setChecked(True)

    def show_relevant(*_):
        """Only settings that do something in the current mode."""
        bubbles, timed = args.display != "heatmap", args.bubble == "time"
        named = lambda kind, name: content.findChild(kind, name)
        named(QtWidgets.QGroupBox, "bubble_group").setVisible(bubbles)
        named(QtWidgets.QGroupBox, "heatmap_group").setVisible(args.display != "bubble")
        named(QtWidgets.QGroupBox, "counted_group").setVisible(args.display != "bubble" or timed or args.combo or args.combo_list or args.neutral_kos)
        di_group.setRowVisible(di_more, args.di_lines or args.trail)
        di_group.setRowVisible(ports_more, args.combo_list or args.neutral_kos)
        di_group.setRowVisible(list_more, args.combo_list)
        di_group.setRowVisible(combo_more, args.combo or args.combo_list or args.neutral_kos)
        di_group.setRowVisible(trail_more, args.trail)
        ring.setRowVisible(matchups, args.bubble in ("habits", "payoff"))
        ring.setRowVisible(radius, args.bubble in ("habits", "time"))
        second.parentWidget().setVisible(args.bubble != "payoff")      # two sets of the same colours would only mix
        for name in ("react", "react_first"):
            ring.setRowVisible(named(QtWidgets.QSpinBox, name), timed)
        by_reaction = args.contrast == "bands"
        for box in reactions:
            heat.setRowVisible(box, by_reaction and not (bubbles and timed))
            for one in (box, named(QtWidgets.QSpinBox, box.objectName()[5:])):       # the same setting in two places
                one.blockSignals(True)
                one.setValue(getattr(args, box.objectName()[5:]))
                one.blockSignals(False)
        quick, typical = sorted((args.react_first, args.react))
        heat.setRowVisible(too_short, by_reaction and args.window <= typical)
        too_short.setText(f"Within {args.window} frames, " + ("everything is too soon to react to" if args.window <= quick else
                          "nothing leaves time for a typical reaction") + f". Set Frames Ahead above {typical} to see all three colors.")
        # Reaction time is the same for everyone, so whose data to use does not matter there.
        first.setRowVisible(named(QtWidgets.QComboBox, "player"), not timed)
        second.setRowVisible(named(QtWidgets.QComboBox, "player2"), not timed and args.second not in (0, args.me))
        fit_height()

    for name in ("display", "bubble", "contrast"):
        content.findChild(QtWidgets.QComboBox, name).currentIndexChanged.connect(show_relevant)
    for name in ("di_lines", "di_range", "combo", "combo_list", "neutral_kos", "trail"):
        content.findChild(QtWidgets.QCheckBox, name).toggled.connect(show_relevant)
    for name in ("me", "second", "window", "react", "react_first", "heat_react", "heat_react_first"):
        content.findChild(QtWidgets.QSpinBox, name).valueChanged.connect(show_relevant)
    everything = widest()                          # before any are left out
    show_relevant()
