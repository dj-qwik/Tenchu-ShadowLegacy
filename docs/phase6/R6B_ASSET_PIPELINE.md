# R6b — Tenchu 1 asset pipeline v1 and replacement models (2026-12-01)

Part of the expanded Phase 6 plan ([ASSET_PIPELINE_FEASIBILITY.md](ASSET_PIPELINE_FEASIBILITY.md)).
Everything below is generated on the player's PC from their own disc; nothing game-derived is
committed or shared.

## For players
1. Launcher → Tenchu 1 game page → **3D assets → Generate** (a few minutes; Blender must be in
   `local/tools/` for the enhanced and mannequin packs).
2. Settings → Remastered → **Character models**: Original (game) / Enhanced (generated) /
   Mannequin (test).
3. Play. The option turns on anti-wobble (PGXP) and its depth buffer, which the swap needs.

## What Generate does (`tools/assets/t1_generate.py`, also `shadow.py assets generate tenchu1`)
| Step | Tool | Result (2026-12-01) |
|---|---|---|
| Extract `\TENCHU\DATA.VOL` (read-only) | `t1_vol.py` | 516 files |
| Export characters and weapons | `t1_batch.py` → `t1_character.py` | 57 characters (55 rigged and animated with a skin; 2 single-part), 59 weapons/items, 0 failures; per-character texture sources chosen by VRAM coverage (most 100%; a few animals/items lower, listed in `report.json`) |
| Pack `original` | `packs.py` | 55 models, round-trip check |
| Pack `enhanced-auto` | `blender_enhance.py` (batch) | 55 models: per-part weld, creases, one Catmull-Clark level |
| Pack `mannequin-test` | `blender_mannequin.py` | Rikimaru and Ayame, procedural (no game geometry) |

## How replacement works in game (`patches/common/model_replace.c`)
Guest-invisible: the game draws every character exactly as on the PS1 (code, RAM, ordering table,
packet buffer, CPU cycles untouched); the swap happens in the renderer:
1. A wrap of the part-draw routine (MAIN.EXE 0x8005B3A0, from the part loop) lets the original run
   and records the packet-buffer range it filled plus the part's GTE matrix.
2. Wraps of `pgxp_get_precise_vertex` and the `gr_draw_*_triangle` facade drop the original
   triangles of replaced parts when the GPU renders them; the first one of a part draws the
   replacement: projected with the recorded matrix plus the GPU drawing offset, sorted back to
   front, exact sub-pixel positions, PGXP depth, perspective-correct UVs, the game's own textures.
3. Characters are matched by fingerprint (per-part vertex counts of the original mesh), so a pack
   entry `HUMAN/RIKIMARU.MAD` finds Rikimaru in every level.
4. Ranges are trusted only for the current and previous game frame (counted from repeated part
   draws) and only while their packet words are unchanged (the game double-buffers packets; a
   stale range once hid an enemy's naginata, fixed).

## Pack format (community packs)
`local/packs/<id>/pack.json` + GLB files; `shadow.py packs build <id>` (or `packs.py`) converts them
for the game:
```json
{"format": 1, "id": "my-pack", "name": "My pack", "game": "tenchu1",
 "author": "...", "licence": "CC-BY-4.0", "shareable": true,
 "models": [{"target": "HUMAN/RIKIMARU.MAD", "file": "rikimaru.glb"}]}
```
- Models: rigged GLB with the same part count as the target, joints named `part00..partNN` or the
  humanoid names in `tools/assets/t1_rig.json` (Hips, Chest, Head, Right/Left Upper/Lower Arm,
  Hand, Upper/Lower Leg, Foot). Each triangle follows the joint most of its vertices are weighted
  to (rigid parts, like the original).
- Matching data comes from the player's extracted disc at build time, so a shareable pack holds
  only its own content. Packs generated from the disc are marked `"shareable": false`.
- Practical workflow for better models: open `local/assets/tenchu1/models/<name>.glb` in Blender
  (rig, original mesh, textures, animations for reference), model a replacement per part or
  skin a new body to the 15 joints, export GLB with the same joint names, add it to a pack.

## Verification
- Round-trip pack: matches the original closely on Rikimaru (missions 1 and 10, Level 1 route)
  and on the mission 4 enemy, including the moments with her naginata
  (`local/reports/r6b/packs/sheet.png`, `m4_weapon.png`). Faces are slightly brighter: the
  converter stores one colour per triangle, the original shades per vertex.
- Replays (Level 1 route, headless): option off in sync 0 pages; **option on (enhanced pack) in sync
  0 pages** — the swap does not touch the guest.
- Save-state loads work with the option on (quick-start points).
- Performance (Level 1 route f11500-12400, Remastered): 60 fps with and without the enhanced
  pack; render-thread records 100k -> 363k per second, render busy time unchanged within noise
  (332 -> 280 ms/s), GPU power 5.0 -> 7.3 W.

## Limits (v1)
- Tenchu 1 only; Tenchu 2 is R6c (its formats and renderer differ).
- Replacements are drawn the PS1 way (texture × colour, no per-pixel lighting): good for shape
  changes, flat for new geometry (the mannequin). Proper shading needs the host renderer (R6d).
- Weapons, props and scenery are exported but not replaceable in game yet (they use other draw
  paths).
- Animation in-betweens in the exported GLBs are linear (the game uses a Hermite spline).
