# Bubble Theory

A live overlay for Super Smash Bros. Melee on Slippi Dolphin. It draws on top of the game to show:

- **Reach:** everywhere each character could hit in the next few frames
- **DI, stun and combos:** where a hit can send someone, how long they are stuck, and whether a follow-up is true
- **Your habits:** the distances where you usually commit, as a bubble around your character

It works in replays, local versus, training and event mode. **It draws nothing online.**

**[Download](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases)** · [Get started](#get-started) ·
[Reach heatmap](#reach-heatmap) · [DI, stun and combos](#di-stun-and-combos) · [Player bubble](#player-bubble) ·
[Fixing problems](#fixing-problems) · [Changelog](CHANGELOG.md)

## Get started

You need Windows and Melee NTSC 1.02.

1. Download **Bubble Theory** from the [Releases page](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases)
   and unzip it. Keep the folder together.
2. Open the program inside. It is not signed, so Windows may warn you: choose **More info**, then **Run anyway**.
3. Start a replay or a match in Slippi Dolphin. The overlay opens by itself.

**Does NOT work with Exclusive Fullscreen, must use Borderless or Windowed Fullscreen.** A normal window works too.

You change everything in the settings window. It stays open, where you put it, from one replay to the next. Closing it
quits the overlay.

**Presets** keep your settings. Set things up as you like, press **Save** at the top and give it a name. Choose it under
**Preset** to go back to it; the one you chose last is used again next time. **Default** is always the original settings.

Click a heading in the settings to open or close that part. **Heatmap** and **Overlay Opacities** start open.

**Display** at the top chooses between the reach heatmap, the player bubble, or both.

## Reach heatmap

The colored area is everywhere a character could hit within **Frames Ahead** (7 to begin with).

- **One character:** red is soonest, yellow is latest.
- **Several characters:** each has its port color, stronger where it is sooner.
- **Teams:** each has a color of their team instead. Red team is red and orange, blue team is blue and blue-purple, and
  green team is green and yellow-green. Set **Colors** to *Port Colors* to keep the port colors.
- **Purple:** grabs.

Each spot is one movement (such as a dash, wavedash or jump) followed by one attack. A clear spot means none of those
reach it, not that it is safe.

| Setting | What it does |
|---|---|
| **Ports** | whose reach to show |
| **Reach** | *Show All, Gray Overlap*: gray where both characters can hit. *Show Overlap Only*: where both characters can hit. *Show Exclusion Only*: where one can and the other cannot |
| **Colors** | *Team Colors*: in a teams match, everyone gets a color of their team. *Port Colors*: always by port |
| **Contrast** | how strongly early and late frames differ. *Reaction Time* sorts them into too soon to react to, only in time with a quick reaction, and time to react; set **Frames Ahead** above 20 to see all three. *Border-High* adds an edge that stands out on any stage |
| **Outline/Fill** | show the edge, the inside, or both |
| **Moves Counted** | leave out attacks or ways of moving, for example to see up smash alone, or only grabs |

## DI, stun and combos

All of these start switched off.

### DI lines

**Show DI Lines in Hitstun** draws where a hit is sending someone. Pause during hitlag to see where their DI would take them:

| Color | Meaning |
|---|---|
| Yellow | the DI they are holding now |
| White | no DI |
| Red | this path is a KO |

**Show Trajectory for No DI** keeps the white line on screen, to compare with where they really went. It works for
true combos too. Without it, you only see white when they are holding no DI.

Once hitlag ends, their DI is decided and one colored line is left. It goes from yellow to pink to violet as their stun runs out. The
small stick shows the DI they used: *DI 100%* bent the launch as far as possible, *DI 0%* did nothing.

### Full DI range

**Show Full DI Range** fills in everywhere DI could take them, with or without the DI lines.

- **Gray:** they survive.
- **Red:** they are KO'd.
- **Faint curves:** where they could be on the same frame, every 5 frames (set by **Mark Every**).

It stays, fainter, until their stun is over, so you can compare where they went with where they could have gone.

- **Throws** have no hitlag, so their range appears as the throw lets go, already in the fainter gray.
- **Hits that leave them standing**, such as shine at low knockback, show a flat strip along the ground. DI cannot
  bend a slide. Holding the stick only shifts it a little to either side.

SDI counts once it has happened, but SDI still to come is not predicted. Neither are platforms, walls and ceilings.

### Stun and follow-ups

**Frames of Stun Remaining** counts down until they can act. **Can a Follow-Up Hit in Time?** compares that with the
nearest opponent's reach:

| It says | Meaning |
|---|---|
| true, 5f to spare | something hits whatever their DI, with 5 frames to spare |
| depends on DI | only some DI can be hit |
| not true, 3f late | the fastest option is 3 frames too slow |
| out of reach | nothing gets there in time |
| no gap | the same as true, on shield |

**List Moves That True Combo** names, at the right of the screen, each move that hits before the stun ends whatever their
DI, with the frames it has to spare. *None* means that no single move does, within 30 frames.

| Marked | Meaning |
|---|---|
| KO | ends past a blast zone whatever their DI |
| may KO | only with some DI, with the strong part of the move, or if they do not cancel the meteor |
| *nothing* | does not KO, or it is not known: grabs and projectiles are never marked |

**List Only KO Moves** leaves out everything that is not marked.

**List KO Moves in Neutral** shows, while nobody is in hitstun, the moves of each player that would KO the
nearest opponent if they hit them where they are now, in reach or not. It is hidden while there are none.

**List Ports** chooses whose moves both lists show. They do not need the heatmap to be on.

It reads how strong each move is from the running game, and counts stale moves and the
charge a move has right now: uncharged until it is held, and for Donkey Kong's punch whatever he has saved up. SDI, platforms, walls and
techs are not predicted.

"True" assumes perfect play. Only moves ticked under **Moves Counted** are considered, so untick **Neutral Special** to
ignore Fox's laser.

### True combos

**Leave True Combos on Screen** keeps a combo where it happened, with each move's name, the path and the DI. It stays
for 1 second, or as long as you set under **Keep For**.

**Keep the Full DI Range Too** adds everywhere DI could have taken them, for each move. It works without the DI lines.

## Player bubble

A bubble around your character. Choose what it is based on under **Shows**.

*Reaction Time* works right away. *Spacing Habits*, *Where Attacks Pay Off* and *Play Style* come from your own replays,
which have to be [analyzed](#analyze-your-replays) once.

The number on each ring is its distance from you, in game units.

### Spacing Habits

- **Inside the red ring:** you mostly attack or grab.
- **Inside the amber ring:** a mix.
- **Outside both:** you mostly move.

The text in the corner says what you usually do at that distance, and how you usually respond to what the opponent starts.

**Matchups:** with 10 or more games against a character, you get separate rings for them. Otherwise the rings come from
all your games. The text says which you are seeing.

These are your habits in neutral. They do not show your character's reach, or what you should do.

### Where Attacks Pay Off

How your own attacks in neutral have gone, by how far away the opponent was when you started them:

- **Green:** they hit clearly more often than you were punished for them. The stronger the colour, the bigger the gap.
- **Amber:** about even.
- **Red:** you were punished clearly more often than you hit.
- **Nothing:** too few attacks from there to tell.

Each distance is judged by itself. The zone the opponent is in has an outline. With 10 or more games against a character
the colours are from that matchup. It shows how your attacks went, not what the
right play is.

### Play Style

Names each attack in neutral, and compares this game with your usual mix (the white tick):

| Style | The attack came |
|---|---|
| Walling | from range, while holding ground or backing off |
| Running In | while moving towards them |
| Up Close | when already near |
| Whiff Punish | after their attack missed |
| Bait and Punish | after you backed off and their attack missed |

It reads movement, not intent. Grabs, shines and projectiles are left out.

### Reaction Time

- **Inside the red ring:** the opponent can hit you before you could react.
- **Inside the amber ring:** only a quick reaction is in time.
- **Outside both:** you have time to react.

It follows what the opponent could do right now, so it changes while you stand still, and its number is the distance on
their side. It uses 15 frames for a quick reaction and 20 for a typical one. Both can be changed.

### Analyze your replays

1. Press **Analyze Replays**, in the window that waits for Dolphin or under **Player Bubble** in the settings.
2. Check the replay folder and the player, then press **Analyze**.

The bubble uses the results as soon as it is done. The first time can take a few minutes with thousands of games; later
runs only read new ones. It pauses while a game is playing, to keep the game and the overlay smooth. Tick **Keep Going
While a Game Is Playing** if you would rather not wait.

It only reads replays, and everything stays on your computer.

### Someone else's bubble

In **Analyze Replays**, set **Player** to *Connect Code* and enter theirs. It can only use games in your own replay
folder. Their results are kept apart from yours: pick them under **Player** in the settings.

Console and tournament recordings have no connect codes. For those, choose *Character and Color* and enter something
like `fox green`. It takes only players without a name tag; add one as `fox green [ABCD]`. Anyone else using the same
color without a tag is mixed in, so check that it is one person.

Set a port under **Second Player** to see two
bubbles at once.

## Fixing problems

| Problem | Try |
|---|---|
| The overlay does not line up with the game, even when paused | restart Bubble Theory. It finds the game picture by itself. The `--window-y`, `--scale` and similar [options](#more-detail) can correct it by hand |
| It runs ahead of moving characters | start it with `--delay 2` (usually 1), see [options](#more-detail) |
| It trails behind moving characters | start it with `--delay 0` |
| The heatmap is choppy | lower **Frames Ahead**, or untick a port |
| The edge is hard to see | set **Contrast** to *Border-High*, or raise the heatmap under **Overlay Opacities** |
| Something covers too much of the game | lower it under **Overlay Opacities**. The heatmap, DI lines, full DI range and player bubble each have their own. They start at 70% (heatmap and bubble) and 90% (DI lines and range) |
| No separate rings for a matchup | press **Analyze Replays** again. It takes 10 games against that character |
| Nothing is drawn | check that you are not online, and that Dolphin is not in exclusive fullscreen |

## More detail

<details>
<summary><b>How exact is it?</b></summary>

- **Projectiles** in flight are followed for everyone. Before they are fired, they are predicted for Fox, Falco, Mario,
  Dr. Mario, Luigi, Pikachu, Pichu, Ness (PK Fire) and Sheik. Homing, returning and exploding ones are not foreseen.
- **Movement:** landing on a platform from above, shield pushback, teetering and sloped edges are left out. Walk
  acceleration, wavedash speed and most ledge jump timings are approximate. Aerials still to land are taken to
  be L-cancelled.
- **Endlag** of the move you are in counts, hitlag, landing lag and auto-cancels included. A few special moves have no
  recorded length, and count as over at once. A jab can sometimes follow another a frame sooner than it says.
- **Missing or partial moves:** the angle of Fire Fox and Fire Bird before they launch (they are taken to go up), charged
  neutral specials, Kirby's Hammer in the air, Thunder's self-hit and Kirby's copied abilities.
- **Hitboxes** come from recorded data, and are drawn flat, without depth. A move without any is learned once the overlay
  has seen all of it, which can take a few uses.
- **DI lines** run through the middle of the body. The green diamond is the collision box the game uses for landing. What
  KOs is worked out from the point the game itself uses, at their feet.

</details>

<details>
<summary><b>How replays are read</b></summary>

**Spacing habits**

- **Commit line:** the distance where half of what you start in neutral is an attack, aerial or grab.
- **Matchups:** with 10 or more games against a character, the lines are also worked out for that matchup alone. Each
  distance leans on your usual habits as if they were 50 more decisions, which described unseen games better than either
  on its own.
- **Responses:** for each option an opponent starts, your play 16-32 frames later is compared with
  ordinary moments at the same distance. The first 9 frames, too early to be a reaction, are used to
  remove whatever was already different. Whole games are resampled 600 times, and only changes well
  beyond chance are named. "No clear response" can simply mean too few examples.

**Where attacks pay off**

Every attack you start in neutral either hits, or misses or gets shielded and may then get you hit or grabbed. Each step
of 5 units is judged by its own attacks, with the steps beside it counting for half. It gets a color only if resampling
your games 300 times leaves little doubt which side is ahead, and no color at all with too few attacks.

**Play style**

Each attack you start in neutral is one of five styles. If their attack's hitbox came out within 50 units and missed, yours is
a *whiff punish*, or a *bait and punish* if you had backed off more than 8 units first. Otherwise it is *running in* if you
move more than 10 units towards them from 5 frames before it starts to 10 after, *up close* if you were within 20 units, and
*walling* if you were farther away or backing off. These limits are choices (`events.py`), so trust the mix more than any
single attack.

**Left out:** doubles, CPU games, offline games without a connect code, games under 20 seconds, and replays from before
Slippi 3.8. Projectiles count neither as hits nor as punishes, and specials without hitbox data are missed.

**Files:** everything is in `.bubble-theory` in your user folder. `ranges.json` and `players` hold the results.
`analyzer\cache` holds what was read from each replay, and is safe to delete. `build_data.py` rebuilds `data.json`, the
hitboxes and move names, from Bubble Theory and libmelee.

</details>


<details>
<summary><b>Run from the source, and command-line options</b></summary>

With Python 3.12 installed, run `run.bat`. The first run installs what it needs into `.bubble-theory` in your user folder.

    .\run.bat --help                      every option
    .\run.bat --window 12 --ports 1       starting values for the settings
    .\run.bat --delay 2 --outline-width 2 timing, and a thicker edge
    .\run.bat --check                     print what it reads from the game
    .\run.bat --check-hitboxes            compare each move used with the game's own hitboxes

The Windows program takes the same options: `"Bubble Theory.exe" --delay 2`, also at the end of a shortcut's **Target**.

`--check-hitboxes` writes `hitbox-check.txt` and `checked-moves.json` in `.bubble-theory` in your user folder.

Replays can be analyzed without the overlay too, with `python analyze.py`: `--code` or `--look` choose the player, `--since`
and `--until` the dates, and a folder can be given first.

`python live.py --replay game.slp` draws the heatmap in its own window instead. It uses approximate movement values and
leaves out projectiles in flight and edge cancels.

Tests: `pip install pytest`, then `pytest`. GitHub [builds the standalone program](.github/workflows/standalone.yml)
from this repository.

</details>

## License

Copyright (C) 2026 NickRossiProjects

Bubble Theory is under the [MIT License](LICENSE). You may use, change and share it, as long as you keep the copyright and
license notice. It comes without any warranty.

The hitbox data in `data.json` is derived from [libmelee](https://github.com/vladfi1/libmelee) and stays under its license, the
[GNU Lesser General Public License, version 3](packaging/LGPL-3.0.txt). The Windows download lists the licenses of everything
else it includes.
