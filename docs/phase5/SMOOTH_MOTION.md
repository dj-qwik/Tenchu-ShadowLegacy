# Smooth motion (60+ FPS presentation) for Tenchu 1 and 2

Status: implemented 2026-11-30, experimental, off by default (Launcher Settings → Enhanced →
"Smooth motion (60+ FPS)"). Automated verification below; manual play pending.

## What it is, and what it is not
Both games run their logic at **30 frames per second** (measured: 29.9-30.0 flips/s in
gameplay; the display runs at 59.94 Hz and each game frame is shown for two VBlanks). True
60 Hz logic would change game timing (bible §6), so we do not touch it.

Instead the pinned framework's Smooth motion (frame generation, `[video] frame_generation`,
framework `docs/FRAME_GENERATION.md`) draws **in-between frames on the render thread from data
already recorded**. It replays the previous game frame's draw list from a camera fitted between
the two real frames. No game code runs again, nothing is rolled back, and the real frames are
unchanged. The number of in-between frames follows the display: one on a 60 Hz screen
(60 FPS), up to four on this 165 Hz laptop. Cost: up to 1/2 of a game frame of extra latency
(17 ms at 60 Hz), as for any interpolation.

## What it took
Turning it on did nothing in Tenchu (`generated` stayed 0). Two framework defects blocked it,
both fixed in our patch layer without modifying the pinned submodule:

1. **A sync point every frame.** Tenchu writes GP1(08h) (display mode) every game frame with
   the same value (libgpu `PutDispEnv`). The runtime treats every write as a mode change; with
   the render thread on that is a sync point (`display_mode_changed`, 30/s), which hands the
   GL context to the emulation thread and discards Smooth motion's frame lists.
   Fix: `patches/common/display_mode_dedupe.c`, linked with
   `-Wl,--wrap=gr_display_mode_changed`, forwards the hook only when the mode really changed
   (read side-effect free via `gpu_observer_video_state`). The hook's only consumers are the GL
   backends' 24-bit upload policy (also re-evaluated on every draw) and that sync, so skipping
   an unchanged rewrite changes nothing guest-visible. Sync points in gameplay: 30/s → 0.
2. **A stale display buffer.** Smooth motion learns display buffers from presents and keeps up
   to four. Tenchu's menus present a 640×478 interlaced buffer at (0,2) that contains both
   320×240 gameplay buffers (y = 0 and y = 240), so every later draw was attributed to it and
   no frame list ever matched a flip (`noplan_why` "newer list is another buffer" / "display
   size changed 640x478@0,2 -> 320x240@0,0"). Fix: `patches/common/fg_buffer_patch.cmake`
   builds a patched copy of the framework's `gpu_gl_renderer.c` in the build tree (the
   submodule stays clean) that forgets remembered buffers a newly learned one overlaps.
   Configuration fails if the patched text is not found, so a framework bump re-checks it.

Both defects are upstream issues worth reporting to PSXRecomp.

## Launch wiring
`tools/shadow.py`: `smooth_motion = on` (Enhanced) sets `PSX_RENDER_THREAD=1` and
`PSX_FRAME_GEN=1`; otherwise `PSX_FRAME_GEN=0` (Classic always). Method: `redraw` (the
framework default; `reprojection` is tuned for Ridge Racer and not used).

## Verification
See TESTING.md (2026-11-30 rows) for the commands; summary:
- **Generation runs** (`tools/fg_probe.py`, 10 s gameplay windows, 2x, 165 Hz panel):
  T1 Level 1: 30.0 game frames/s → 29.5 real + 132.7 generated presents/s; 0.5 rejections/s.
  T2 Training Course: 29.9 → 25.3 real + 114.2 generated/s; 4.5 rejections/s ("few inliers":
  the camera fit fails, that game frame is shown without in-betweens).
- **Images** (`tools/fg_shots.py`, present-shot bursts): generated frames step smoothly
  between the real ones; no tears or holes seen in T1 or T2 bursts.
- **Game state** (`tools/replay_check.py play`): all three routes in sync, 0 RAM pages, with
  the two fixes and Smooth motion off, and again with `PSX_RENDER_THREAD=1 PSX_FRAME_GEN=1`
  (headless fast replays exercise the path; generation itself only draws from surplus).
- **Everything together** (T2 Training Course, 16:9 + PGXP + Smooth motion, 20 s): 29.9 game
  frames/s → 23.3 real + 105.0 generated presents/s; 6.6 rejections/s. Generated frame clean
  with wide view, corner HUD and PGXP. `local/reports/tenchu2/fg_all*`.

## Tools
- `tools/fg_probe.py` — `frame_gen` and `render_thread` counters over a replay window
  (`--off` for the baseline).
- `tools/fg_shots.py` — present-shot bursts of real (`r`) and generated (`g`) frames.
