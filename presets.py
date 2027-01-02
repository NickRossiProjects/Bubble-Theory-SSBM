"""Named sets of settings, kept in .bubble-theory in the user folder.

The delay and the alignment are left out: they belong to the computer, not to what is being looked at.
"""
import copy
import json
import os
from pathlib import Path

FILE = Path.home() / ".bubble-theory" / "presets.json"
DEFAULT = "Default"                     # the settings as they are without a preset; cannot be saved over
SETTINGS = ("display", "window", "ports", "region", "colours", "contrast", "show", "grab_colour", "disable", "disable_moves",
            "di_lines", "di_ports", "di_range", "di_none", "di_step", "stun", "combo", "combo_list", "combo_kos", "neutral_kos", "list_ports", "trail", "trail_keep", "trail_range", "trail_alone",
            "alpha", "di_opacity", "range_opacity", "bubble_opacity", "outline_width", "outline_cell", "cell",
            "bubble", "me", "player", "second", "player2", "react", "react_first", "radius", "matchups")
LIMITS = {"window": (1, 60), "di_step": (0, 60), "trail_keep": (0, 600), "alpha": (0, 255), "di_opacity": (0, 100),
          "range_opacity": (0, 200), "bubble_opacity": (0, 200), "outline_width": (1, 12), "outline_cell": (0.1, 3),
          "cell": (0.15, 3), "me": (1, 4), "second": (0, 4), "react": (1, 60), "react_first": (1, 60)}


def read():
    """{"chosen": name, "presets": {name: settings}}, empty if there is no file or it cannot be read."""
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        saved = {str(k): v for k, v in data["presets"].items() if isinstance(v, dict) and k != DEFAULT}
        return {"chosen": data.get("chosen") if data.get("chosen") in saved else DEFAULT, "presets": saved}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return {"chosen": DEFAULT, "presets": {}}


def write(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(".new")                    # a crash half way leaves the old file as it was
    new.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(new, FILE)


def current(args):
    return {name: copy.deepcopy(getattr(args, name)) for name in SETTINGS}


def usable(values, args):
    """The settings of a preset that this version understands. The others stay as they are by default."""
    out = copy.deepcopy(args.usual)
    for name, value in values.items():
        if name not in out:
            continue
        usual, choices = out[name], args.choices.get(name)
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if isinstance(usual, bool) or isinstance(usual, str):
            good = type(value) is type(usual) and (choices is None or value in choices)
        elif isinstance(usual, list):
            good = isinstance(value, list) and all(choices is None or v in choices for v in value)
        else:
            good = number and LIMITS[name][0] <= value <= LIMITS[name][1]
        if good:
            out[name] = type(usual)(value)
    out["react_first"] = min(out["react_first"], out["react"])
    return out


def apply(name, args):
    """Change the settings to those of a preset, and remember it for the next start."""
    data = read()
    for key, value in usable(data["presets"].get(name, {}), args).items():
        setattr(args, key, value)
    data["chosen"] = name if name in data["presets"] else DEFAULT
    write(data)


def save(name, args):
    data = read()
    data["presets"][name] = current(args)
    data["chosen"] = name
    write(data)


def delete(name):
    data = read()
    data["presets"].pop(name, None)
    data["chosen"] = DEFAULT
    write(data)
