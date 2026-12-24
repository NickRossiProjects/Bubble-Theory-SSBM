# Bubble Theory

A live overlay for Super Smash Bros. Melee on Slippi Dolphin. It shows:

- **where each character can hit** in the next few frames
- **your own spacing habits**, as a bubble around your character, and whether you reacted or guessed
- **DI, stun and combos**: where a hit sends someone, how long they are stuck, and whether a follow-up is true

It works in replays, versus, training and event mode, including both Training Mode builds. **It draws nothing online.**

## Get started

You need Windows and Melee NTSC 1.02.

1. Download **Bubble Theory** from the [Releases page](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases) and unzip it.
2. Keep the folder together and open the program inside. If Windows warns you, choose **More info**, then **Run anyway**:
   the program is not signed.
3. Start a match or a replay in Slippi Dolphin, windowed or borderless. The overlay opens by itself.

Everything is set in the window that opens with it. Closing that window quits the overlay. If you close
the game or Dolphin instead, the overlay waits for the next one and keeps your settings.

The overlay finds the game picture inside Dolphin's window by itself, whatever its size or shape, and follows it. If it
is ever off, adjust it under **Picture > Window and Scaling**; **Reset Alignment** goes back to automatic. If it runs ahead
of the game, raise **Delay**; if it trails, lower it.

## Reach heatmap

Red is soonest and the edge is as far as they can get within **Frames ahead**. Purple is grab range. With several
characters, each is drawn in its port colour.

Each spot is the best of one movement (dash, wavedash, jump, drop and so on) followed by one attack. A clear area means
none of those reach it, not that it is safe. Under **Moves Counted** you can leave out moves and movement options.

**Reach** chooses which part to show. *Show Overlap Only* is the area both characters could hit within the frames ahead, with
red where both get there soonest. *Show Exclusion Only* is the area one could hit and the other could not, in port colours.
Both use the ports ticked under Heatmap.

## Player bubble

A bubble around you, sized by how you really play. It needs the
[Bubble Theory SLP Analyzer](slp-analyzer/README.md), which reads your replays. Run that once, then restart the overlay.

| Shows | Inner ring | Outer ring | Beyond |
|---|---|---|---|
| **Spacing Habits** | red: you mostly attack or grab | amber: mixed | you mostly move |
| **Reaction Time** | red: too close to react to | amber: only your quickest reaction is in time | time to react |

- **Spacing Habits** also says what you usually do at that distance, and how you usually respond. It describes your habits
  in neutral, not what is right.
- **Reaction or Read?** has no ring. After an opponent's attack threatens you, it shows how many frames you took to attack,
  grab, shield, jump or dodge, and whether the attack would have hit where you stood. A threat is a hitbox that comes within
  10 units, so the label waits until the hitbox is out. Sooner than your quickest reaction, it was a read or already decided. Later, it could be a
  reaction. It says nothing if you were already attacking, got hit first or only moved about. Projectiles are left out.
- **Play Style** has no ring. It labels each attack in neutral, and shows this game's mix with a white tick at the usual
  share. *Walling*: from range, holding ground or backing off. *Running in*: moving towards them. *Up close*: already near.
  *Whiff punish*: their attack missed first. *Bait and punish*: the same, after backing off. It reads movement, not intent.
  Grabs, shines and projectiles are left out.
- **Reaction Time** follows what the opponent could do right now, so it changes while you stand still. Fox's laser is left
  out, because it does not stun. **Try Other Reaction Times** replaces your measured ones until you untick it.

To show someone else, run the Analyzer with their connect code and pick them under **Player**. Set a port under
**Second Player** for two bubbles at once.

## DI lines

Shown while a character is in hitstun. Pause during hitlag to see every option:

- **White:** no DI
- **Cyan:** the strongest DI either way
- **Yellow:** the stick as it is held now
- **Red:** crosses a blast zone

After hitlag there is one line, coloured by the stun left: yellow for 30 frames or more, pink around 15, violet as it
runs out. The small stick shows the DI they used. *DI 100%* bent the launch as far as possible, *DI 0%* did nothing.

## Stun and combos

- **Frames of stun left:** how long until they can act. With the next setting on too, the number takes the
  colour of its answer: green for true, amber for depends on DI, grey for not true.
- **Can a follow-up hit in time?** Compares the nearest opponent's reach with where the victim is going.

  | It says | Meaning |
  |---|---|
  | true, 5f to spare | something connects on every DI, with 5 frames of leeway |
  | depends on DI | only some DI can be hit |
  | not true, 3f late | the fastest option is 3 frames too slow |
  | out of reach | nothing gets there, or not within 10 frames of the stun ending |
  | no gap | the same, on shield |

- **Leave true combos on screen:** keeps the path, moves and DI of a real combo where it happened on the stage, for 1 second or as
  long as you set. *Until Next* keeps it until the next combo.

"True" means possible with perfect play. SDI, platforms and walls are not predicted. Only moves ticked under
**Moves Counted** are considered: untick **Neutral special** to ignore Fox's laser.

## Hitbox data

Most hitboxes come from recorded data. A few are missing or estimated, and the overlay learns those from the game the
first time it sees the whole move. **Hitbox Data** in the settings lists what is left: use each move once in training
mode, without cancelling it. Jigglypuff's, Luigi's and Roy's dash attacks and Roy's down air are estimates until then.

**Check moves against the game** compares every move used with the game's own hitboxes, and writes the result to
`.bubble-theory\hitbox-check.txt` in your user folder.

<details>
<summary><b>What it does not model</b></summary>

- **Projectiles** in flight are followed for everyone. Before they are fired they are predicted for Fox, Falco, Mario,
  Dr. Mario, Luigi, Pikachu, Pichu, Ness (PK Fire) and Sheik. Homing, returning and exploding ones are not foreseen.
- **Movement:** landing on a platform from above, shield pushback, teetering and sloped edges are left out. Walk
  acceleration, wavedash speed and most ledge jump timings are approximate. Aerials are taken to be L-cancelled.
- **Missing or partial moves:** Bowser's and Donkey Kong's dash attacks (until learned, see below), Falco's grounded up-B
  charge, most Fire Fox and Fire Bird angles, charged neutral specials, Thunder's self-hit and Kirby's copied abilities.
- Hitboxes are drawn flat, without depth.

</details>

<details>
<summary><b>Run from the source, and command-line options</b></summary>

With Python 3.12 installed, run `run.bat`. The first run installs what it needs into `.bubble-theory` in your user folder.

    .\run.bat --help                      every option
    .\run.bat --window 12 --ports 1       starting values for the settings
    .\run.bat --check                     print what it reads from the game

`python live.py --replay game.slp` draws the heatmap in its own window instead. It uses approximate movement values and
leaves out projectiles in flight and edge cancels.

Tests: `pip install pytest`, then `pytest`. GitHub [builds the standalone programs](.github/workflows/standalone.yml)
from this repository.

</details>

See the [changelog](CHANGELOG.md) for what is new in each version.
