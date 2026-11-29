# Phase 4 — Fidelity plan and status

Goal (bible §10 Phase 4, §12): both games play correctly end to end — every mission,
cutscenes, audio, saves, unlockables, and Tenchu 2's mission editor — with evidence.

## Test layers

| Layer | Tool | What it proves | Level |
|---|---|---|---|
| Boot/route smoke | `tools/boot_gate.py` + `tests/inputs/*.json` | Reaches a screen, stays alive, frames change, audio buffer healthy | A |
| Deterministic regression | `tools/replay_check.py` (PSXRecomp player replays) | Same input → same CPU cycles and RAM as a reference run of an earlier build | A |
| Native-code coverage | `scripts/aot_static.sh` + run report (`psx_last_run_report.json`) | Game code runs natively, not in the fallback interpreter | A |
| Reference comparison | DuckStation (portable) | Behaviour matches a mature emulator on the same disc | A/M |
| Human play | user | Feel, audio by ear, completion | M |

Replays are build artefacts (`local/replays/`, not committed). Re-record after an intended
behaviour change (`replay_check.py record ...`); a divergence after an unintended change is a
regression.

## Native-coverage finding (2026-11-29)

Both titles' boot executables are small loaders that chain-load the real game:

| Title | File | Load address | Size |
|---|---|---|---|
| Tenchu 1 | `TENCHU/MAIN.EXE` (gameplay) | 0x80011000 | 535 KB |
| | `TENCHU/MENU.EXE` | 0x80011000 | 294 KB |
| | `TENCHU/ENDING.EXE` | 0x80011000 | 252 KB |
| | `TENCHU/RUN.EXE` | 0x80110000 | 46 KB |
| Tenchu 2 | `TENCHU2/GAME.EXE` (gameplay) | 0x80012000 | 494 KB |
| | `TENCHU2/TRIAL.EXE` (mission editor) | 0x80012000 | 480 KB |
| | `TENCHU2/MENU.EXE` | 0x80100000 | 224 KB |
| | `TENCHU2/SAVE.EXE` | 0x80190000 | 172 KB |

Upstream statically compiles only the loader (`SLUS_007.06` / `SLUS_009.39`). The loaded
executables overwrite the loader's text (T1 run report: 27 text pages diverged, ~49 M native
dispatches blocked by the text guard), so the game ran on runtime-captured overlay DLLs or the
dirty-RAM interpreter. Fix: our AOT profiles `patches/<game>/aot/overlays.json` (`psx_exe`
method; T1 4 images / 7 recipes, T2 4 images / 6 recipes) compile those executables from the
player's disc into a static shard, linked by `patches/common/inject.cmake`.

### Results
| Title | Recipes | Audited native variants | Excluded data (hash-pinned) | Effect |
|---|---|---|---|---|
| Tenchu 1 | 6 | 42,192 | MENU 0x8004EDB0–EE50, ENDING 0x800468B0–69F0, ENDING tail 0x8004C000+ (declared as extent) | Interpreter work boot→Level 1: ~1.5 G → 0.34 M instructions; 0 audio underruns |
| Tenchu 2 | 5 | 46,663 | TRIAL 0x8007CBE8–0x80089800 (fonts/text/tables); MENU.EXE deliberately excluded (KI-019) | GAME/TRIAL/SAVE native (26–33 M static dispatches per route); routes run at full speed; one 0.09 s audio blip at MENU load (KI-020) |

Each exclusion was found by the pipeline's generated-C audit and confirmed by disassembly (no
returns or stack frames in the range; self-referencing pointer tables). Exclusions only keep
data from being compiled as code; anything excluded still runs correctly via the fallback.

## Mission coverage matrix
Mission names are recorded from the games' own stage-select screens as each route is added.
Columns: reached (A) · completed (A/M) · saved/loaded (A/M) · replay recorded.

### Tenchu: Stealth Assassins
| # | Mission | Reached | Completed | Save/load | Replay |
|---|---|---|---|---|---|
| 1 | Punish The Evil Merchant | A | — | — | `boot_to_level1` |
| 2–10 | (to record) | — | — | — | — |

### Tenchu 2: Birth of the Stealth Assassins
| Campaign / mode | Reached | Completed | Save/load | Replay |
|---|---|---|---|---|
| Rikimaru — The Training Course | A | — | — | `story_training` |
| Ayame / Tatsumaru campaigns | — | — | — | — |
| Mission Editor — Run Mission (Shiunsai's First Test) | A | — | — | `mission_editor` |
| Mission Editor — Edit / create / save / load | — | — | — | — |

## Known limits of automation
Completing missions needs real play (stealth, combat). Scripted inputs reach and exercise
content; completion and feel are confirmed by the user. A memory-card save made during a
human session can be turned into regression coverage by recording a replay of the session
(F12 / launcher recording) and replaying it.
