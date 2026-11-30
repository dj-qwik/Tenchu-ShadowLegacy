# Extended draw distance

Status (2026-11-30): **implemented for both games** (experimental, off by default; Launcher
Settings → Enhanced → Draw distance "Far"). Tenchu 1: about +27%. Tenchu 2: story missions,
about +30% in the Training Course (its engine is different; below). Automated verification only;
manual play pending.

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

## Tenchu 2: how the original limits distance (TENCHU2/GAME.EXE)
GAME.EXE leaves the GTE depth cue at the libgte defaults and none of Tenchu 1's constants occur.
(The ÷16000 grid at `0x8004A2E0` is a height lookup, not the draw limit.) The limit is **data**:
- **One word, `0x8008CEC8`**, in SZ/16 units. The game's own polygon renderer (`0x800185CC`,
  `0x800187FC`, `0x80018A78`, `0x80018DB0`, all inside the mesh draw `0x80018304`) flags a
  vertex "too far" when SZ/16 ≥ the word and drops a polygon only when all its vertices carry a
  flag. Its fog fades vertex colours to black over the last 4,000 units before word×16
  (`0x80018890`); the per-object fog colour helpers `0x8001E858` / `0x8006082C` use
  distance×127/word. So fog follows the word.
- **Set per stage** from a table at `0x80081EF0` (20-byte entries, field 0 = depth, `>> 4`) by
  three loaders (`0x800471D0`, `0x80047508`, `0x80048068`, the last adding small per-stage
  bonuses). Training Course: 1375 (depth 22,000). Every game frame the map draw `0x8004B95C`
  raises it to 2047 around the player draw and restores it.
- **Also read by non-drawing code**: object visibility tests (`0x80017F74`, bracketed by the
  game with +300/−300, and ~15 object routines) and map-block selection (`0x8004A748`,
  word×16 + 11,400).
- **Ordering table**: 2048 slots (the clear loop `0x80018560` links 2048 words); a quad's slot
  is its average vertex SZ/16.

Tools for this: `tools/ram_probe.py` (sample/write a RAM word during a replay, write-trace a
range to find who stores it), `tools/ws_ab.py` (frame-matched shots and RAM), `tools/mips_scan.py`.

## What "Far" changes in Tenchu 2
`patches/common/draw_distance.c` (`SHADOW_LEGACY_GAME_tenchu2`) wraps the mesh draw `0x80018304`
and the two fog helpers with guarded overrides. On entry the word is raised (×1.5, at most 1791)
and on return the game's value is put back, so only drawing sees the farther limit.
Training Course: 1375 → 1791, depth 22,000 → 28,656 (+30%). A stage whose own limit is already
≥ 1791 is unchanged.

Dead ends, kept for the record:
1. **Scaling the word itself** (wrapping the three loaders). The farther view showed, but
   game state changed: in a frame-matched replay the player faced a different way at frame
   16,300 and the item counter differed (the logic-side readers saw the new value).
2. **Also raising it in map-block selection** (`0x8004A748`). Farther blocks replaced a near
   one, and a hill in front of the player vanished (frame 14,800).
3. **A limit up to 2047.** Visually the same as 1791 on this route, but a polygon straddling the
   limit keeps its far vertices, and near 2047 its average slot can pass the table's end and wrap
   to the front. 1791 keeps the average below 2048 for any polygon spanning less than ~5,400
   units.

Not changed: objects and characters keep the original distance (their visibility tests feed game
logic), so in open areas they can appear at the old distance while terrain beyond them is
already visible. Mission Editor missions run TRIAL.EXE, which uses different code: not covered.
Diagnostics: `SHADOW_T2_DD_PCT` (100-300, default 150) and `SHADOW_T2_DD_SITES` (bit mask of
the three wraps).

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

## Verification, Tenchu 2 (2026-11-30, automated, Training Course replay)
- Off: both routes in sync, 0 RAM pages (the wraps are not registered).
- On: Mission Editor route in sync (TRIAL.EXE untouched). Story route ends on the recorded cycle
  with 24 RAM pages different (64 when the word was scaled globally).
- Frame-matched captures, original vs Far (`tools/ws_ab.py`, frames 13300-17000): the player's
  position, pose, HUD and camera match in every frame (16300 is pixel-identical, 17000 differs
  by 1,368 px). At 14800 and 15300 the stairs and fence beyond the original limit appear in
  front of the distant hill. `local/reports/tenchu2/dd_ab_off/`, `dd_final/`, `dd_cmp_final/`.
- Speed: 26.13 game frames/s with Far vs 26.11 without, same window (14000-16200, Smooth motion
  on); this stretch of the route runs below 30 either way.
