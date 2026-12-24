"""Save what the live overlay needs: your reaction times and your habits by spacing."""
import json
from collections import Counter

import numpy as np

import outcomes
from habits import for_overlay
from reaction import estimate


VERSION = "1.11"               # of the SLP Analyzer; see CHANGELOG.md
LOOSEST = 10                   # a reaction time is saved only if its range is this narrow, in frames


def save(games, path, code):
    """Returns ((quickest or None, typical or None), characters with habits, characters with attack results)."""
    e = estimate([g["stimuli"] for g in games])
    narrow = lambda name: e["ok"] and np.ptp(e[name + "_range"]) <= LOOSEST
    typical = round(e["half"], 1) if narrow("half") else None
    first = round(e["first"], 1) if typical and narrow("first") else None
    habits, works = {}, {}
    for char in Counter(g["char"] for g in games):
        found = for_overlay([g for g in games if g["char"] == char])
        if found:
            habits[char] = found
        found = outcomes.for_overlay([g for g in games if g["char"] == char])
        if found:
            works[char] = found
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"analyzer": VERSION, "code": code, "games": len(games), "react_first": first,
                                "react": typical, "habits": habits, "works": works,
                                "answers": outcomes.answers(games, first)}), encoding="utf-8")
    return (first, typical), list(habits), list(works)
