# melee-reach

Shows where characters could land a hitbox within the next N frames, drawn over the game.
Characters: the whole playable cast.

Offline only: draws in versus, training, event and replay modes; blank otherwise, including Slippi online.
Also accepts Training Mode and Training Mode Community Edition, whose events count as event mode.

## Setup (Windows, Python 3.12, Melee NTSC 1.02)

Run Slippi Dolphin windowed or borderless, start a game, then in this folder:

    .\run.bat --check      # readings should follow the characters
    .\run.bat              # overlay (Ctrl+C here to quit)

The first run installs the dependencies into `%USERPROFILE%\.melee-reach`. Later runs, including
from a newer copy of this folder, reuse them. If Windows then asks "Terminate batch job?",
the overlay has already closed, so either answer is fine.

## Options

A settings window opens with the overlay, where you can change these while it runs (not `--rect` or
`--camera-aspect`). The options below set the starting values. `--no-panel` hides the window, and
closing it quits the overlay.

| Option | Meaning | Default |
|---|---|---|
| `--window 30` | frames to look ahead, 1-60 | 7 |
| `--ports 1 2` | which ports to draw | all |
| `--contrast normal\|high\|bands` | how strongly early and late frames differ | normal |
| `--disable dash shield` | turn options off (list below), or `all` | all on |
| `--cell 0.2` | heatmap pixel size, down to 0.15 (coarsened above 8 frames ahead to keep up) | 0.15 |
| `--cover screen` | size the overlay to the whole monitor instead of Dolphin's window | game |
| `--window-width 110` `--window-height 95` | resize the overlay window, percent | 100 |
| `--window-x 10` `--window-y -20` | move the overlay window, pixels | 0 |
| `--outline-cell 0.3` | pixel size of the edges, down to 0.1; finer than `--cell` smooths them (up to 8 frames ahead) | 0.1 |
| `--di-lines` | predicted path of characters in hitstun, also while paused | off |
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

**DI lines** (tick the box or use `--di-lines`) show where a character in hitstun will travel.
Paused during hitlag: white is no DI, the two cyan lines are the strongest DI either way, and
yellow is the stick as it was held on that frame. After hitlag, DI is already decided and there is
one pink line. The dot marks the end of hitstun. SDI, platforms, walls, ceilings and techs are
not predicted. Numbered marks on each line show where the character will be after that many
frames of flight (the hitlag freeze is not counted). A line turns red when it crosses a blast zone before hitstun ends. With DI lines on, a character in hitstun also gets a white dot at the position the
game moves (where the lines start) and a green diamond for the collision box (ECB).

Purple marks where a grab can reach (including Falcon Dive); it is drawn over strikes.

With one character, early frames are red. With several, each takes its port colour.

`live.py` draws the same thing in its own window, e.g. `python live.py --replay game.slp --contrast bands`.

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
