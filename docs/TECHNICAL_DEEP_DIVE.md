# Star Force: The art of making a machine fly
**Tehkan, 1984 · An illustrated technical study of the native Python translation**

> Study edition — original-derived artwork and data: review rights before redistribution.

## The art of making a machine fly
*A technical study of Tehkan’s 1984 vertical shooter and its native Python translation.*

Star Force is a particularly good example of what an arcade game could achieve with small memories, integer arithmetic and an extraordinary amount of reusable data. The floating islands rush beneath the player, enemy squadrons sweep through recognizable trajectories, the scenery is itself a scoring system, and a dedicated programmable sound engine gives the game its infectious momentum.

![Figure 1. Original title, a native map-rendering sample, and the player’s 138,000-point high score after the first play with sound. All three are actual game images.](images/overview.png)
*Figure 1. Original title, a native map-rendering sample, and the player’s 138,000-point high score after the first play with sound. All three are actual game images.*

### A translation, not a remake

This project follows the original annotated Z80 program rather than recreating the game by eye. The finished runtime operates on Python objects, array-backed tilemaps and a dedicated music bytecode interpreter. Neither Z80 instruction set is emulated. MAME is a reference instrument, not a runtime component.

| 32 KiB | 8 KiB | 22 | 292 |
| --- | --- | --- | --- |
| Main program ROM | Sound program ROM | Enemy families | Wave records |

The numbers above describe the original program regions and the decoded wave stream, not the total size of the arcade ROM set. This paper celebrates the original developers and explains how the translation retains their design. All sprites and game captures are from the supplied assets; trajectory graphics are newly generated from the native implementation.

## 01 / The arcade board
*Two processors, three background planes, one coherent game.*

Star Force uses the Tehkan Senjyo-family hardware. Its main Z80 executes the game and writes video and sound-control registers. A separate Z80 runs the sound driver. The main program occupies 32 KiB and the sound program 8 KiB. The hardware reference in MAME models a 6 MHz pixel clock, 384 × 264 total raster timing and a nominal 2 MHz sound CPU clock. The latter is marked uncertain in MAME; it is the reference used here.

| Subsystem | Original hardware / native equivalent |
| --- | --- |
| Main logic | Z80 program → Game, EnemyEngine, Ground, Boss |
| Video | Three 16 × 32 tilemaps; 8 × 8 characters; sprites |
| Sound | Three SN76489A PSGs and waveform DAC → Sequencer / Synth |
| Raster | 6,000,000 ÷ (384 × 264) = 59.1856 Hz; 224 × 256 visible portrait pixels |

### The update is the unit of time

An arcade frame is not an arbitrary elapsed-time physics step. The translation retains logic updates, fractional counters, palette transitions and order-dependent sprite allocation. The render stage converts decoded pixel indices to RGB, composites layers and rotates the native raster into portrait orientation. The original interrupt handlers service inputs, palettes, deferred reveals, coins and sound requests; the native implementation expresses their observable effects as ordered updates.

```python
Game.tick(...)
  player movement / collisions / bullets
  ground explosions and bonus text
  enemy maintenance and wave scheduling
  background scroll and strip replacement
  boss processing / deferred reveals / sound dispatch
```

The order above describes the Python implementation during an active normal-play update; start delays, death, bonus screens and attract mode have their own branches. It is not a literal Z80 instruction trace.

### Reading the source

Original: starforce.z80, game_loop and interrupt service routines. Native: starforce.py, Game.tick, Renderer.render; cabinet.py; audio_runtime.py. Hardware: MAME senjyo.cpp [3].

## 02 / The landscape is a data structure
*The secret behind seemingly endless scenery is a compact, three-stage map format.*

![Figure 2. A real building-map chunk, selected from the decoded data. Its 32 bytes select pairs of reusable half-strips; the resulting tile codes are shown as two rows for readability.](images/map_expansion.png)
*Figure 2. A real building-map chunk, selected from the decoded data. Its 32 bytes select pairs of reusable half-strips; the resulting tile codes are shown as two rows for readability.*

