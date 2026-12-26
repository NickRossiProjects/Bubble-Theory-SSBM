# Bubble Theory SLP Analyzer

Reads your saved Slippi replays and writes one report about how you play. It also gives the
[Bubble Theory](../README.md) overlay your spacing habits. It only reads replays, and everything stays on your computer.

## Get started

1. Download **Bubble Theory SLP Analyzer** from the
   [Releases page](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases), unzip it and open the program inside.
2. Choose your replay folder and the player, then press **Analyze**. The first run can take a few minutes with thousands
   of games. Later runs only read new ones.
3. The report opens in your browser. Restart the overlay to use the new results there.

## What the report tells you

| Section | What you learn |
|---|---|
| What stands out | the clearest findings, in a few sentences |
| Where your attacks work | the distances where attacking pays off, and your best moves there |
| Play style | how often you wall, run in, stay close, bait or punish a miss, and how each goes |
| Decisions by spacing | the distance where you start to commit, for each matchup too, and what you respond to |
| When you decide | how long you move around before you pick something |
| Reaction window | an estimate of your reaction time |
| Move spacing | how far your moves miss by |
| Execution | your L-cancels, wavedashes and other inputs |
| Decision points | what you usually do after common situations |

The report covers one character: the one you played most, unless you choose another. Spacing habits are saved for every
character with enough decisions. **A matchup gets its own numbers from 10 games.**

Left out: doubles, CPU games, offline games without a connect code, games under 20 seconds, and replays from before
Slippi 3.8.

## Someone else's play

Set **Player** to *Connect Code* and enter theirs to see how they play against you. It can only use games in your own replay folder. Their results
are kept apart from yours, and you can pick them in the overlay under its own **Player** setting.

Console and tournament recordings have no connect codes. For those, choose *Character and Color* and enter
something like `fox green`. It takes only players without a name tag; add one as `fox green [ABCD]`. Anyone else using the
same color without a tag is mixed in, so check that it is one person.

## More detail

<details>
<summary><b>Run from the source, and command-line options</b></summary>

With Python 3.12 installed, double-click `run.bat`. It finds your Slippi folder and connect code by itself.

    .\run.bat --since 2026-10-01
    .\run.bat --vs falco
    .\run.bat --character jigglypuff
    .\run.bat --code ABCD#123
    .\run.bat "D:\Tournament replays" --look "fox green"

| Option | Meaning | Default |
|---|---|---|
| folder | where the replays are, subfolders included | your Slippi folder |
| `--code` | connect code | the one in most recent games |
| `--look` | a character and costume color instead of a code | |
| `--character` | the character to report on | the one played most |
| `--vs` | only games against this character | all |
| `--since`, `--until` | date range, YYYY-MM-DD | all |
| `--out` | where to write the report | `report.html` here |
| `--no-open` | do not open the report when done | opens |

A run with `--vs` does not save anything for the overlay.

</details>

<details>
<summary><b>How each part works</b></summary>

**Reaction estimate**

A replay cannot show whether one response was a reaction or a guess. Across many games it can:
when opponents tech or roll left rather than right, your stick should differ too, but only after
you have seen it. The tool measures, frame by frame, how strongly your stick follows their
direction, allowing for both positions and how you were already moving. "Typical" is where that
reaches half its height, "quickest" is where the climb begins. Ranges come from resampling whole
games 400 times. `test_analyzer.py` checks this on simulated players with known reaction times.

**Spacing habits**

- **Commit line:** the distance where half of what you start in neutral is an attack, aerial or grab.
- **Matchups:** with 10 or more games against a character, the lines are also worked out for that matchup alone. Each
  distance leans on your usual habits as if they were 50 more decisions, which described unseen games better than either
  on its own.
- **Responses:** for each option an opponent starts, your play 16-32 frames later is compared with
  ordinary moments at the same distance. The first 9 frames, too early to be a reaction, are used to
  remove whatever was already different. Whole games are resampled 600 times, and only changes well
  beyond chance are named. "No clear response" can simply mean too few examples.

**Where your attacks work**

Every attack you start in neutral either hits, or misses or gets shielded and may then get you hit or grabbed. The two
limits are the distances where hits stop being 10 points more common than punishes, and where they stop being more common
at all. A distance is shown only if it turns up in at least 9 of 10 resamplings of your games. Moves are ranked by hits minus
punishes at that distance, with small samples pulled towards your average.

**Play style**

Each attack you start in neutral is one of five styles. If their attack's hitbox came out within 50 units and missed, yours is
a *whiff punish*, or a *bait and punish* if you had backed off more than 8 units first. Otherwise it is *running in* if you
move more than 10 units towards them from 5 frames before it starts to 10 after, *up close* if you were within 20 units, and
*walling* if you were farther away or backing off. These limits are choices (`events.py`), so trust the mix more than any
single attack.

**When you decide**

While you are free on the ground in neutral, each frame carries some chance that you stop moving
around and pick something: attack, jump, grab, shield or dodge. That chance is fitted as distance x what
the opponent is doing x whether the gap is closing, then given as the number of frames by which you
have picked half of the time. In games held back from the fit, distance explained most of it, and the
other two gave a small but consistent improvement.

</details>

<details>
<summary><b>Known limits</b></summary>

- The opponent's body is a simple upright shape, so "missed by" can be off by a few units.
- "Missed" counts only moves that came within 10 units. That line is a choice (`AIMED` in `events.py`).
- Projectiles are not counted, neither as hits nor as punishes.
- Fox and Falco get the shine chart. Characters whose specials lack hitbox data miss those moves.
- Reaction times include controller, display and online delay.

</details>

<details>
<summary><b>Where things are kept</b></summary>

Everything is in `.bubble-theory` in your user folder:

- `reports`: reports from the standalone program
- `ranges.json` and `players`: the results the overlay uses
- `analyzer\cache`: results for each replay, safe to delete

Hitboxes and move names come from Bubble Theory and libmelee; `build_data.py` rebuilds `data.json` from them.

</details>
