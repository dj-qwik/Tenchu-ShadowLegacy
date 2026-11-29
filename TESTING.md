# Testing

## Verification levels (always label results)
- **B — build success**: compiled and linked from a clean tree.
- **A — automated runtime success**: a scripted run (boot gate, replay, screenshot compare)
  passed, with logs.
- **M — manual gameplay verification**: a human played it (the user, on request).
- **U — untested**.

Never upgrade a level without evidence (command, date, log path, commit).

## Reference
DuckStation running the same verified disc images is the behavioral reference (bible §4, §12).
Upstream also uses Beetle PSX oracles; we may use those tools too.

## Planned automated tests
| Test | Phase | Method |
|---|---|---|
| Input verification | 0 | `tools/verify_inputs.py` (done) |
| Repo cleanliness | 0 | `tools/check_repo_clean.py` pre-commit (done) |
| Recompiler unit tests | 0 | psxrecomp ctest via `scripts/toolchain_check.sh` |
| Boot gate | 1/2 | launch runtime, wait for title screen, screenshot via debug server |
| Replay routes | 1/2 | upstream deterministic replays; add our own per mission |
| Screenshot compare | 4 | native-res frames vs DuckStation captures, tolerance-based |
| Save compatibility | 4 | memory card created in one, loaded in the other |
| Mission editor | 4 | T2 create/save/load/play scripted |

## Automated boot/input gate
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\boot_gate.py --exe local\b\tenchu1-RelWithDebInfo\Tenchu_Stealth_Assassins_Recompiled.exe --game games\tenchu1\game.toml --disc "games\tenchu1\disc\Tenchu - Stealth Assassins (USA) (Rev 1).cue" --bios scph1001.bin --out local\reports\tenchu1\run --seconds 260 --interval 4 --window hidden --memcard-dir local\saves\tenchu1-test --inputs tests\inputs\tenchu1_mission1_start.json
```
PASS = process alive for the whole budget, debug server reachable, ≥1 non-blank screenshot,
screenshots change. Input events use `"at"` (wall-clock seconds; drifts 1–2 s between runs) or
`"at_frame"` (guest frame counter; reproducible — prefer it). Menus may ignore very short
presses; a held `set_input` + `clear_input` pair is more reliable. Every screenshot records the
guest frame number. These are smoke tests, not frame-exact deterministic replays. Pad buttons use the PS1 inverted mask (0 = pressed): Start 0xFFF7,
Cross 0xBFFF, Square 0x7FFF, Up 0xFFEF, Right 0xFFDF, Down 0xFFBF.

## Launcher tests
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\launcher_e2e.py tenchu1 --end quit   # clean session
C:\msys64\mingw64\bin\python3.exe -I tools\launcher_e2e.py tenchu2 --end kill   # crash reporting
local\b\launcher\ShadowLegacy.exe --screenshot local\reports\launcher\shots\games.png --page games
```
(`--page`: games, game:tenchu1, game:tenchu2, settings, saves, diagnostics, about; needs
`C:\msys64\mingw64\bin` on PATH.) A `kill` run writes a crash report: move it out of
`local/launcher/crashes/` afterwards so Diagnostics isn't polluted by simulated crashes.