Each map plane has a sequence of chunk indices. A normal index selects 32 bytes: sixteen pairs of half-strip references. Each reference selects ten tile codes. Combining the pair produces a twenty-tile strip, written into the circular map. In the native raster the write pointer moves along a column; in portrait orientation it looks like a new horizontal row entering the screen.

| Plane | Sequence bytes | Chunks | Half-strips |
| --- | --- | --- | --- |
| Buildings | 227 | 65 | 174 |
| Landscape | 256 | 57 | 199 |
| Starfield | 118 | 16 | 92 |

The table counts are derived from the final decoded assets (32 bytes per chunk, 10 per half-strip). A zero-valued tile is transparent in compositing; repeated empty or common strips cost only a single reference. Instead of storing each long island as an image, the designers reuse building and terrain shapes with a relatively small dictionary.

### Map commands

The sequence also acts as a small script: F0 saves the restart pointer, F1–F8 selects a landscape palette, and FF wraps to the plane’s designated repeat position. Building tile selection also varies by area, and the map generator chooses a lucky Magikka tile. Map progression, checkpoints, appearance and bonus placement therefore meet in one system.

Original: draw_tile_strip, draw_half_strip and associated chunk/strip files [1]. Native: MapPlane.pick_chunk, draw_half_strip, draw_tile_strip.

## 03 / Parallax without floating point
*The perspective comes from different rates and a small, bounded lateral shift.*

![Figure 3. Separately rendered planes. The foreground score rows remain fixed while the landscape and structure planes travel together.](images/layers.png)
*Figure 3. Separately rendered planes. The foreground score rows remain fixed while the landscape and structure planes travel together.*

Each background map contains 512 tile entries, representing a 256 × 512 native-pixel surface. A circular write pointer replaces the strip that has passed out of view. The software does not redraw a giant bitmap on every frame. It updates tile codes as needed, then changes the scroll offset used when sampling the background.

| Plane | Vertical increment | Horizontal increment* |
| --- | --- | --- |
| Starfield | 30/60 = 0.5 px | 15/60 = 0.25 px |
| Landscape | 60/60 = 1 px | 30/60 = 0.5 px |
| Buildings | 60/60 = 1 px | 30/60 = 0.5 px |

*Nominal rate while a horizontal input is active, before the bounded scroll limits; boss phases may hold planes. At each update the accumulator adds an integer amount, subtracts 60 on overflow and moves the register by one pixel. A new strip is decoded at each 16-pixel vertical boundary.

```python
acc += 30 if starfield else 60
if acc >= 60:
    acc -= 60
    scroll = (scroll - 1) & 255
    if scroll % 16 == 0: draw_tile_strip()
```

Moving right makes the scenery shift in the opposite direction. Enemies and bombs have independent flight coordinates but receive a half-pixel-rate viewpoint correction too. In early development its sign was reversed; the corrected version retains autonomous flight rather than incorrectly dragging enemies with the player. Original: update_vert_scroll and update_side_scroll [1].

## 04 / A six-byte recipe for a formation
*One scheduler feeds the diverse enemy engine.*

![Figure 4. All 22 ordinary enemy-family IDs ($00–$15), with initial sprites from the actual game. Larios and other compound enemies use additional parts during their encounters.](images/enemy_catalogue.png)
*Figure 4. All 22 ordinary enemy-family IDs ($00–$15), with initial sprites from the actual game. Larios and other compound enemies use additional parts during their encounters.*

The wave table contains 292 six-byte records followed by a two-byte terminator. The scheduler checks the active-object count against a busy threshold, waits the wave delay, and then releases members of the formation at the specified interval. The regular enemy pool has fifteen slots, shared with bombs and explosions; special encounters reserve or manage extra objects. When the stream ends, normal play returns to record 103 (zero-based).

