# R6f — Tenchu 1 stages (2026-12-03)

Goal (roadmap R6f): Tenchu 1 stage extraction (terrain, props, placements, collision) to GLB /
Blender scenes. Exit criterion: mission 1 opens in Blender at the correct scale, with a collision
overlay. (Tenchu 2's share was done in R6c.)

Tool: `tools/assets/t1_stage.py <STAGE>` or `--all` → `local/assets/tenchu1/stages/<stage>.glb`
(derived from the player's disc, never committed). `--camera view.json` adds a glTF camera with the
game's view (position, 3x3 rotation, projection distance), for side-by-side checks.

## Formats (all our own readers; collision field layout from the decompilation's notes, read for facts)
| File (STAGE/<name>/) | Content | Layout |
|---|---|---|
| `MAP.MAD` | terrain, 72-394 blocks per stage | TMD archive (magic `0x96102900`, count, 16-byte entries: s16 -400, index, x, y, z, -1, u32 TMD offset - 8). World position = **10 x** (x, y, z); vertices are world units around it |
| `OBJECTS.MAD` | prop meshes (24 on mission 1) | same archive, no positions; one mesh per prop type, in type order |
| `STAGE.CON` | placements | 32-byte records: u32 kind (low half; 2 = prop, high half = index of the record naming its type), name[12] on type records, s32 x, y, z (world), s32 rotation about y (4096 per turn). Type records are placements too. Kinds 0 (stage), 6 (textures), 11 (effects, 7 on mission 1) are listed, not placed. `STAGE.POS` is the readable source of the same list |
| `STAGE.ACM` | collision ("area map"): floors | rows (s16 y, n, s32 node-list offset, s16 x1, z1, x2, z2) up to an all-zero row; n < 0: the offset points at a subdivision table whose first word is the list offset, \|n\| nodes. Nodes: s16 y, dy, x1, z1, x2, z2, u16 attribute, s16 division. Units 10 x world. Attributes: 0x0004 water, 0x0008 wood, 0x0100 damage, 0x0200 death, 0x4000 / 0x8000 slope along x / z (dy), base materials 0x0001 / 0x0002 |
| `IMAGE/COMMON.TPD`, `TIM.TPD` | textures | uploaded into a VRAM image as the game does; decoded per page + palette |

Output (1 unit = 1 mm, glTF axes x, -y, -z like the character exports): node `terrain` (one mesh,
materials `tex_<TSB>_<CBA>` with the game's texture page and palette, vertex colours), node `props`
(one mesh per type, one node per placement with its rotation), node `collision` (floor quads, sloped
where flagged, translucent, one material per surface: ground, material 2, water, wood, damage, death).

## Checks against the running game (A)
At the mission 1 start point (quick start `m1`, original models, 320 x 240) the game's camera was
read from RAM (position `0x800B5CD8`, rotation `0x800C4128`, as for the torch lights) with the GTE's
projection distance (H = 300):
- **Terrain scale:** projected block edges sit on the wall seams and floor line of the screenshot
  at 10x; 9x and 11x visibly miss (`local/reports/r6f/m1_scale_cmp.png`).
- **Collision:** projected floor boxes follow the street edges, and one sits exactly on the bucket
  standing at the right (`m1_acm_10_10.png`).
- **Props:** the plant, the bucket with its stick and the barrel land on the drawn ones; type order
  = mesh order (`m1_props.png`).
- **Textures:** 90 of 92 terrain textures equal the game's VRAM (captured at the same point) over
  the area their triangles use; the other two (a 15-bit page and one palette) differ, likely
  written at run time (animated surfaces).
- **Blender:** the GLB imported in Blender 4.5.9 and rendered from the exported game camera matches
  the screenshot (street, wall, bucket, plant); the terrain is 106.5 x 100.5 x 14 m. Top-down
  overview with the collision over it: walls, buildings, pond, river (`m1_blender_cmp2.png`,
  `akindo_top_cmp.png`).
- **All 12 stages** export without errors (49 s, 73 MB): 2-394 blocks, 3-377 placements, 41-2,624
  collision nodes each; death floors in the caves, damage floors and water where expected.

## Limits
- Water surfaces, the pond's included, are not part of the terrain (the game draws them as effects:
  `EFFECT` lines in `STAGE.POS`, kind-11 records); they are not exported yet, nor are other effects.
- Collision is floors only (the game derives walls from height steps between nodes); the subdivision
  tables' 4x4 cell masks are not used (every node of a list is drawn).
- Base material 0x0002 is labelled "material 2": the decompilation calls it buoyant, but on mission 1
  it covers roofs.
- Vertex colours are the stored ones; the game's per-vertex lighting at run time is not applied.
- Not checked in play (nothing in game changes).
