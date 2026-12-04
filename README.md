# Star Force — Native Python

**Tehkan, 1984 · An educational translation of a remarkable arcade shooter**

![Star Force: the original title and graphics rendered natively](docs/images/title.png)

Star Force is a wonderfully energetic vertical shooter: floating islands race beneath the player, enemies attack in sweeping formations, and one of the most memorable arcade soundtracks drives the action. This project studies the original design by expressing its game logic and music sequencer as readable Python, rather than emulating the two Z80 processors.

The original annotated disassembly was used as the basis for the translation. The intention is to retain its algorithms, data structures, gameplay rhythm and idiosyncrasies, while making them accessible to readers interested in retro game programming.

## What is included

- Three original background tile planes, with two vertical parallax rates and bounded horizontal movement.
- The compressed map engine, destructible buildings, Zmuda arrows, Magikka, Cleopatra and the original bonus mechanisms.
- All 22 enemy families and the 292-record enemy wave stream, including Larios, Purser and area bosses.
- Original-style title and attract sequence, alternating two-player operation, life-loss checkpoints and high-score entry.
- Native programmable music and effects: three synthesized SN76489A PSGs, the DAC instrument, the original sequence bytecode and its priority rules.
- Native AVI recording with audio, frame-state and sound-command traces, and a regression test suite.

![Actual game rendering, separated into its original background planes](docs/images/layers.png)

*Three tilemaps, two vertical scroll rates. See the technical paper for the map format and renderer.*

## Running the standalone edition

Extract the complete archive, including `assets/`, into a folder. With Python installed, use Windows Command Prompt or double-click `runme.bat`. If needed, install the dependencies once:

```bat
python -m pip install -r requirements.txt
runme.bat
```

On other platforms:

```sh
python -m pip install -r requirements.txt
python starforce.py
```

The dependencies are Python 3, pygame-ce (2.5.5 or newer), NumPy (2.1 or newer) and Pillow (10 or newer). The bundled assets are sufficient for runtime: no original ROM ZIP, MAME, CPU emulator, prerecorded WAV or FFmpeg is required.

Insert a coin with **5**, then press **1** for one player. Insert two coins and press **2** for alternating two-player play.

| Key | Action |
| --- | --- |
| Arrows | Move the ship |
| Space / left Ctrl | Fire |
| 5 / 1 / 2 | Coin / one-player / two-player start |
| F3 | Reset |
| F4 | Mute speaker (recording remains audible) |
| F5 / F6 | Pause / single-frame step |
| F7 / F8 / F9 | Toggle individual background layers |
| F11 | Fullscreen |
| F12 | Screenshot |
| Esc | Quit |

## Configuration and recording

```bat
runme.bat --lives 5 --extend 0
runme.bat --avi starforce.avi --wav starforce.wav
runme.bat --no-audio --avi silent.avi
runme.bat --seed 0 --trace frames.csv --audio-trace sound.csv
```

Use `python starforce.py --help` for all options, including area, difficulty, scale, seed and diagnostic encounters. The native recording is 224 × 256 at approximately 59.1856 Hz, with mono 44.1 kHz 16-bit PCM audio. No FFmpeg is needed. Quit normally to finalize the files; keep classic RIFF AVI recordings below 2 GB.

## How the game works

![Flight paths of six opening enemy families](docs/images/flight_atlas_1.png)

The paths above were sampled from the native movement code, using the original sprites and representative wave parameters. This is not a set of hand-drawn curves. The original game uses integer fixed-point positions and velocities, small tables and state transitions to create its remarkably varied enemies.

The full illustrated **[technical deep dive](docs/TECHNICAL_DEEP_DIVE.md)** explores the hardware, map compression, scrolling, all enemy families, boss direction trick, secret targets, attract mode and programmable music driver. A [printable PDF edition](docs/Star_Force_Technical_Deep_Dive.pdf) is included.

## Project layout

| File | Purpose |
| --- | --- |
| `starforce.py` | Native game loop, map planes, renderer, controls and AVI |
| `enemies.py`, `late_enemies.py` | Formation scheduler, fixed-point flight and collisions |
| `larios.py`, `boss.py` | Special encounters and area transitions |
| `ground.py` | Ground targets, reveals, scoring and explosions |
| `cabinet.py` | Attract, coins, player switching and high-score entry |
| `starforce_sound.py` | Music interpreter and PSG/DAC synthesizer |
| `audio_runtime.py` | Frame-clocked audio playback and recording |
| `assets/graphics.npz` | Decoded tile and sprite arrays |
| `assets/game_tables.json` | 22 map, palette, wave and related data tables |
| `assets/sound_data.json` | Music bytecode, note and envelope tables, DAC waveform |
| `test_*.py` | Regression and subsystem tests |

## Validation and deliberate differences

```bat
python -m unittest discover -v
python starforce.py --headless 3000 --attract --trace frames.csv --wav test.wav --screenshot test.png
```

All 75 tests pass on the standalone package. Earlier development checks included 534 consecutive pixel-identical aligned frames of the title/opening demo against MAME, and close synchronization across later attract demos during manual comparison. The final asset loader was previously checked against the ROM-loading build over 3,000 frames, with identical frame-state traces, final image, sound-command logs and generated WAV; all 42 isolated sound commands also matched the earlier loader. These are bounded checks, not a claim of full arcade hardware equivalence.

The Z80 refresh register is replaced with a seeded random generator. This preserves selection ranges but not instruction-dependent random values. Some later multi-part enemies, exact two-player and interrupt timings, and rare events are less thoroughly verified. Sound is sequenced at timer-tick granularity; the mixer is not a cycle-accurate MAME resampler. The unusual sound command `$25` is guarded. High scores are session-local. See the technical paper for details.

## Acknowledgments and rights

The original Star Force was created by **Tehkan**. Its programmers, artists, musicians and hardware engineers deserve the credit for the extraordinary design explored here.

The translation was informed by the supplied annotated `star-force` disassembly (its archive includes a CC BY-SA 4.0 license; canonical repository and author still to be established), the supplied IDA sound-CPU disassembly, and these hardware references:

- [MAME — Senjyo / Star Force hardware driver](https://github.com/mamedev/mame/blob/master/src/mame/tecmo/senjyo.cpp)
- [MAME — SN76496-family sound implementation](https://github.com/mamedev/mame/blob/master/src/devices/sound/sn76496.cpp)

Original graphics, music, game data and marks remain the property of their respective rights holders. The standalone package is intended for private study; converting original assets does not change copyright. The source-only package is described in [README_SOURCE_ONLY.md](README_SOURCE_ONLY.md). Resolve the disassembly attribution and license terms, and obtain necessary permissions before distributing the code or original-derived assets, screenshots and illustrations publicly. This is an unofficial project, not affiliated with or endorsed by the original rights holders. Any rights-holder concerns will be promptly reviewed and disputed material removed or amended as appropriate. This statement does not grant redistribution rights.