| Byte | Opening record | Interpretation |
| --- | --- | --- |
| 0 | 51 | Delay 80; busy threshold 1 |
| 1 | 41 | Galli ($01); coordinate hook 2 |
| 2 | 08 | Inter-member interval parameter 8 |
| 3 | 80 | 8 enemies; zero bombs each |
| 4 | 11 | First bomb timer 8; reload 2 |
| 5 | 21 | Vertical velocity $0100; shift 9 |

The record above is the first six bytes of enemy_waves. Countdown and allocation order mean the interval parameter is not necessarily the number of elapsed frames between two actual successful allocations. A formation may choose from edge coordinates, choose a side from the player’s position, reuse its initial choice, or traverse a coordinate table forwards and backwards. The result is a large vocabulary of attacks from a small set of routines.

Original: enemy wave tables, enemy_outer_edge and coordinate hooks [1]. Native: enemies.py, Wave.decode, EnemyEngine.coords and process_wave.

## 05 / Flight atlas I
*Opening enemies: oscillations, vertical dives and stepped turns.*

![Figure 5. Native movement samples from first-occurrence wave parameters. Gold markers are eight updates apart; sprite images are transparent and anchored to sampled positions. The red cross marks the fixed player reference.](images/flight_atlas_1.png)
*Figure 5. Native movement samples from first-occurrence wave parameters. Gold markers are eight updates apart; sprite images are transparent and anchored to sampled positions. The red cross marks the fixed player reference.*

### Fixed-point movement

Positions and velocities are stored as 8.8 fixed-point integers: the upper byte is the pixel coordinate and the lower byte carries subpixel motion. Movement adds velocity modulo 65536. For Galli and Zoff, the horizontal velocity is adjusted using a signed difference from $7800 (120 pixels), shifted by a wave-supplied amount.

```python
error = signed16(0x7800 - x_fixed)
vx = signed16(vx + (error >> shift))
x_fixed = (x_fixed + vx) & 0xffff
```

This is a discrete spring-like oscillator, not a trigonometric curve or a lookup of an entire flight path. Momentum carries the ship past the centre, then the correction reverses its motion. Galli and Zoff select orientation frames from the correction. Ettori alternates vertical and horizontal phases; Titta reverses upward diagonally before resuming its descent. These state transitions create variety without expensive mathematics.

The atlas uses isolated maintenance routines, one representative initial condition per family and no lateral player movement or collision. Paths are not universal or claims of exact MAME trajectories.

## 06 / Flight atlas II
*A change of focus or state can make a familiar mathematical rule feel entirely different.*

![Figure 6. Later movement examples, sampled from the native implementation. Lope and Riva reuse oscillatory corrections; other attackers change phase or retarget.](images/flight_atlas_2.png)
*Figure 6. Later movement examples, sampled from the native implementation. Lope and Riva reuse oscillatory corrections; other attackers change phase or retarget.*

### Targeting with shifts rather than division

The tracking helper takes signed differences to the player, converts them to fixed-point magnitudes, then repeatedly halves both components until the larger lies below the selected speed limit. The ratio is preserved approximately, yielding a directed velocity without a square root or division. This is especially well suited to an 8-bit processor.

```python
dx, dy = abs(target_x - x) << 8, abs(target_y - y) << 8
while max(dx, dy) >= speed << 8:
    dx >>= 1
    dy >>= 1
# Restore the signs from the original differences.
```

A bombing enemy similarly derives the projectile direction from the player’s position at launch. After that, the bomb travels on its own velocity. The player is not followed continuously by the bomb. Different enemies call the tracking helper at different stages of flight, which is why some attacks feel reactive and others are predictable.

Native: late_enemies.py, track, sway and maintain; enemies.py, create_bomb. The samples show the final implementation and are not independent hardware verification.

## 07 / Flight atlas III
*More elaborate enemies reuse the same primitives, with additional states and hit counters.*

