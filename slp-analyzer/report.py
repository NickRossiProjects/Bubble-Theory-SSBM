"""Summaries, charts and the HTML page."""
import html
import math
from collections import Counter, defaultdict

import numpy as np

from events import AIMED, BAND, DECISIONS, PUNISH
import deciding
import outcomes
from habits import MID, decisions, responses, words
from reaction import LAGS, estimate
from ranges import VERSION
from replay import char_name, move_name

OUTCOMES = [("hit", "Hit"), ("shield", "Shielded"), ("whiff", "Missed"), ("beaten", "Beaten")]
MIN_N = 20
esc = html.escape


def rate(k, n):
    """Share with a 95% Wilson range."""
    if not n:
        return 0, 0, 1
    p, z = k / n, 1.96
    mid, half = (p + z * z / 2 / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return p, (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def pc(x):
    return f"{100 * x:.0f}%"


def ms(frames):
    return f"{frames * 1000 / 60:.0f} ms"


def cell(k, n):
    p, lo, hi = rate(k, n)
    return f'<td class="n">{pc(p)} <small>{pc(lo)}–{pc(hi)}</small></td>' if n else '<td class="n">–</td>'


def table(head, rows, caption=""):
    h = "".join(f"<th{'' if k == 0 else ' class=n'}>{c}</th>" for k, c in enumerate(head))
    body = "".join("<tr>" + "".join(c if str(c).startswith("<td") else
                                    f"<td{'' if k == 0 else ' class=n'}>{c}</td>"
                                    for k, c in enumerate(r)) + "</tr>" for r in rows)
    cap = f"<caption>{caption}</caption>" if caption else ""
    return f'<div class="scroll"><table>{cap}<thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


# -- charts ------------------------------------------------------------------

def bars(labels, series, title, x_title, width=340, height=190, note=""):
    """Vertical bars, stacked when there are several series: [(name, css colour, values)]."""
    left, right, top, bottom = 34, 6, 10, 38
    totals = [sum(s[2][k] for s in series) for k in range(len(labels))]
    peak = max(totals + [1])
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 10**9)
                if peak / s <= 4)
    ceiling = math.ceil(peak / step) * step
    ph, pw = height - top - bottom, width - left - right
    y = lambda v: top + ph * (1 - v / ceiling)
    out, slot = [], pw / len(labels)
    for v in range(0, ceiling + 1, step):
        out.append(f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{left - 5}" y="{y(v) + 3.5:.1f}" text-anchor="end">{v:,}</text>')
    every = math.ceil(len(labels) / (pw / 30))
    for k, label in enumerate(labels):
        x, base = left + slot * k + 1, 0
        tip = f"{label}: " + ", ".join(f"{s[0].lower() + ' ' if len(series) > 1 else ''}{s[2][k]:,}"
                                       for s in series)
        tip += f" (of {totals[k]:,})" if len(series) > 1 else f" ({pc(totals[k] / max(sum(totals), 1))})"
        for name, colour, values in series:
            if values[k]:
                y0, y1 = y(base), y(base + values[k])
                gap = 1.5 if base and y0 - y1 > 3 else 0
                out.append(f'<rect x="{x:.1f}" y="{y1:.1f}" width="{slot - 2:.1f}" '
                           f'height="{y0 - y1 - gap:.1f}" rx="1.5" fill="var(--{colour})"/>')
                base += values[k]
        out.append(f'<rect class="hit" x="{left + slot * k:.1f}" y="{top}" width="{slot:.1f}" '
                   f'height="{ph}" data-tip="{esc(tip)}"/>')
        if k % every == 0:
            out.append(f'<text x="{x + slot / 2 - 1:.1f}" y="{height - bottom + 14}" '
                       f'text-anchor="middle">{esc(str(label))}</text>')
    out.append(f'<text x="{left + pw / 2}" y="{height - 6}" text-anchor="middle">{esc(x_title)}</text>')
    note = f"<p class=note>{note}</p>" if note else ""
    return (f'<figure><figcaption>{esc(title)}</figcaption><svg viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{esc(title)}">{"".join(out)}</svg>{note}</figure>')


def share_bars(rows, colour="s1"):
    """Horizontal shares: [(label, share, tip)]."""
    peak = max(r[1] for r in rows)
    return '<div class="shares">' + "".join(
        f'<span>{esc(a)}</span><span class="track" data-tip="{esc(tip)}"><i style="width:{100 * v / peak:.1f}%;'
        f'background:var(--{colour})"></i></span><span class="n">{pc(v)}</span>' for a, v, tip in rows) + "</div>"


def reaction_chart(e):
    w, h, left, right, top, bottom = 720, 300, 44, 16, 26, 42
    x = lambda f: left + (f - LAGS[0]) / (LAGS[-1] - LAGS[0]) * (w - left - right)
    lo, hi = min(min(e["low"]), -.05), max(max(e["high"]), .2)
    y = lambda v: top + (hi - v) / (hi - lo) * (h - top - bottom)
    out = []
    for v in np.arange(math.ceil(lo * 10) / 10, hi + 1e-6, .1):
        out.append(f'<line class="{"axis" if abs(v) < 1e-6 else "grid"}" x1="{left}" x2="{w - right}" '
                   f'y1="{y(v):.1f}" y2="{y(v):.1f}"/><text x="{left - 6}" y="{y(v) + 4:.1f}" '
                   f'text-anchor="end">{abs(v) if abs(v) < 1e-6 else v:.1f}</text>')
    for f in range(-10, 46, 5):
        out.append(f'<text x="{x(f):.1f}" y="{h - bottom + 16}" text-anchor="middle">{f}</text>')
    out.append(f'<text x="{(left + w - right) / 2}" y="{h - 6}" text-anchor="middle">'
               'Frames after the opponent starts to tech or roll</text>')
    band = [f"{x(f):.1f},{y(v):.1f}" for f, v in zip(LAGS, e["high"])]
    band += [f"{x(f):.1f},{y(v):.1f}" for f, v in zip(LAGS[::-1], e["low"][::-1])]
    if e["ok"]:
        a, b = e["half_range"]
        out.append(f'<rect x="{x(a):.1f}" y="{top}" width="{x(b) - x(a):.1f}" height="{h - top - bottom}" '
                   f'fill="var(--s2)" opacity=".18"/><line x1="{x(e["half"]):.1f}" x2="{x(e["half"]):.1f}" '
                   f'y1="{top}" y2="{h - bottom}" stroke="var(--s2)" stroke-width="2"/>'
                   f'<text x="{x(e["half"]):.1f}" y="{top - 9}" text-anchor="middle" class="strong">'
                   f'typical: {e["half"]:.0f} frames</text>')
    line = " ".join(f"{x(f):.1f},{y(v):.1f}" for f, v in zip(LAGS, e["curve"]))
    out.append(f'<polygon points="{" ".join(band)}" fill="var(--s1)" opacity=".18"/>'
               f'<polyline points="{line}" fill="none" stroke="var(--s1)" stroke-width="2"/>')
    slot = x(1) - x(0)
    for f, v, a, b in zip(LAGS, e["curve"], e["low"], e["high"]):
        out.append(f'<rect class="hit" x="{x(f) - slot / 2:.1f}" y="{top}" width="{slot:.1f}" '
                   f'height="{h - top - bottom}" data-tip="Frame {f}: {v:.2f} ({a:.2f} to {b:.2f})"/>')
    return (f'<figure class="wide"><figcaption>How strongly your stick follows the direction they chose'
            f'</figcaption><svg viewBox="0 0 {w} {h}" role="img" aria-label="Reaction curve">{"".join(out)}'
            '</svg><p class=note>0 means your stick does not depend on their choice; 1 means it always follows '
            'fully. The blue band is the 95% range; the orange band is the range for the typical reaction.</p></figure>')


# -- sections ----------------------------------------------------------------

def usable(games):
    return [a for g in games for a in g["attacks"] if a["neutral"]
            and (a["outcome"] != "whiff" or a["gap"] <= AIMED)]


SHOWN = (("Commit", "s2", ("attack", "aerial", "grab")), ("Move in or out", "s1", ("dash in", "dash away", "wavedash")),
         ("Jump", "s3", ("jump",)), ("Shield or dodge", "s4", ("shield", "dodge")))
HAPPENS = {"attack": "They attack", "grab": "They grab", "dash in": "They dash in", "dash away": "They dash away",
           "jump": "They jump", "shield": "They shield", "dodge": "They roll or spot dodge",
           "projectile": "They use a projectile"}


def habit_section(games, name, findings):
    d = decisions(games)
    if d is None or not d["last"]:
        return "<p>Not enough decisions in neutral yet.</p>"
    last, total = d["last"], d["counts"].sum(0)
    w, h, left, right, top, bottom = 720, 290, 44, 16, 26, 42
    x = lambda u: left + u / (last * BAND) * (w - left - right)
    y = lambda v: top + (1 - v) * (h - top - bottom)
    svg = []
    for v in (0, .25, .5, .75, 1):
        svg.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{pc(v)}</text>')
    slot, share = x(BAND) - x(0), d["counts"] / np.maximum(total, 1)
    for k in range(last):
        base, tip = 0, []
        for label, colour, kinds in SHOWN:
            v = float(share[[DECISIONS.index(c) for c in kinds], k].sum())
            tip.append(f"{label.lower()} {pc(v)}")
            if v:
                svg.append(f'<rect x="{x(k * BAND) + 1:.1f}" y="{y(base + v):.1f}" width="{slot - 2:.1f}" '
                           f'height="{max(y(base) - y(base + v) - 1.5, .5):.1f}" rx="1.5" fill="var(--{colour})"/>')
            base += v
        svg.append(f'<rect class="hit" x="{x(k * BAND):.1f}" y="{top}" width="{slot:.1f}" height="{h - top - bottom}" '
                   f'data-tip="{k * BAND}–{(k + 1) * BAND} units: {", ".join(tip)} ({int(total[k]):,} decisions)"/>')
    for k in range(0, last * BAND + 1, 10):
        svg.append(f'<text x="{x(k):.1f}" y="{h - bottom + 16}" text-anchor="middle">{k}</text>')
    svg.append(f'<text x="{(left + w - right) / 2}" y="{h - 6}" text-anchor="middle">Distance to the opponent (units)</text>')
    lines = d["lines"]
    if "commit" in lines:
        c, a, b = lines["commit"]
        svg.append(f'<line x1="{x(c):.1f}" x2="{x(c):.1f}" y1="{top - 6}" y2="{h - bottom}" stroke="var(--ink)" '
                   f'stroke-width="2"/><text x="{x(c):.1f}" y="{top - 11}" text-anchor="middle" class="strong">'
                   f'commit line: {c:.0f}</text>')
        findings.insert(0, f"<b>Your commit line as {name} is about {c:.0f} units</b> (range {a:.0f}–{b:.0f}). Closer "
                           "than that, more than half of what you start in neutral is an attack, aerial or grab.")
    legend = '<p class="legend">' + "".join(f'<span><i style="background:var(--{c})"></i>{l}</span>'
                                            for l, c, _ in SHOWN) + "</p>"
    text = ("<p>Every time you were on the ground in neutral and free to choose, what you started next and how far away "
            "the opponent was. A jump that becomes an aerial within 15 frames of take-off counts as committing.</p>")
    if "mixed" in lines:
        c, a, b = lines["mixed"]
        text += (f"<p>Beyond about <b>{c:.0f} units</b> (range {a:.0f}–{b:.0f}) you commit less than a third of the time "
                 "and mostly move.</p>")
    rows, clear = [], []
    for r in responses(games):
        option, lo, hi, n, _ = r
        said = words(r)
        where = "any distance" if (lo, hi) == (0, 90) else f"{lo}–{hi} units"
        if (lo, hi) != (0, 90) and not said:
            continue
        if (lo, hi) == (0, 90) and said:
            clear.append(f"{HAPPENS[option].lower()}, you {' and '.join(said)}")
        shift = {m[0]: m[2] for m in r[4]}
        pts = lambda m: f"{100 * shift[m]:+.0f}"
        answer = f"You {', '.join(said)}" if said else "No clear response"
        rows.append([HAPPENS[option], f"<td>{where}</td>", n, f"<td>{answer}</td>", pts("attacking"), pts("shielding"),
                     pts("backing off")])
    if clear:
        findings.insert(1, "<b>Options you visibly respond to:</b> when " + "; when ".join(clear) + ".")
    out = (text + legend + f'<figure class="wide"><figcaption>What you choose at each distance</figcaption>'
           f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Decisions by distance">{"".join(svg)}</svg></figure>')
    if rows:
        out += ("<h3>What you respond to</h3><p>How your play 16–32 frames after they start something differs from "
                "ordinary moments at the same distance, in percentage points of time. A response is listed only when it is well "
                "beyond chance and was not already there before you could have reacted. “No clear response” can also mean "
                "too few examples, so run this on as many games as you can.</p>"
                + table(["Their option", "<span style='float:left'>Where</span>", "Seen",
                         "<span style='float:left'>What you do</span>", "Attacking", "Shielding", "Backing off"], rows))
    return out


def when_section(games, findings):
    m = deciding.model(games)
    if m is None:
        return "<p>Not enough decisions in neutral yet.</p>"
    now, soon = m["rings"][deciding.NOW], m["rings"][deciding.SOON]
    far = lambda r: "never, even up close" if r[0] is None else f"{r[0]:.0f} units" if r[0] < 87 else "88+ units"
    sub = lambda r: "" if r[0] is None else f"range {r[1]:.0f}–{r[2]:.0f}"
    waits = deciding.wait(m["chance"])
    out = ("<p>While you are free in neutral, how long you keep moving around before you pick something: an attack, "
           "jump, grab, shield or dodge. Dashing and walking do not count as picking.</p>"
           '<div class="tiles">'
           + tile(f"You usually pick within {deciding.NOW} frames inside", far(now), sub(now))
           + tile(f"and within {deciding.SOON} frames inside", far(soon), sub(soon))
           + tile("Evidence", f"{m['picks']:,} picks", f"in {len(games):,} games") + "</div>")
    if now[0] is not None:
        findings.insert(1, f"<b>You usually decide quickly inside about {now[0]:.0f} units</b> ({sub(now)}): half the "
                           f"time you pick something within {deciding.NOW} frames.")
    rows = []
    for k in range(0, len(waits) - 1, 2):
        c = m["kinds"][k:k + 2].sum(0)
        if c.sum() < 10:
            continue
        top = ", ".join(f"{deciding.PICKS[t]} {pc(c[t] / c.sum())}" for t in np.argsort(-c)[:3] if c[t])
        rows.append([f"{k * BAND}–{(k + 2) * BAND} units", int(c.sum()), f"{waits[k:k + 2].mean():.0f} frames",
                     f"<td class=n>{top}</td>"])
    out += table(["Distance", "Picks", "Typical wait", "What you pick"], rows)
    say = lambda f: "no real change" if .9 < f < 1.1 else f"{abs(f - 1) * 100:.0f}% {'more' if f > 1 else 'less'} likely"
    rows = [[f"They are {w}", int(n), say(f)] for w, n, f in zip(deciding.DOING, m["seen_what"], m["what"]) if n >= 200]
    rows += [[f"The gap is {g}", "", say(f)] for g, f in zip(deciding.GAP, m["gap"])]
    return out + ("<h3>What makes you decide sooner</h3><p>Compared with your average at the same distance. "
                  "Distance matters far more than any of them.</p>"
                  + table(["Situation", "Frames seen", "Chance you pick at any moment"], rows))


def spacing(games, char, findings):
    acts, by = usable(games), defaultdict(list)
    for a in acts:
        by[a["move"]].append(a)
    order = sorted((m for m in by if len(by[m]) >= MIN_N), key=lambda m: -len(by[m]))
    if not order:
        return "<p>Not enough attacks in neutral yet.</p>"
    rows, miss_rows, charts, risk = [], [], [], []
    for m in order:
        v, n = by[m], len(by[m])
        c = Counter(a["outcome"] for a in v)
        lost = [a for a in v if a["outcome"] in ("shield", "whiff")]
        pun = sum(a["punished"] for a in lost)
        if len(lost) >= MIN_N:
            risk.append((rate(pun, len(lost)), m, pun, len(lost)))
        bar = "".join(f'<i style="flex:{c[k]};background:var(--s{j + 1})"></i>'
                      for j, (k, _) in enumerate(OUTCOMES) if c[k])
        tip = ", ".join(f"{label.lower()} {c[k]}" for k, label in OUTCOMES)
        rows.append([move_name(char, m), n,
                     f'<td><span class="stack" data-tip="{esc(tip)}">{bar}</span></td>',
                     cell(c["hit"], n), pc(c["shield"] / n), pc(c["whiff"] / n), pc(c["beaten"] / n),
                     cell(pun, len(lost))])
        whiffs = [a for a in v if a["outcome"] == "whiff"]
        if len(whiffs) >= 10:
            ways = Counter(a["way"] for a in whiffs)
            q = lambda s: "–".join(f"{abs(t):.0f}" for t in np.percentile(
                [abs(a["dx"]) for a in s], [25, 75])) if len(s) >= 10 else "–"
            text = {"in front": "too short", "behind": "went past them", "above": "too low",
                    "below": "too high"}
            miss_rows.append([move_name(char, m), len(whiffs), q([a for a in v if a["outcome"] == "hit"]),
                              q(whiffs), f"{max(np.median([a['gap'] for a in whiffs]), 0):.1f}",
                              ", ".join(f"{text[w]} {pc(k / len(whiffs))}" for w, k in ways.most_common(2))])
        if len(charts) < 6 and m not in ("grab", "dashgrab"):
            labels = [f"{5 * k}" for k in range(10)] + ["50+"]
            series = []
            for j, (k, label) in enumerate(OUTCOMES):
                vals = [0] * 11
                for a in v:
                    if a["outcome"] == k:
                        vals[min(int(abs(a["dx"]) // 5), 10)] += 1
                series.append((label, f"s{j + 1}", vals))
            charts.append(bars(labels, series, f"{move_name(char, m)} ({n})",
                               "Horizontal distance when the move starts (units)"))
    everything = sum(r[2] for r in risk), sum(r[3] for r in risk)
    if risk:
        (p, lo, _), m, k, n = max(risk, key=lambda r: r[0][1])
        base = everything[0] / everything[1]
        if lo > base:
            findings.append(f"<b>{move_name(char, m)} is your riskiest miss.</b> You were hit or grabbed after "
                            f"{pc(p)} of the {n} that missed or were shielded, against {pc(base)} across your moves.")
    legend = '<p class="legend">' + "".join(
        f'<span><i style="background:var(--s{j + 1})"></i>{label}</span>'
        for j, (_, label) in enumerate(OUTCOMES)) + "</p>"
    return (f'<p>Moves started in neutral: both players on stage, neither in hitstun, on the floor or on the ledge. '
            f'“Missed” counts only moves that came within {AIMED:.0f} units of the opponent, so attacks thrown far '
            f'away are left out. “Beaten” means you were hit before your move came out. “Punished” means you were '
            f'hit or grabbed before you recovered or within {PUNISH} frames after.</p>'
            + legend + table(["Move", "Uses", "", "Hit", "Shielded", "Missed", "Beaten",
                              "Punished when missed or shielded"], rows)
            + "<h3>Where each move works</h3>" + legend + f'<div class="grid-3">{"".join(charts)}</div>'
            + "<h3>How you miss</h3><p>Distances are horizontal, between the two characters when the move starts "
              "(middle half of cases). “Missed by” is the closest any hitbox came to them.</p>"
            + table(["Move", "Misses", "Distance on hits", "Distance on misses", "Missed by (typical)",
                     "Most common reasons"], miss_rows))


def execution(games, char, findings):
    ex, out = [g["exec"] for g in games], []
    lc = [x for e in ex for x in e["lcancel"]]
    if lc:
        by = defaultdict(list)
        for m, ok, contact in lc:
            by[m].append((ok, contact))
        rows = []
        for m, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
            touch, air = [o for o, c in v if c], [o for o, c in v if not c]
            rows.append([move_name(char, m), len(v), cell(sum(o for o, _ in v), len(v)),
                         cell(sum(touch), len(touch)), cell(sum(air), len(air))])
        total = sum(x[1] for x in lc) / len(lc)
        worst = min((m for m in by if len(by[m]) >= 30), default=None,
                    key=lambda m: rate(sum(o for o, _ in by[m]), len(by[m]))[2])
        if worst and rate(sum(o for o, _ in by[worst]), len(by[worst]))[2] < total:
            findings.append(f"<b>{move_name(char, worst)} is your weakest L-cancel</b> at "
                            f"{pc(np.mean([o for o, _ in by[worst]]))} ({len(by[worst])} landings), against "
                            f"{pc(total)} overall.")
        out.append(f"<h3>L-cancels: {pc(total)} of {len(lc):,}</h3>"
                   + table(["Aerial", "Landings", "L-cancelled", "Just after contact", "Without contact"], rows))
    charts, wd = [], [x for e in ex for x in e["wavedash"]]
    if len(wd) >= MIN_N:
        late = sum(e["late_dodge"] for e in ex)
        delay = Counter(min(x[0], 4) for x in wd)
        charts.append(bars(["0", "1", "2", "3", "4+"], [("Wavedashes", "s1", [delay[k] for k in range(5)])],
                           "Air dodge timing", "Frames late (0 is perfect)",
                           note=f"{pc(delay[0] / len(wd))} perfect, {len(wd):,} wavedashes, {late} that never landed."))
        angles = [x[1] for x in wd]
        cuts = list(range(15, 75, 5))
        hist = np.histogram(np.clip(angles, 15, 74.9), cuts + [75])[0].tolist()
        charts.append(bars([f"{c}°" for c in cuts[:-1]] + ["70°+"], [("Wavedashes", "s1", hist)],
                           "Wavedash angle", "Stick angle below horizontal (17° goes furthest)"))
        flat = [x[2] for x in wd if x[1] <= 30]
        steep = [x[2] for x in wd if 35 < x[1] <= 55]
        if np.median(angles) > 32 and min(len(flat), len(steep)) >= MIN_N and \
                np.median(flat) > np.median(steep) * 1.1:
            findings.append(f"<b>Your wavedashes are steep.</b> The typical angle is {np.median(angles):.0f}°, and "
                            f"those between 35° and 55° travel {np.median(steep):.0f} units in the first "
                            f"10 frames of landing, against {np.median(flat):.0f} for those at 30° or less.")
    jumps = [x for e in ex for x in e["jumps"]]
    if len(jumps) >= MIN_N:
        speeds = sorted(v for v, _ in Counter(x[0] for x in jumps if x[0] > .5).most_common(2))
        cut = sum(speeds) / 2 if len(speeds) == 2 and speeds[1] > 1.2 * speeds[0] else None
        held = [x for x in jumps if x[1]]
        if cut and len(held) >= MIN_N:
            size = Counter(x[2] for x in held).most_common(1)[0][0]
            full = [x for x in held if x[0] > cut]
            short = [x for x in held if x[0] <= cut]
            near = [x for x in full if x[1] - size in (0, 1)]
            series = [(name, col, [sum(min(x[1], 12) == k for x in v) for k in range(1, 13)])
                      for name, col, v in (("Short hop", "s1", short), ("Full hop", "s2", full))]
            charts.append(bars([*range(1, 12), "12+"], series, "How long you hold jump",
                               "Frames the button is held",
                               note='<span class="legend"><span><i style="background:var(--s1)"></i>Short hop</span>'
                                    '<span><i style="background:var(--s2)"></i>Full hop</span></span>'
                                    f"{len(near)} full hops were released 1–2 frames too late for a short hop."))
            if len(near) >= MIN_N:
                findings.append(f"<b>Some full hops may be missed short hops.</b> {len(near)} jumps were released "
                                f"only 1–2 frames too late, next to {len(short)} successful short hops.")
            rise = [x[3] for x in short if x[3] is not None]
            if len(rise) >= MIN_N:
                charts.append(bars([*range(0, 15), "15+"],
                                   [("Short hops", "s1", [sum(min(r, 15) == k for r in rise) for k in range(16)])],
                                   "Short hop to aerial", "Frames airborne before the aerial starts"))
    shine = [x[0] for e in ex for x in e["shine"]]
    if len(shine) >= MIN_N:
        c = Counter(min(x, 6) for x in shine)
        charts.append(bars([0, 1, 2, 3, 4, 5, "6+"], [("Shines", "s1", [c[k] for k in range(7)])],
                           "Jumping out of shine", "Frames later than the earliest possible",
                           note=f"{pc(c[0] / len(shine))} on the first possible frame, {len(shine):,} shines."))
    out.append(f'<h3>Timing</h3><div class="grid-3">{"".join(charts)}</div>')
    idle = defaultdict(list)
    for e in ex:
        for g, k in e["idle"]:
            idle[g].append(k)
    rows = []
    for g, v in sorted(idle.items(), key=lambda kv: -len(kv[1])):
        if len(v) >= MIN_N:
            v = np.array(v)
            rows.append([f"After a {g}" if g[0] not in "a" else f"After an {g}", len(v), pc((v == 0).mean()),
                         pc(((v >= 1) & (v <= 3)).mean()), pc(((v >= 4) & (v <= 9)).mean()),
                         pc((v >= 10).mean()), f"{v[v < 30].mean():.1f}"])
    if rows:
        land = np.array(idle.get("aerial landing", []))
        if len(land) >= 100 and (land >= 4).mean() > .2:
            findings.append(f"<b>{pc((land >= 4).mean())} of your aerial landings are followed by 4 or more idle "
                            f"frames</b> ({len(land):,} landings). Some of that will be deliberate waiting.")
        out.append("<h3>Wasted frames</h3><p>Frames spent standing or crouching once you could act again, with the "
                   "opponent within 70 units. The game cannot tell a wasted frame from a deliberate pause.</p>"
                   + table(["Situation", "Times", "None", "1–3", "4–9", "10+", "Average (under 30)"], rows))
    return "".join(out)


def works_section(games, char, findings):
    m = outcomes.model(games)
    if m is None:
        return "<p>Not enough attacks in neutral yet.</p>"
    out = ("<p>Every attack you started in neutral, by how far away the opponent was at that moment. “Punished” means "
           "it missed or was shielded, and you were then hit or grabbed. This shows how "
           "your attacks have gone, not what the right play is.</p>")
    tiles = []
    for key, label in (("pays", "Attacks pay off inside"), ("even", "They cost you beyond")):
        if key in m["rings"]:
            at, lo, hi = m["rings"][key]
            tiles.append(tile(label, f"{at:.0f} units", f"range {lo:.0f}–{hi:.0f}"))
    out += f'<div class="tiles">{"".join(tiles)}</div>' if tiles else ""
    if "even" in m["rings"]:
        at, lo, hi = m["rings"]["even"]
        findings.append(f"<b>Attacks you start from beyond about {at:.0f} units cost you</b> (range {lo:.0f}–{hi:.0f}): "
                        "from there you are punished more often than you hit.")
    rows = []
    for k, (n, hit, lost) in enumerate(m["total"]):
        if n >= MIN_N:
            best = ", ".join(f"{move_name(char, key)} {pc(h)}" for key, h, _, _ in m["moves"][k][:2]) or "–"
            rows.append([f"{k * BAND}–{(k + 1) * BAND} units", int(n), cell(hit, n), cell(lost, n), f"<td class=n>{best}</td>"])
    return out + table(["Distance", "Attacks", "Hit", "Punished", "What works best there (hits)"], rows)


STYLE_WORDS = {"wall": ("Walling", "from range, holding your ground or backing off"),
               "in": ("Running in", "moving towards them as it starts"),
               "close": ("Up close", "already near them, without moving in"),
               "bait": ("Bait and punish", "you back off, their attack misses, then you attack"),
               "punish": ("Whiff punish", "their attack misses and you attack, without backing off first")}


def style_section(games):
    m = outcomes.play_style(games)
    if m is None:
        return "<p>Not enough attacks in neutral yet.</p>"
    rows = [[f"<b>{STYLE_WORDS[k][0]}</b>: {STYLE_WORDS[k][1]}", int(n),
             f'<td class="n">{pc(share)} <small>{pc(lo)}–{pc(hi)}</small></td>', cell(round(n * hit), n), cell(round(n * lost), n)]
            for k, (share, lo, hi, n, hit, lost) in m.items()]
    return ("<p>How you bring your attacks in neutral, judged by how you were moving and what they had just done. Grabs, "
            "shines and projectiles are left out. This reads movement, not intent: a badly spaced aerial can look like "
            "walling.</p>" + table(["Style", "Attacks", "Share", "Hit", "Punished"], rows))


def answer_section(games, e):
    a = outcomes.answers(games, e["first"] if e.get("ok") else None)
    if a is None:
        return ""
    won = lambda v: "too few" if v is None else pc(v)
    says = {"attack": "You attack", "grab": "You grab", "shield": "You shield", "jump": "You jump",
            "dodge": "You roll or spot dodge"}
    return ("<h3>Reaction or read?</h3><p>When their attack threatens you and you are not already attacking or stuck, how "
            f"soon you pick something. A threat is a hitbox that comes within 10 units of where you were when it began: "
            f"{pc(a['threats'])} of these would have hit you. Under {a['limit']} frames is too soon to be a reaction, so it was a read or already decided. "
            "Later ones had time to be a reaction, but need not be one. Dashing and walking are not counted.</p>"
            '<div class="tiles">' + tile("Too soon to be a reaction", pc(a["early"]), f"of {a['n']:,} answers")
            + tile("Early attacks that hit", won(a["early_won"]), "within 30 frames")
            + tile("Later attacks that hit", won(a["late_won"]), "within 30 frames") + "</div>"
            + table(["What you do", "Times", "Too soon to be a reaction"],
                    [[says[kind], n, cell(round(n * early), n)] for kind, (n, early) in a["kinds"].items()]))


def reaction(games, findings):
    pick = lambda want: [[x for x in g["stimuli"] if want(x)] for g in games]
    e = estimate(pick(lambda x: True))
    out = ["<p>When your opponent techs or rolls, your stick starts to follow the direction they chose, but only once "
           "you have seen it. This finds that point by comparing how your stick behaves for each choice, after "
           "allowing for where you both were and how you were already moving.</p>"]
    if "curve" not in e:
        return (out[0] + f"<p><b>No estimate yet:</b> only {e['directional']} techs and rolls with a direction, in "
                f"{e['games']} games. At least 60 are needed, and several hundred work better.</p>"), e
    if e["ok"]:
        f, h = e["first_range"], e["half_range"]
        out.append('<div class="tiles">' + tile("Typical reaction", f"{e['half']:.0f} frames",
                                                f"{ms(e['half'])}; range {h[0]:.0f}–{h[1]:.0f} frames")
                   + tile("Quickest reactions start", f"{e['first']:.0f} frames",
                          f"{ms(e['first'])}; range {f[0]:.0f}–{f[1]:.0f} frames")
                   + tile("Evidence", f"{e['directional']:,} choices",
                          f"in {e['games']:,} games; confidence {e['confidence']}") + "</div>")
        findings.insert(0, f"<b>You typically react to a tech or roll in about {e['half']:.0f} frames "
                           f"({ms(e['half'])})</b>, with a range of {h[0]:.0f}–{h[1]:.0f}. "
                           + (f"Your quickest reactions start around frame {e['first']:.0f}." if f[1] - f[0] <= 10 else
                              "There are too few examples to pin down the quickest."))
    else:
        out.append(f"<p><b>No estimate:</b> {e['why']}.</p>")
    out.append(reaction_chart(e))
    lo, hi = e["guess_range"]
    out.append("<p><b>Guessing:</b> " + (
        "you were already moving the way they went more often than chance before you could have reacted, so some of "
        "these are reads." if lo > 0 else
        "you were moving the opposite way more often than chance before you could have reacted." if hi < 0 else
        "no sign that you were moving the right way before you could have reacted. Any guesses are about as often "
        "wrong as right.") + "</p>")
    rows = []
    for kind, label in (("tech", "Techs"), ("getup", "Getting up from the floor"), ("roll", "Rolls and spot dodges")):
        k = estimate(pick(lambda x: x[0] == kind))
        rng = lambda name: f"{k[name]:.0f} <small>{k[name + '_range'][0]:.0f}–{k[name + '_range'][1]:.0f}</small>"
        rows.append([label, k["events"], k["directional"], *(
            [rng("half"), rng("first"), k["confidence"]] if k["ok"] and k["confidence"] != "low" else
            ["–", "–", "range too wide yet"] if k["ok"] else ["–", "–", k["why"]])])
    out.append(table(["Opponent's choice", "Seen", "With a direction", "Typical (frames)", "Quickest (frames)",
                      "Confidence"], rows))
    rows = []
    for lo, hi in ((0, 20), (20, 35), (35, 55), (55, 81)):
        k = estimate(pick(lambda x: lo <= abs(x[2]) < hi))
        if "curve" not in k:
            rows.append([f"{lo}–{hi if hi < 81 else 80} units", k["directional"], "–", "too few yet"])
            continue
        w = (LAGS >= 20) & (LAGS <= 35)
        low, mid, high = (float(np.mean(np.array(k[c])[w])) for c in ("low", "curve", "high"))
        rows.append([f"{lo}–{hi if hi < 81 else 80} units", k["directional"],
                     f"{mid:.2f} <small>{low:.2f}–{high:.2f}</small>", "yes" if low > .05 else "not clearly"])
    out.append("<h3>Does it depend on spacing?</h3>" + table(
        ["Horizontal distance", "Techs and rolls", "How strongly you follow", "Do you react?"], rows))
    out.append("<p class=note>These figures include your controller, your display and any online delay, so your "
               "own reaction is somewhat faster. They describe following a direction, which is slower than pressing "
               "one prepared button.</p>")
    return "".join(out), e


ORDER = ["Opponent shields nearby", "Landed an aerial that hit", "Landed an aerial on shield",
         "Landed an aerial that missed", "Finished a wavedash or waveland", "Shield was hit",
         "Holding the ledge", "Knocked to the floor", "Holding a grab"]


def decision_points(games, findings):
    by = defaultdict(list)
    for g in games:
        for d in g["decisions"]:
            by[d[0]].append(d)
    cards, spread = [], []
    for where in ORDER:
        v = [d for d in by[where] if d[1] != "got hit" and "got hit" not in d[1]]
        if len(v) < 30:
            continue
        c = Counter(d[1] for d in v)
        p = np.array(list(c.values())) / len(v)
        eff = float(np.exp(-(p * np.log(p)).sum()))
        spread.append((eff, where, len(v), c.most_common(1)[0]))
        rows, trs = [], []
        for choice, k in c.most_common(7):
            if k < 5:
                continue
            sel = [d for d in v if d[1] == choice]
            net = np.array([d[3] for d in sel])
            rows.append((choice, k / len(v), f"{choice}: {k} of {len(v)}"))
            half = 1.96 * net.std(ddof=1) / math.sqrt(k)
            trs.append([choice[0].upper() + choice[1:], k, f"{np.median([d[2] for d in sel]):.0f}",
                        f"{net.mean():+.1f} <small>±{half:.1f}</small>" if k >= MIN_N else "–"])
        cards.append(f"<article><h3>{where}</h3><p class=note>{len(v):,} times. You spread your choices like "
                     f"{eff:.1f} equally likely options.</p>{share_bars(rows)}<details><summary>Timing and result"
                     f"</summary>{table(['Choice', 'Times', 'Frames to act', 'Net damage, next 90 frames'], trs)}"
                     "</details></article>")
    floor = [d[1] for d in by["Knocked to the floor"]]
    if len(floor) >= 50 and floor.count("missed tech") / len(floor) > .35:
        k = floor.count("missed tech")
        net = {w: np.mean([d[3] for d in by["Knocked to the floor"] if (d[1] == "missed tech") == w])
               for w in (True, False)}
        findings.append(f"<b>You missed the tech on {pc(k / len(floor))} of {len(floor)} knockdowns.</b> The next 90 "
                        f"frames went {net[True]:+.1f} damage for you after a miss and {net[False]:+.1f} after a tech. "
                        "Some of these may not have been techable.")
    if spread:
        eff, where, n, (top, k) = min(spread, key=lambda s: -s[3][1] / s[2])
        if k / n > .5:
            findings.append(f"<b>Your most predictable spot is “{where.lower()}”.</b> You chose “{top}” "
                            f"{pc(k / n)} of {n} times.")
    return ("<p>Moments your play usually branches from, and what you did next. This shows habits, not what you were "
            "thinking. Net damage is dealt minus taken; read it with its ± range, since the situations behind each "
            "choice differ.</p>" + f'<div class="grid-2">{"".join(cards)}</div>')


def months(games):
    by = defaultdict(list)
    for g in games:
        by[g["date"][:7]].append(g)
    if len(by) < 2:
        return ""
    rows = []
    for m, v in sorted(by.items()):
        lc = [x[1] for g in v for x in g["exec"]["lcancel"]]
        wd = [x[0] == 0 for g in v for x in g["exec"]["wavedash"]]
        acts = usable(v)
        lost = [a["punished"] for a in acts if a["outcome"] in ("shield", "whiff")]
        rows.append([m, len(v), cell(sum(lc), len(lc)), cell(sum(wd), len(wd)),
                     cell(sum(a["outcome"] == "hit" for a in acts), len(acts)), cell(sum(lost), len(lost))])
    return "<section><h2>Month by month</h2>" + table(
        ["Month", "Games", "L-cancelled", "Perfect wavedashes", "Neutral moves that hit",
         "Punished when missed or shielded"], rows) + "</section>"


def tile(label, value, sub):
    return f"<div><span>{label}</span><strong>{value}</strong><small>{sub}</small></div>"


CSS = """
:root{color-scheme:light;--bg:#f6f7f8;--card:#fff;--ink:#191919;--dim:#5f6368;--line:#e3e5e8;
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#101112;--card:#191919;--ink:#efefef;--dim:#a3a3a3;
--line:#303234;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,"Segoe UI",sans-serif}
main{max-width:1080px;margin:auto;padding:32px 20px 64px}h1{font-size:32px;line-height:1.2;margin:0 0 4px}
h2{font-size:23px;margin:0 0 10px}h3{font-size:17px;margin:24px 0 8px}p{max-width:75ch;margin:0 0 12px}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:24px;margin-top:20px}
.sub,.note,small{color:var(--dim)}.note{font-size:14px}small{font-size:12px;white-space:nowrap}
ul{margin:0;padding-left:20px}li{margin:8px 0;max-width:80ch}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:middle}
th{color:var(--dim);font-weight:600}.n{text-align:right;font-variant-numeric:tabular-nums}
.stack{display:flex;gap:2px;width:150px;height:12px}.stack i{border-radius:2px}
.legend{font-size:14px;margin:12px 0}.legend>span{margin-right:16px;white-space:nowrap}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px}
.grid-3{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:20px}
.grid-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:12px 36px}
figure{margin:0}figure.wide{max-width:760px;margin:20px 0}figcaption{font-weight:600;font-size:15px;margin-bottom:6px}
svg{width:100%;height:auto;display:block}svg text{font-size:11px;fill:var(--dim)}svg .strong{fill:var(--ink);font-size:13px;font-weight:600}
.grid{stroke:var(--line)}.axis{stroke:var(--dim)}.hit{fill:transparent}.hit:hover{fill:var(--ink);fill-opacity:.07}
.tiles{display:flex;flex-wrap:wrap;gap:16px 44px;margin:16px 0}.tiles div{display:flex;flex-direction:column}
.tiles span{color:var(--dim);font-size:14px}.tiles strong{font-size:28px;line-height:1.25}
.shares{display:grid;grid-template-columns:minmax(120px,auto) 1fr 44px;gap:6px 10px;font-size:14px;align-items:center}
.track{height:12px}.track i{display:block;height:100%;border-radius:0 3px 3px 0}
details{margin-top:10px;font-size:14px}summary{cursor:pointer;color:var(--dim)}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--card);padding:5px 9px;border-radius:5px;font-size:13px;display:none;max-width:280px;z-index:9}
"""
JS = """const t=document.getElementById('tip');addEventListener('pointermove',e=>{const n=e.target.closest('[data-tip]');
if(!n){t.style.display='none';return}t.textContent=n.dataset.tip;t.style.display='block';
t.style.left=Math.min(e.clientX+12,innerWidth-t.offsetWidth-8)+'px';t.style.top=(e.clientY>60?e.clientY-38:e.clientY+18)+'px'})"""


def build(games, all_games, code, char, vs=None, other=None):
    """games: this character only. all_games: every singles game, used for the reaction estimate."""
    findings = []
    name = char_name(char)
    react, e = reaction(all_games, findings)
    react += answer_section(all_games, e)
    habit = habit_section(games, name, findings)
    works = works_section(games, char, findings)
    when = when_section(games, findings)
    space = spacing(games, char, findings)
    execute = execution(games, char, findings)
    decide = decision_points(games, findings)
    opp = Counter(char_name(g["opp"]) for g in games)
    dates = sorted(g["date"] for g in games)
    who = ", ".join(f"{a} {n}" for a, n in opp.most_common(5))
    title = f"{code} report" if name.lower() in code.lower() else f"{code} {name} report"
    whose = "" if other is None else (
        f'<p class="note">In this report, “you” means {esc(other)}. It uses only the games in this replay folder, so '
        "it describes how they play against the opponents found there.</p>")
    pooled = "" if len(all_games) == len(games) else (
        f"<p class=note>This section uses all {len(all_games):,} of your singles games, whichever character you "
        "played, since it needs volume.</p>")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head><body><main>
<h1>{esc(title)}</h1><p class="sub">{len(games):,} singles games{' vs ' + esc(vs) if vs else ''}, {dates[0]} to
{dates[-1]}, {sum(g['minutes'] for g in games) / 60:.1f} hours of play. Most common opponents: {esc(who)}.</p>{whose}
<section><h2>What stands out</h2><ul>{"".join(f"<li>{f}</li>" for f in findings) or "<li>Nothing clear yet.</li>"}</ul></section>
<section><h2>Where your attacks work</h2>{works}</section>
<section><h2>Play style</h2>{style_section(games)}</section>
<section><h2>Decisions by spacing</h2>{habit}</section>
<section><h2>When you decide</h2>{when}</section>
<section><h2>Reaction window</h2>{pooled}{react}</section>
<section><h2>Move spacing</h2>{space}</section>
<section><h2>Execution</h2>{execute}</section>
<section><h2>Decision points</h2>{decide}</section>{months(games)}
<section><h2>How to read the numbers</h2><ul>
<li>Small grey ranges are 95% ranges. When two ranges overlap a lot, treat the values as the same.</li>
<li>Distances are in Melee's own units. Fox's D-tilt reaches about 21 in front of him.</li>
<li>The opponent's body is a simple upright shape, not the game's real hurtboxes, so “missed by” can be off by a
few units, more against tall or crouching characters.</li>
<li>Projectiles are not counted as hits or punishes.</li></ul>
<p class="note">Made with Bubble Theory SLP Analyzer {VERSION}.</p></section>
</main><div id="tip"></div><script>{JS}</script></body></html>"""
