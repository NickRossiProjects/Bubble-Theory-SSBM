# Melee Unlocked support

The Windows x64 Source Port runs as `melee_source.exe`. Start it windowed or borderless.
Use the overlay's default detection or `--backend unlocked` to skip Dolphin. Closing the
game returns the overlay to its waiting window. Close the settings window to quit.

## Checking a new DLL

From the game folder, run `Get-FileHash .\melee_game.dll -Algorithm SHA256` in PowerShell.
Compare the hash with [unlocked_builds.py](unlocked_builds.py). Unsupported builds stay
disconnected. For a support request include the release number, hash, and whether you use
a custom build. Keep game files, replays and local settings private.

| Tested build | SHA-256 prefix | Local check |
| --- | --- | --- |
| 1.0.85 | 3404d21e | Fox vs Falco on Final Destination |
| 1.1.10 | 125c0f69 | Jigglypuff vs Sheik on Yoshi's Story |
| 1.1.11 | 415b94d8 | Marth vs Zelda on Battlefield |
| 1.0.85 custom | c356d9ea | Native replay and Training with Fox vs Ness |

## Maintaining the reader

The reader requests only `PROCESS_VM_READ`. It checks the on-disk DLL hash and compares
the first 512 bytes with the mapped image at the expected base before reading game state.
These checks identify supported layouts. They do not authenticate an installation.

The source port keeps game memory at 0x80000000 and loads the game DLL at 0x82800000.
Native pointers are 64-bit little-endian. Fighter movement attributes, shared physics
and MapLine records retain big-endian disc encoding. The shared reader in `memory.py`
uses GameCube defaults. The overrides in `unlocked.py` describe the native structures.

1. Use GNU nm on a local symbol-bearing build. Run
   `python tools_layout.py path/to/melee_game.dll` to print a candidate registry entry.
   The tool never edits the registry or starts the game. Missing or ambiguous symbols fail.
2. Check offsets against the matching source and debug types. With GDB on a matching
   debug build use `ptype /o Fighter`, `ptype /o StaticPlayer`, `ptype /o HSD_GObj`,
   `ptype /o HSD_JObj`, `ptype /o CollData`, `ptype /o Item`, `ptype /o HitCapsule`,
   `ptype /o game_camera`, `ptype /o state_machine` and `ptype /o mu_online`.
   Check the camera transform, scene frame counter, slot size and the three online flags.
   A matching symbol list by itself cannot verify offsets within a structure.
3. If the layout matches, add the candidate locally. If any structure changed, implement
   a separate layout before testing. Keep the offline allow-list and block active, pending
   and test network sessions. The overlay checks the mode before and after reading a frame.
4. Run `python -m pytest test_unlocked.py test_overlay.py test_waiting.py` and the full
   suite with the analyzer dependencies installed. On Windows use an interactive desktop
   for the window finder test.
5. In an isolated game directory, test local versus, training and a local replay. Use
   `python overlay.py --backend unlocked --check` to compare both characters, frame
   progression, stage positions and camera with the game. Check the heatmap, resize,
   minimize and restore, exit and reconnect. Verify a Dolphin replay with auto detection.
   Record the build hash and actual checks before proposing an entry. No online match
   is required to exercise the simulated network guards.

For the standalone build use Python 3.12 on Windows in a fresh environment.
Install `python -m pip install --require-hashes -r packaging/overlay.txt` and run
`python packaging/build.py overlay`. The build runs a window and rendering self-test
and places the executable folder, ZIP and checksum in `dist`.
