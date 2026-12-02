# R6c — Tenchu 2 discovery (2026-12-01 .. 2026-12-02, **complete**)

Goal (roadmap R6c): open Tenchu 2's data, identify its formats, and get its characters into
glTF, as R6b did for Tenchu 1. Everything here was worked out on the player's disc with our own
tools (no community material exists for Tenchu 2; nothing copied). Outputs stay in
`local/assets/tenchu2/`.

## Close-out (2026-12-02)
Acceptance ("T2 Rikimaru exported to GLB with animation") is met: every clip of Rikimaru,
Ayame and Tatsumaru is decoded frame-exact and exported on the rigged models. R6c went further
than planned and also covers Tenchu 2's half of the stage work the roadmap lists under R6f.

| Area | Tool | Verified how |
|---|---|---|
| Volume (`VOLUME.DAT`, name hash, 4,756 files) | `t2_vol.py` | hash checked on literal paths; extraction read-only |
| Characters, weapons, items (`.MDL` + `.ARC`) | `t2_character.py`, `t2_batch.py` | Blender renders; RAM vs disc bytes |
| In-game model swap (Remastered option) | `model_replace.c`, `t2_generate.py`, packs | game frames; replays in sync with packs loaded |
| Motions (`.MOT` in the stage bundles, 1,752 clips) | `t2_motion.py` | 2,145 / 2,145 recorded frames bit-exact incl. blend-in |
| Stage geometry (`MAP.MSD` + `MAP%04d.MDL`, 23 stages) | `t2_stage.py` | player on exported floors; game's loaded-piece window |
| Stage objects and sky (`MAP.OSD`, `MAPOBJ.ARC`, `MAPBG*`) | `t2_stage.py` | 160 / 160 records equal the game's tables |
| Collision (`MAP.MCD`, 62,784 boxes) | `t2_collision.py` | game's floor query reproduced; 39 / 45 player samples exact (rest mid-step) |
| Mission variants (object sets, evening sky, extra collision) | `t2_stage.py`, `t2_collision.py` | flag case in game: `MAP_E.OSD` 106 / 106 |
| Mission layouts (`SEQ<n>.LAY`), trigger zones | `t2_layout.py`, `t2_stage.read_osd` | start, routes, actors, triggers vs the game's tables |

Open (meanings of fields, not structure; none blocks R6d): actor behaviour and route modes,
trigger types other than 19, collision surface kinds 0x200..0x400, the geometry that goes with
`MAP2/3.MCD`, the stage of 6 missions on near-twin stages, the run-time sky tint and dome spin,
clip names (which id is walk or slash), the swap of items and of stages other than the Training
Course in game (KI-028). Tenchu 2 memory card screen with HD textures: untested (PROGRESS
item 21). The file-name count in the table below is the extractor's; the stage, motion and
layout tools resolve further names (every `MAP%04d.MDL`, `SEQ%03d.LAY`, `<letter>_<nn>.MOT`)
when they read.

Tools are MIT; their outputs are game-derived and stay local. Unit tests:
`tools/test_t2_motion.py`, `tools/test_t2_stage.py` (no disc needed).

