# Stick dead zone and vibration (Phase 5, 2026-11-30)

Launcher → Settings → Controls: **Stick dead zone** (0–30%, default 10%) and **Vibration**
(Off, 25/50/75%, Full). One setting for both games.

## Dead zone
The runtime already supports a stick dead zone: raw SDL travel inside it reads as centred,
and the rest is rescaled. Its value comes from `settings.toml [controller]` next to the executable,
over `game.toml` and `input.ini`. The launcher writes `deadzone` and `p1_deadzone` there at each
launch (`shadow.py apply_input_map`), because a per-player value would otherwise win. Other
keys and tables are kept. 10% = 3277 raw units = the runtime's own default, so an untouched
setting changes nothing. It applies to Tenchu 2's analog sticks and to Tenchu 1, whose
digital pad folds the left stick onto the D-pad past the same threshold.

## Vibration
The runtime forwards the game's DualShock motor commands to the host pad and has no strength or
off setting. `patches/common/pad_host.c` is linked with `-Wl,--wrap=SDL_RumbleGamepad`. The
runtime's default SDL3 backend maps its `SDL_GameControllerRumble` calls onto that function, so
both motor speeds pass through the wrap and are scaled by `SHADOW_RUMBLE`, which the launcher
sets. 100 passes them through unchanged. Only the host pad's output changes; the game's pad
protocol, timing and RAM are untouched. Tenchu 1 presents a digital pad (no motors), so only
Tenchu 2 vibrates.

## Test pad
For verification without a person, `pad_host.c` also wraps `SDL_Init`. When
`SHADOW_TEST_VPAD=<raw left-stick X>` is set (the launcher never sets it), an SDL virtual gamepad
is attached with that stick value. Its rumble callback adds to mod counters
(`shadow.test.vpad_rumble_*`, TCP `mod_counters`). The runtime opens it like a real pad.

## Verification (2026-11-30)
- Unit tests (`tools/test_shadow_controls.py`, 9/9): percent → raw units (10% = 3277, the
  runtime default), a runtime-written `settings.toml` keeps its tables, a created file puts
  `settings_format` before `[controller]`.
- Dead zone, Tenchu 2, virtual pad, launcher-written `settings.toml`, `pad_status` stick X:
  raw 5000 at 10% → 135 (passes); 5000 at 20% → 128 (held); 0 at 10% → 128; 1500 at 0% → 133
  (inside the default dead zone, passes only at 0%). The runtime logged "opened controller for
  slot 1: Shadow Legacy test pad". (A) `local/reports/tenchu2/dz_e2e/result.json`.
- Vibration, Tenchu 2 story replay (the game drives the large motor to 126 twice), virtual pad:
  Full → 2 rumbles reached the pad, large-motor sum 64,764 (= 2 × 126 × 257, unchanged);
  50% → 32,382 (exactly half); Off → none reached the pad. The game's own motor commands were
  identical in all three runs. (A) `local/reports/tenchu2/rumble_e2e/`, `rumble_trace/`.
- Real controller: not checked here (the DualSense was off). Pending the user (M).
