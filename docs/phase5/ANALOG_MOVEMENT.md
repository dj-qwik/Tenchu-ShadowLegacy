# Direction-based (analog) movement (2026-12-01, maintainer request)

Launcher → Settings → Controls → **Left stick**: "Tank (original)" (default) or "Direction
(experimental)". With Direction, the character runs the way the left stick points, relative to
the camera (stick up = away from the camera, right = screen right), in both games. Off, nothing
is registered and the games run their original controls. `SHADOW_ANALOG_MOVE=1`.

## How each game moves (reverse engineering, read-only)
- **Tenchu 1** (MAIN.EXE, `gp` = `0x80095340`) uses tank controls. Live probes with scripted
  presses: the game's pad word `gp+0x812` (Up `0x1000`, Down `0x4000`, Left `0x8000`); player
  state `gp+0x824` (`0x501` stand, `0x600` run, `0x505` turn in place at ~1,500 units/s,
  `0x602` step back); the player's rotation record pointer `gp+0x818`, facing at +2
  (4096 per turn). Running moves along facing − 2048 in atan2(dx, dz) terms (0 = toward −Z),
  checked against the movement vector (2775 measured vs 2774 computed). Writing the facing
  while standing changed the next run's direction as predicted. During a dash the direction is
  locked (a write mid-dash had no effect).
- **Tenchu 2** (GAME.EXE `gp` = `0x8008C8AC`, TRIAL.EXE `0x8008908C`) already reads its pad
  relative to the **live** camera. Holding Left turned the character toward the camera's left,
  and since its follow camera swings behind the character, a held direction keeps chasing the
  camera: the character runs in circles. Its facing (player object at `gp+0x748`, +0x28) is
  rebuilt every frame from several per-frame copies, so writing it has no effect. Found with
  write traces (`wtrace`) on the camera eye and the facing copies.

## What the option does (`patches/common/modern_camera.c`, `right_stick_look.c`)
- The look-at wrap (the same one the orbit camera uses, registered for either option) records
  the game camera's forward direction every frame (target − eye of the camera record).
- A title pad transform (offline play only: never under replay, netplay or a debug override)
  reads the left stick. When it leaves the dead zone (~31% of travel) it **latches** the
  camera direction and keeps it until the stick returns; orbit-camera turns are added on top.
  Without the latch the follow camera keeps moving the goal and the character spins
  (seen in the first live run).
- **Tenchu 1:** the game is sent "forward" only (D-pad directions released), and the facing is
  turned toward the stick's world direction (up to 250 units per 30 Hz call, ~1.8 turns/s)
  in the look-at wrap, only in states `0x501` / `0x600` / `0x505`. Other states (climbing,
  hanging, attacks, the dash) are left to the game.
- **Tenchu 2:** nothing is written. The game's analog stick is given the latched world
  direction re-expressed in the live camera's frame, so the game's own camera-relative
  movement goes where the player points even while the camera swings.
- L1 held (look mode) or the right stick pushed (Tenchu 2 right-stick look) pass the pad through.

## Verification (2026-12-01, live play with the SDL virtual test pad)
Scripted menus into Tenchu 1 mission 1 and the Tenchu 2 Training Course, then the virtual left
stick on a schedule (`SHADOW_TEST_VPAD_SCRIPT`, verification only), sampling over TCP.
- Tenchu 1: right, down (toward camera), up-left and up each hold one facing and run straight
  until a wall (e.g. right → 3801 throughout, up → 1221); screenshots show "right" turning
  toward the screen's right. Before the latch, sideways input made the facing jump around.
- Tenchu 2: right ran 15,000 units straight toward screen right; down ran straight back toward
  the camera; up-left and up ran the expected way, apart from turns forced by terrain and a slope.
  Before the fix, holding a direction left the character turning on the spot.
- Replays with the option on: see TESTING.md.
- Not checked: feel on a real controller, every special move/state, keyboard (the option is
  for the left stick only), the Mission Editor (TRIAL.EXE) live.
