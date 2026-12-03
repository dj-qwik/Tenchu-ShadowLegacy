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
| Pack `enhanced-auto` | `blender_enhance.py` (batch) | 55 models: per-part weld, creases, one Catmull-Clark level, fitted so the smooth surface passes through the original vertices (since 2026-12-03, see below) |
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

## Enhanced pack: no more shrunken parts (2026-12-03)
User report (Tenchu 1, Character lighting): heads "barely attached by a tiny triangle", bodies that
do not look right, and Rikimaru's face seemingly on backwards. Cause: Tenchu 1 characters are
separate rigid parts, and Catmull-Clark subdivision of a closed part shrinks it towards its middle
(mean 54 mm per vertex over the 55 characters; Rikimaru 37 mm): thin necks, balloon thighs, gaps at
every joint, ears floating off the head, and the head's open underside (14 boundary edges) pulled
wide, so the inside of the face showed through. `blender_enhance.py` now fits each part first: the
control points are moved, over 6 rounds, by the remaining offset between each original vertex and
its subdivided position, until the smooth surface passes through the original vertices again
(mean 3 mm left; `--fit=0` gives the old result). Volume, joints and the head's opening match the
game's own model; the surfaces stay rounded.

Results (A): all 55 characters re-enhanced in 15 s, none failed; Blender turnarounds of Rikimaru
(original / old / fitted) and the in-game mission 2 quick start (old / fitted) show the full neck,
closed shoulders, elbows and knees, and the original proportions. Shots:
`local/reports/r6e/t1_fit_cmp.png`. Not checked in play (M).

Tenchu 2 (same day, on request): its continuous meshes have no gaps at the joints but thinned the
same way (mean 32 mm per vertex over 267 characters, weapons and items; Rikimaru 25 mm: narrower
shoulders, thinner arms and legs, thin scabbard). The whole-mesh path is fitted the same way now
(mean 1.2 mm left, worst 8 mm; 267 / 267 in 33 s, none failed) and the pack's Tenchu 2 section was
regenerated (831 material maps). Training Course shot (old / fitted): fuller shoulders, arms, hands,
sword guard and scabbard. Shots: `local/reports/r6e/t2_fit_cmp.png`.

## Replacements take the game's lighting (2026-12-03)
User report: Echigoya (end of mission 1, lantern-lit room) showed "a big hole where his face
should be". Reproduced from the user's quick save (local start point `echi`, the user's own
launcher settings: Character lighting off, Smooth motion, FSR, 16:9, HD textures): the face
texture was there, but at full brightness. Tenchu 1 lights characters per vertex (the colour the
GTE computes for each corner, written into the packets); our replacements drew their textures as
they are (0x80), so in the warm, dim room his pale face became a white blank with only the
dark eye band left, and everything looked flat and too bright (at night too). Not HD textures (same
without them) and not geometry.
Fix (`model_replace.c`): when a part is recorded, the mean colour of the game's own primitives
in its packet range (gouraud and flat, raw-textured ones skipped) is kept as that part's light.
The PS1-path replacement multiplies its vertex colours by it; the host layer uses it as Tenchu 1's
lighting table (each vertex indexed by its part), as Tenchu 2's per-vertex table is used.
`SHADOW_T1_GAME_LIGHT=0` turns it off (A/B); counter `shadow.models.game_lit`.

Results (A): the `echi` scene with the user's settings: warm skin, eyes and mouth visible, collar
and hands in the original's tones, both on the PS1 path and with Character lighting; mission 2 at
night: the replacement as dark as the original game's model. Shots:
`local/reports/r6e/echi_scene/` (`face_fix.png`, `face_host.png`), `local/reports/r6e/m2_light_cmp.png`.
Limits: one colour per part (the game's shading inside a part is not reproduced; with Character
lighting the per-pixel moonlight adds it back). Not checked in play (M).