![Figure 7. Representative later enemy paths. Obsess is shown before its hit-triggered fragmentation; Topper and Girard are shown before their hit-dependent behaviour.](images/flight_atlas_3.png)
*Figure 7. Representative later enemy paths. Obsess is shown before its hit-triggered fragmentation; Topper and Girard are shown before their hit-dependent behaviour.*

Neira combines an approach and lateral movement; Supersonic uses a fast diagonal; Gadoha sways before releasing bombs and moving away. Girard is an eight-hit enemy whose destruction clears other ordinary enemies in the native engine. Topper needs four hits, and successive hits reduce the correction shift, increasing the strength of its oscillation response.

### Randomness belongs to the rules, not a replay

The original reads the Z80 R refresh register in enemy_outer_edge to choose among coordinate entries, and in try_bombing to add 0–15 updates to a reload interval. The first bombing timer is defined by wave data. The third use is lucky Magikka placement. The R register depends on instruction fetches and execution paths; even changing player actions affects its value.

The translation uses a seeded Python generator for the same intended selection ranges instead. This is an accepted difference, not a claim that random streams match. Attract recordings stayed close over multiple cycles with occasional different formations, and a naturally played game is not expected to reproduce another run exactly. Original: enemy_outer_edge, try_bombing, draw_half_strip [1].

## 08 / Enemies that are more than one sprite
*The object pool is also a resource-allocation puzzle.*

![Figure 8. Actual development-build captures of Larios, an Obsess encounter and an area boss. These illustrate the native renderer, not an independent MAME verification.](images/special_encounters.png)
*Figure 8. Actual development-build captures of Larios, an Obsess encounter and an area boss. These illustrate the native renderer, not an independent MAME verification.*

### Larios: assembly as choreography

Larios approaches, then draws four axial components and four diagonal components towards the centre. The nine-piece formation is built from sprite templates and coordinate limits. During assembly the player can earn the 50,000-point special bonus by correctly timing eight hits; once assembled, ordinary destruction awards 1,000 points in the translation. A palette sequence and a dedicated tune cue the encounter.

### Obsess, Splitta and Guiler

Obsess tracks the player until hit, then creates four lava fragments with horizontal velocities -2, -1, +1 and +2 pixels per update. Splitta uses linked components and several separation/animation phases, progressively creating smaller enemies. Guiler is a large aircraft with an additional hitbox and releases Quiri. Calderon is the opportunity to attach Purser, which accelerates firing and vertical movement.

These encounters are why a list of independent sprites is insufficient: parts, partner slots, invisible collision regions and allocation order must be represented. The Python code covers all enemy-family IDs, but compound sprite handling (particularly Splitta and Guiler) remains less extensively verified than the opening waves.

Original: maint_larios and enemy-specific routines [1]. Native: larios.py, late_enemies.py, enemies.py. See tests for Larios, Obsess, Splitta and the full wave stream.

## 09 / Shooting the landscape
*A scoring system hidden inside the tilemap.*

![Figure 8a. Selected original building-plane tile codes. The hidden target looks deliberately unremarkable before its reveal.](images/ground_targets.png)
*Figure 8a. Selected original building-plane tile codes. The hidden target looks deliberately unremarkable before its reveal.*

A bullet can hit the building plane as well as a flying object. The game transforms screen coordinates into the moving map’s local coordinates, finds the relevant tile and applies a tile-specific rule. A multi-tile building can be destroyed from any quadrant; neighboring tiles are rewritten to leave rubble. Its explosion moves with the terrain.

| Target | Required behaviour / reward |
| --- | --- |
| Small / large structure | One successful hit; 100 / 300 points |
| B and b | One hit; 500 points each; area bonus tally |
| Zmuda green arrow | Four shared hits; 1,000 points |
| Magikka question mark | Four shared hits; reveal; lucky extra life |
| Hidden H | Reveal, then destroy; 2,000 points |
| Cleopatra | 16 hits to reveal; 16 to destroy; 1,000,000 bonus |
| 16 consecutive Zmuda arrows | Same column; additional 80,000 points |

