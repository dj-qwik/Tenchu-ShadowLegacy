# Extended draw distance

Status (2026-11-30): **Tenchu 1 implemented** (experimental, off by default; Launcher Settings →
Enhanced → Draw distance "Far"). **Tenchu 2 not yet**: its engine is different (below).
Automated verification only; manual play pending.

## Tenchu 1: how the original limits distance (MAIN.EXE)
- **Map blocks.** The map is a grid of 16,000-unit blocks. The renderer `0x8003B3E4` turns the
  camera position (`0x800B5CD8`, ÷16000 via the `0x10624DD3` multiply) into a block index and
  visits blocks −2..+2 in X and Z, −1..+1 in Y.
- **Per-block test** `0x8003AC1C`: a block is skipped unless each axis offset from the camera
  is < 30,001 (`slti` at `0x8003AC5C/7C/A4`, |d| via `0x800741B8`) and its camera depth minus
  its radius is < 17,001 (`0x8003ACF0`).
- **Packet budget.** Map drawing stops once 25,600 bytes of packets were used this frame
  (`0x8003B95C`; `0x80064048` returns libgs `GsOUT_PACKET_P` at `0x800C4180`).
- **Fog.** GTE depth cueing to black (FarColor 0). The game sets DQA/DQB once per mission via
  `0x8005B390` (ctc2 a0→DQA, a1→DQB). Mission 1 values: H 300, DQA −32500, DQB 0x02F282E0, so
  fog begins at depth ~12,900 and reaches black at ~19,600.

## What "Far" changes
- **Distance tests**, through the framework's guarded mod immediates
  (`patches/tenchu1/draw_distance.toml`, group 7): axis limit 30,001 → 32,767 (the largest
  16-bit `slti` immediate), far depth 17,001 → 30,001, packet budget 25,600 → 32,767 bytes.
  The instruction bytes stay original; the native code switches on the selector, which
  `patches/common/draw_distance.c` sets during offline activation only when the launcher asked
  for it (`SHADOW_DRAW_DISTANCE=1`). Selector 0, the default at every session start, is the
  original code.
- **Fog**, by a guarded pre-hook on `0x8005B390`: DQB × 6/7, so the fog runs from ~15,100 to
  black at ~25,000 (≈ +27% visible distance).
- **Not changed: the ±2 block radius.** Radius-3 blocks start 40,000 away on an axis, beyond
  any 16-bit compare, so widening the loop gains nothing. Because the radius ends the map
  between ~24,000 and ~40,000 along an axis, the fog must reach black by ~25,000. Pushed to
  ~31,000 (DQB × 3/4) the hard block edges showed.

## What it took (dead ends kept for the record)
1. Rewriting the instruction words in RAM (`psx_mod_write_code_word`) does nothing for
   statically compiled code: it keeps running its native translation (72 block draws either way).
   The framework's `[mod_immediate]` exists for exactly this case.
2. Widening the loop to ±3 alone changed nothing (the per-block test rejected the new blocks).

The package `shadow.draw-distance` (`patches/common/mods/…`, staged into
`<exe>/mods/bundled` by `inject.cmake`) is what lets the activation callback run.

## Tenchu 2 (open)
GAME.EXE leaves the GTE depth cue at the libgte defaults (DQA −4194, DQB 1.25, FarColor 0), and
none of Tenchu 1's constants (30,001 / 17,001 / 0x6401) occur. It uses the same 16,000-unit grid
(÷16000 at 14 sites, e.g. `0x8004A2F4`..`0x8004A4C8` snaps to block centres ±8000), but its draw
limit has not been located yet.

## Verification (2026-11-30, automated)
- Native code contains the selector switch at all five sites (`overlays_static_0000.c`,
  `switch (psx_mod_immediate_select(7u))`); AOT audit 42,192 variants, all guards match.
- Counters with Far on: `shadow.draw_distance.selected` 1 at activation; fog scaled at
  mission load.
- Frame-matched captures (16:9, frames 11550 / 13000 / 14500): more ground and alley visible
  at 11550 and 13000, far edges in darkness as in the original; a view facing a near wall
  (14500) is unchanged. `local/reports/tenchu1/dd_off*/`, `dd_on4/`.
- Off: all three replay routes in sync, 0 RAM pages (T1 + both T2).
- On: T1 replay ends on the same cycle as recorded (8,467,764,480); 19 RAM pages differ at
  the end (packets, fog colours), the same class as widescreen (KI-021).
- Speed on: 29.94 game frames/s over a 35 s gameplay window (unchanged 30 fps), with Smooth
  motion still generating (~120/s).
