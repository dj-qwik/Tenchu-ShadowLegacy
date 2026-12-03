# Changelog

Format: Keep a Changelog. Versions are project checkpoints, not playable releases, until stated.

## [0.9.2-dev] — 2026-12-03 — R6g: a real ninja outfit for the modern Rikimaru
### Changed
- The modern Rikimaru wears an authored ninja suit instead of the generated garments: "F_Ninja" by
  Mindfront (MakeHuman community pack suits03, CC BY 4.0; credited in THIRD_PARTY_NOTICES and the
  pack's `pack.json`): hood, face mask with an eye slit, wrapped jacket, belt, trousers, wrapped
  shins, tabi, with its own colour and normal maps. Characters list authored clothes under
  "clothes" in `modern_characters.json`; the generated outfit remains the fallback.
### Fixed
- Modern characters: skin around the eyes stays under a mask (no lidless eyes in the slit); the
  body height for the fit ignores skin hidden by clothes (was 1.6 % too tall under a hood); the
  Blender preview no longer cuts half the head away when clothes hide skin.

## [0.9.1-dev] — 2026-12-03 — R6g: modern characters, first slice
### Added
- Skinned characters with their own images in the host renderer (SLM4: up to 4 joint weights per
  vertex, inverse binds, base-colour and normal-map images, roughness / metalness), for
  Remastered characters that follow the game's animation (`gltf_to_slm.py --skinned`).
- MPFB pipeline: `tools/assets/t1_modern.py` + `blender_modern.py` build a modern character from
  MPFB (installed into the project's portable Blender, CC0 system assets), fit it onto the game's
  skeleton, generate its outfit and write it as SLM4 (`local/packs/modern`). Rikimaru first.

## [0.9.0-dev] — 2026-12-03 — R6f: Tenchu 1 stages
### Added
- `tools/assets/t1_stage.py`: Tenchu 1 stages to GLB (terrain from MAP.MAD at its 10x block scale,
  props from OBJECTS.MAD placed by STAGE.CON, collision floors from STAGE.ACM as a translucent
  overlay coloured by surface; `--camera` adds the game's view). All 12 stages; checked against the
  running game's camera and in Blender. `tools/test_t1_stage.py`.

## [0.8.15-dev] — 2026-12-03 — Smooth motion keeps replacement characters whole
### Fixed
- With Smooth motion on, replacement characters on the original drawing path (Character lighting
  off) broke into shards and popped in the in-between frames (user report). Their triangles now
  report identities to the frame generator (one corner each) and a patched copy of its camera fit
  (`patches/common/fg_objects_patch.cmake`) treats them as moving objects. Costs about a tenth of
  the presented frame rate on this laptop with Enhanced characters on screen.

## [0.8.14-dev] — 2026-12-03 — Tenchu 1 faces keep their expression
### Fixed
- Tenchu 1 Enhanced models: heads of the 15-part humans keep the game's own shape (rounding bent
  the flat painted faces: Hanbe's angry look turned sad and his face looked oversized); designed
  hard edges are creased; texture coordinates are no longer smoothed, which also removed thin
  dark crack lines across faces (`blender_enhance.py` `--crease`, `--keep-head`).

## [0.8.13-dev] — 2026-12-03 — No more hole in Echigoya's face
### Fixed
- Replacement characters on the original drawing path (Character lighting off) are drawn far to
  near: sorted by texture first, the inside of Echigoya's head could paint over his face where the
  depth test did not hold (Smooth motion), leaving the "hole" (user report, the user's save).
### Added
- Developer readout `mod_cmd shadow.models tex`: texture page / palette words per recent part, game
  vs replacement.

## [0.8.12-dev] — 2026-12-03 — Tenchu 1 replacements take the game's lighting
### Fixed
- Tenchu 1 replacement characters ignored the game's per-vertex lighting and drew their textures
  at full brightness: flat and too bright everywhere, and Echigoya's pale face turned into a
  white "hole" in his lantern-lit room (user report, reproduced from the user's save). Each part
  now takes the mean colour the game computed for its own primitives, on the PS1 path and with
  Character lighting. `SHADOW_T1_GAME_LIGHT=0` for A/B tests.

## [0.8.11-dev] — 2026-12-03 — Material map uploads keep the GL unpack state
### Fixed
- Material-map uploads now set and restore the GL unpack state (row length, skips, alignment)
  instead of assuming the defaults.
### Known
- KI-034: heap corruption with Character lighting and the render thread, seen only while taking
  automated screenshots during Tenchu 1's intro; not seen in play or replays yet.

## [0.8.10-dev] — 2026-12-03 — Enhanced models keep their shape (both games)
### Fixed
- Tenchu 1's Enhanced character models no longer shrink: subdivision of each separate body part
  pulled it towards its middle (thin necks with the head on a sliver, balloon thighs, gaps at the
  joints, the inside of the face showing through the head's opening). `blender_enhance.py` now
  fits each part so the smooth surface passes through the original vertices (`--fit=N`, default 6
  rounds); the Tenchu 1 section of the Enhanced pack was regenerated.
- Tenchu 2's Enhanced models (whole meshes) are fitted the same way: their limbs, shoulders and
  weapons had thinned (mean 32 mm per vertex); the Tenchu 2 section was regenerated.

## [0.8.9-dev] — 2026-12-02 — R6e: generated materials
### Added
- Generated materials for lit characters (Remastered, with Character lighting): building a model
  pack now also makes, for each textured material, a map of surface detail (height slopes),
  roughness and metalness from the model's own texture (`tools/assets/materials.py`, `.slmat`
  beside each `.slm`; per-asset overrides in the pack's `materials.json`). The host shader bends
  its normals with them (cotangent frame, no stored tangents) and takes roughness and metalness
  per pixel. Launcher option Settings → Remastered → Character materials (Generated / Plain);
  `SHADOW_HOST_MATERIALS`, `SHADOW_HOST_MATDEBUG` (tests); `frame_gen` `sl_host[7]`.
- `tools/test_materials.py` (generator, overrides, file layout; synthetic images).
### Changed
- Host shader: screen derivatives are taken before any discard (were taken after).

## [0.8.8-dev] — 2026-12-02 — R6d: torch shadows in Tenchu 2
### Added
- Character lighting's torch light and shadows now work in Tenchu 2 too: its bonfire flames are
  taken from the game's sprite sort (the flame routines' calls, checked by return address and
  call instruction), range 4,500 (Tenchu 2's characters are about a third of Tenchu 1's size).
- Quick start point `tenchu2 toda` (Lord Toda's War Camp, rain and bonfires), reached through the
  US version's own all-missions code on the mission screen.
### Fixed
- Torch shadows on Tenchu 2's depthless near floor: torch tiles use the ground plane under the
  character there, as the moon shadows do.

## [0.8.7-dev] — 2026-12-02 — R6d: torch and lantern shadows (Tenchu 1)
### Added
- Character lighting (Remastered) in Tenchu 1 now also lights characters from the nearest bonfire
  or stone-lantern glow and casts their shadow from it: a perspective shadow tile per character
  (atlas grown to 2048 x 4096), darkening surfaces behind the character that face the flame,
  fading with distance, plus a warm light on the character. Light positions are read from the
  game without changing it: bonfires from its map-object table (with the frame's camera),
  lantern glows from its sprite sort. `SHADOW_HOST_TORCH` (0 = off, tests); `frame_gen`
  `sl_host[6]` counts torch tiles.
- Developer probe `SHADOW_LIGHT_PROBE` (TCP `shadow.lights`, `shadow.sprites`): the games'
  semi-transparent draws and sprite-sort calls, used to find the fires.
### Known
- Tenchu 2's fires are not found yet (KI-031): no start point has fire, and its library sprite
  sort sees only the HUD on the Training Course.

## [0.8.6-dev] — 2026-12-02 — Quit crash fixed (KI-032)
### Fixed
- Quitting with the render thread on (Smooth motion and Remastered setups) could end with a
  crash code instead of 0: `exit()` destroyed static objects while the render thread still drew
  the in-game menu overlay. `patches/common/clean_exit.c` wraps `exit()` and stops the render
  thread first (the framework's own stop). With exit work held 3 s to widen the window: 7 of 8
  quits crashed before; after, none crashed (19 of 21 exit 0 at once, 2 hit
  KI-033 below); earlier builds of the fix: 138 of 146 exit 0, the other 8 KI-033, no crash. The HD replay captures that crashed 5 of 8 times
  now exit 0. Memory cards were never at risk (written through per sector).
### Known
- KI-033 (new): about 1 exit in 25 stalls for minutes in kernel-side process teardown, with
  or without the fix (pre-existing; seen in automated hidden-window runs).

## [0.8.5-dev] — 2026-12-02 — R6d: Tenchu 1 in the host scene layer
### Added
- Character lighting works in Tenchu 1: the game draws each character part by part, and the
  parts of one character in one game frame are gathered into a single host draw (a matrix per
  part), so Tenchu 1 characters get per-pixel moonlight, moon shadows, motion interpolation in
  Smooth motion and HD textures like Tenchu 2's. Tenchu 1 packs carry no normals: smooth ones
  are computed when the mesh is built. Faster than the PS1 path in the same runs. Launcher
  label no longer says "Tenchu 2".
### Changed
- Smooth motion's blend of a part that is collapsed in one of the two frames takes the redrawn
  frame's matrix (was a linear blend).

## [0.8.4-dev] — 2026-12-02 — R6d: HD textures on host-drawn characters
### Added
- With an HD texture pack on, host-drawn characters use its images: meshes are sorted by
  material, each material's replacement is looked up through the framework's HD system over
  its UV footprint, and the mesh is drawn range by range with it (mip-mapped, the framework's
  alpha rules, indexed replacements through the live palette). 92% of textured character
  ranges matched on the Training Course route. Frame rate and Smooth motion unchanged.
### Known
- KI-032 (new, framework): quitting with the render thread on can end with 0xC0000374 (the
  render thread draws the menu overlay after static destruction began); timing-dependent,
  not caused by R6d. KI-031 updated.

## [0.8.3-dev] — 2026-12-02 — R6d: character motion interpolation in Smooth motion
### Added
- Smooth motion's in-between frames pose host-drawn characters between the two real frames:
  each draw is matched to the same character in the other frame and its part matrices are
  blended (quaternion slerp, scale and translation linear). Their shadows follow (in-between
  frames render their own shadow tiles). Before, characters showed the next real frame's
  pose until it arrived. No measurable frame-rate cost; replays in sync.
### Known
- KI-031 updated: up to 8 shadow-casting characters per frame; unmatched characters (appear,
  vanish, camera cut) show their real pose.

## [0.8.2-dev] — 2026-12-02 — R6d: character moon shadows
### Added
- Moon shadows of host-drawn characters (Remastered, with Character lighting): each character
  renders its depth from the moon into a tile of a 2048 x 2048 shadow atlas, and a new post
  pass (`postfx/slshadow.glsl`) darkens the world and the characters behind it (3x3 PCF,
  strength 0.5). Works in 4:3, 16:9 and Smooth motion; no measurable frame-rate cost on the
  Training Course. On Tenchu 2's depthless near floor the shadow falls on the ground plane
  under the character (sent with each draw).
### Fixed
- Post chain screen centre (framework, both games): `u_proj` used the GTE screen offset only,
  but both games leave it at 0,0 and centre the picture with the GPU drawing offset, so
  Moonlight, AO, depth fog and shadows rebuilt positions half a screen off. The patched post
  executor now adds the latched drawing offset (measured 160,120 in both games).
### Known
- KI-031 updated: shadows come from host-drawn characters and the moon only.

## [0.8.1-dev] — 2026-12-02 — R6d started: host scene layer, first slice
### Added
- Host scene layer (Remastered, opt-in: Settings → Remastered → Character lighting; Tenchu 2):
  replacement characters are drawn by our own GL program in the game's draw order, with the
  game's texture and per-vertex lighting plus a per-pixel moon light (GGX specular, wrapped
  diffuse, rim), depth-tested against and written into the game's depth. A render-thread
  command (`RTH_SL_HOST`) added to the patched renderer copy (`patches/common/host_scene.*`,
  `fg_buffer_patch.cmake`), kept by Smooth motion. Faster than the PS1 path (158 vs 104 fps
  with the enhanced pack). Replays stay in sync (presentation only).
- Packs carry smooth normals (`NRM3` chunk in SLM3, read by builds since this one; older
  readers ignore it). `modern_camera.c` shares the moon direction with the layer.
### Known
- KI-031: first-slice limits (Tenchu 2 only, no shadows yet, next-frame pose in Smooth
  motion's in-between frames, no HD textures on host-drawn characters).

## [0.8.0-dev] — 2026-12-02 — Checkpoint: R6c (Tenchu 2 discovery) complete
### Changed
- R6c closed: Tenchu 2's volume, characters, motions, stages, objects, sky, collision, mission
  variants and layouts are all read by our own tools and checked against the running game
  (summary: docs/phase6/R6C_TENCHU2_DISCOVERY.md, close-out). ASSET_PIPELINE.md rewritten as
  the current overview. Roadmap: R6c done, next R6d; deviation recorded (Ghidra not needed).
  Tag `checkpoint-2026-12-02-phase6-r6c`.

## [0.7.14-dev] — 2026-12-02 — Tenchu 2 mission layouts and trigger zones
### Added
- `tools/assets/t2_layout.py`: mission layouts (`SEQ<mission>.LAY`: player start, actors named
  from the game's character table, patrol routes), each mission's stage, and a glTF of markers
  and routes per mission to lay over the stage. 56 missions, 600 actors, 278 routes.
- `t2_stage.read_osd` reads the trigger zones (the OSD's third list).
- `tools/test_t2_stage.py`: layout and trigger tests.

## [0.7.13-dev] — 2026-12-02 — Tenchu 2 mission variants
### Added
- `t2_stage.py --variant e|e2|2`, `--evening`, `--all-variants`: the alternate object sets and
  the evening backdrop some missions use, with the game's selection rules (mission number and an
  in-mission flag) recorded in the tool and in docs/phase6/R6C_TENCHU2_DISCOVERY.md. 24 extra
  stage exports.
- `t2_collision.py --file MAP2.MCD|MAP3.MCD`, `--all-variants`: the extra collision of 3 missions.
### Found
- The per-mission bundles `MG<n>.CAB` / `ME<n>.CAB` are loading caches (846 stage pieces, all
  identical to the stage files).

## [0.7.12-dev] — 2026-12-02 — Tenchu 2 stage collision
### Added
- `tools/assets/t2_collision.py`: Tenchu 2's stage collision (`MAP.MCD`: 16 m cells of flat and
  sloped floor boxes with 4x4 masks) read, queried exactly like the game's floor test, and
  exported per stage as coloured surfaces (flat, slopes, "no floor"). 62,784 boxes over 23
  stages; recorded player positions stand on the reproduced floor.
- `tools/test_t2_stage.py`: a collision query test (flat, slope, mask).

## [0.7.11-dev] — 2026-12-02 — Tenchu 2 stage objects and sky
### Added
- `t2_stage.py`: placed and interactive objects (`MAP.OSD` + `MAPOBJ.ARC`, named from the
  developers' list where the stage has one) and the sky (dome and far scenery), each in its own
  node of the stage GLB; `--no-sky`, `--no-objects`. 3,528 objects over 23 stages; on the
  Training Course every record equals the game's own runtime table.
- `tools/test_t2_stage.py`: 5 unit tests (cell order, OSD records, rotation, ARC, TIM upload).
### Fixed
- `t1_formats.tim_blit(..., clut_last=True)` for TIMs whose image overlaps their own CLUT (the
  Tenchu 2 sky came out without colours). Default order unchanged.

## [0.7.10-dev] — 2026-12-02 — Tenchu 2 stages exported
### Added
- `tools/assets/t2_stage.py`: Tenchu 2's stage geometry decoded (16 m streaming cells: `MAP.MSD`
  grid + one `MAP%04d.MDL` piece per filled cell) and exported to one textured GLB per stage.
  23 stages, 438,996 triangles; the Training Course (MAP0) checked in game: the player stands
  on an exported floor at every sampled position.

## [0.7.9-dev] — 2026-12-02 — Tenchu 2 motion blend-in
### Added
- `t2_motion.py`: the blend-in between clips (`blend_frames`: the game folds the current angles
  into half a turn, then moves them by (first key - value) / remaining ticks each tick).
  `verify` now accounts for every captured frame: 2,145 of 2,145 exact (2,095 inside clips,
  50 blend frames, root translation included).
- `tools/test_t2_motion.py`: 7 unit tests on synthetic data (key hits, wrap, blend, MOT and
  bundle parsing).

## [0.7.8-dev] — 2026-12-02 — Tenchu 2 motions decoded
### Added
- `tools/assets/t2_motion.py`: Tenchu 2's `.MOT` motions decoded and evaluated exactly as the game
  does (keyframes with Hermite / Catmull-Rom blending in the game's integer arithmetic; format in
  docs/phase6/R6C_TENCHU2_DISCOVERY.md). Motions sit in each stage's `R_/A_/T_<nn>.CAB` bundle;
  1,752 clips (Rikimaru 617, Ayame 637, Tatsumaru 498) export as JSON and as glTF animations on
  the character (`export`). Checked against 2,145 frames recorded from the game (`verify`): all
  2,095 frames inside a clip match exactly; the 50 blend-in frames at clip starts (a cross-fade
  from the previous pose) are not modelled yet.
- `t2_character.py --motion R_10 [--clips ...]`: add decoded clips to a character export.
### Fixed
- Docs: the motion data is plain keyframes, not bit-packed as noted earlier.

## [0.7.7-dev] — 2026-12-02 — Dithering option
### Added
- Settings -> Video -> Dithering: Off (default for Enhanced / Remastered), Fine, Original. The PS1's
  4x4 dither on shaded polygons, enlarged by the internal resolution and sharpened, showed as a
  grid of lines on characters and the HUD (user report). Classic keeps the original pattern.
### Known
- Moonlight lighting draws horizontal lines at non-integer window sizes (KI-030); turned off in
  the user's settings, which they confirmed looks right.

## [0.7.6-dev] — 2026-12-02 — Play-test fixes 2: HD texture text in both games, full-detail models
### Fixed
- HD textures (both games): semi-transparent pixels kept (alpha level 143 was snapped to opaque:
  solid title letters and a solid light shaft over Rikimaru on Tenchu 1's character select);
  colour fill of transparent areas black beyond one texel (patterned boxes behind blended text);
  only the largest sub-rectangle of an upload gets a replacement (stacked copies); text-like
  textures keep native pixels (`shadow.native_textures`, replaces 0.7.5's broader "dynamic" rule,
  which had also taken the loading orbs and many faces native). Packs re-upscaled.
- Tenchu 1 title: blended grey caption overlays ("TENCHU", "STEALTH ASSASSINS", "START") keep
  native pixels too (rough dark edges around the upscaled letters).
### Changed
- Enhanced character models back to full subdivision (the 2x triangle cap made them look
  faceted); `blender_enhance.py --budget=N` stays as an option. Packs regenerated.

## [0.7.5-dev] — 2026-12-02 — Play-test fixes: Tenchu 2 text, intro audio, model cost; Settings tabs
### Fixed
- Tenchu 2 garbled story / briefing text with HD textures on: textures the game writes into VRAM
  piece by piece are "dynamic" and never get an HD copy (`shadow.dynamic_textures`); existing
  ones are moved to `replacements-dynamic/` at launch (kept). Applies to both games.
- Tenchu 2 intro / menu audio crackle in Enhanced and Remastered (KI-029): new `menu_budget.c`
  suspends PGXP tracking and presents 4:3 while MENU.EXE (interpreted) runs; intro and menus
  now hold 60 fps with no underruns (one ~8 s stretch dips to ~58 fps with HD textures on).
### Changed
- Launcher Settings split into sub-menus: Video, Remastered, Audio, Controls, Profiles
  (`--page settings:<tab>` for screenshots).
- Replacement models: opaque triangles drawn grouped by material when the PGXP depth buffer is
  on (fewer renderer batches); Blender enhancement capped at 2x the original's triangles
  (`--budget`), packs regenerated (Enhanced Tenchu 2 Rikimaru 2,604 -> 888 triangles; presented
  frames with Smooth motion ~100 -> ~132/s on this PC).

## [0.7.4-dev] — 2026-12-01 — Phase 6 R6c (part 4): Tenchu 2 weapons and items
### Added
- Tenchu 2 weapons (127) and items (26) exported with their shared texture archives and
  included in the generated packs (267 models each); weapons replace in game (sword sheathed
  and in hand).
### Changed
- Tenchu 2 recognition hashes vertex positions as well as the UV layout (left / right pieces);
  recognition cache keyed by the loaded model (512 entries); loader holds up to 1,024 models.
- Tenchu 2 pack files are named `<folder>_<name>.slm` / `.glb` (folders reuse names).

## [0.7.3-dev] — 2026-12-01 — Phase 6 R6c (part 3): Tenchu 2 character models in game
### Added
- Remastered → Character models now works in Tenchu 2: `model_replace.c` serves both games
  (guest-invisible swap; per-vertex part matrices and the game's own lighting table; live texture
  page / palette per material; costume variants told apart by UV layout).
- Game page → 3D assets → Generate for Tenchu 2 (`t2_generate.py`, `t2_batch.py`): 114
  characters exported; packs `original`, `enhanced-auto`, `mannequin-test`.
- SLM3 pack format (`gltf_to_slm.py --mdl`); `pack.json` format 2 (one pack, both games).
- Blender enhancement: whole-mesh mode for continuous (Tenchu 2) meshes.
- `SHADOW_MODEL_DEBUG` developer switch and `shadow.models` debug command.
### Fixed
- Both games: a dropped original triangle's sub-pixel position / depth / perspective state could
  reach the next draw (Tenchu 2's HUD gauge vanished with a pack on).
- `quickstart.start` no longer leaves a half-started game running when the state load fails.
- `t2_character.py`: models whose parents follow their children; MDLs recognised by structure.

## [0.7.2-dev] — 2026-12-01 — Phase 6 R6c (part 2): Tenchu 2 draw path and motion capture
### Added
- `tools/assets/t2_motion_capture.py`: records a character's per-frame pose from a replayed run
  (RAM-write trace, every frame exact) — interim animation source until `.MOT` is decoded.
- `t2_character.py --anim`: adds captured motions to the GLB as glTF animations (verified in
  Blender: Rikimaru, 379 frames).
### Found
- Tenchu 2 character draw path (`0x80018DB0`, hot loop copied into low RAM), per-part pose
  records (draw object +0x5C, 0x58 bytes, Y·X·Z angles at +0x50) and the `.MOT` decoder location
  (`0x8001B4D4` → `0x8002EC0C`). Details in `docs/phase6/R6C_TENCHU2_DISCOVERY.md`.
### Not done yet
- `.MOT` decoding, `.CAB`, stages, in-game replacement for Tenchu 2.

## [0.7.1-dev] — 2026-12-01 — Phase 6 R6c (part 1): Tenchu 2 discovery
### Added
- `tools/assets/t2_vol.py`: reads Tenchu 2's VOLUME.DAT (layout and the game's name hash
  worked out from GAME.EXE), extracts all 4,756 files read-only, recovers 622 file and 40
  directory names from the executables' strings.
- `tools/assets/t2_character.py`: actor `.MDL` + `.ARC` to a rigged, textured GLB (continuous
  skinned mesh). Rikimaru and Tatsumaru verified in Blender.
- `docs/phase6/R6C_TENCHU2_DISCOVERY.md`: formats, findings, next steps.
### Not done yet
- Motions, level bundles, stages, runtime draw path (no in-game replacement for Tenchu 2 yet).

## [0.7.0-dev] — 2026-12-01 — Phase 6 R6b: Tenchu 1 asset pipeline v1 and replacement models
### Added
- Game page → **3D assets → Generate** (`shadow.py assets generate tenchu1`): extracts the disc,
  exports 57 characters (rigged, animated GLB) and 59 weapons, builds packs `original`,
  `enhanced-auto` (Blender) and `mannequin-test` (procedural).
- Settings → Remastered → **Character models**: Original / Enhanced (generated) / Mannequin (test).
- `patches/common/model_replace.c`: guest-invisible replacement at the renderer facade (game draws
  as always; original triangles of replaced parts are dropped and ours drawn with the recorded
  matrix, exact depth and the game's textures); characters matched by mesh fingerprint.
- Pack format (`pack.json` + GLB, `shadow.py packs list|build`), humanoid rig map
  (`tools/assets/t1_rig.json`), SLM2 (fingerprinted) files, batch tools (`t1_batch.py`,
  `t1_generate.py`, `packs.py`), Blender batch enhancement.
### Verified
- Round-trip pack matches the original on Rikimaru and the mission 4 enemy; replays in sync with
  the option off **and on**; save-state loads work; 60 fps with the enhanced pack; 19/19 tests.
### Fixed during the work
- Replacements drawn in the wrong place (GPU drawing offset), and an enemy's weapon hidden by a
  stale packet range (ranges now limited to the current and previous frame).

## [0.6.9-dev] — 2026-12-01 — AAA-direction feasibility and asset pipeline prototype
### Added
- `docs/phase6/ASSET_PIPELINE_FEASIBILITY.md`: data-access evidence, three-tier architecture
  (in-pipeline replacement, host scene layer, selective decompilation of drawing), asset
  extraction/modernisation plan, collision preservation, expanded roadmap R6b–R6k.
- `tools/assets/`: `capture_runtime.py` (RAM + VRAM capture), `tmd_extract.py` (runtime character
  → GLB), `t1_vol.py` (DATA.VOL reader), `t1_formats.py` (TMD/MAD/TIM/TPD/AMD readers),
  `t1_character.py` (disc character → rigged, animated GLB), `gltf_to_slm.py` (GLB → per-part
  replacement file), Blender scripts `blender_preview.py`, `blender_enhance.py`,
  `blender_mannequin.py`. All outputs stay under `local/`.
- `model_spike.c` mode `slm:` draws a replacement character in game with the game's matrices,
  textures and ordering-table formula (research hook, env-gated, inert by default).
- Repo guard blocks model/asset file types and asset folders.
### Verified
- Rikimaru extracted from RAM and from the disc (same 15-part hierarchy, 253 vertices, 431
  triangles); animation convention proven exact against the running game; round-trip,
  Blender-enhanced (2,532 tris) and procedural (5,648 tris) models drawn in the Level 1 route.

## [0.6.8-dev] — 2026-12-01 — Phase 6 R6a: lighting and weather
### Added
- Remastered effects → **Lighting**: Off / Moonlight (screen-space normals from the PGXP depth,
  a world-fixed moon direction sent each frame by the look-at hook as `u_light`), and
  **Weather**: Off / Rain / Snow (depth-layered, 3D pixels only). Both off by default.
- `replay_check.py` warns when a build's `mods/state.toml` has HD textures on (KI-027).
### Verified
- Captures on T1 missions 1/5/10 and the T2 Training Course; no measurable frame-rate or power
  cost; replays in sync with 0 RAM pages in both games. Look in play pending (M).

## [0.6.7-dev] — 2026-12-01 — Phase 6 R5: research spikes
### Added
- `docs/phase6/R5_SPIKES.md`: go / no-go with evidence for replacement models (go), water
  reflections (no-go for now), weather (go) and lighting (go, screen space).
- `patches/common/model_spike.c` + package `shadow.model-spike`: Tenchu 1 research hook at the
  character part draw (survey / hide / inject test geometry); inert unless a developer sets
  `SHADOW_MODEL_SPIKE`.
- Prototype passes `patches/common/postfx/proto/weather.glsl` and `light.glsl` (not wired).
### Verified
- Player's 15 body parts hidden and replaced by injected geometry in Tenchu 1; rain/snow and
  depth-normal prototypes on missions 1, 5, 10. Replay with the hook built in but unset: TESTING.md.

## [0.6.6-dev] — 2026-12-01 — Phase 6 R4: HD textures
### Added
- Remastered effects → **HD textures** (show your local pack) and **Collect textures** (save the
  game's original textures while playing). The launcher switches the framework's
  DuckStation-compatible pack system through the runtime's `mods/state.toml`, keeping its other
  entries. Packs live in `local/texture-packs/<serial>/` and never enter git.
- Game page row "HD textures": collected / in-pack counts, Open Pack, Upscale N new
  (`shadow.py textures status|upscale <game>`).
- `tools/texture_upscale.py`: 4x AI upscale with the local Real-ESRGAN tool (x4plus), seamless
  wrap, halo-free transparency, crisp alpha, and grain restore for textures the AI smooths away.
- Repo guard blocks `texture-packs/` paths and DuckStation texture names.
### Verified
- Round trip in both games (T1 173, T2 175 textures; 97-98% of texture draws replaced);
  Tenchu 1 replay exact; 60 fps with ~11% more render-thread time.
### Known
- KI-027: in Tenchu 2 the pack leaves 2 RAM pages different at the end of a route (cycle-exact;
  the game's screen grab). Look in play pending (M).

## [0.6.5-dev] — 2026-12-01 — Phase 6 R3: FSR 1 upscaling
### Added
- Remastered effects → Upscaling: Off (default) / FSR Quality (display ÷ 1.5) / FSR Performance
  (display ÷ 2). The game draws at the matching internal resolution (from the display height) and
  our own implementations of FSR 1's EASU upscaler and RCAS sharpener restore it to full size
  (`patches/common/postfx/fsr_easu.glsl`, `fsr_rcas.glsl`; no AMD code).
- `patches/common/fsr_grid.c`: link-time wraps of the three present calls give the pass the real
  picture size per frame (`u_grid`); movies pass through unchanged. Inert unless `SHADOW_FSR=1`.
### Verified
- Content-matched composed frames at a 1440×1080 window vs a 5x render: T1 missions 1/4/8 EASU
  +1.1 to +1.6 dB over a plain 3x scale-up, full FSR +0.9 to +1.3 dB; Performance +0.5 to +1.0 dB
  over plain 2x; T2 Training Course about equal (−0.4 dB), crisper. Same frame rate as 5x with
  ~19% less GPU power. Replays and unit tests: TESTING.md. Look on screen pending (M).

## [0.6.4-dev] — 2026-12-01 — Phase 6 R2: post-processing set
### Added
- Remastered effects: Ambient occlusion (on), Depth fog "Night mist" (off), Tone mapping "Filmic"
  (on), Sharpening Low/High (Low). Our own GLSL passes (`patches/common/postfx/`) chained into one
  generated preset (`PSX_POST_SHADER`); AO and fog turn on PGXP and its depth buffer.
- `quickstart.start(..., config=)` to load a point under a derived config (e.g. PGXP).
### Verified
- Composed-frame A/B (`present_shot`) on T1 missions 1/4/8 and the T2 Training Course: AO shades
  creases and contacts, fog tints distant geometry, the filmic curve keeps the night look,
  no patches after unmasking the colour passes. Look on screen pending (M).

## [0.6.3-dev] — 2026-12-01 — Quick start for testing
### Added
- `tools/quickstart.py`: saved start points (runtime save states, local only) that load a mission
  in ~3 s instead of 3–4.5 min of menus and movies. Tenchu 1: any mission for either character,
  built through the game's own Select Stage with the US stage-unlock code; Tenchu 2: Training
  Course and Mission Editor. `list` / `make` / `run`, and `start()` for test scripts.
### Verified
- T1 mission 3 built via the code (Select Stage showed "Level 3 Rescue The Captive Ninja", forest
  start) and loaded in 3.1 s; the other points are listed in TESTING.md as they were built.

## [0.6.2-dev] — 2026-12-01 — Phase 6 R1: 120+ FPS
### Added
- Settings → "Display sync" (Enhanced/Remastered): Match display refresh (default) or Variable
  refresh for G-Sync/FreeSync displays (`PSX_VSYNC=2`; Smooth motion then targets the panel maximum).
### Verified
- Smooth motion on the T1 route: 138 presented frames/s on the 165 Hz laptop panel, 120 at a
  simulated 144 Hz, 101 at 120 Hz; same 138 with variable refresh. Feel on screen pending (M).

## [0.6.1-dev] — 2026-12-01 — Phase 6 R0: Remastered preset
### Added
- Launcher Settings → Presentation → "Remastered" (Enhanced settings + "Remastered effects"):
  first effect is the framework's bloom (Off / Low / Medium / High → `PSX_BLOOM` 0 / 0.5 / 1.0 / 1.6).
  `shadow.py config graphics_mode remastered`, `config bloom`; Diagnostics and the launch log list
  the active passes; Games badge lit in Remastered.
### Verified
- Composed-frame capture shows bloom running (strength 1.6, 10,494 passes) and glowing bright
  areas; Classic/Enhanced env unchanged (unit tests 14/14). Look-and-feel pending (M).

## [0.5.20-dev] — 2026-12-01 — Direction-based analog movement
### Added
- Settings → Controls → Left stick "Direction (experimental)", off by default: the character runs
  the way the left stick points, relative to the camera (`SHADOW_ANALOG_MOVE`,
  `patches/common/modern_camera.c` + `right_stick_look.c` transform). Tenchu 1 (tank controls):
  the game is sent "forward" and the player's facing is turned toward the stick direction while
  standing/running/turning. Tenchu 2 (already camera-relative, but its follow camera made held
  directions circle): its stick gets the direction latched at push time, re-expressed in the live
  camera's frame; nothing written. docs/phase5/ANALOG_MOVEMENT.md.
- Test pad: `SHADOW_TEST_VPAD_SCRIPT` schedules the virtual pad's left stick (verification only).
### Verified
- Live runs in both games: right / toward camera / up-left / up each run straight the expected
  way. Real-controller feel pending (M).

## [0.5.19-dev] — 2026-12-01 — Launcher music and click sounds; camera tilt inverted
### Added
- Launcher audio (`launcher/src/audio.cpp`, `launcher/audio/manifest.json`): the maintainer's menu
  theme loops from startup (1.5 s fade-in, trimmed ends, 60 ms equal-power crossfade at the
  seam) and fades out over 0.8 s when a game is started; main-menu items (Games, Settings, Saves,
  Diagnostics, Credits) play a sword click; sub-menus are silent. MP3s are decoded with Windows
  Media Foundation (no new third-party code) and mixed through SDL2 audio; the Master volume
  setting applies. `ShadowLegacy.exe --audio-info <file> [music]` reports decode length and levels.
- Click sound options generated with ElevenLabs Sound Effects on the maintainer's account (8 takes).
### Changed
- Orbit camera: up/down inverted (stick up raises the camera, looking down), at the maintainer's request.
### Verified
- Song decodes to 147.2 s (trim removes 17 ms); clicks 0.54 s with onsets at 38–69 ms; the launcher
  runs with audio (+59 MB for the decoded song). Audible check pending (M).

## [0.5.18-dev] — 2026-12-01 — Orbit camera (Phase 5 completion 5g)
### Added
- Launcher Settings → Right stick "Orbit camera (Enhanced, experimental)": the right stick turns
  the view around the player, R3 resets (`patches/common/modern_camera.c`, `SHADOW_MODERN_CAMERA`).
  It wraps the look-at routine both games share (T1 MAIN `0x80064058`, T2 GAME `0x800725D0`,
  TRIAL `0x8006C198`), turning the camera record only for that call. Classic falls back to "Look
  around". `shadow.py config right_stick_look orbit`.
- Test pad: `SHADOW_TEST_VPAD_RX` / `_RY` hold the virtual pad's right stick (verification only).
### Verified
- Full-circle orbit and pitch limits in the T1 route and both T2 routes; stick idle → replays
  in sync; stick held → timing, game camera and player path unchanged (RAM differs). Feel on a
  real controller pending (M). docs/phase5/MODERN_CAMERA.md.

## [0.5.17-dev] — 2026-12-01 — Subtitles research (Phase 5 completion 5f)
### Research
- docs/phase5/SUBTITLES.md: Tenchu 1's story scenes have their own English subtitle text (loaded
  in mission 1); both games already show their briefings as text; neither game has text for its
  FMVs; Tenchu 2's story-scene text was not found. No feature added (own transcripts excluded).
  One play check added to the user's list (T1 merchant scene).
- Marked 21:9 manual play optional (no 21:9 display available).

## [0.5.16-dev] — 2026-12-01 — Ultrawide 21:9 (Phase 5 completion 5e)
### Added
- Launcher Settings → Aspect ratio "21:9 ultrawide (experimental)" (Enhanced only); `shadow.py`
  accepts every aspect `shadow_config.py` derives and falls back to 4:3 for unknown saved values.
  Same build and cull fragments as 16:9 (all sites take the framework's aspect-derived margin).
### Verified
- 41 frame-matched 21:9 shots over the T1 route and both T2 routes: 1120×480, scene edge to edge,
  HUD in the corners, briefing 4:3. Replays play through cycle-identical; RAM differs as at 16:9
  (KI-021). Manual play pending (M).

## [0.5.15-dev] — 2026-12-01 — Master volume and stick sensitivity (Phase 5 completion 5c/5d)
### Added
- Launcher Settings → "Master volume" (0–100%): sets the runtime's host master volume at startup
  (`SHADOW_VOLUME`, `pad_host.c` → `host_volume_set`). Host output only.
- Launcher Settings → Controls → "Stick sensitivity" (50–200%): `pad_host.c` wraps
  `SDL_GetGamepadAxis` and scales stick travel outside the dead zone (gain above 100%, a curve
  below it so full tilt stays full speed). `shadow.py config volume / stick_sensitivity`.
### Verified
- Virtual-pad stick values match the formula (148 / 169 / 131 at 100 / 200 / 50%); dead zone
  unchanged; volume 40% → host peak 0.400×, SPU output identical; replays 3/3 in sync with both
  set. Real-controller feel and audible level pending (M). docs/phase5/VOLUME_STICK.md.

## [0.5.14-dev] — 2026-11-30 — Distant textures, 5K/8K (Phase 5 completion 5a/5b)
### Added
- Launcher Settings → "Distant textures": Original / Mipmaps / Mipmaps + 4x, 8x or 16x
  anisotropic (Enhanced only, off by default). Maps to the framework's `PSX_TEXTURE_LOD` /
  `PSX_ANISO` (GL renderer, presentation only). `shadow.py config texture_lod`.
- Internal resolution choices 5K and 8K (launcher and `shadow.py config internal_resolution`).
### Verified
- Replays in sync with 16x on (3/3, 0 RAM pages); frame-matched A/B changes only mid-distance
  floor texels. 8K plays the T1 route without error; its full-speed frame rate is unmeasured.
### Decisions
- Maintainer (Phase 6 plan §8): finish Phase 5 first; AI texture upscaler allowed; RT skipped
  unless a good method exists; FSR 1 instead of DLSS/FSR 2+; replacement models wanted.

## [0.6.0-dev] — 2026-11-30 — Phase 6 plan
### Added
- `docs/phase6/REMASTERED_PLAN.md`: Remastered-mode plan from the bible's Phase 6 targets and a
  survey of the pinned framework (HD texture packs, post-pass chain, bloom, PGXP depth and
  Smooth motion already exist, OpenGL only; no models, tone mapping, AO, FSR/DLSS or RT).
  Milestones R0–R6, acceptance gate (Phase 4 manual play), proposed deviations, open decisions.
  Plan only: nothing implemented.

## [0.5.13-dev] — 2026-11-30 — Tenchu 2 briefing transitions at 16:9
### Fixed
- Story-mission briefing fly-over panels presented wide (level visible beside the panel), and
  the loading screen and briefing text flickered between 4:3 and wide (the state-word gate reads
  a stack slot). In GAME.EXE the frame is now wide only while the HUD is drawn: a native-scene
  predicate forces 4:3 otherwise (`hud_anchor.c`). In-engine cutscenes without a HUD present
  4:3. KI-022 item 2.
### Verified
- 16:9 story timeline: 4:3 unbroken to gameplay, wide unbroken after; editor route unchanged.
  4:3 replays in sync ×2; 16:9 replays identical to before (same pages and end cycles).

## [0.5.12-dev] — 2026-11-30 — Stick dead zone and vibration strength
### Added
- Launcher Settings → Controls: Stick dead zone (0–30%, default 10% = the runtime's own) and
  Vibration (Off, 25/50/75%, Full). The dead zone goes into the runtime's `settings.toml`
  `[controller]` at launch; vibration is scaled by `patches/common/pad_host.c`, linked with
  `--wrap=SDL_RumbleGamepad` (host output only). Launcher 0.3.3-dev.
- Env-gated SDL virtual test pad (`SHADOW_TEST_VPAD`, `--wrap=SDL_Init`) for checking stick and
  vibration handling without a person.
### Verified
- Unit tests 9/9; dead zone holds/passes an injected stick as expected at 0/10/20%; vibration
  reaching the pad is unchanged at Full, exactly half at 50%, none at Off (T2 story replay).
  Replays in sync (T2 ×2, T1). Real controller not tested yet.

## [0.5.11-dev] — 2026-11-30 — Tenchu 2 Mission Editor widescreen
### Added
- Mission Editor missions (TRIAL.EXE) now present 16:9 like story missions, with the HUD in the
  wide corners. TRIAL has no usable state word (GAME.EXE's gate word turned out to be a stack
  slot; TRIAL's copy is overwritten mid-frame), so `hud_anchor.c` wraps TRIAL's sprite call too
  and a world-scene predicate reports gameplay while TRIAL's HUD is being drawn. New bundled
  package `shadow.widescreen` (activation installs the predicate; VBlank plugin = host clock).
### Fixed
- `tools/ram_probe.py`: `--dump` resumed the game with a command the debug server lacks
  (`resume`, now `continue`), leaving it paused; `--dump` now takes several frames.
### Verified
- 16:9 editor route: briefing 4:3, gameplay wide with corner HUD; 4:3 replays in sync ×2;
  16:9 editor replay: same 16 RAM pages and end cycle as before the change (guest untouched).

## [0.5.10-dev] — 2026-11-30 — Button remapping
### Added
- Launcher Settings → Controls: remap the controller (12 buttons) and keyboard (16 buttons) for
  both games; press-to-bind, clashes swap, reset per device. `shadow.py controls` stores the map
  and writes it into the runtime's `input.ini` / `keybinds.ini` at launch (only those keys).
  Keyboard direction keys also drive Tenchu 2's left stick. Alt, Windows, Tab, Esc and F-keys
  are reserved. The launcher can now be navigated with a controller.
- `tools/test_shadow_controls.py` (unit tests).
### Verified
- Unit tests 7/7; real key presses reach both games as the remapped buttons; launcher
  press-to-bind with a real key press. Controller remap not pressed on a real pad (U).
- Launcher build 0.3.2-dev.

## [0.5.9-dev] — 2026-11-30 — Tenchu 2 extended draw distance
### Added
- Tenchu 2 Draw distance "Far" (story missions; launcher label no longer says Tenchu 1 only).
  The draw limit is a RAM word (`0x8008CEC8`) that gameplay code reads too, so it is raised
  (×1.5, capped at 1791 for the 2048-slot ordering table) only inside the mesh draw and the
  fog helpers and restored on return. Training Course: depth 22,000 → 28,656 (+30%).
- `tools/ram_probe.py`: sample, write or write-trace guest RAM words during a replay.
### Verified
- Off: replays in sync ×2. On: player, pose, HUD and camera match the original in
  frame-matched captures; speed unchanged. Manual play pending (KI-025).

## [0.5.8-dev] — 2026-11-30 — Right stick looks around in Tenchu 2
### Added
- Tenchu 2: right-stick look (launcher Settings → Right stick, default on). T2 reads the pad in
  analog mode, where `input.ini` stick-to-button mappings do nothing, so a pad transform
  plugin (`patches/common/right_stick_look.c`, package `shadow.controls`) turns a deflected
  right stick into L1 held + left-stick look. `shadow.py` passes `SHADOW_RIGHT_STICK_LOOK`.
### Verified
- Unit harness 5/5; build; plugin registers; T2 replays in sync ×2. In-game feel pending.

## [0.5.7-dev] — 2026-11-30 — KI-024: Smooth motion wall chunks and trails
### Fixed
- Smooth motion: chunks of wall near the camera vanishing and moving things leaving trails.
  Tenchu starts drawing its next frame into the buffer it just flipped to while that buffer's
  in-between frames are still shown; the framework's redraw method seeded them from that
  live surface. `patches/common/fg_seed.inc.c` (inserted by `fg_buffer_patch.cmake`) seeds
  them from a copy taken at the flip. Third framework defect patched in our build.
### Added
- `frame_gen` diagnostics `sl_late`, `sl_cnt`, `sl_buf`, `sl_seed` (our patch);
  `SHADOW_FG_SEED=0` for A/B; `tools/fg_shots.py --off`.
### Verified
- Counters: every in-between frame seeded from the copy (T1 1,676, T2 1,497; a third would
  have read a half-drawn buffer); generation rates unchanged; replays in sync ×6. Manual
  play pending.

## [0.5.6-dev] — 2026-11-30 — Play-test fixes (launcher, controls, display)
### Changed
- Launcher: a game's log is hidden while it runs and cleared after a clean exit (it covered
  the game buttons); failures still show the log.
- Games start in borderless full screen (launcher Settings → Display, default Full screen):
  `PSX_GAME_MODE=1` for that run only; the saved window setting is untouched.
- Right stick looks around (Settings → Right stick, default on): `shadow.py` manages five
  `input.ini` mapping lines (right stick = hold L1 + direction). Tenchu 1 only for now.
### Found
- KI-024: Smooth motion causes the wall chunks vanishing near the camera and the enemy trails
  reported in play-testing (composed frames only; the game's own frames are intact).
- `tools/frame_ring.py` (present-image ring dump).

## [0.5.5-dev] — 2026-11-30 — Phase 5: Tenchu 1 extended draw distance
### Added
- Launcher Settings → "Draw distance" (Original / Far, Enhanced only, Tenchu 1);
  `shadow.py config set draw_distance on` → `SHADOW_DRAW_DISTANCE=1`.
- `patches/tenchu1/draw_distance.toml`: `[mod_immediate]` group 7 on MAIN.EXE's per-block
  distance tests and map packet budget (instruction bytes unchanged; selector 0 = original).
- `patches/common/draw_distance.c`: activation plugin selecting the variant when enabled, and a
  guarded fog (DQB × 6/7) pre-hook; package `patches/common/mods/shadow.draw-distance`, staged into
  `<exe>/mods/bundled` by `inject.cmake`.
- `tools/shadow_config.py` merges every per-title fragment (`FRAGMENTS`).
- `docs/phase5/DRAW_DISTANCE.md`.
### Verified
- Far: more of mission 1 visible, edges in darkness; 30 fps held; same CPU cycles in replays.
  Off: replays bit-identical (×3).
### Known
- KI-025 (Tenchu 2 not yet; T1 bounded by the map's block radius).

## [0.5.4-dev] — 2026-11-30 — Phase 5: Smooth motion (60+ FPS presentation)
### Added
- Launcher Settings → "Smooth motion (60+ FPS)" (Enhanced only, off by default);
  `shadow.py config set smooth_motion on` → render thread + framework frame generation.
- `patches/common/display_mode_dedupe.c` (`--wrap=gr_display_mode_changed`): display-mode hook
  only on a real change (Tenchu rewrites GP1(08h) every frame → a sync point every frame).
- `patches/common/fg_buffer_patch.cmake`: build-tree patched copy of the framework's
  `gpu_gl_renderer.c` that forgets stale overlapping display buffers (menu 640×478).
- `tools/fg_probe.py`, `tools/fg_shots.py`; `docs/phase5/SMOOTH_MOTION.md`.
### Verified
- Both games generate in-between frames (T1 ~133/s, T2 ~114/s on a 165 Hz panel); replays
  bit-identical with the fixes and with Smooth motion on (6/6).
### Known
- KI-024 (camera-fit rejections, latency, manual play pending).

## [0.5.3-dev] — 2026-11-30 — Phase 5: widescreen HUD in the wide corners
### Added
- `patches/common/hud_anchor.c` (linked by `inject.cmake` per title): guarded wrap of the libgs
  sprite call (T1 `0x80062508`, T2 wrapper `0x80017888`); packets written for the HUD functions
  are tagged left/right/centre by screen third, so the HUD moves to the wide corners at 16:9.
  Declines at 4:3 and for non-HUD callers. `-DSHADOW_LEGACY_NO_HUD_ANCHOR=ON` leaves it out.
- `tools/gpu_census.py`, `tools/fn_callers.py`; `docs/phase5/HUD_WIDESCREEN.md`.
### Verified
- HUD at the wide corners in T1 Level 1 and the T2 Training Course; 4:3 replays bit-identical;
  16:9 replays end on the same cycle with the same RAM difference as before (KI-021).

## [0.5.2-dev] — 2026-11-29 — Phase 5: PGXP (anti-wobble) and controller default
### Added
- Launcher Settings → "Anti-wobble (PGXP)" (Enhanced only, off by default); `shadow.py config set pgxp on`.
- `patches/common/inject.cmake`: `-DSHADOW_LEGACY_PGXP=ON` builds the PGXP hook flavour
  (`PSX_PGXP=1`, overlay flavour 2) without editing upstream; nothing is regenerated.
- `tools/shadow_config.py --pgxp` arms PGXP in the derived config (`shadow.game[.16x9].pgxp.toml`).
- `tools/replay_check.py play --config-name`, `SHADOW_BUILD_SUFFIX` for sibling build trees,
  `tools/ws_ab.py --geom` (PGXP coverage counters per shot), `--shot`, per-shot timestamps.
- `docs/phase5/PGXP_TENCHU.md`.
### Changed
- `build_game.sh` and launcher Build produce the PGXP hook flavour by default (`PGXP=0` opts out).
- PGXP arms geometry correction, perspective texturing and CPU-mode propagation (T2 needs it).
### Verified
- PGXP build replays bit-identical off and armed (T1 + both T2 routes). Coverage: T1 100% precise
  vertices; T2 100% with CPU mode. T2 holds 59.97 fps (4:3) / 59.96 fps (16:9) at 2x with PGXP.
- DualSense opened automatically as Player 1 in both games; T1 buttons confirmed by the user.
### Known
- KI-023 (PGXP: manual play pending; NCLIP sign disagreement with precise culling off).
- Derived configs set `[controller] p1_device = "auto"`: Player 1 is the first connected
  game controller (PS5 DualSense, DualShock 4, Xbox) in every build type, keyboard still live.

## [0.5.1-dev] — 2026-11-29 — Phase 5: 16:9 widescreen (experimental, opt-in)
### Added
- Launcher Settings → Aspect ratio (4:3 / 16:9, Enhanced only; Classic always 4:3);
  `shadow.py config set aspect_ratio`.
- `patches/tenchu{1,2}/widescreen.toml`: per-title widescreen cull sites, fade quads and
  gameplay-state gates, all through the framework's guarded helpers (identity at 4:3).
- `tools/shadow_config.py`: derives `games/<game>/shadow.game[.16x9].toml` (upstream config +
  our fragments), hidden from the submodule via its local `info/exclude`.
- `tools/mips_scan.py` (read-only disassembly of disc EXEs), `tools/ws_ab.py` (frame-matched
  widescreen A/B on replays: screenshots or RAM dumps, forced margin).
- `docs/phase5/WIDESCREEN_TENCHU.md`.
### Changed
- `scripts/aot_static.sh` compiles the native shard from the derived config when a fragment exists.
- `tools/replay_check.py play --toml-dir/--tag`, `tools/replay_parts.py play … [game.toml]`,
  `tools/boot_gate.py` reads BOM-prefixed input scripts.
### Verified
- Derived 4:3: T1 + both T2 replays bit-identical (in_sync, 0 RAM pages).
- 16:9: wide frames edge to edge; T2 edge holes fixed (frame-matched A/B); menus/briefings 4:3.
### Known
- KI-021 (16:9 guest RAM differs: off-screen checks see the wider view), KI-022 (gaps).

## [0.5.0-dev] — 2026-11-29 — Phase 5 start: Enhanced preset
### Added
- Enhanced mode applies FXAA (off/fxaa/fxaa_hq) and bilinear texture filtering (nearest/bilinear)
  in addition to internal resolution; Classic forces native, no AA, nearest. Launcher Settings
  gains Anti-aliasing and Texture filtering choices.
### Investigated
- Widescreen: config key alone does not engage native-wide; plan recorded in RENDERER.md.

## [0.4.0-dev] — 2026-11-29 — Phase 4: native game code + regression harness
### Added
- `patches/tenchu1/aot/overlays.json`, `patches/tenchu2/aot/overlays.json`: AOT profiles that
  compile each title's secondary executables (the actual game) from the player's disc; data
  tables excluded with SHA-256-pinned ranges and written reasons.
- `scripts/aot_static.sh`; `patches/common/inject.cmake` links the shard; launcher Build/Repair
  runs it (3 stages: generate, native, compile).
- `tools/replay_check.py`: record/play deterministic PSXRecomp replays with verdicts.
- `tools/disc_catalog.py`: read-only ISO9660 + PS-X EXE catalogue.
- `docs/phase4/FIDELITY_PLAN.md`.
### Changed
- `boot_gate.py`: `at_frame` inputs, frame per screenshot (earlier); `build_game.sh`: `JOBS`.
### Verified
- T1: 42,192 native variants; boot→Level 1 interpreter work ~1.5 G → 0.34 M instructions; 0 underruns.
- T2: 46,663 native variants (GAME/TRIAL/SAVE); story + editor routes at full speed.
- Replays (pre-AOT build): 3/3 in sync.

## [0.3.1] — 2026-11-29 — Launcher redesign to the approved mockup
### Changed
- Layout rebuilt on a 1672×941 design canvas, scaled to any window: brush-calligraphy 天誅 +
  TENCHU / SHADOW LEGACY / THE RECOMPILED COLLECTION lockup; left stone nav panel with vector
  icons, a red brush-stroke highlight, and Exit; full-bleed art cards in ornate gold frames
  with Continue/Details; feature badges (Native Build, 4K/HD, Enhanced, Remastered); studio
  logo; build/profile footer. Content pages use a compact lockup and a framed panel.
- Different background art per page (home, each game's details, settings, saves, diagnostics, credits).
### Added
- `launcher/art/` (processed art + manifest), `tools/prepare_art.py`, stb_image (pinned).
- Procedural fallback is kept when art is missing.

## [0.3.0] — 2026-11-29 — Phase 3 checkpoint: Shadow Legacy launcher
### Added
- `launcher/`: ShadowLegacy.exe (C++20, SDL2, OpenGL 3.3, Dear ImGui v1.93.0 pinned at
  `third_party/imgui`). Pages: Games, per-game setup, Settings (Classic/Enhanced, internal
  resolution, profiles), Saves (list, open, back up), Diagnostics (toolchain, disk, crashes,
  logs), Credits & Legal. Procedural ink/moon/castle/torii scenery; Windows fonts at runtime.
- `tools/shadow.py`: orchestration CLI (status, import-bios, import-disc, build/repair, launch,
  config, profiles, diagnostics) with a streamed progress protocol and crash reports.
- `tools/launcher_e2e.py`: launcher → CLI → game end-to-end test (clean exit and crash paths).
- `scripts/build_launcher.sh`, `scripts/launch.ps1`.

## [0.2.0] — 2026-11-29 — Phase 2 checkpoint: Tenchu 2 builds and runs natively
### Added
- `games/tenchu2` submodule (upstream T2 recomp @dab97c4; same framework pins as Tenchu 1).
- `scripts/play.ps1 -Game tenchu1|tenchu2` (+ `play_tenchu2.ps1`; `play_tenchu1.ps1` now wraps it).
- `tools/boot_gate.py`: `at_frame` (guest-frame-timed) input events; frame number per screenshot.
- `tests/inputs/tenchu2_story_start.json`, `tests/inputs/tenchu2_mission_editor.json`.
### Verified
- Tenchu 2 build (B); boot → title → story gameplay with movement, and Mission Editor → custom
  mission playing in real time, with 0 audio underruns (A).

## [0.1.1] — 2026-11-29 — Tenchu 1 menu audio fix
### Fixed
- Glitchy audio from the title screen on (KI-012): the runtime ran below 60 Hz, starving audio.
  - `patches/common/gpu_preference.c` (+ `inject.cmake`, wired into `build_game.sh`): exports
    `NvOptimusEnablement`/`AmdPowerXpressRequestHighPerformance` so hybrid laptops use the
    discrete GPU (KI-007).
  - `play_tenchu1.ps1` defaults the internal resolution to 2× (`-InternalResolution`).
### Added
- `tools/boot_gate.py --probe/--final` (per-shot telemetry, end-of-run commands such as WAV dumps).
- `scripts/compile_overlays.sh` (offline gcc compile of captured overlays; see KI-011).

## [0.1.0] — 2026-11-29 — Phase 1 checkpoint: Tenchu 1 builds and boots natively
### Added
- `games/tenchu1` submodule (upstream T1 recomp @9831d33) with nested psxrecomp @578bd3b,
  recomp-ui @5302f1f, retcomm-rbengine @b29bdde.
- `scripts/msys.sh`, `scripts/build_game.sh`, `scripts/play_tenchu1.ps1`.
- `tools/boot_gate.py`: automated launch + debug-server screenshots + scripted pad input + verdict.
- `tests/inputs/tenchu1_menu_walk.json`, `tests/inputs/tenchu1_mission1_start.json`.
### Verified
- Tenchu 1 native x64 build (B); boots to title, menus, and Level 1 gameplay with input (A).
### Changed
- Framework is a nested submodule per title (same pin) instead of a shared junctioned checkout.

## [0.0.1] — 2026-11-29 — Phase 0 checkpoint
### Added
- Build bible stored at `docs/build-bible/`.
- `tools/verify_inputs.py`: read-only BIN/CUE + BIOS verifier (CUE/FILE presence, sector
  sync/mode/MSF, whole-track hashes, ISO9660, SYSTEM.CNF, boot EXE header/hash, track count,
  known-good identity) and `tools/known_inputs.json`.
- `tools/check_repo_clean.py`: content-scanning pre-commit guard against retail data, BIOS,
  generated code and secrets; comprehensive `.gitignore`.
- `scripts/toolchain_check.sh`: builds the pinned PSXRecomp recompiler and runs its tests.
- Full documentation set; upstream evaluation in `docs/phase0/`.
### Decided
- PSXRecomp (pin `578bd3b`) as the shared recompilation framework for both games.
- MSYS2 MINGW64 toolchain. Our code MIT; collection noncommercial due to PolyForm NC deps.
