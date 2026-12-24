"""Save what the live overlay needs: your habits by spacing and your play style."""
import json
from collections import Counter

import outcomes
from habits import for_overlay


VERSION = "1.15"               # of the SLP Analyzer; see CHANGELOG.md


def save(games, path, code):
    """Returns the characters there were enough games with."""
    habits, styles = {}, {}
    for char in Counter(g["char"] for g in games):
        mine = [g for g in games if g["char"] == char]
        found = for_overlay(mine)
        if found:
            habits[char] = found
        found = outcomes.play_style(mine)
        if found:
            styles[char] = {k: round(row[0], 3) for k, row in found.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"analyzer": VERSION, "code": code, "games": len(games), "habits": habits,
                                "styles": styles}), encoding="utf-8")
    return list(habits)
