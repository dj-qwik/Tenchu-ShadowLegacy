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
| Motions `.MOT` | Located by name pattern (`%s%c_%02d.mot`); format not decoded yet | — |
| Stages `.MCD` / `.LAY` | Located (`MAP<n>\MAP.MCD`, `MAP2.MCD`, `MAP3.MCD`, layouts `SEQ<nnn>.LAY`); not decoded yet | — |
| Runtime character draw path | Not located yet: no Tenchu 1 patterns; the 28-byte polygon records are not read directly by any routine (probably converted at load); the full-matrix loaders found are a point-visibility test (`0x8004E35C`) and one other (`0x8004A748`, 1 caller) | `local/reports/r6c/` |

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
- In-game replacement for Tenchu 2 needs its draw path. Next step: a runtime trace like Tenchu 1's
  (record GTE matrix loads and their callers while a known character is on screen, then follow
  the matrices to the vertex transform), possibly with Ghidra for the larger routines.
- The continuous meshes are good news for quality: replacements can be real skinned meshes
  rather than rigid parts.

## Next steps (R6c continued)
1. Motion format (`.MOT`) → glTF animations, verified against a running pose (as for Tenchu 1).
2. `.CAB` unpacking (same key scheme) and better name recovery from it.
3. Runtime draw path and a guest-invisible swap like `model_replace.c`.
4. Batch export of all actors and weapons; Generate step and packs for Tenchu 2.
