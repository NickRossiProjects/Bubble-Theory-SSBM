# Bubble Theory SLP Analyzer

Reads your saved Slippi replays and writes one report: decisions by spacing, reaction window,
move spacing, execution and habits after common situations. It only reads replays; it does not touch the game.

## Standalone program (Windows)

Download **Bubble Theory SLP Analyzer** from the
[Releases page](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases), unzip it and open the program inside.
Choose the replay folder and the player, then press **Analyze**. Reports are kept in `.bubble-theory\reports` in
your user folder.

## Run from the source (Windows, Python 3.12)

Unzip, then double-click `run.bat`. It finds your Slippi folder and connect code, reads every
singles game and opens `report.html`. The first run takes a few minutes with thousands of games;
later runs only read new ones.

From a terminal in this folder:

    .\run.bat --since 2026-10-01
    .\run.bat --vs falco
    .\run.bat --character jigglypuff
    .\run.bat "D:\Other replays" --code ABCD#123

    .\run.bat --code ABCD#123          (someone you have played)

    .\run.bat "D:\Tournament replays" --look "fox green"

`--look` picks a player by character and costume colour, for console or tournament recordings that have
no connect codes. It takes only players without a name tag; add one as `--look "fox green [ABCD]"`.
Anyone else using the same colour without a tag is mixed in, so check that it is one person.

A run for someone else writes its own `report-ABCD-123.html` and overlay profile, and leaves yours
alone. It can only use games from your own replay folder, so it describes how they play against you.

| Option | Meaning | Default |
|---|---|---|
| folder | where the replays are, subfolders included | your Slippi folder |
| `--code` | connect code | the one in most recent games |
| `--character` | your character | the one you played most |
| `--vs` | only games against this character | all |
| `--since`, `--until` | date range, YYYY-MM-DD | all |
| `--out` | where to write the report | `report.html` here |
| `--no-open` | do not open the report when done | opens |

Doubles, CPU games, offline games without a connect code, games under 20 seconds and replays from
before Slippi 3.8 are left out.

Each run without `--vs` also saves your reaction times and spacing habits to
`%USERPROFILE%\.bubble-theory\ranges.json`, which the Bubble Theory overlay reads when it starts.

## How the reaction estimate works

A replay cannot show whether one response was a reaction or a guess. Across many games it can:
when opponents tech or roll left rather than right, your stick should differ too, but only after
you have seen it. The tool measures, frame by frame, how strongly your stick follows their
direction, allowing for both positions and how you were already moving. "Typical" is where that
reaches half its height, "quickest" is where the climb begins. Ranges come from resampling whole
games 400 times. `test_analyzer.py` checks this on simulated players with known reaction times.

## How the spacing habits work

- **Commit line:** the distance where half of what you start in neutral is an attack, aerial or grab.
- **Responses:** for each option an opponent starts, your play 16-32 frames later is compared with
  ordinary moments at the same distance. The first 9 frames, too early to be a reaction, are used to
  remove whatever was already different. Whole games are resampled 600 times, and only changes well
  beyond chance are named. "No clear response" can simply mean too few examples.

## How "where your attacks work" works

Every attack you start in neutral either hits, or misses or gets shielded and may then get you hit or grabbed. The two
limits are the distances where hits stop being 10 points more common than punishes, and where they stop being more common
at all. A distance is shown only if it turns up in at least 9 of 10 resamplings of your games. Moves are ranked by hits minus
punishes at that distance, with small samples pulled towards your average.

"Reaction or read?" counts how soon you attack, grab, shield, jump or dodge after their attack begins. Only attacks
whose hitbox comes within 10 units of where you were standing are counted; if they are hit out of it, the rest of the move is
assumed to come out where they were. Sooner than your quickest reaction, it cannot have
been a reaction. Later, it may have been one, or a plan you were going to carry out anyway.

## How "play style" works

Each attack you start in neutral is one of five styles. If their attack's hitbox came out within 50 units and missed, yours is
a *whiff punish*, or a *bait and punish* if you had backed off more than 8 units first. Otherwise it is *running in* if you
move more than 10 units towards them from 5 frames before it starts to 10 after, *up close* if you were within 20 units, and
*walling* if you were farther away or backing off. These limits are choices (`events.py`), so trust the mix more than any
single attack.

## How "when you decide" works

While you are free on the ground in neutral, each frame carries some chance that you stop moving
around and pick something: attack, jump, grab, shield or dodge. That chance is fitted as distance x what
the opponent is doing x whether the gap is closing, then given as the number of frames by which you
have picked half of the time. In games held back from the fit, distance explained most of it, and the
other two gave a small but consistent improvement.

## Known limits

- The opponent's body is a simple upright shape, so "missed by" can be off by a few units.
- "Missed" counts only moves that came within 10 units. That line is a choice (`AIMED` in `events.py`).
- Projectiles are not counted, neither as hits nor as punishes.
- Fox and Falco get the shine chart. Characters whose specials lack hitbox data miss those moves.
- Reaction times include controller, display and online delay.

Hitboxes and move names come from [Bubble Theory](https://github.com/NickRossiProjects/Bubble-Theory-SSBM)
(branch v33) and libmelee; `build_data.py` rebuilds `data.json` from them.
Results are cached in `%USERPROFILE%\.bubble-theory\analyzer\cache`, which is safe to delete. Your saved
profiles are `ranges.json` and the `players` folder in `.bubble-theory`.