### The counter that is not attached to a target

The four-hit counter is shared between arrows and Magikka tiles. A player can strike three different targets and destroy the fourth; no separate counter per building is needed. Absorbed bullets still contribute to the boss trigger. The native implementation adds two to the tally for accepted ground hits and one on completed air-explosion removal; reaching 250 requests a boss, unless a special encounter is already pending.

### A visible reward for efficient representation

Small explosions use six frames of artwork, held for three updates each; large ones use seven. Four ground-explosion slots are reused. Even the original slot-copy duplication quirk is preserved. This is a useful reminder that translating an old game faithfully can include retaining harmless bugs that shape its observable behaviour.

Original: bullet_to_building, destroy_tile, check_zmuda_column, service_reveals [1]. Native: ground.py. See test_ground.py for shared counters, explosion allocation and bonus cases.

## 10 / The boss and the hidden score trick
*The score itself predicts the initial direction of the area boss.*

![Figure 9. Two trajectories generated using the actual boss initial states and signed fixed-point update rule. The scores differ by 100 points; odd hundreds start left, even hundreds start right. The sprite markers lie on their corresponding traces.](images/boss_paths.png)
*Figure 9. Two trajectories generated using the actual boss initial states and signed fixed-point update rule. The scores differ by 100 points; odd hundreds start left, even hundreds start right. The sprite markers lie on their corresponding traces.*

When the hit tally requests a boss, the map engine finishes the current chunk and begins a scripted platform sequence. The building plane is held and the landscape changes to the boss platform. Palette darkening and lightening accompany the transition; the boss becomes vulnerable only after its lightening sequence. Two guardians fire using area-dependent timers.

