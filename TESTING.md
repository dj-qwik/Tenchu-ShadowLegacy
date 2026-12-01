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

## Phase 5 results (2026-11-29)
| Test | Level | Result | Evidence |
|---|---|---|---|
| T1 Level 1, 2x, baseline vs FXAA+bilinear | A | Both 16.682 ms frames; bilinear smooths textures, HUD sharp | `local/reports/tenchu1/enh_base/hires.png`, `enh_fxaa_bil/hires.png` |
| T1 `[video] aspect_ratio = "16:9"` only | A | Not engaged: wide_frames=0 (needs title plugin) | `local/reports/tenchu1/ws1`, `ws2` |
| Launcher Enhanced options + e2e launch | A | PASS; invalid AA value rejected | `local/reports/launcher/shots/v7_settings.png` |

## Deterministic replays
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\replay_check.py play                 # every replay in local/replays/<game>/
C:\msys64\mingw64\bin\python3.exe -I tools\replay_check.py record tenchu1 NAME --inputs tests\inputs\X.json --frames N
C:\msys64\mingw64\bin\python3.exe -I tools\replay_parts.py play <exe> <game> <replay> out.log   # per-checkpoint partitions
C:\msys64\mingw64\bin\python3.exe -I tools\replay_parts.py diff a.log b.log                   # first differing checkpoint
```
Replays are only comparable within one build flavour: recordings from a no-shard build live in
`local/replays/_preaot/` (KI-018). Re-record after an intended behaviour change.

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
| 2026-11-29 | replay harness | `tools/replay_check.py play` (3 replays recorded on the pre-AOT build) | A | PASS ×3 — in_sync, 0 RAM pages differ (T1 15,000 frames/251 digests; T2 editor 15,500/259; T2 story 17,400/291); A/V digests differ (KI-017) | `local/reports/replays/summary.json` |
| 2026-11-29 | T1 + AOT shard | AOT static audit | A | PASS — 6 recipes, 42,192 variants, all guards match original bytes | `games/tenchu1/generated/AOT_STATIC_AUDIT.json` |
| 2026-11-29 | T1 + AOT shard | boot_gate boot→Level 1 (262 s, 2×) with dirty_ram_stats/overlay_loader_status | A | PASS — interpreter 339,520 insns (was ~1.5 G for a title-only run), 107,196,302 static hits, 0 underruns, gameplay renders and moves | `local/reports/tenchu1/aot1/` |
| 2026-11-29 | T2 | AOT static audit (with MENU.EXE) | A | PASS — 6 recipes, 55,591 variants | — |
| 2026-11-29 | T2 + AOT incl. MENU | story / editor routes | A | FAIL (perf) — intro at ~7-8 fps, 4.3 M / 8.1 M underrun samples (KI-019) | `local/reports/tenchu2/aot_story`, `aot_editor` |
| 2026-11-29 | T2 + AOT (GAME/TRIAL/SAVE) | AOT static audit | A | PASS — 5 recipes, 46,663 variants | `games/tenchu2/generated/AOT_STATIC_AUDIT.json` |
| 2026-11-29 | T2 + AOT (GAME/TRIAL/SAVE) | story (300 s) / editor (262 s) routes | A | PASS — full speed (frame 17,643 at 300 s), 26–33 M static dispatches, one 0.09 s underrun blip at MENU load (KI-020) | `local/reports/tenchu2/aot2_story`, `aot2_editor` |
| 2026-11-29 | DuckStation 0.1.11894 | Reference emulator boots T1 disc (portable mode) | A | PASS — reached Activision FMV at 30 s | session log |
| 2026-11-29 | psxrecomp 578bd3b | Recompiler ctest | A | PARTIAL — 370/393 pass, 5 fail, 18 not run (see KI-005); executed in this run, no cache | `local/reports/rc_ctest.log` |
| 2026-11-29 | T1 widescreen (derived config, 16:9) | boot_gate Level 1 with `screenshot_wide_hires` (`ws3`) | A | PASS — native-wide 1704×960 frames at 4×; world fills 16:9 at correct proportions; HUD stays at 4:3 positions; FMV/briefing pillarboxed | `local/reports/tenchu1/ws3/` |
| 2026-11-29 | T1 AOT shard rebuilt with widescreen sites | AOT static audit | A | PASS — 42,192 variants (unchanged); `psx_ws_*` helpers emitted at the listed sites | `local/reports/tenchu1/aot_static.log` |
| 2026-11-29 | same | Replay `boot_to_level1_aot` under derived **4:3** config | A | PASS — in_sync, 15,000/15,000 frames, **0 RAM pages differ** (sites are identity at 4:3) | `local/reports/replays/tenchu1_boot_to_level1_aot_derived43.json` |
| 2026-11-29 | same | Replay under derived **16:9** config + digest parts (`replay_parts.py`) | A | Cycles, clock/IRQ and timers identical at all 251 checkpoints; RAM differs from ~frame 8,580, CPU regs from ~11,400; 12 pages at end. Attributed to widened on-screen tests (KI-021). Variants a–d (no fragment / gte / gate / full) give identical digests | `local/reports/replays/parts_t1_*.log` |
| 2026-11-29 | same | Frame-matched A/B (`tools/ws_ab.py`) margin 0 vs widened, 28 frames over walk + turn; margin 300 stress | A | No edge differences (only ±1-frame character jitter); draw-command counts equal within jitter. Map is a fixed 5×3×5 block neighbourhood (no FOV cull) — black "staircase" edges are draw distance, present in 4:3 too | `local/reports/tenchu1/ab_*`, `ab2_*` |
| 2026-11-29 | launcher | Settings page with Aspect ratio; `config set aspect_ratio 21:9` rejected; `launcher_e2e.py tenchu1 --end quit` | A | PASS — game loaded `shadow.game.toml` (derived 4:3) | `local/reports/launcher/shots/v8_settings.png` |
| 2026-11-29 | T2 widescreen (first shard, object/fade sites only) | story route at 16:9 (`ws1`) | A | FAIL (visual) — gameplay renders wide but map polygons wholly in the revealed strips are missing (black stair-step holes at both edges). Root cause: per-vertex X outcodes (±160) in the world mesh transform | `local/reports/tenchu2/ws1/` |
| 2026-11-29 | T2 shard + outcode sites (`bgez`/`bias_lower`/`bltz`) | AOT audit; frame-matched A/B margin 0 vs widened, 16 frames of Training Course gameplay | A | PASS — 46,663 variants; every pixel difference lies inside the revealed strips (holes filled: ground, walls, grass); centre 4:3 identical | `local/reports/tenchu2/ab_*`, `ab_cmp15750.png` |
| 2026-11-29 | same | Replays under derived **4:3** config (editor, story) | A | PASS ×2 — in_sync, 0 RAM pages (15,500 and 17,400 frames) | `local/reports/replays/tenchu2_*_derived43.json` |
| 2026-11-29 | same | Replays under derived **16:9** config | A | Expected divergence (KI-021): cycles +0, `av` only at checkpoints, end RAM 16 / 25 pages | `local/reports/replays/tenchu2_*_derived169.json` |
| 2026-11-29 | T2 gate `0x800856E8` ∈ {0x8006D8A0, 0x800652FC} | Presentation timeline every 3 s over the story route (`gpu_state.present_native_43`) | A | PASS — title/menus/briefing text 4:3; fly-over panel transitions wide (KI-022); gameplay wide 245–296 s | `local/reports/tenchu2/ws9/` |
| 2026-11-29 | T1 gate `0x80088210` = 0x80031C64 | Timeline every 4 s (`ws10`); Rikimaru and Ayame runs | A | PASS — menus, character select, mission intro, item select 4:3; wide from mission start (~188 s) to end; both characters | `local/reports/tenchu1/ws10`, `gate_riki`, `gate_ayame` |
| 2026-11-29 | — | Concurrency note | — | Running a headless replay and a boot_gate run at once makes both use debug port 4370: boot_gate's inputs took over the replay (`stopped_by_input`). Run them one at a time | — |
| 2026-11-29 | T1 + T2 PGXP hook flavour (`-DSHADOW_LEGACY_PGXP=ON`, `-pgxp` trees) | `build_game.sh` (BUILD_SUFFIX=-pgxp) | B | PASS — T1 821 s, T2 1069 s | `local/reports/<game>/build-RelWithDebInfo-pgxp.log` |
| 2026-11-29 | same | Replays, PGXP off and armed (geometry + perspective; then final incl. CPU mode) | A | PASS ×9 — T1 route and both T2 routes in_sync, 0 RAM pages, in every setting | `local/reports/replays/*_pgxpbuild_*.json`, `*_pgxp_final.json` |
| 2026-11-29 | same | Coverage + frame-matched pairs (`ws_ab.py --geom --shot screenshot_hires`), T1 Level 1 and T2 Training Course | A | PASS — T1 100% precise vertices, 0 mixed triangles; T2 86.8% / 5.37% mixed without CPU mode → 100% / 0.01% with it (shipped). Affine kinks gone on roofs, kerbs, walkways; no seams seen | `local/reports/<game>/pgxp_{off,on,cpu}/`, docs/phase5/PGXP_TENCHU.md |
| 2026-11-29 | same | Replay speed (headless fast) | A | T1: normal 130 s, PGXP off 137 s, armed 151 s (final). T2 editor/story: off 206/238 s, armed 225/266 s | replay logs |
| 2026-11-29 | T2 PGXP armed (final), real-time replay pace, 2x | `ws_ab.py` timestamps over Training Course frames 15000-17100, 4:3 and 16:9 | A | PASS — 59.97 fps (4:3), 59.96 fps (16:9), per-interval min 59.70; 16:9+PGXP coverage 100% vertices, 0.01% mixed, no edge holes | `local/reports/tenchu2/pgxp_final_rt*/` |
| 2026-11-30 | Widescreen HUD anchoring (`hud_anchor.c`), both games | `gpu_census` at 16:9 (T1 frames 11550/13000, T2 16200) with `func_override` + `mod_counters` | A | PASS — wrap reached (T1 33,597 calls, T2 12,842; 0 guard misses); health/ki block in the wide bottom-left corner, item box in the bottom-right, nothing left behind (v1 left one digit of "100" behind; fixed by measuring written packets) | `local/reports/tenchu1/hud_v2/`, `local/reports/tenchu2/hud_v2/` |
| 2026-11-30 | same | Replays 4:3 (T1 + both T2 routes) and 16:9 | A | PASS — 4:3 in_sync, 0 RAM pages ×3. 16:9: same end cycle and same differing-page counts as before the plugin (T1 12, T2 16/25 = KI-021), so the wrap adds no guest change | `local/reports/replays/*_hud43.json`, `*_hud169.json` |
| 2026-11-30 | Smooth motion, stock framework | `fg_probe.py` T1 Level 1 | A | FAIL → root-caused — 0 generated. (1) 30 sync points/s, reason `display_mode_changed` (GP1(08h) rewritten every frame); (2) after fixing that, `noplan_why` "display size changed 640x478@0,2 -> 320x240@0,0" (stale menu buffer) | `local/reports/tenchu1/fg_on{,2,3}/` |
| 2026-11-30 | Smooth motion + `display_mode_dedupe.c` + patched `gpu_gl_renderer.c` | `fg_probe.py` (10 s, 2x, 165 Hz) | A | PASS — T1: 30.0 game fps → 29.5 real + 132.7 generated/s, 0 sync points; T2: 29.9 → 25.3 + 114.2/s, 4.5 rejections/s; T2 16:9+PGXP: 23.3 + 105.0/s | `local/reports/<game>/fg_on4`, `fg_on`, `fg_all` |
| 2026-11-30 | same | `fg_shots.py` bursts (T1 11560/13000, T2 15600/16800, T2 all options) | A | PASS (visual) — in-between frames step smoothly; no tears/holes seen; HUD stable | `local/reports/<game>/fg_shots/`, `fg_all_shots/` |
| 2026-11-30 | same | Replays ×6: all routes with the fixes (smooth off), then `PSX_RENDER_THREAD=1 PSX_FRAME_GEN=1` | A | PASS — in_sync, 0 RAM pages every run | `local/reports/replays/*_fgpatch_off.json`, `*_fg_on.json` |
| 2026-11-30 | T1 draw distance, attempt 1 (RAM code rewrite) | `fn_callers` on the block renderer 0x8005B3A0 | A | FAIL — 72 block draws off and on: statically compiled code ignores rewritten RAM words | `local/reports/tenchu1/dd_blocks_*` |
| 2026-11-30 | T1 draw distance, `[mod_immediate]` group 7 + fog pre-hook (final: axis 32,767, depth 30,001, budget 32,767, DQB ×6/7) | AOT regen + build; `gpu_census` captures off/on; counters | B + A | PASS — switch emitted at 5 sites; selector 1 at activation; farther ground/alley visible with dark edges (11550, 13000), wall view unchanged (14500) | `local/reports/tenchu1/dd_on4/`, docs/phase5/DRAW_DISTANCE.md |
| 2026-11-30 | same | Replays off (×3) and on (T1); `fg_probe` speed on | A | Off: in_sync ×3, 0 RAM pages. On: same end cycle, 19 RAM pages differ (expected). Speed on: 29.94 game fps | `local/reports/replays/*_dd_off.json`, `*_dd_on.json`, `local/reports/tenchu1/dd_speed/` |
| 2026-11-30 | User play-test report: wall chunks vanish near the camera | Burst (`fg_shots`) with the user's settings vs original; frame-by-frame `ws_ab` (display buffer) with all features, render thread on/off, Smooth motion on/off | A | Hole only in Smooth-motion composed frames (real frame f4495); none in the game's display buffer in any configuration; none with original settings → Smooth motion (KI-024) | `local/reports/tenchu1/bug_walls*`, `hole_user`, `hole_rt`, `hole_fg` |
| 2026-11-30 | Launch env + controller map | `launch_args` env (both games) and `apply_input_map` on a copy of input.ini | A | PASS — `PSX_GAME_MODE=1`; managed lines written; Off restores the original byte-for-byte; idempotent | scratchpad check |
| 2026-11-30 | KI-024 diagnosis: draws vs flips (counters in our patched `gpu_gl_renderer.c`) | `fg_probe.py` T1 12700-13300 (user settings and original), T2 15000-15800 (16:9+PGXP) | A | Every gameplay draw lands in the buffer just flipped to, after its second VBlank (`sl_cnt` displayed-before-dup 0, displayed-after-dup ~490/frame, other buffer 0); buffers learned correctly (0,0 / 0,240). The flip-time lists are complete; in-between frames read the live surface the game is redrawing | `local/reports/tenchu1/ki024_probe_*`, `local/reports/tenchu2/ki024_probe_fix` |
| 2026-11-30 | KI-024 fix: flip-time copy seeds in-between frames (`fg_seed.inc.c`) | `fg_probe.py` (same windows) | A | PASS — seeded from the copy: T1 1,676/1,676, T2 1,497/1,497, 0 fallbacks; of these 554 (33%) / 507 (34%) were drawn after the game had started redrawing the buffer (the ones exposed before). Rates unchanged: T1 ~134 generated/s, T2 23.5 real + 106 generated/s | same |
| 2026-11-30 | same | `fg_shots.py` bursts T1 12950/13300/13700/14100 (16:9+PGXP+Far), T2 14800/15300/16300; hole metric (black in an in-between frame, lit in both real neighbours) | A | PASS — unfixed build: T1 b13300 #17 with black edge strips (2,585 px); fixed: worst 193 scattered px, present unfixed as well. Defect is timing-dependent (1 in ~50 frames before); `SHADOW_FG_SEED=0` A/B samples showed none either way, so the counters are the evidence. No enemy on either route: trails covered by mechanism, not an image | `local/reports/tenchu1/ki024_move*`, `ki024_ab_*`, `local/reports/tenchu2/ki024_ab_*` |
| 2026-11-30 | same | Replays ×6 (`replay_check.py play --config-name shadow.game.toml`), then with `PSX_RENDER_THREAD=1 PSX_FRAME_GEN=1` | A | PASS — all 3 routes in_sync, ram_diff 0, both ways | `local/reports/replays/ki024_replays.txt`, `*_ki024_fg_on.json` |
| 2026-11-30 | T2 draw distance "Far" (`draw_distance.c` T2 wraps; `SHADOW_DRAW_DISTANCE=1`) | `replay_check.py play tenchu2` off and on; `ws_ab.py` frames 13300-17000 original vs Far (shots, RAM 14000/17000); `fg_probe.py` 14000-16100 off vs on | A | PASS — off: 2/2 in_sync, 0 pages. On: editor route in_sync (TRIAL.EXE untouched); story route same end cycle, 24 RAM pages (draw packets/fog). Player, pose, HUD, camera identical in all 6 matched frames (16300 pixel-identical); stairs/fence beyond the old limit drawn at 14800/15300. 26.13 vs 26.11 game frames/s. Rejected variants recorded in DRAW_DISTANCE.md (global scaling changed gameplay; map-selection wrap lost a near hill) | `local/reports/tenchu2/dd_final*`, `dd_ab_off/`, `dd_cmp_final/`, `local/reports/replays/*ddfinal*` |
| 2026-11-30 | T2 briefing transitions (GAME.EXE wide only while its HUD is drawn; native-scene predicate) | scratch `ws_timeline.py` (gpu_state `present_native_43` over the 16:9 story and editor replays, canonical shots every 90 frames); `replay_check.py play tenchu2` at 4:3 and 16:9 | B + A | PASS — before: fly-over 13077–13592 wide + 10 flickers 12752–14288; after: 4:3 unbroken to 14294, wide unbroken to 17300; editor 4:3 to 13252 then wide. 4:3: both in_sync, 0 pages. 16:9: story 25 pages / editor 16, end cycles 9,822,516,480 / 8,750,004,480 — identical to before the change | `local/reports/tenchu2/brief_before/`, `brief_after/`, `brief_after_editor/`, `local/reports/replays/*brief*` |
| 2026-11-30 | Distant textures (mipmap emulation + anisotropic taps, `PSX_TEXTURE_LOD`/`PSX_ANISO`) and 5K/8K internal resolution | `shadow.py launch_args` mapping (Enhanced off/mipmap/16x/invalid, Classic forced off); launcher build; `ws_ab.py tenchu1` frames 11400/11520 LOD off vs 16x; `replay_check.py play --tag lod16` with 16x on; `ram_probe.py` T1 route at `PSX_INTERNAL_RESOLUTION=8k` vs 2x | B + A | PASS — 16x changes 0.01% / 0.47% of pixels (>8 levels), concentrated in the mid-distance floor band (rows 120–180 of 480); all 3 replays in_sync, 0 RAM pages. 8K: 18x surfaces allocated, route plays to f11927 with no error at the same wall-clock pace as 2x (306 s); dynamic resolution may step the scale down under load, so true 8K frame rate is not measured (U) | `local/reports/tenchu1/lod_off/`, `lod_a16/`, `ir_8k/`, `ir_2x/`, `local/reports/replays/*lod16*` |
| 2026-12-01 | Master volume (`SHADOW_VOLUME` → runtime `host_volume_set` at first `SDL_Init`) and stick sensitivity (`SHADOW_STICK_SENS`, `pad_host.c` `--wrap=SDL_GetGamepadAxis`) | `tools/test_shadow_controls.py`; builds T1/T2/launcher; scratch `sens_e2e.py` (virtual test pad, real DualSense hidden with `SDL_GAMECONTROLLER_IGNORE_DEVICES`, `pad_status`), `vol_e2e.py` (`audio_wav` SPU tap vs host tap, BIOS boot chime, 100% vs 40%); `replay_check.py play` with `SHADOW_STICK_SENS=200 SHADOW_VOLUME=40`; launcher `--page settings`, `--auto show:controls` | B + A | PASS — 10/10. Stick X at 10% dead zone, raw 8000: 100% → 148, 200% → 169, 50% → 131 (as computed); raw 2000 at 200% → 128 (dead zone keeps its size); full tilt at 50% → 255. Volume: host peak 17,976 → 7,190 at 40% (0.400) in both games, SPU output identical across runs. Replays 3/3 in_sync, 0 pages. Real controller feel and audible volume: pending (M) | `local/reports/tenchu2/sens_e2e/`, `local/reports/tenchu{1,2}/vol_e2e/`, `local/reports/launcher/shots/*_5cd.png` |
| 2026-11-30 | Stick dead zone + vibration strength (`settings.toml [controller]`, `pad_host.c` `--wrap=SDL_RumbleGamepad`/`SDL_Init`) | `tools/test_shadow_controls.py`; builds T1/T2/launcher; scratch `dz_e2e.py` (SDL virtual test pad `SHADOW_TEST_VPAD`, `pad_status`), `rumble_e2e.py` (T2 story replay, `SHADOW_RUMBLE` 100/50/0, `PSX_RUMBLE_TRACE`, `mod_counters`); `replay_check.py play` T2 ×2 + T1 | B + A | PASS — 9/9. Dead zone: 5000 raw → X 135 at 10%, 128 at 20%; 1500 → 133 at 0%. Vibration at the pad: Full 64,764 (unchanged), 50% 32,382, Off none; game's commands identical. Replays in_sync, 0 pages (3/3). Real DualSense not tested (was off) | `local/reports/tenchu2/dz_e2e/`, `rumble_e2e/`, `rumble_trace/`, `local/reports/replays/*padhost*` |
| 2026-11-30 | T2 Mission Editor widescreen (TRIAL HUD wrap + world-scene predicate, package `shadow.widescreen`) | `build_game.sh tenchu2`; `ws_ab.py` 16:9 editor route frames 12500/13300/13600/14700/15300; `replay_check.py play tenchu2 --config-name shadow.game.toml` (4:3) and `mission_editor_aot --config-name shadow.game.16x9.toml`; state-word search: `ram_probe.py` dumps ×5, write trace of `0x800856E8` (story), `fn_callers.py` on TRIAL `0x800182A8` | B + A | PASS — briefing 4:3 (no wide surface), gameplay 852×480 wide with corner HUD and centred timer. 4:3: both routes in_sync, 0 pages. 16:9 editor: 16 RAM pages, end cycle 8,750,004,480 — identical to the 16:9 runs before the change (`_hud169`, `_derived169`), so the guest is untouched | `local/reports/tenchu2/ws_editor_on/`, `ed_state/`, `ed_hud_callers/`, `gate_wtrace/`, `local/reports/replays/*wsed*` |
| 2026-11-30 | Button remapping (launcher Settings → Controls; `shadow.py controls`, `apply_input_map`) | `tools/test_shadow_controls.py`; launcher build + `--auto show:controls` / `bind:keys:cross` screenshots; scratch e2e: remapped files written into each build dir (originals restored), game started windowed with `--debug-port`, real key presses (SendInput scancodes), `pad_status`; launcher started waiting on keys/circle, real Space press, `controls get` | B + A | PASS — 7/7. T1 and T2: Space → Cross, X → none, W → Up, Up arrow → R1 (swap); T2 W also left stick Y = 0. Launcher bound Space (first run bound the Alt tap used to focus the window → Alt/Windows keys now ignored, focus loss cancels; rerun PASS). Controller remap: no physical press possible here (U) | `local/reports/tenchu{1,2}/remap_e2e/result.json`, `local/reports/launcher/shots/controls_*.png` |
| 2026-11-30 | T2 right-stick look (pad transform plugin `shadow.right_stick_look`, package `shadow.controls`) | Unit harness (5 cases: rest, drift, full right, up-left, digital); `build_game.sh tenchu2 RelWithDebInfo`; `gpu_census.py` with `SHADOW_RIGHT_STICK_LOOK=1`; `replay_check.py play tenchu2 --tag rsl` with the same env | B + A | PASS — 5/5; built, package staged to `mods/bundled/shadow.controls`; counter `shadow.right_stick_look.registered` = 1; both routes in_sync, ram_diff 0 (transform is inert under replay by design). In-game feel: pending (user) | `local/reports/tenchu2/configure-RelWithDebInfo.log`, `rsl_census/`, `local/reports/replays/*aotrsl.json` |
| 2026-11-29 | Controller default (`p1_device = "auto"`) | SDL probe with the runtime's hints; launch both games as the launcher does; user pressed buttons during a 90 s T1 window | A + M | PASS — SDL lists "DualSense Wireless Controller" (PS5 type, rumble). Both games log `opened controller for slot 1: DualSense Wireless Controller`. T1 `pad_status`: Cross, Circle, Square, Triangle and Up/Down/Left/Right (left stick folded to D-pad, digital pad) | scratchpad probe; GAME_COMPATIBILITY.md |