## The hole in Echigoya's face (2026-12-03, second report)
After the lighting fix the user still saw "a big hole" in his face in the same cut-scene (Smooth
motion on, Character lighting off). Dense captures of the "Get him, get him!" shot showed it: the
face triangles were drawn, then covered by the inside of the back of his head. The PS1-path
replacement sorted each part's triangles by texture first (fewer state changes) and depth second,
trusting the depth test to hide what lies behind; the face's palette sorts first, and wherever that
test does not hold (Smooth motion's redrawn frames), the head's far side, drawn later, painted over
it. Now the triangles go strictly far to near (semi-transparent ones last), which is right with or
without the depth test. Texture switching was ruled out first: a new developer readout
(`mod_cmd shadow.models tex`) lists, per recent part, the page / palette words in the game's own
packets next to the replacement's: identical for his head at every moment of the scene.
Results (A, the user's save and settings): the face is visible in the frames where the hole was;
one frame in 30 still shows thin dark lines across it (painter order on a concave head). Shots:
`local/reports/r6e/echi_scene/zS.png` (after), `zz.png` (the hole before).

## Faces keep their expression; no crack lines (2026-12-03)
User report: Hanbe (Echigoya's bodyguard; his taunt after he kills you) had a face "too big for
his head", the corners of his eyes and brows dragged down (an angry look turned sad), and thin
dark lines crossed replacement faces. Compared at the same shot (`echi` point, the user's
settings): the game's own model (pack off), the unsmoothed `original` pack, and Enhanced.
- The unsmoothed pack keeps his determined expression, so the smoothing caused it: rounding the
  head bent his flat, painted face panel, folding the outer eye and brow corners away and down,
  and widened the face against its hair.
- Turning off texture-coordinate smoothing (Blender's UV smoothing had moved points inside each
  texture area) and creasing designed hard edges removed the crack lines (and a dotted line on his
  chest), but not the droop.
`blender_enhance.py` now: (1) creases edges where two textures meet at more than 50 degrees and any
fold over 80 degrees (`--crease=0` off); (2) interpolates texture coordinates linearly; (3) keeps
the head of Tenchu 1's 15-part humans (part02, 48 of 55 characters) as the game made it
(`--keep-head=0` smooths it too). Results (A): Hanbe's taunt close-up matches the game's own face
(angular panel, level brows), no crack lines; the body stays smoothed. Shots:
`local/reports/r6e/echi_scene/hanbe_keephead_cmp.png` (original / before / now).
Tenchu 2's Enhanced models are unchanged by this (no report there).

## Smooth motion: replacement characters tore apart (2026-12-03)
User report: "a lot of flicker on all the characters, certain parts popping in and out" (Smooth
motion on, Character lighting off). Bursts of consecutive composed frames (`present_shot` with
`PSX_PRESENT_SHOT_BURST`) in the `echi` scene, the user's settings: in Smooth motion's in-between
frames, Hanbe's hand and face broke into shards and his sword arm jumped, then snapped back on
every real frame.
Cause: Smooth motion moves a vertex between two real frames by its projection identity and
camera-space position, which the emulator reports for the game's own triangles. The replacement's
triangles had none, so the in-between frames could not move them with the character.
Fix, two parts:
- `model_replace.c` reports an identity (character, part, triangle; top byte 0xA5) and the
  camera-space position for one corner of each replacement triangle (the frame generator moves
  the other corners with it, its "neighbour" rule). One corner instead of three keeps the pairing
  cost down: with all corners the pairing took 4.4 ms per real frame instead of 0.6 ms
  (`SHADOW_MODEL_FG_IDS`: 0 off, 3 every corner, 2 test records without identities).
- `patches/common/fg_objects_patch.cmake` (new; patched copy of the framework's `frame_gen.c`,
  anchor-checked like `fg_buffer_patch.cmake`): marked vertices are left out of the camera fit
  (sampling, inlier counts, minimums), so thousands of moving character vertices cannot outvote
  the world (with them counted, every in-between frame of the fight was rejected), and are placed
  as moving objects, as the game's own characters are.
Results (A, Hanbe fight from the `echi` point): body, hands and face whole in every frame, the arm
moving through the in-between frames. Cost (mission 2 quick start, the user's settings, walking, 3
alternating runs): about 57 vs 64 presented frames per second; with Character lighting the host
layer interpolates characters itself and is unaffected. Shots: `local/reports/r6e/zoom_f_off.png`
(torn), `zoom_f3_one.png` (now).

