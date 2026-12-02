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

**MDL** (actors): u32 magic `0xA051xxxx`, u16 0, u16 parts, u16 vertices, u16 polygons, u32
polygon offset; 16-byte part records (s16 rest offset x/y/z, s16 parent, u32 vertex count, u32
vertex offset; vertices are 8 bytes in the part's space); 28-byte polygons (u16 palette, u16
texture page, 4 UV pairs, 4 shades, 4 vertex byte offsets, 0xFFFF = triangle).
Unlike Tenchu 1, a polygon can join vertices of different parts: Tenchu 2 characters are one
continuous mesh whose vertices follow their part's bone (seamless joints). The GLB export keeps
that (one skinned mesh, each vertex weighted to its part).

## What this means for the roadmap
- Asset extraction for Tenchu 2 is feasible on the same footing as Tenchu 1 (container, models,
  textures done; motions, bundles and stages next).
- In-game replacement for Tenchu 2 now has its hook points: wrap `0x80018DB0` (one call per
  character, the model pointer as argument) and read the per-part matrices from the draw object,
  the same pattern as `model_replace.c` (record the packet range, skip the original triangles,
  draw the replacement in their place).
- The continuous meshes are good news for quality: replacements can be real skinned meshes
  rather than rigid parts.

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
3. Guest-invisible swap for Tenchu 2 (wrap `0x80018DB0`), like `model_replace.c`.
4. Batch export of all actors and weapons; Generate step and packs for Tenchu 2.
