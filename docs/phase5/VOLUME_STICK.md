# Master volume and stick sensitivity (Phase 5 items 5c/5d, 2026-12-01)

Launcher → Settings → **Master volume** (0–100% in steps of 10, default 100) and Settings →
Controls → **Stick sensitivity** (50/75/100/125/150/200%, default 100 = original). One setting
for both games, available in Classic and Enhanced (both are host-side, not presentation).

## Master volume
The runtime already has a host master volume: a gain applied to the mixed output in its SDL
audio callback, after the SPU (`host_volume_get` in `main.cpp`), adjustable in-game with
numpad +/- and normally set by the framework's own launcher. We run with `--no-launcher`, so
nothing set it and it stayed at 100. `patches/common/pad_host.c` (which already wraps
`SDL_Init`) now calls `host_volume_set(SHADOW_VOLUME)` once, at the first successful
`SDL_Init`, before audio is queued. The launcher passes `SHADOW_VOLUME`. Only the bytes handed
to the host audio device change; the guest SPU, its timing and RAM are untouched.

## Stick sensitivity
The runtime reads each stick axis with `SDL_GameControllerGetAxis` (SDL3 old-name macro →
`SDL_GetGamepadAxis`) and applies its radial dead zone, rescaling the travel outside it to full
range. `pad_host.c` is linked with `-Wl,--wrap=SDL_GetGamepadAxis`. For stick axes (triggers
pass through), it takes the stick's radial magnitude `m` and, outside the dead zone
`dz` (`SHADOW_STICK_DZ`, the same raw value the launcher writes to `settings.toml`):

- travel `t = (m − dz) / (32767 − dz)`, clamped to 1;
- above 100%: `t × sens/100` (full output at 100/sens of the travel);
- below 100%: `t^(100/sens)` (softer near the centre, full tilt still full output);
- the new magnitude `dz + t × (32767 − dz)` keeps the stick's direction.

Inside the dead zone the raw value is returned, so the runtime still centres it: the dead zone
keeps its size at every sensitivity. 100% returns the raw value untouched. It is host input,
the same as tilting the stick more or less; the pad protocol and game timing are unchanged.
Tenchu 1's digital pad folds the left stick onto the D-pad past the dead zone, so there the
setting only moves where a press starts; Tenchu 2's analog sticks get the full curve.

## Verification (2026-12-01)
- Unit test (`tools/test_shadow_controls.py`, 10/10): defaults pass `SHADOW_VOLUME=100`,
  `SHADOW_STICK_SENS=100`, `SHADOW_STICK_DZ=3277`; set values pass through; invalid saved values
  fall back to 100.
- Stick, Tenchu 2, SDL virtual test pad (`SHADOW_TEST_VPAD`; the user's DualSense was connected
  and took slot 1 in the first attempt, so it was hidden with `SDL_GAMECONTROLLER_IGNORE_DEVICES`
  for the test), `pad_status` stick X at the 10% dead zone, raw 8000: 100% → 148,
  200% → 169, 50% → 131, as computed from the formulas above. Raw 2000 at 200% → 128 (inside
  the dead zone, still centred). Full tilt at 50% → 255. (A) `local/reports/tenchu2/sens_e2e/`.
- Volume, both games, `audio_wav` dumps of the SPU output tap and the host tap (bytes handed to
  SDL) during the BIOS boot chime: host peak 17,976 at 100% and 7,190 at 40% (0.400); the SPU
  output is identical in both runs. (A) `local/reports/tenchu{1,2}/vol_e2e/`.
- Replays with `SHADOW_STICK_SENS=200 SHADOW_VOLUME=40`: 3/3 in_sync, 0 RAM pages.
- Not checked here: how it feels with a real controller, and the audible level (M).
