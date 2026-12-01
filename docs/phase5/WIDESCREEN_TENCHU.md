# Widescreen for Tenchu 1 and Tenchu 2 (Phase 5)

Status: in progress (2026-11-29). See RENDERER.md for the summary table and TESTING.md for runs.

## Mechanism (no upstream changes)
- The pinned framework already implements **native-wide** rendering: the GTE is not squashed,
  the GPU draws into a wider mirror surface and presents it 1:1. HUD and 2D keep their pixels.
- It engages only on frames classified as gameplay. Tenchu tags no sprites, so we set
  `[widescreen] gte_game_mode = true` (frames that use the GTE count as 3D gameplay).
- The game's own screen-space culls were written for 320 px. Each is widened with the framework's
  guarded, aspect-derived helpers. They are identity at 4:3, are full-word guarded (a
  different instruction at the same address, e.g. another overlay, runs unchanged), and are
  applied identically by native code, AOT overlay shards and the dirty-RAM interpreter.
- Our fragments live in `patches/<game>/widescreen.toml`. `tools/shadow_config.py` appends them
  to the pinned upstream `game.toml` and writes `games/<game>/shadow.game[.16x9].toml` next to
  it (same relative paths). The generated files are hidden through the submodule's local
  `info/exclude`, so the pinned checkout stays clean.
- `scripts/aot_static.sh` compiles the native shard with the derived config, so the widened
  sites exist in native code. Because every site is identity at 4:3, **one build serves
  4:3 and 16:9**. The launcher (`aspect_ratio`) picks the derived config for the chosen aspect.
- Deviation from the framework's intended route (a trusted plugin in a title mod catalog calls
  `psx_mod_set_fixed_display_aspect`): selecting the aspect with `[video] aspect_ratio` in the
  derived config gives the same native-wide path without compiling a plugin into an upstream
  CMake target. Recorded in ROADMAP Deviations.

## How the sites were found
`tools/mips_scan.py` reads each PS-X EXE straight from the user's BIN/CUE (in memory, nothing
extracted) and disassembles it. Candidate patterns were confirmed by reading the code paths:
- **Per-polygon** tests in both games use only the GTE FLAG guard band (±1024) plus NCLIP and
  depth, so polygons are not clipped at the 4:3 edge.
- **Tenchu 1 map**: the world renderer (`0x8003B3E4`) takes the camera's grid cell and draws a
  fixed 5×3×5 neighbourhood of blocks, bucketed by depth, through the model renderer
  `0x8005B3A0`. There is **no view-direction cull of map blocks**. The black "staircase"
  edges are the neighbourhood limit (draw distance), visible inside the 4:3 area too.
  An early reading of wall-clock burst shots as edge pop-in was wrong. Frame-matched replay A/B
  (`tools/ws_ab.py`) showed no edge difference between margin 0 and the widened build.
- **Tenchu 1 clip-box renderer**: `0x80057908` stores a clip box X ∈ [-160, 160],
  Y ∈ [-120, 120] (centred coordinates, OFX = 0). Its polygon loops (`0x80057D68` + 3 siblings)
  reject polygons whose min/max SX lie wholly outside. It did not run in the tested Level 1
  window. It is widened anyway (`signed_x_bound` at `0x800579A4` / `0x800579AC`), which is
  harmless if unused.
- **Tenchu 2 world mesh**: per-vertex outcodes in the transform loops (GAME `0x800185CC`,
  `0x80018A78`; TRIAL `0x80019xxx`): `addiu a0,a0,160; bgez` sets the left bit, and
  `addiu a0,a0,-320; bltz` the right bit. A polygon is rejected when all its vertices share a
  bit (`0x80018E80` tri / `0x80018EE0` quad). This made black stair-step holes at both 16:9
  edges. Widened per vertex with `bgez_sites` (left) and `bias_lower_sites` (right, the -320
  bias also subtracts the margin); the software projection at `0x800189D4` uses
  `bltz_sites`. Masking the X bits at the consumer (`masked_reject`) was rejected. A vertex
  behind the camera carries all bits, so a straddling polygon would then be drawn with
  saturated coordinates.