The original tests bit 0 of the relevant BCD score byte. In the Python version this becomes (score // 100) % 2. The odd initial state starts with negative horizontal velocity; the even state starts positive. Both then oscillate around the same centre with shift 11 and descend at half a pixel per update. The trick rewards a player who knows how the original game thinks.

| Outcome | Next action |
| --- | --- |
| Eight valid hits | Destroy boss; calculate bonus; advance area |
| Boss exits | Repeat current area |
| Player loses life | Restore checkpoint; reset boss state; resume |

The guardian first-shot and reload values shorten over the first eight areas (from $58/$B0 to $14/$28 updates). The bonus screen uses the counts of missed B/b targets. Original: update_boss, boss_movement_overlay, bonus_countdown [1]. Native: boss.py.

## 11 / Attract mode is a playable program
*Five map entry points, one tiny input script, no prerecorded gameplay.*

The demo rotates through five predetermined map starting pairs. Its 154 control/duration pairs specify joystick and firing bits and the number of updates for which they remain active. The complete table totals 1,670 updates (roughly 28.2 seconds if uninterrupted); three dedicated enemy wave records repeat. The actual collision engine terminates a demo when the player dies, then the map index advances modulo five.

| Phase | Observable behaviour |
| --- | --- |
| Title / INSERT COIN | Fixed score rows, original logo and flashing prompt |
| Demo initialization | Logo clears; ship appears; partial map builds; red GAME OVER |
| Demo game loop | Scripted inputs; effects but no travel music; no score |
| BEST PLAYERS | All background planes continue scrolling; sprites removed |
| Next title | Central screen cleared; score rows preserved |

The high-score table includes 16 × 16 Greek area symbols constructed from four 8 × 8 character tiles, not standalone sprites. Previous player scores remain visible through attract screens; a real game’s score entry retains the original three-character interface. The first player achieved 138,000 on their first play of the integrated sound build.

![Figure 10. Corrected high-score table with original area symbols, foreground text and scrolling landscape.](images/scores.png)
*Figure 10. Corrected high-score table with original area symbols, foreground text and scrolling landscape.*

Original: attract_controls, demo_game_screen, hiscore_screen [1]. Native: cabinet.py. The staged title transition reproduces observed raster construction; it does not emulate the instruction-level writes.

## 12 / A programmable music machine
*Ten logical voices; a compact language interpreted by a dedicated Z80.*

The original main CPU sends commands at $D004. The sound CPU’s PIO interrupt receives a command; the main sound loop dispatches its zero-terminated track-pointer list. Every track starts with its channel number. Nine logical channels address the three SN76489A chips (three tone voices each), and channel nine controls the DAC instrument. The noise generator of each PSG is accessed through its register protocol.

| Opcode | Meaning | Opcode | Meaning |
| --- | --- | --- | --- |
| F0 | Envelope | F1 | Jump |
| F2 / F3 | Loop / repeat | F4 / F5 | Call / return |
| F6 | Pitch slide | F7 / F8 | Noise on / off |
| F9 / FA | Raw periods on / off | FB | Octave shift |
| FF | End track | Note / length | Pitch nibble + duration index |

### A small virtual machine before the term was fashionable

The sound driver contains an interpreter with loops, musical subroutines and pitch slides. Ordinary events store a note byte whose low nibble gives C–B or a rest, and whose high nibble selects octave shifts. A second byte indexes the sixteen-entry duration table. Raw mode uses a period word instead. Twenty-six envelope definitions hold attenuation and duration pairs; the original FF hold is decremented rather than being an explicit permanent stop.

```python
period = note_period_table[note] >> octave_shift
note_timer = length_table[length & 0x0f]
# On each tempo tick, decrement note and envelope timers.
# When a timer expires, interpret the next event.
```

The original maintains ten 32-byte channel records: just 320 bytes of RAM. A track has a single return address and loop counter, not an arbitrarily nested stack. Commands replace only the channels assigned to them. Two lock timers protect selected jingles and filter competing effects. Thus sound and music can overlap, interrupt and resume according to the original command system.

Original: supplied IDA listing [2], process_sound_command, chan_sequence_step, chan_envelope_step, fx_jump_table. Native: starforce_sound.py, Sequencer.

## 13 / Timing the soundtrack
*The synthesizer has a separate clock from the video update.*

![Figure 11. A 512-tick window of Purser tone-frequency activity, sampled from the native sequencer. Muted tones are omitted; DAC and noise are not plotted.](images/sound_timeline.png)
*Figure 11. A 512-tick window of Purser tone-frequency activity, sampled from the native sequencer. Muted tones are omitted; DAC and noise are not plotted.*

The CTC configuration sets the master tempo: 2,000,000 ÷ (16 × 8 × 176) = 88.7784 Hz, one tick every 11.264 ms. A 512-tick phrase therefore lasts 5.767168 seconds. The tempo configuration is fixed after initialization; later CTC channel 2 writes set DAC pitch. A PSG tone period P gives 2,000,000 / (32P) Hz; DAC time constant T gives 2,000,000 / (16 × 16T) Hz for the repeating sixteen-sample waveform.

The Python synthesizer integrates the square wave over each sample interval to reduce aliasing, advances the noise LFSR and reconstructs the DAC waveform from the PROM. It uses the MAME reference gain ratios (0.5 per PSG, 0.05 DAC). The audio runtime allocates samples from the cumulative rational video clock rather than truncating every frame to the same integer sample count. PCM is mono, 16-bit, 44.1 kHz. AVI audio and separately recorded WAV share the same samples.

In development, 42 MAME command captures enabled direct comparison of period writes and timing. The measured Purser loop agreed with the clock calculation, and the tested music period streams matched over their overlapping traces. The rare command $25 remains guarded due to its unusual nonzero track-list terminator. Neither tick-based scheduling nor waveform mixing is asserted to be cycle-accurate. Native: starforce_sound.py, audio_runtime.py; reference [2–4].

## 14 / What was verified
*Accuracy is a collection of measurable properties, not a single percentage.*

| Check | Result / scope |
| --- | --- |
| Standalone regression suite | 75 tests passed in the documentation environment |
| Earlier title / opening demo | 534 consecutive aligned frames matched MAME in development |
| Attract sequence | Five map cycles exercised; player reported close synchronization and deaths across three consecutive demos |
| Wave table | All 292 records traversed in isolated simulated-hit test; all 22 type IDs recognized |
| Standalone vs ROM-loading build | Prior 3,000-frame frame-state, audio log, PNG and WAV comparison identical |
| Audio commands | Prior 42 isolated command comparisons verified loader equivalence; not universal MAME waveform parity |

### A practical method for a native translation

Start with graphics and map decoding, compare layers in isolation, implement original arithmetic, introduce enemy scheduling and collisions, then restore cabinet transitions. Use reproducible inputs, CSV traces, frame recordings and automated tests. Separate exact deterministic checks from stochastic play. For sound, compare hardware period and envelope writes before adjusting the audible mix.

### Deliberate limits

The refresh register is approximated by a seeded generator. Complex later enemy interactions, rare bonus and two-player timing, exact interrupt and sprite priority behaviour, and sample-level audio are not exhaustively validated. The staged title transition is a measured display reproduction, not instruction-cycle emulation. The source also retains a guard for command $25. High scores are held in memory for a session. The source-only package requires a local preparation step; it is not asset-free in the sense of running with no data.

The final standalone build does not read CPU ROM files at runtime. The asset loader reads graphics.npz, game_tables.json and sound_data.json. Decoded graphics, tables and music data remain original-derived copyrighted material. Runtime independence does not create a right to distribute them.

This project demonstrates a useful middle ground: much of the arcade’s design can be made readable as native code while keeping the original algorithms, data structures and player experience.

## 15 / Sources & acknowledgments
*In admiration of the people who built Star Force.*

Original Star Force (1984) was created by Tehkan. This paper is dedicated to the craftsmanship of the original game’s programmers, artists, sound designers and hardware engineers. The ingenuity of its compact map representation, simple integer flight routines, layered scoring, and expressive music language remains worth studying more than four decades later.

### Primary material

[1] star-force.zip: supplied annotated main-CPU disassembly, starforce.z80 and seven companion source files. The archive README records analysis completed on 16 February 2024, with 17 TODOs remaining; it contains a CC BY-SA 4.0 license. The author and canonical repository have not yet been established. Credit and license obligations must be resolved before public release.

[2] ida84801.tmp.asm: supplied annotated Star Force sound-CPU listing (1.3hj), including the channel layout, timing, opcode handlers, tables and track sequences. Annotations were checked against the executable instructions where relevant. The IDA header checksums differ from the embedded ROM identification; this discrepancy is not a claim of complete reassembly equivalence.

### Reference implementations and evidence

[3] MAME, Senjyo-family hardware driver: https://github.com/mamedev/mame/blob/master/src/mame/tecmo/senjyo.cpp

[4] MAME, SN76496-family sound implementation: https://github.com/mamedev/mame/blob/master/src/devices/sound/sn76496.cpp

[5] Supplied original unencrypted starforc reference archive, MAME attract recording starforce_auto.zip and sound captures captures_v02.zip; user’s comparison screenshots and play-testing observations. Final standalone Python source, decoded assets and 75-test suite. The atlas and diagrams in this paper were generated from those assets and native routines; development measurements are distinguished from new checks.

### Rights and attribution

The original game, artwork, logo, music and sound remain the property of their respective rights holders. This is an unofficial educational study, not an affiliated product. Keep original-derived assets and illustrated material private unless authorized to distribute them. Any rights-holder concerns should be promptly reviewed and disputed material removed or amended as appropriate. Such a statement does not itself grant permission or satisfy license requirements.
