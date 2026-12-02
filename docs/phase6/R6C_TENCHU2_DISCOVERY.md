# R6c — Tenchu 2 discovery (2026-12-01)

Goal (roadmap R6c): open Tenchu 2's data, identify its formats, and get its characters into
glTF, as R6b did for Tenchu 1. Everything here was worked out on the player's disc with our own
tools (no community material exists for Tenchu 2; nothing copied). Outputs stay in
`local/assets/tenchu2/`.

## Results
| Item | Status | Evidence |
|---|---|---|
| `\TENCHU2\VOLUME.DAT` container | **Cracked**: layout and name hash recovered; all 4,756 files extracted (175 MB, read-only from the dump) | `tools/assets/t2_vol.py` |
| File names | 40 of 62 directories and 622 of 4,756 files named (stages `MAP0..MAP23`, `ACTOR`, `WEAPON`, `ITEM`, `EFFECT`, `SOUND`, `IMAGE`, menus); the rest keep their keys | name recovery from strings and format patterns in the executables |
| Character models `.MDL` | **Decoded**; Rikimaru (15 parts, 233 vertices, 348 polygons) and Tatsumaru (16 parts) export as rigged, textured GLB and render correctly in Blender | `tools/assets/t2_character.py`; `local/assets/tenchu2/models/t2_pair.png` |
| Texture archives `.ARC` | **Decoded** (count + offsets from byte 4 → TIMs) | 21 TIMs for Rikimaru |
| Level bundles `.CAB` | Structure seen: an entry count, then records reusing the volume's (directory key, file key, offset) scheme | not unpacked yet |
| Motions `.MOT` | Container read (count + offsets from byte 4); clips are bit-packed and **not decoded yet**. The decoder is located: the per-frame pose writer (angle blend) at `0x8002EC0C`, called from `0x8001B4D4` | write trace on the pose angles |
| Motion capture (interim) | **Working**: the replayed game's decoded poses are recorded per frame from the RAM-write trace (379 of 379 frames, 0 missed) and exported as a glTF animation; renders as a coherent pose in Blender | `tools/assets/t2_motion_capture.py`, `t2_character.py --anim`; `local/assets/tenchu2/models/rikimaru_captured.png` |
| Stages `.MCD` / `.LAY` | Located (`MAP<n>\MAP.MCD`, `MAP2.MCD`, `MAP3.MCD`, layouts `SEQ<nnn>.LAY`); not decoded yet | — |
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

## Motion capture (interim until `.MOT` is decoded)
`t2_motion_capture.py NAME REPLAY FROM TO` runs a recorded replay (deterministic), finds the
character's draw object (its loaded MDL by magic and counts, then the pointer to it, checked by
part 1's parent link), reads the starting pose, and watches the pose angles (and part 0's
translation) with the RAM-write trace; every write carries its frame, so the pose of every frame
is rebuilt exactly (TCP polling missed frames). `t2_character.py NAME --anim capture.json` adds it
as a glTF animation (one key per game frame at 60 Hz, step interpolation, root kept in place).
Limits: only motions the replay shows are captured; a full set needs the `.MOT` decoder.

## Next steps (R6c continued)
1. Decode `.MOT` at `0x8001B4D4` / `0x8002EC0C` (Ghidra is a candidate for this routine) → every
   clip, verified against captured poses.
2. `.CAB` unpacking (same key scheme) and better name recovery from it.
3. ~~Guest-invisible swap for Tenchu 2~~ done (above), ~~weapons and items~~ done; stage
   objects (single-part models in the MAP folders, drawn by the same routine) next.
4. ~~Batch export of actors, weapons, items; Generate step and packs~~ done; textures for
   actors known only by key (from the stage bundles) next.
