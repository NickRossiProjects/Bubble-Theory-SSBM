# Bubble Theory

A live overlay for Super Smash Bros. Melee on Slippi Dolphin. It shows:

- **where each character can hit** in the next few frames
- **your own spacing habits**, as a bubble around your character, and how you bring your attacks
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

Red is soonest and the edge is as far as they can get within **Frames Ahead**. Purple is grab range. With several
characters, each is drawn in its port colour.

Each spot is the best of one movement (dash, wavedash, jump, drop and so on) followed by one attack. A clear area means
none of those reach it, not that it is safe. Under **Moves Counted** you can leave out moves and movement options.

**Reach** chooses which part to show. *Show Overlap Only* is the area both characters could hit within the frames ahead, with
red where both get there soonest. *Show Exclusion Only* is the area one could hit and the other could not, in port colours.
Both use the ports ticked under Heatmap.

**Contrast** sets how the colours change with time. If the edge is hard to see on a stage, use *Border-High*: a bright line
with a black one around it.

## Player bubble

A bubble around you, sized by how you really play. It needs the
[Bubble Theory SLP Analyzer](slp-analyzer/README.md), which reads your replays. Run that once, then restart the overlay.

| Shows | Inner ring | Outer ring | Beyond |
|---|---|---|---|
| **Spacing Habits** | red: you mostly attack or grab | amber: mixed | you mostly move |
| **Reaction Time** | red: too close to react to | amber: only a quick reaction is in time | time to react |

- **Spacing Habits** has separate rings for each matchup you have at least 10 games of, and says which it is using.
  Otherwise they come from all your games. It also says what you usually do at that distance, and how you usually respond. It describes your habits
  in neutral, not what is right.
- **Play Style** has no ring. It labels each attack in neutral, and shows this game's mix with a white tick at the usual
  share. *Walling*: from range, holding ground or backing off. *Running In*: moving towards them. *Up Close*: already near.
  *Whiff Punish*: their attack missed first. *Bait and Punish*: the same, after backing off. It reads movement, not intent.
  Grabs, shines and projectiles are left out.
- **Reaction Time** follows what the opponent could do right now, so it changes while you stand still. Fox's laser is left
  out, because it does not stun. It uses the same reaction times for everyone: 15 frames for a quick one and 20 for a typical
  one. You can change both.

The number on each ring is its distance from you in game units. *Reaction Time* is not a circle, so there it is the
distance on the opponent's side. **Show Radius** turns the numbers off.

To show someone else, run the Analyzer with their connect code and pick them under **Player**. Set a port under
**Second Player** for two bubbles at once.

## DI lines

Shown while a character is in hitstun. Pause during hitlag to see every option:

- **White:** no DI
- **Yellow:** the stick as it is held now
- **Red:** crosses a blast zone
- **Gray area**, with **Show Full DI Range** on: everywhere they could be, over all DI. The faint curves are where they could
  be on the same frame. The part that is red crosses a blast zone. It stays, fainter, until the stun is over, to compare
  with where they went

The lines run through the middle of the green diamond (their collision box), at the height it had when they were first hit.
What KOs is worked out from the point the game uses, at their feet.

After hitlag there is one line, coloured by the stun left: yellow for 30 frames or more, pink around 15, violet as it
runs out. The small stick shows the DI they used. *DI 100%* bent the launch as far as possible, *DI 0%* did nothing.

**Leave True Combos on Screen:** keeps the path, moves and DI of a real combo where it happened on the stage, for 1 second or as
long as you set. *Until Next* keeps it until the next combo.

## Stun and combos

- **Frames of Stun Remaining:** how long until they can act. With the next setting on too, the number takes the
  colour of its answer: green for true, amber for depends on DI, grey for not true.
- **Can a Follow-Up Hit in Time?** Compares the nearest opponent's reach with where the victim is going.

  | It says | Meaning |
  |---|---|
  | true, 5f to spare | something connects on every DI, with 5 frames of leeway |
  | depends on DI | only some DI can be hit |
  | not true, 3f late | the fastest option is 3 frames too slow |
  | out of reach | nothing gets there, or not within 10 frames of the stun ending |
  | no gap | the same, on shield |

"True" means possible with perfect play. SDI, platforms and walls are not predicted. Only moves ticked under
**Moves Counted** are considered: untick **Neutral Special** to ignore Fox's laser.

## Hitbox data

Most hitboxes come from recorded data. The six normal attacks that were missing from it have been measured in the game
itself, and Fox's jab and aerials matched it exactly. Any other move without hitboxes, such as Kirby's Hammer in the air, is learned once the overlay has seen all of it, which can
take a few uses.

Started with `--check-hitboxes`, the overlay compares every move used with the game's own hitboxes, and writes the result to
`hitbox-check.txt` in `.bubble-theory` in your user folder. What it measured goes in `checked-moves.json` beside it.

<details>
<summary><b>What it does not model</b></summary>

- **Projectiles** in flight are followed for everyone. Before they are fired they are predicted for Fox, Falco, Mario,
  Dr. Mario, Luigi, Pikachu, Pichu, Ness (PK Fire) and Sheik. Homing, returning and exploding ones are not foreseen.
- **Movement:** landing on a platform from above, shield pushback, teetering and sloped edges are left out. Walk
  acceleration, wavedash speed and most ledge jump timings are approximate. Aerials are taken to be L-cancelled.
- **Missing or partial moves:** the angle of Fire Fox and Fire Bird before they launch (they are taken to go up), charged
  neutral specials, Kirby's Hammer in the air, Thunder's self-hit and Kirby's copied abilities.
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
