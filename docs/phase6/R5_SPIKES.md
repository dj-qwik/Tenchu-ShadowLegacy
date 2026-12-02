# Phase 6 R5 — research spikes (2026-12-01)

Four questions from the plan, each answered with an experiment on the real games, then a
go / no-go for R6. Evidence lives in `local/reports/r5/` (local only).

| Spike | Decision | One line |
|---|---|---|
| R5a Replacement models | **Go** (high effort; needs content) | We can find, hide and replace the player's 15 body parts with our own geometry, drawn by the game's own renderer. |
| R5b Water + reflections | **No-go for now** | Water is ordinary textured polygons; post effects can't tell it apart. HD water textures (R4) work today. |
| R5c Weather | **Go** | A depth-aware rain/snow pass works; Tenchu 1 mission 10 already has its own snowfall. |
| R5d Lighting | **Go, screen space only** | Surface directions rebuilt from the depth buffer are clean; the games bake lighting into vertex colours, so there is nothing "real" to relight beyond that. |

## Survey
Composed captures of every Tenchu 1 mission start (quick-start points) and the Tenchu 2 Training
Course: `local/reports/r5/survey/sheet.png`. Water: T1 mission 5 (garden pond). Weather: T1
mission 10 has the game's own falling snow (a few flakes also in mission 5).

## R5a — replacement models (Go)
**How Tenchu 1 draws a character** (MAIN.EXE, found with `fn_callers.py` and `mips_scan.py`):
- The GTE matrix setters are the PsyQ library's (`0x80075E20`… SetRotMatrix, `0x80076698`
  SetTransMatrix); `0x80063244` loads a whole matrix (both). Of ~39 matrix loads per frame in
  Level 1, the caller at `0x80016E54` loops over a character's parts with s1 = 0..14.
- The loop (`0x80016E18`..): object `+0x64` = part count (15), `+0x68` = list of part pointers;
  per visible part (flag `+0x5A` bit 0 clear): `0x80064978` builds the part's world matrix,
  `0x80063244` loads it, then `0x8005B3A0(part+0x64, GsOT*, z offset)` sorts the part's
  primitives into the ordering table (a GsSortObject-style walker with a per-type handler table).
- So characters are **15 rigid parts**, each drawn with its own matrix, from one call site.

**Experiment** (`patches/common/model_spike.c`, Tenchu 1, env `SHADOW_MODEL_SPIKE`, never set by
the launcher; package `shadow.model-spike` only lets its activation allocate memory):
- `survey`: mission 1 start draws one character (the player, object `0x8012A4FC`), 15 parts
  per frame (1,245 calls in ~83 frames).
- `hide:8012A4FC:7FFF`: every part skipped → the body disappears; sword and scabbard stay (drawn
  as another object). `local/reports/r5/models/hide_sheet.png`.
- `inject:8012A4FC:7FFF`: each skipped part is replaced by a test diamond defined in that part's
  own space, projected with the GTE matrix the game just loaded, written as GP0 triangles into a
  framework GPU-DMA arena (`psx_mod_alloc_gpu_dma_memory`) and linked into the game's ordering
  table. The diamonds follow the body parts (`local/reports/r5/models/inject_route/sheet.png`).
  At one distant frame they did not show: the ordering-table slot is a guess (see open items).

**Why go:** the attachment point is exact (per part, matrix ready), the framework offers the
rest (retained high-resolution **texture banks** and a **tagged GT3 packet arena** with precise
per-vertex 1/z, `mod_plugins.h`), and the injected geometry is drawn by the normal renderer, so
PGXP, AA, HD textures, Smooth motion and the post passes all apply.

**What R6 would need** (high effort):
1. Correct depth: read how `0x8005B3A0`'s handlers pick the OT index, use the same.
2. Reference export (local, retail-derived): read each part's mesh (`part+0x64` → block list)
   into OBJ/glTF with the part pivots, so a replacement can be modelled to fit.
3. Content: the maintainer's own models or properly licensed ones (plan D3). The parts are rigid;
   a smooth replacement can either be cut into the same 15 parts or skinned on the host using the
   15 matrices we see each frame.
4. Import: glTF → GT3 packets + texture bank, per part; hide the original part.
5. Tenchu 2: same approach, its own addresses (not yet located). Enemies/NPCs: same loop, other
   objects (would need telling characters apart).
6. Hiding/injecting writes guest RAM (OT links): replays diverge with it on (expected for the
   spike). R6 must keep the arena out of the guest's view or accept a documented exception.

## R5b — water and reflections (No-go for now)
- Mission 5 census (`ws_census`, one frame): 495 primitives, of which 466 opaque (mostly
  Gouraud-textured 0x34/0x3C) and 29 semi-transparent (0x2E/0x26). Water is not a separate kind
  of draw; it is textured polygons like the ground.
- Post passes only see the finished image plus depth and the "3D/additive" mask. A reflection
  needs to know which pixels are water. That needs a per-texture (or per-draw) material tag in
  the framework renderer, which it does not have; adding one means changing the pinned
  framework (rule: no upstream edits) or asking upstream.
- What works today: an HD water texture through R4.
- Revisit if the framework gains per-texture material tags (or R6 model work gives us a host
  draw path for water surfaces).

## R5c — weather (Go)
Prototype `weather.glsl` (now `patches/common/postfx/weather.glsl`, shipped in R6a): rain
streaks or snowflakes in four layers at view depths 1,200 · 2,640 · 5,800 · 12,800; a layer
shows on a pixel only where the scene is farther than the layer, so it falls in front of distant
walls and behind near ones; 3D pixels only (mask), the HUD stays clean; animated by `u_time`.
Captures on missions 1, 5 and 10: `local/reports/r5/proto/sheet.png`.
For R6: a Remastered option (off by default; it changes the atmosphere), tuning (flake size,
density), per-level choice (rain where it fits, extra snow where the game already snows), the
sky (no depth/mask there today), performance and replay checks.

## R5d — lighting (Go, screen space only)
Prototype `light.glsl` (now `patches/common/postfx/light.glsl`, shipped in R6a): view-space position from PGXP depth and the
framework's `u_proj`; normals from neighbouring depth (taking the side without a depth jump).
The normal view (`local/reports/r5/proto/sheet.png`, column "normals") is clean and stable:
floors one colour, walls another, characters faceted. A directional "moonlight" + rim term on top
works but is subtle in view space.
For R6: world-fixed light (the camera rotation sent each frame as a live uniform from the look-at
hook we already have), tuning, maybe normal-aware AO. Real dynamic lights (torches) would need the
light positions from game data (RE per level) and are not in scope; the games light by baked
vertex colours, so there is no lighting model to extend beyond screen space.

## Not measured
Performance of the two prototype passes; Tenchu 2 for R5a; replays with the prototypes on.