## Results log
| Date | Commit | Test | Level | Result | Evidence |
|---|---|---|---|---|---|
| 2026-11-29 | (first commit) | verify_inputs: T1, T2, BIOS | A | PASS ×3 — 0 bad sectors, hashes match known-good | `local/reports/input_verification.json` |
| 2026-11-29 | (first commit) | check_repo_clean negative test (synthetic `.cue` + fake PS-X EXE header force-added) | A | PASS — both blocked, exit 1 | session log |
| 2026-11-29 | psxrecomp 578bd3b | Recompiler build (MSYS2 GCC 16.2, Release) | B | PASS — 718/718 steps; `psxrecomp-game --help` exit 0 | `local/reports/rc_build.log`, `rc_help.log` |
| 2026-11-29 | T1 9831d33 / fw 578bd3b | T1 generate from disc | B | PASS — 27 shards, 1,012,088 lines, 1,333 dispatch entries | `local/reports/t1/generate.log` |
| 2026-11-29 | T1 9831d33 / fw 578bd3b | T1 runtime build RelWithDebInfo (MSYS2 GCC 16.2) | B | PASS — 403/403, 380 s, links generated game C + SCPH1001 backend | `local/reports/tenchu1/build-RelWithDebInfo.log` |
| 2026-11-29 | same | boot_gate 90 s, no input (`boot3`) | A | PASS — alive 90 s; BIOS LLE intro → game entry at guest frame 666; Sony logo, Activision + Sony Music FMVs, intro FMV; 12 distinct non-blank frames | `local/reports/tenchu1/boot3/` |
| 2026-11-29 | same | boot_gate 200 s + `tenchu1_menu_walk.json` (`menu1`) | A | PASS — title screen, Select Stage (Level 1 "Punish The Evil Merchant"), Items loadout reached | `local/reports/tenchu1/menu1/` |
| 2026-11-29 | same | boot_gate 260 s + `tenchu1_mission1_start.json` (`mission1b`) | A | PASS — Level 1 gameplay loaded (~195 s); character walks/turns on scripted d-pad input; HUD, health 100, ki meter; process stable to end | `local/reports/tenchu1/mission1b/` |
| 2026-11-29 | same + gpu_preference patch | Audio at title menu (KI-012): iGPU 4× default | A | FAIL — 26k–108k underruns/5 s, frames 19.5–31.7 ms | `local/reports/tenchu1/audio1`, `ab1` |
| 2026-11-29 | same | RTX 4050, per-setting menu windows (32 s) | A | 2×: 0 underruns (16.66 ms); native: 0; 3×: 3,055; 4×: ~20k/15 s | `local/reports/tenchu1/clean_*`, `visible1` |
| 2026-11-29 | same | RTX 4050 + `PSX_INTERNAL_RESOLUTION=2x`, visible window, boot → menus → Level 1 (260 s) | A | PASS — 0 underruns in every phase; min buffer 99 ms | `local/reports/tenchu1/fix_2x_full` |
| 2026-11-29 | 763bb5f | User replay with `play_tenchu1.ps1` (RTX 4050, 2×) | M | PASS — user: "Audio is clean" | user report |
| 2026-11-29 | T2 dab97c4 / fw 578bd3b | T2 generate | B | PASS — 19 files, 18.9 MB, 586 dispatch entries | `local/reports/tenchu2/generate.log` |
| 2026-11-29 | same | T2 build RelWithDebInfo + patch layer | B | PASS — 385 s | `local/reports/tenchu2/build-RelWithDebInfo.log` |
| 2026-11-29 | same | T2 boot_gate 150 s, 2× | A | PASS — RTX 4050; BIOS → game entry at frame 641; FMVs; 0 underruns | `local/reports/tenchu2/boot1` |
| 2026-11-29 | same | T2 `tenchu2_story_start.json` | A | PASS — prologue, mission select, cutscene, Training Course gameplay with movement; 0 underruns | `local/reports/tenchu2/story2` |
| 2026-11-29 | same | T2 `tenchu2_mission_editor.json` (frame-timed) | A | PASS — Mission Editor → Run Mission → Custom Missions → briefing → mission plays; timer 0:11→0:35 over 24 s wall; 0 underruns | `local/reports/tenchu2/editor8` |
| 2026-11-29 | launcher 0.3.0-dev | `shadow.py` import-bios, import-disc ×2 (+ wrong-disc rejection), config validation, profile add/remove, status, diagnostics | A | PASS — T2 disc offered as T1 rejected with a clear message; invalid graphics_mode refused | session log |
| 2026-11-29 | same | `shadow.py build tenchu2` (incremental) streams `@@progress` and `@@result` | A | PASS — 13 s | session log |
| 2026-11-29 | same | Launcher build (MSYS2 GCC 16.2, ImGui v1.93.0, SDL2) | B | PASS | `local/reports/launcher/build.log` |
| 2026-11-29 | same | Launcher `--screenshot` of all 6 pages | A | PASS — reviewed visually (kanji, fonts, theme, real save files listed) | `local/reports/launcher/shots/` |
| 2026-11-29 | same | `tools/launcher_e2e.py tenchu1 --end quit` | A | PASS — game up in 1.3 s, frame captured, clean exit recorded ok:true | `local/reports/launcher/e2e/tenchu1_quit.json` |
| 2026-11-29 | same | `tools/launcher_e2e.py tenchu2 --end kill` | A | PASS — forced kill reported ok:false with crash report written | `local/reports/launcher/e2e/tenchu2_kill.json` |
| 2026-11-29 | same | Classic mode → runtime "internal resolution Native … 1x" | A | PASS | `local/launcher/last_run_tenchu1.log` |
| 2026-11-29 | launcher 0.3.1-dev (redesign) | Screenshots of all pages at 1672×941, plus Games at 1280×720 and without art | A | PASS — reviewed; blended against the mockup to check alignment | `local/reports/launcher/shots/final_*`, `v2_overlay.png` |
| 2026-11-29 | same | `launcher_e2e.py tenchu2 --end quit` / `tenchu1 --end kill` | A | PASS / PASS | `local/reports/launcher/e2e/` |
| 2026-11-29 | DuckStation 0.1.11894 | Reference emulator boots T1 disc (portable mode) | A | PASS — reached Activision FMV at 30 s | session log |
| 2026-11-29 | psxrecomp 578bd3b | Recompiler ctest | A | PARTIAL — 370/393 pass, 5 fail, 18 not run (see KI-005); executed in this run, no cache | `local/reports/rc_ctest.log` |
