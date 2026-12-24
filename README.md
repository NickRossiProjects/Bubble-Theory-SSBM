# Bubble Theory

Shows where characters could land a hitbox within the next N frames, drawn over the game.
Characters: the whole playable cast.
It can also draw a bubble around a player, sized by how they actually play. That data comes from your
own replays, read by the [Bubble Theory SLP Analyzer](slp-analyzer/README.md) in this repository.

Offline only: draws in versus, training, event and replay modes; blank otherwise, including Slippi online.
Also accepts Training Mode and Training Mode Community Edition, whose events count as event mode.

## Standalone program (Windows, Melee NTSC 1.02)

Download **Bubble Theory** from the [Releases page](https://github.com/NickRossiProjects/Bubble-Theory-SSBM/releases),
unzip it, keep its folder together and open the program inside. It needs no Python, and waits until Slippi Dolphin is
running a game. The programs are not signed, so Windows may warn the first time: **More info**, then **Run anyway**.
They are built from this repository by [GitHub](.github/workflows/standalone.yml).

## Run from the source (Windows, Python 3.12, Melee NTSC 1.02)

Run Slippi Dolphin windowed or borderless, start a game, then in this folder:

    .\run.bat --check      # readings should follow the characters
    .\run.bat              # overlay (Ctrl+C here to quit)

The first run installs the dependencies into `%USERPROFILE%\.bubble-theory`. Later runs, including
from a newer copy of this folder, reuse them. If Windows then asks "Terminate batch job?",
the overlay has already closed, so either answer is fine.

## Options

A settings window opens with the overlay, where you can change these while it runs (not `--rect` or
`--camera-aspect`). It shows only the groups that matter for the chosen **Display**. The options below set the starting values. `--no-panel` hides the window, and
closing it quits the overlay.

| Option | Meaning | Default |
|---|---|---|
| `--window 30` | frames to look ahead, 1-60 | 7 |
| `--ports 1 2` | whose heatmap to draw (the bubble has its own port setting) | all |
| `--contrast normal\|high\|bands` | how strongly early and late frames differ | normal |
| `--disable dash shield` | turn options off (list below), or `all` | all on |
| `--cell 0.2` | heatmap pixel size, down to 0.15 (coarsened above 8 frames ahead to keep up) | 0.15 |
| `--cover screen` | size the overlay to the whole monitor instead of Dolphin's window | game |
| `--window-width 110` `--window-height 95` | resize the overlay window, percent | 100, 90.6 |
| `--window-x 10` `--window-y -20` | move the overlay window, pixels | 0 |
| `--outline-cell 0.3` | pixel size of the edges, down to 0.1; finer than `--cell` smooths them (up to 10 frames ahead) | 0.1 |
| `--di-lines` | predicted path of characters in hitstun, also while paused | off |
| `--di-ports 2` | whose DI lines to draw, separately from the heatmap and bubbles | all |
| `--di-step 10` | mark and number DI lines every this many frames, 0 for none | 5 |
| `--disable-moves aerials upb` | leave out whole categories or single moves (also in the **Moves** section of the settings window) | none |
| `--attacks grabs` | which ranges to draw (`both`, `hitboxes`, `grabs`) | both |
| `--no-grab-colour` | colour grabs like other attacks | grabs are purple |
| `--show outline` | only the edge of the threat range (`fill`, `outline`, `both`) | both |
| `--outline-width 5` | edge thickness | 1 |
| `--scale 1.05` `--stretch 0.98` | resize the drawing to match the game | 1 |
| `--shift-x 1` `--shift-y -2` | move it right / down, in percent | 0 |
| `--show-frame` | green box where the overlay thinks the game picture is | off |
| `--alpha 80` | opacity | 110 |
| `--delay 2` | raise if the heatmap runs ahead of the picture, lower if behind | 1 |
| `--picture-aspect 1.778` | set the picture shape by hand | detected |
| `--rect x,y,w,h` | set the game area by hand | auto |

`--disable` names: dash wavedash shorthop fullhop doublejump fastfall platformdrop ledge specials landinglag shield shieldstun float

**DI Lines** (tick the box or use `--di-lines`) show where a character in hitstun will travel.
Paused during hitlag: white is no DI, the two cyan lines are the strongest DI either way, and
yellow is the stick as it was held on that frame. After hitlag, DI is already decided and there is
one line, coloured by the stun left: yellow for 30 frames or more, pink around 15, violet as it runs
out. A small stick beside the spot where they were hit shows how the victim held it, with how much of the
largest possible turn that gave: *DI 100%* is square to the launch, *DI 0%* is a stick held along it. The game
only looks at the last frame of hitlag, so the reading settles then. Throws, and hits that keep the victim on
the ground, have none. The dot marks the end of hitstun. SDI, platforms, walls, ceilings and techs are
not predicted. Numbered marks on each line show where the character will be after that many
frames of flight (the hitlag freeze is not counted). A line turns red when it crosses a blast zone before hitstun ends. With DI lines on, a character in hitstun also gets a white dot at the position the
game moves (where the lines start) and a green diamond for the collision box (ECB).

Purple marks where a grab can reach (including Falcon Dive); it is drawn over strikes.

With one character, early frames are red. With several, each takes its port colour.

`live.py` draws the same thing in its own window, e.g. `python live.py --replay game.slp --contrast bands`.

## Player Bubble

A bubble around **you**, sized by how you actually play. Double-click `bubble.bat`, run
`.\run.bat --display bubble`, or pick **Display > Player Bubble** in the settings.

**Spacing Habits** (default). The rings sit where your own decisions change. Look at which ring the
opponent's chest is in:

- **Red:** inside your commit line. More than half of what you start in neutral is an attack,
  aerial or grab.
- **Amber:** mixed, between a half and a third.
- **Outside:** you mostly move.

The top left corner adds, live:

- what you usually start at the current distance, e.g. `31 units, usually: dash in 27%, attack 18%`
- how you usually respond when the opponent starts something, for 1.5 seconds, e.g.
  `FALCO shields: you usually attack more`. "No clear response" means your play did not measurably
  change after that option; "too few examples" means there were under 60 to go on.

**When I Decide** (`--bubble decide`). When you usually stop moving around and pick something: attack,
jump, grab, shield or dodge. Red: you usually pick within 8 frames. Amber: within 15. Outside: you
usually keep moving longer. The rings follow the moment: they grow and shrink with what the opponent is
doing and whether the gap is closing, by amounts measured from your games. The text gives the typical
wait and what you usually pick here. While you are already attacking, airborne or shielding there is
nothing to decide, so the rings stay but nothing lights up. A patient player may have no red ring.

**Reaction Time** (`--bubble time`). How close the opponent can be before you cannot react, from
your reaction times and what they can do from their current state. Red: they can land something
before even your quickest reactions. Amber: only your quickest would be in time.

Both read `ranges.json`, which the Bubble Theory SLP Analyzer writes to `%USERPROFILE%\.bubble-theory` each time it runs
without `--vs`; a copy in this folder is the fallback. The habits bubble
keeps the same size whatever the opponent does; the reaction time one changes with them. A character
without enough games borrows the habits of the one you have most data for, and says so.

| Option | Meaning | Default |
|---|---|---|
| `--display bubble` | `heatmap`, `bubble` or `both` | heatmap |
| `--bubble decide` | `habits`, `decide` or `time` | habits |
| `--me 2` | the port the bubble goes on | 1 |
| `--player ABCD#123` | whose data shapes it: `me` or a connect code | me |
| `--second 2` | port for a second bubble, 0 for none | 0 |
| `--player2 ABCD#123` | whose data shapes the second bubble | the other measured player |
| `--react 20` `--react-first 15` | your typical and quickest reaction, for `time` | measured |

**Two at once.** Set **Port** and **Player** under **Second Player**. Each bubble then takes its
port's colour: a solid ring for the inner range, a dashed one for the outer. The part the other player
is standing in is brighter, and the text lines start with the port. The two reaction frame settings
apply to the first bubble; the second uses its player's measured times.

**Other players.** Run the Bubble Theory SLP Analyzer with their connect code (`.\run.bat --code ABCD#123`) and restart the
overlay. Then set **Port** and **Player** under **First Player** to put the bubble on them. Their data comes only from
games in your replay folder. If only their typical reaction could be measured, the quickest is taken
as 5 frames less.

Habits describe neutral, on the ground, averaged over every opponent. They say what you tend to do,
not what is right. In doubles the bubble follows whoever is closest, teammates included.

## Stun and Combos

Two options in **Stun and Combos** in the settings, or `--stun` and `--combo`:

- **Frames of stun left** puts a number over anyone in hitstun or shieldstun: the frames until they can
  act, hitlag included. A hit on or before that frame is a true follow-up.
- **Can a follow-up hit in time?** compares the nearest opponent's reach with where the stunned
  character will be on each frame.
  - *true, 5f to spare*: some move connects in time on every DI line, with that many frames of leeway
    on the hardest one.
  - *depends on DI*: only some of the lines can be hit.
  - *not true, 3f late* or *out of reach*: nothing connects before they can act. It may still work if
    they react badly.
  - Only a new hit counts: the rest of a hitbox that already connected does not, but each kick of a
    drill does. Anything more than 10 frames after the stun is *out of reach*.
  - Only moves ticked in **Moves Counted** are considered. Untick Neutral special to leave out Fox's laser, which does
    not stun, both in flight and not yet fired. The tick covers every character's.
  - On shield: *no gap*, or how late the next hit is.

DI is still open during hitlag, so the check covers no DI and full DI both ways. After hitlag it is
settled and the answer firms up. It is an estimate: it assumes a perfect follow-up, treats the body as a
simple upright shape, does not predict SDI or platforms, and takes grounded characters to stay put.
Landing ends the check, since they can tech. The **Moves Counted** settings apply, so you can ask about
aerials only, or leave out a move you would not use.

**Leave true combos on screen** (`--trail`) records combos that really happened and leaves them on the stage,
following the camera. Each hit has its number and name; tick **Show Successful Hitboxes** (`--trail-hitboxes`) to add the hitboxes
that were out when it landed, in the attacker's port colour. The coloured line is where the victim really went, SDI and DI included, going from yellow to violet as
the stun runs out (a line that stops while still yellow was hit with time to spare); tick **Show trajectory for No DI**
(`--trail-no-di`) to add a faint line for where that hit would have sent them with neither. **Hide the heatmap
while a combo is shown** (`--trail-alone`) clears the reach heatmap until the combo goes away; with **Keep for**
on *Until Next* that is until the next match, so set a few seconds to get it back sooner. Hits count while the victim is still in hitstun or held in
a grab, and it takes two different moves. The last combo stays until the next one, or for a set number of
seconds (`--trail-keep`).

## How to read it

Each path is one movement (walk, dash, wavedash, jump, double jump, fast fall, drop, ledge option)
followed by one attack. A clear area means none of the modelled paths reach it, not "safe".

## Projectiles, Rest and the ledge

- Any of your projectiles in the air (lasers, needles, turnips, arrows, fireballs and so on) is read
  from the game with its real hitboxes and swept forward. "Projectiles in flight" under
  Moves > Other attacks hides them.
- New shots appear once the frames ahead cover the
  wind-up: Fox 10 in the air and 12 on the ground, Falco 13 and 23, plus the jump for a short hop.
  Turning off "Neutral special" hides unfired shots.
- Jigglypuff's Rest only threatens on its first frame; the sleep shows nothing.
- From the ledge: catch delay, get-up, roll and ledge attack (each followed by what can be done
  from the stage), ledge jump, drop, and ledgedash.

## Edge cancels

The ends of the surface underfoot are read from the game, moving platforms included. If a landing
slide, wavedash, dash or walk carries the character past an end before the frames run out, their air
options are drawn from that point.

## Known gaps

- Projectiles show once they exist. Only Fox's and Falco's lasers are predicted before being fired.
  Their path is extended from current speed and measured gravity: bounces, homing, returning
  boomerangs and later explosions are not foreseen.
- No combos or a second attack after the first.
- Hit radius of a laser not yet fired (1 unit) and the height of Fox's grounded shot are estimates. `live.py` does not
  draw projectiles already in flight.
- Ledge jump timing is an estimate (12 frames) except for Fox, Falco, Marth and Captain Falcon.
- Grab start frames for characters after the original nine are not checked against published data.
- Not modelled: Pikachu's and Pichu's self-hit from Thunder, Kirby's copied abilities.
- `live.py` uses Dr. Mario's movement values for characters after the original nine.
- Hitbox data is missing for some moves: Jigglypuff and Luigi dash attack, Falco's grounded up-B charge,
  and travel angles of Fire Fox / Fire Bird other than the recorded one.
- Charged neutral specials are partial; Marth's lead-in time is a guess (10 frames).
- No landing on platforms from above, so no edge cancel is foreseen for a character still in the
  air over one. Teetering and sloped edges are ignored. `live.py` does not do edge cancels.
   Shield pushback is not predicted. Assumes aerials are L-cancelled.
- Walk acceleration and wavedash speed are approximations.
- `live.py` uses hand-entered movement values; the overlay reads the real ones from the game.
- Depth is flattened: 3D hitboxes are drawn in 2D.

Tests use fake game memory: `pip install pytest && pytest test_overlay.py`
