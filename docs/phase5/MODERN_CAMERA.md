# Optional orbit camera (Phase 5 item 5g, 2026-12-01)

Launcher → Settings → **Right stick** (below Master volume): "Orbit camera (Enhanced, experimental)".
Off by default: the default stays "Look around" (the original first-person look). In Classic,
"Orbit camera" falls back to "Look around", so Classic's view is never changed.

## How the games build their view (reverse engineering, read-only)
- The view matrix of Tenchu 1 was found in RAM by searching for orthonormal 3×3 blocks in Q12
  that change while the camera turns (`0x800C40E8`, copy `0x800C4128`). A write trace
  (`tools/ram_probe.py --wtrace`) led to its writer, a look-at routine at MAIN.EXE
  `0x80064058`. It takes a camera record {eye x,y,z; target x,y,z; roll} (s32, Y down),
  builds the rotation from eye→target, and stores the matrix and translation.
  `tools/fn_callers.py`: one caller (`0x800311E8`, the camera update), record `0x800B5CD8`,
  about once per two VBlanks.
- Tenchu 2 has the same routine (243 of 244 instructions match after masking addresses):
  GAME.EXE `0x800725D0` and TRIAL.EXE (Mission Editor) `0x8006C198`. GAME calls it three
  times a frame: twice for the camera record `0x80092A48` and once (`0x8004B95C`) with a
  temporary record at the origin that holds only the view direction, apparently for the sky.

## What the option does (`patches/common/modern_camera.c`)
A guarded wrap of the look-at routine (`func_override_add_guarded`, 4 guard words, so other
code at the same address is never touched). Only while the routine runs, the record is turned
by the player's offset and then restored:
- a normal record orbits its eye around the target (the player) by the yaw offset and moves
  its elevation by the pitch offset (clamped between slightly below level and ~75°), keeping
  the distance;
- a record at the origin (direction only) has its direction turned the same way.
The offset follows the right stick (host clock, 2.6 rad/s yaw and 1.2 rad/s pitch at full
tilt, 22% dead zone; up/down inverted at the maintainer's request, 2026-12-01: stick up raises
the camera and looks down); R3 resets it. The game's own camera logic (following,
collision) is untouched and keeps working underneath. Off (or offset 0), the routine runs
unchanged.

Scope and limits:
- Movement is the games' own (forward is the character's facing), so it does not turn with
  the orbited view.
- The orbited eye can pass through walls; the game's camera collision applies to its own eye.
- What the game derives from the view matrix follows the orbited view, so guest RAM differs
  while the camera is turned (draw buffers, matrix copies, and possibly its "on screen" tests,
  as with widescreen, KI-021). Over the test routes the player's path and the game's own
  camera stayed identical and timing was unchanged (below). With the stick untouched, nothing
  changes.
- Controller only (right stick + R3). The keyboard has no orbit keys.
- Tenchu 2 runs the same routine for its briefing fly-over panels; the offset applies there too
  if the stick is moved.

## Verification (2026-12-01)
Right stick driven by the SDL virtual test pad (`SHADOW_TEST_VPAD`, new `SHADOW_TEST_VPAD_RX` /
`_RY`; the user's DualSense hidden with `SDL_GAMECONTROLLER_IGNORE_DEVICES`), real-time replays.
- Orbit: right stick held right turns the view a full circle around the player in T1 (route
  11500–11650), T2 story (15600–15750) and the T2 Mission Editor (13600–13690); HUD
  unchanged. Counters `shadow.camera.calls` / `orbited` confirm the wrap runs.
- Pitch: both directions stop at their limits. After the inversion (same day), stick up
  gives the high view looking down (`local/reports/tenchu1/cam/pitch_inv/`).
- Stick untouched, option on: all three replays in sync, 0 RAM pages.
- Stick held, option on, T1 real-time replay to the end: cycle +0, A/V checkpoints only,
  39 RAM pages differ. RAM dumps with vs without the orbit at T1 frames 12000/13500/14900
  and T2 15000/16200/17300: the game's camera record (eye and player target) is identical
  at every frame, so the player's path and the game camera are unchanged.
- Headless replays (`replay_check.py`) have no controller, so they cannot exercise the orbit;
  the held-stick evidence above is from real-time runs only.
- Not checked here: feel on a real controller, wall clipping in tight spots, and the T2 sky
  (direction-only record) while orbiting (M).