- **Object screen tests** (`|SX| < N` then `|SY| < M` after RotTransPers of the object origin):
  T1 `N = 241` (4 sites), T2 `N = 321 / 161 / 193` (16 sites in GAME.EXE, 16 in TRIAL.EXE).
  Widened with `[widescreen.cull] slti_sites` (`|SX| < N + margin`).
- **Full-screen fade/dim quads** built at X = ±160: widened with `signed_x_bound` so fades
  cover the whole wide frame.
- **Menus and pre-mission screens stay 4:3** (`gameplay_state_addr` / `_values`: wide only
  while the word matches one of the values; otherwise the frame is presented 4:3):
  - T1 `0x80088210` = `0x80031C64`: the first object-table slot holds the player's update
    routine once a mission's actors exist. It is 0 on MAIN.EXE's mission intro and item
    select, which drew a 4:3 picture plus a one-sided sliver when wide. A first gate on
    MAIN.EXE's code word (`0x8001699C`) let those screens through.
    Verified with Rikimaru and Ayame: menus and pre-mission screens 4:3, wide from mission start
    (~188 s) to the end of the route (`ws10`, `gate_riki`, `gate_ayame`).
  - T2 `0x800856E8` ∈ {`0x8006D8A0`, `0x800652FC`}: the current top-level routine. Briefing text
    (`0x80068880`) is excluded because its 4:3 tile panel would show the level in the side
    strips. The fly-over panel transitions share `0x800652FC` with later gameplay, so they stay
    wide (cosmetic). `0x80084318` (a callback slot) was rejected: it holds its gameplay
    value during the fly-over panels. A single `0x8006D8A0` was rejected: gameplay switches
    to `0x800652FC` once an exercise starts. Timeline: `ws9`.
    (Found 2026-11-30 with a write trace: `0x800856E8` is a stack slot, the saved return
    address at a fixed depth of GAME.EXE's stack at `0x800856C0`, written at `0x80067850` and
    `0x80069874`.)
  - T2 Mission Editor (TRIAL.EXE), added 2026-11-30: TRIAL runs on the main stack, where the
    matching slot (`0x801FFEB0`, value `0x80067258`, the copy of `0x8006D8A0`) is overwritten
    by other calls several times a frame, and no data word marks gameplay cleanly (sampled
    over the editor route). The signal used instead is the HUD: TRIAL draws it only in a
    mission. `patches/common/hud_anchor.c` wraps TRIAL's sprite call (`0x800182A8`) for HUD
    anchoring anyway; that wrap also notes the host VBlank at which a TRIAL HUD routine drew,
    and a world-scene predicate (`psx_mod_set_world_scene_predicate`, installed by the
    `shadow.ws_editor` activation plugin, package `shadow.widescreen`) reports gameplay while
    that was within 30 VBlanks. It returns 0 otherwise, so GAME.EXE keeps the state-word gate.
    Host-side only. The culls in TRIAL were already widened at 16:9 (constant margin), so
    only presentation changes. The few frames before the HUD first appears in a mission stay 4:3.
  - T2 story missions, from 2026-11-30 (KI-022 item 2): the same HUD signal now decides
    GAME.EXE as well. A 16:9 presentation timeline over the story route showed that the
    state-word gate (a) presented the fly-over panels (13156–13526) wide, so the level showed
    beside the panel, and (b) flickered between 4:3 and wide every few frames on the loading
    screen and the briefing text (12752–14288), because its word is a stack slot rewritten
    within a frame. While GAME.EXE is loaded (two code words of its sprite wrapper), a
    native-scene predicate (`gpu_ws_set_native_scene_predicate`, checked before anything else)
    forces 4:3 unless a GAME HUD routine drew within the last 12 VBlanks. The world-scene
    predicate reports wide while it did. The state-word gate remains as the fallback when the
    `shadow.widescreen` package is disabled. Trade-off: in-engine cutscenes without a HUD now
    present 4:3 (safe fallback).
  - A mission whose state differs from the verified ones falls back to 4:3, never a broken frame.