## Results
| Item | Status | Evidence |
|---|---|---|
| `\TENCHU2\VOLUME.DAT` container | **Cracked**: layout and name hash recovered; all 4,756 files extracted (175 MB, read-only from the dump) | `tools/assets/t2_vol.py` |
| File names | 40 of 62 directories and 622 of 4,756 files named (stages `MAP0..MAP23`, `ACTOR`, `WEAPON`, `ITEM`, `EFFECT`, `SOUND`, `IMAGE`, menus); the rest keep their keys | name recovery from strings and format patterns in the executables |
| Character models `.MDL` | **Decoded**; Rikimaru (15 parts, 233 vertices, 348 polygons) and Tatsumaru (16 parts) export as rigged, textured GLB and render correctly in Blender | `tools/assets/t2_character.py`; `local/assets/tenchu2/models/t2_pair.png` |
| Texture archives `.ARC` | **Decoded** (count + offsets from byte 4 → TIMs) | 21 TIMs for Rikimaru |
| Level bundles `.CAB` | **Read**: u32 count, then per entry u32 offset (from byte 4), u32 directory key, u32 file key (the volume's hash). Each stage's `R_/A_/T_<nn>.CAB` carries that character's motions for the stage | `tools/assets/t2_motion.py` (`cab_entries`) |
| Motions `.MOT` | **Decoded, frame-exact**: plain keyframes (the earlier "bit-packed" note was wrong), evaluated with the game's own integer Hermite / Catmull-Rom arithmetic. 42 motion sets (Rikimaru, Ayame, Tatsumaru; stages 10-23; 140-342 clips each). Checked on 2,145 frames recorded from the replay (4 clips): all of them reproduced bit for bit: 2,095 inside clips and 50 blend-in frames between clips (root translation included); all clips export to glTF | `tools/assets/t2_motion.py`, `t2_character.py --motion R_10`; `local/assets/tenchu2/models/rikimaru_R_10_*.png` |
| Motion capture (interim) | **Working**: the replayed game's decoded poses are recorded per frame from the RAM-write trace (379 of 379 frames, 0 missed) and exported as a glTF animation; renders as a coherent pose in Blender | `tools/assets/t2_motion_capture.py`, `t2_character.py --anim`; `local/assets/tenchu2/models/rikimaru_captured.png` |
| Stage geometry | **Decoded**: streamed in 16 m cells (`MAP.MSD` grid + one `MAP%04d.MDL` piece per filled cell). All 23 stages with data export to textured GLB (438,996 triangles, 0 bad polygons; MAP7 has none). Placement checked in game on the Training Course (MAP0): the player stands on an exported floor at 45 of 45 sampled positions across 3 cells (28 exact, the rest within 70 units on slopes and steps) | `tools/assets/t2_stage.py`; `local/assets/tenchu2/stages/map0v_oblique.png` |
| Stage objects `.OSD` + `MAPOBJ.ARC` | **Decoded**: 2,118 placed and 1,410 interactive objects over 23 stages (1 placement names a model its stage does not have, skipped as in the data). Training Course: all 101 + 59 records equal the game's own runtime tables (position, model, angle, type) | `tools/assets/t2_stage.py` (`read_osd`) |
| Sky `MAPBG1.MDL`, `MAPBGW.MDL`, `MAPBG.MDL` | **Exported** (18 stages): dome and far scenery, drawn around the camera in game; exported centred on the stage and scaled to enclose it. Base sky colours (the game re-tints one palette at run time; the dome's top cap is transparent in game too) | `local/assets/tenchu2/stages/map0_up.png` |
| Stage collision `MAP.MCD` | **Decoded**: a grid of 16 m cells holding floor boxes (flat or sloped, 4x4 masks); 62,784 boxes over 23 stages, exported as coloured surfaces. The game's floor query is reproduced: 39 of 45 recorded player positions stand exactly on it (the other 6, mid-step, 10-40 units above); on 1,787 sampled Training Course points 82 % of collision floors lie within 10 units of a visible floor, 87 % within 100 | `tools/assets/t2_collision.py`; `local/assets/tenchu2/collision/map0c_oblique.png` |
| Mission variants | **Mapped and exported**: the rules that pick each object set (`MAP_E.OSD` / `MAP_E2.OSD` / `MAP2.OSD` with `MAPOBJE` / `MAPOBJE2` / `MAPOBJ2.ARC`), the evening backdrop and the extra collision (`MAP2.MCD`, `MAP3.MCD`) read from GAME.EXE; 24 extra stage exports and 3 extra collision files. In game: with the flag forced on the Training Course the game loads exactly `MAP_E.OSD` (106/106), as the rule says | `t2_stage.py --variant / --evening / --all-variants`, `t2_collision.py --file / --all-variants` |
| Mission bundles `MG<n>.CAB` / `ME<n>.CAB` | **Read**: copies of the stage pieces around a mission's start (846 pieces in 33 bundles, all identical to the stage's own files), a loading cache rather than new content; `<n>` is the mission number, which gives 33 missions' stages | — |
| Mission layouts `SEQ<mission>.LAY` | **Decoded**: player start, up to 40 actors (type, route, facing, position, id; named from the game's character table in `DATAMNG.BIN`) and up to 20 patrol routes. 56 missions, 600 actors, 278 routes; each mission's stage found from its floors (49 of 56 decided, 6 near-twin ties left). Training Course checked in game: start, routes 1/1, all 9 actor positions in spawned objects, the game's actor table equal except two ids it swaps | `tools/assets/t2_layout.py` |
| Trigger zones (OSD third list) | **Decoded**: position, type, two parameters; 412 over the stages and their variants (type 5 most common, 19 = stage switch). Training Course: 2/2 equal to the game's table | `t2_stage.read_osd` |
| Runtime character draw path | **Located**: polygons drawn by `0x80018DB0(mdl)` (called from `0x8001851C`), whose hot loop is copied into low RAM at run time (the trace's `func` reads 0xF40; use the exact `pc`); per part `0x80072EB0` (local-screen matrix, like GsGetLs), `0x80071580` (set GTE matrix), `0x800185CC` (vertex transform). Packets land at `0x80096AEC..0x800AF8C0` (Training Course) | `local/reports/r6c/` |
| In-game character swap | **Working** (Remastered → Character models, opt-in): guest-invisible like Tenchu 1's; packs `original` / `enhanced-auto` / `mannequin-test` generated for 114 characters; replays stay in sync with a pack loaded | `patches/common/model_replace.c`, `tools/assets/t2_generate.py`; `local/reports/r6c/swap/` |
| Actor pose in RAM | **Mapped**: draw object +0 → loaded MDL; per-part coordinate records (0x58 bytes) from +0x5C: matrix +4, translation +0x18, parent +0x48, rotation angles +0x50 (s16 x, y, z; Y·X·Z order, 4096 per turn — checked exactly against the matrices the game builds) | Training Course: Rikimaru's MDL `0x8018F93C`, draw object `0x8013F178` |

## Formats
**VOLUME.DAT** (code: GAME.EXE 0x80015600 open + lookup, 0x800154C4 hash):
- Sector 0: u32 magic `0xA0617023`, u32 0, u32 file count (4,756), u32 directory count (62), then
  per directory (u32 key, u32 first file index).
- From byte 0x800: per file 16 bytes: u32 start sector (in the volume), u32 size (bytes),
  u32 directory key, u32 file key; sorted by keys. Data starts at sector 39.
- Lookup: the game splits the path at the last backslash and hashes both halves, upper case,
  directory without the final backslash, e.g. `O:\CDIMAGE\GAME\ACTOR` + `RIKIMARU.MDL`.
- Hash: for each character (upper-cased) at position i, every set bit b adds `1 << (4b + i mod 4)`
  (mod 2^32). It is weak (sums of bits), so short names collide; the extractor lists collisions
  instead of guessing.

**MDL** (actors, also weapons, items and stage objects): u32 id (differs per file, not a magic
number), u16 0 (the game sets bit 15 at run time), u16 parts, u16 vertices, u16 polygons, u32
polygon offset; 16-byte part records (s16 rest offset x/y/z, s16 parent, u32 vertex count, u32
vertex offset; vertices are 8 bytes in the part's space); 28-byte polygons (u16 palette, u16
texture page, 4 UV pairs, 4 shades, 4 vertex byte offsets, 0xFFFF = triangle).
Unlike Tenchu 1, a polygon can join vertices of different parts: Tenchu 2 characters are one
continuous mesh whose vertices follow their part's bone (seamless joints). The GLB export keeps
that (one skinned mesh, each vertex weighted to its part).

**MOT** (code: GAME.EXE `0x8001A478` load, `0x8001A768` clip start, `0x8001B0E0` per frame,
`0x8001B3AC` track evaluation, `0x8001B220` tangents, `0x8002EC0C` GTE blend):
- File name `<letter>_<stage>.MOT` (R Rikimaru, A Ayame, T Tatsumaru), directory key of
  `O:\GRAPHIC\MOTION\BIN\MOT` (`0x593A6987`), stored inside the stage bundle of the same name.
- A zero-terminated list of u32 clip offsets (from the file start; the loader adds the load
  address). Clip: s16 id, s16 last frame, s16 track count N, s16 blend-in frames, u32 (unused
  here), u32 root track, N x u32 rotation tracks (part order). The game caps N at the model's
  part count.
- Track: 8-byte keys (s16 x, y, z, s16 frame), frame 0 .. last frame. Rotation tracks hold the
  part angles (same units as the draw object's +0x50). The root track is part 0's translation;
  its y is a fraction (x4096) of part 0's rest height (Rikimaru: -1040).
- Evaluation at frame f in key segment k0..k1: `t = ((f - f0) << 5) / (f1 - f0)` picks a row of
  a 33-row cubic Hermite table at `0x800802F4` (h00, h01, h10, h11, x4096); value =
  `(k0*h00 + k1*h01 + T0*h10) >> 12` (GTE MVMVA, sf=1) plus `(T1*h11) >> 12`, kept as s16.
  Tangents are Catmull-Rom with non-uniform knots: `T0 = (k1 - kprev) * (dt<<8)/(f1 - fprev) >> 8`,
  `T1 = (knext - k0) * (dt<<8)/(fnext - f0) >> 8` (kprev = k0 at frame 0, knext = k1 at the end).
- Timing: the game advances one clip frame per two 60 Hz frames (30 fps); a looping clip shows
  its last frame (equal to frame 0) and then frame 0.
- Blend-in (`0x8001A768` clip start, `0x8001ACC4` per tick): starting a clip folds the current
  part angles into -2048..2048 (`a -= 4096` past +-2048, then the truncated remainder mod 4096)
  and sets the clip frame to -blend. While it is negative, each tick moves every angle (and the
  root translation, y scaled as above) by `(key0 - value) / remaining ticks` (truncated), so the
  last tick lands on the clip's first key exactly; then frame 0 plays. A clip can be replaced on
  any tick (seen: one blend tick into the idle, then a different clip), and the new blend starts
  from whatever pose is shown.
- Tracks beyond the model's part count are ignored (clip 164 has 16 for Rikimaru's 15 parts).
  Clip 61 is Rikimaru's standing idle; other ids are not named yet.

**Stage geometry** (code: GAME.EXE `0x80047868` reads `map.msd`; pieces `%smap%04d.mdl`):
- Names: every hashed file in `GAME\STAGE\MAP<n>` resolves as `MAP%04d.MDL` (plus `MAP.MSD`,
  `MAP.OSD`, `MAP2.OSD`, `MAP_E.OSD`, `MAP_E2.OSD`).
- `MAP.MSD`: s16 x0, y0, z0 (cell origin in 1000s of units), s16 nx, ny, nz, then nx*ny*nz u32
  (non-zero = filled). The game's cell of a position: ix = (X/1000 - x0) >> 4,
  iy = (y0 - Y/1000) >> 4, iz = (Z/1000 - z0) >> 4 (16 m cells, PS1 y down). Cell index
  = (ix * nz + iz) * ny + iy: chosen by matching shared piece edges (MAP10: 3,692 shared
  boundary points against at most 1,645 for any other order) and confirmed by the window of
  pieces the game keeps loaded around the player.
- `MAP%04d.MDL`: the piece of cell %04d, a single-part MDL (first word `0xA0615A11`) with
  vertices relative to the cell centre (+-8000). Textures: `MAPTEX.ARC`, `MAP.TIM`, `MAPOBJ*.ARC`,
  `MAPBG.ARC` (TIMs at their own VRAM places).
- Training Course = `MAP0` (its pieces are the ones in RAM there).

**Stage objects** (code: GAME.EXE `0x8004C3D4` loads `map.osd`, then the `mapOBJ*.arc` that suits
the mission):
- `MAP.OSD`: 12-byte records. Record 0: u16 placed count n1, interactive count n2, n3, model
  count nm. Then nm model records (s16 box centre x, y, z, half-height, half-width x, z), n1
  placements, n2 interactive objects, n3 records not decoded.
- Placement: s16 x, y, z (x10 = world units), u8 Y angle (x16 = 4096 per turn), u8 second
  byte, s16 flag (0 = the game gives it a random phase 0..63), u16 model index into
  `MAPOBJ.ARC`. The game's table (`*(gp+1820)`, gp = `0x8008C8AC`): 24-byte entries
  (x, y, z, ?, model | 0x8000 when the flag is 0, angle, phase, cell index); the cell index
  it computes equals ours.
- Interactive (`*(gp+1816)`, 120-byte entries): same position and angle, s16 type at +8
  (13 boxes, 14 bamboo, 0 doors, ...), model at +10 (low byte for types < 4 and 5). The game
  also keeps the position plus the model's box centre (half its height up).
- `MAPOBJ.ARC`: an ARC of MDLs with their origin at the base. Some stage folders hold the
  developers' `enum` of the entries' names (MAP0: BAMBOO02, BOX01, ..., MATO01 archery target,
  TOUROU stone lantern, TOBIRA01 door), used to name them.

**Sky**: `MAPBG1.MDL` (dome, radius 29,371, between 10,000 and 26,500 above the eye; it turns
slowly) and `MAPBGW.MDL` / `MAPBG.MDL` (far scenery, only +-100 units in the file) are drawn
with no translation and no far clip (`0x8008C938` bit 2), so their size does not matter in
game. Textures from `MAPBG.ARC`, where one TIM's 1-line image lies on its own CLUT: upload
pixels first, CLUT last (`t1_formats.tim_blit(..., clut_last=True)`), as the game ends up.

**Collision** (`MAP.MCD`, code: GAME.EXE `0x8002CF6C` load, `0x8002CFDC` floor query; units are
1/10 of world units):
- Header: u32 id, s16 x0, z0, s16 nx, nz, s16 cell size (1600 = 16 m), s16 cell count.
- Cells (16 bytes, index iz * nx + ix): s16 ymin, ymax, s16 box count, s16 first box for three
  height bands (a search shortcut), u32 offset of the boxes (0 = empty).
- Boxes (16 bytes): s16 y, dy, xmin, zmin, xmax, zmax, u16 flags, u16 mask. Surface at y, plus
  dy across x (flags & 0xC000 = 0x8000) or across z (0xC000); mask bit iz*4+ix switches each
  4x4 sub-square on. flags & 0xF00 = 0x100: the query answers "no floor" (0x200..0x400 are
  other surface kinds, meaning not checked).
- Query: the first box at or below the point in its cell; a flat box (flags 0) whose
  sub-square is clear ends the search. Walls are not boxes: they follow from height steps.

**Mission variants** (code: GAME.EXE `0x8004C204` picks the `.OSD`, `0x8004C438` the `mapOBJ*.arc`,
`0x8002CF24` the `.MCD`, `0x8004729C` / `0x800480F0` / `0x80048260` the backdrop). Inputs: the
stage number, the mission number (`0x8008CDF8`) and a flag (`0x8008CFAA`) that the game sets
in play: a collision box of kind `0x400` points at a record of the OSD's third list, and
when that record is type 19 the flag goes on (`0x800511D0`); the stage then reloads with the
flagged set. Object list and archive always pair (`MAP_E.OSD` + `MAPOBJE.ARC`, ...):
- `_E`: flag set on stages 2, 4, 8, 11, 13, 15, 17, 18, on stage 0 (other missions) and on
  stage 5 for mission 120; flag clear on stage 23 for missions 243, 245.
- `_E2`: flag set on stage 0 for missions 17, 117; flag clear on stage 8 for mission 128.
- `2`: flag clear on stage 23 for missions 92, 94, 96, on stage 8 for missions 28, 30, and for
  missions 47, 58, 64, 72, 74, 79, 144 (stages that have a `MAP2.OSD`).
- Evening backdrop (`mapBGe.arc`, `mapBG1e.mdl`, `mapfog2.tim`): missions 16, 17, 26, 117, 186
  (MAP0 and MAP15 have one).
- Collision: missions 179 and 216 load `MAP2.MCD`, mission 245 `MAP3.MCD` (MAP13, MAP23). These
  cover 100 m areas whose floors mostly do not match the stage's visible geometry (MAP23
  `MAP2.MCD`: 204 of 340 sampled floors have no stage triangle above or below); which
  geometry goes with them is not known yet.
- In the extractor's name list `MAPOBJE2.ARC`'s key collides with a sound bank name; the
  stage tool recognises it by content.

**Mission layouts** (`GAME\LAYOUT\SEQ<mission>.LAY`, directory key `0x4C3BB4F8`; loader
`0x8002ECD8`, read into a 7,000-byte buffer of which 3,616 bytes are used):
- 0x000: player start: s32 x, y, z, s32 facing (the player then lands on the floor: start
  2980, standing 3000 on the Training Course).
- 0x010: 40 actors x 24 bytes: s16 type (-1 empty), s16 route (0 none), u16 behaviour (not
  decoded), u16 facing (4096 per turn), s32 x, y, z, s16 id, s16 0. Copied to `0x800C21A8`.
- 0x3D0: 20 routes x 132 bytes: s16 actor slot, s16 point count, up to 8 points of s32 x,
  mode (not decoded), z, wait. Copied to `0x800C2568`.
- Actor types name characters through the table in `GAME\MODULE\DATAMNG.BIN` (linked to
  load at `0x800CEA50`; 24-byte entries: s16 type, s16 health, u32 name, u32 motion table,
  ...; 130 entries, e.g. 0 rikimaru, 104 roujin, 114 niwatori, 245 kagami).
- Stage of a mission: the stage on whose collision most start / actor positions stand. It
  agrees with every mission bundle (`MG<n>.CAB`) and every variant rule above (e.g. 28 and
  128 on MAP8, 92/94/96/243/245 on MAP23, 179/216 on the stages with `MAP2.MCD`). Left
  undecided: missions 66, 102, 227, 229 (MAP0 or its near-twin MAP17) and 110, 112 (MAP2 or
  MAP3).

**Trigger zones** (the OSD's third list, loader `0x8004CF80`; the game's table `*(gp+1824)`,
112-byte entries): s16 x, y, z (x10), s16 a, s16 type, s16 b. Collision boxes of kind
`0x400` name one by their low byte when it is below the trigger count (423 of 1,958 such
boxes do; for the rest the game finds no trigger). Type 19 switches the stage to its flagged
object set; the other types and both parameters are not decoded.

## What this means for the roadmap
- Asset extraction for Tenchu 2 is feasible on the same footing as Tenchu 1 (container, models,
  textures done; motions, bundles and stages next).
- The continuous meshes are good news for quality: replacements can be real skinned meshes
  rather than rigid parts.

## In-game character swap (R6c part 3)
`model_replace.c` now serves both games. For Tenchu 2:
- **Recording.** Guarded wraps of the two per-part vertex transforms (`0x800185CC`,
  `0x80018A78`; a0 = the part record inside the loaded model) note the GTE matrix of every part;
  the wrap of the mesh draw `0x80018DB0` (a0 = model, s3 = draw object, $ra `0x8001851C` /
  `0x800184D4`) recognises the character, calls the original and records the packet range it
  filled (packet pointer `0x800CD430` before / after) with all part matrices, the projection, the
  game's lighting table (`0x8008CED8`, 256 entries index → colour) and each material's live
  texture page / palette (read from the loaded model's polygons).
- **Recognition.** Per-part vertex counts plus the polygon count and a hash of the UV layout
  (costume variants share vertex counts). The model's half-word at +4 is 0 on the disc but the
  game sets bit 15 at run time; the first word differs per file (not a magic number).
- **Swapping.** As for Tenchu 1, at the renderer facade: the original triangles in the range are
  dropped, the first one draws the replacement, each vertex with its own part's matrix and the
  game's lighting-table colour for its shade index (so the stage's lighting applies).
- **Two fixes found here (both games):** the renderer keeps a triangle's sub-pixel position,
  depth and perspective until the next draw consumes them, so a dropped triangle's state must be
  cleared (it made the HUD gauge disappear: the sprite drawn after the character's nearest
  triangle took that triangle's depth); and Tenchu 2 relinks its ordering table after drawing,
  so the packet check compares packet bodies only (link words skipped).
- **Pack format.** SLM3 (`gltf_to_slm.py --mdl`): one continuous mesh, every vertex in its joint's
  space with its part, lighting index and tint; header with the original's polygon count, UV hash
  and material table. Packs can now carry both games (`pack.json` format 2, one section per game;
  the generators keep the other game's section).
- **Generation.** `t2_generate.py` (launcher: game page → 3D assets → Generate): extract,
  `t2_batch.py` (114 actor models with 8+ parts; 25 named, the rest by key; parents may follow
  their children), packs `original`, `enhanced-auto` (Blender, whole-mesh mode for continuous
  meshes so the joints stay closed) and `mannequin-test` (Rikimaru, Ayame). About 3 minutes.
- **Weapons and items (part 4).** The 129 WEAPON (127 exported; two have archive-style names)
  and 26 ITEM models are single-part MDLs drawn
  by the same routine (verified for the sword: sheathed on the back and in hand during attacks),
  so the same hook replaces them. `t2_batch.py` exports them with the shared archives
  (WEAPON.ARC + NINJA.ARC, ITEM.ARC); packs now hold 267 models, built as `<folder>_<name>.slm`
  (folders reuse names, e.g. BORON is an actor and a weapon). Recognition hashes the UV layout
  *and every vertex position* (left / right pieces such as TSUME_L / TSUME_R share counts and
  UVs); RAM holds the same vertex and polygon bytes as the disc (checked). The recognition
  cache is keyed by the loaded model (not the draw object) and holds 512 entries; the loader
  holds up to 1,024 models.
- **Developer switch.** `SHADOW_MODEL_DEBUG=1` records without swapping, `2` drops without
  drawing; TCP `{"cmd":"mod_cmd","name":"shadow.models"}` lists recent ranges and odd drops.
- Limits: KNOWN_ISSUES KI-028.

## Motion capture (ground truth for the `.MOT` decoder)
`t2_motion_capture.py NAME REPLAY FROM TO` runs a recorded replay (deterministic), finds the
character's draw object (its loaded MDL by magic and counts, then the pointer to it, checked by
part 1's parent link), reads the starting pose, and watches the pose angles (and part 0's
translation) with the RAM-write trace; every write carries its frame, so the pose of every frame
is rebuilt exactly (TCP polling missed frames). `t2_character.py NAME --anim capture.json` adds it
as a glTF animation (one key per game frame at 60 Hz, step interpolation, root kept in place).
Now used to verify `t2_motion.py` (`verify <capture>` matches every captured frame to a decoded
clip frame). Use a debug port other than 5141 (taken by a vendor service on the test PC).

## Next steps (R6c continued)
1. ~~Decode `.MOT`~~ done (above): every clip and the blend-in, verified against captured
   poses. Left: clip names (which id is walk, slash, ...); ids are kept.
2. ~~`.CAB` reading~~ done (`t2_motion.cab_entries`); stage geometry, objects, sky,
   collision, mission variants, layouts and trigger zones done (above). Left (meanings,
   not structure): actor behaviour and route modes, trigger types, collision surface kinds,
   the geometry that goes with `MAP2/3.MCD`, six missions' stage between near-twins.
3. ~~Guest-invisible swap for Tenchu 2~~ done (above), ~~weapons and items~~ done; stage
   objects (single-part models in the MAP folders, drawn by the same routine) next.
4. ~~Batch export of actors, weapons, items; Generate step and packs~~ done; textures for
   actors known only by key (from the stage bundles) next.