## Ultrawide 21:9 (2026-12-01, Phase 5 item 5e)
Selected the same way (`aspect_ratio = "21:9"`, derived `shadow.game.21x9.toml`). No new sites:
every widened site adds the framework's live margin, which is 120 at 21:9 (wide surface 560 at
320, 1120×480 at 2x) instead of 53 at 16:9. The object tests stay covered: T1 `|SX| < 241 + 120`
and T2's tightest `|SX| < 161 + 120` both reach past the 280 half-width. The gates and HUD
anchoring do not depend on the aspect.
- `ws_ab.py` at 21:9: T1 route 11400–11685 (20 shots), T2 story 15000–17250 (16), T2 editor
  (5): gameplay frames fill edge to edge with the HUD in the corners; the editor briefing stays
  4:3. Black pixels in the outer strips are dark scenery or the night sky (inspected; story
  frame 16800 also compared with its 16:9 shot), not missing polygons.
- Replays: all frames played, end cycles identical, RAM differs (7 / 16 / 34 pages; KI-021, as
  at 16:9). Derived 4:3 still in sync.
- T1's map draws a fixed block neighbourhood (see above), so the far side edges at 21:9 can show
  more of the darkness where the level stops; that is draw distance, not a cull.

## Verification results (Tenchu 2 briefing transitions, 2026-11-30)
- `ws_timeline.py` (scratch) at 16:9, presented 4:3 vs wide per sample: before, story route
  wide 13077–13592 (fly-over) plus 10 short wide flickers (5–35 frames each) 12752–14288; after, 4:3 without a
  break from the title to 14294, then wide without a break to 17300 (gameplay, HUD drawn).
  Editor route after: 4:3 to 13252, wide to the end. `local/reports/tenchu2/brief_before/`,
  `brief_after/`, `brief_after_editor/`.

## Verification results (Tenchu 2 Mission Editor, 2026-11-30)
- `ws_ab.py` at 16:9 on the editor route (Shiunsai's First Test): briefing (12500) presents
  4:3 ("no wide surface"); gameplay 13300/13600/14700/15300 present 852×480 wide, scene edge to
  edge, ki/health gauge in the left corner, items in the right corner, timer centred
  (`local/reports/tenchu2/ws_editor_on/`).
- Derived 4:3 config: both routes in_sync, 0 RAM pages.

## Verification results (Tenchu 1)
- Derived config at **4:3** replays the Level 1 route bit-identically (in_sync, 0 RAM pages).
  So Classic and 4:3-Enhanced are unaffected by the widescreen build.
- At **16:9**, guest timing is identical (cycles, clock/IRQ, timers at every checkpoint) but
  guest RAM is not (KI-021). The widened object screen tests double as the game's "on screen"
  check (`0x80017950` → animation update via `0x80027694`). Objects in the revealed strips are
  treated as visible, which is the correct widescreen semantics: otherwise visible enemies
  would freeze. It is still a guest-state change, so widescreen stays opt-in.
- HUD stays at its 4:3 position (inset from the wide corners) at native proportions.
  FMV/briefing are pillarboxed. Character select is gated to 4:3 (MENU.EXE).
- Manual play: pending (user).

## Tools
- `tools/mips_scan.py`: disassemble/scan an EXE on the disc (read-only, in memory).
- `tools/ws_ab.py`: replay at real-time pace, frame-matched wide screenshots or RAM dumps,
  optional forced margin (`ws_margin`).
- `tools/replay_check.py play --toml-dir`, `tools/replay_parts.py play … [game.toml]`: replay
  under a derived config.
