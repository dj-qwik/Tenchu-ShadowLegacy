# Shadow Legacy — AAA-direction feasibility report and asset pipeline (2026-12-01)

**Question.** Can Remastered move from "enhanced PS1 presentation" towards a modern remake look
(replacement models, skeletal animation, PBR, dynamic lights and shadows, volumetrics, water,
vegetation) while the original Tenchu gameplay keeps running unchanged, using our hybrid of static
recompilation and selective decompilation, with **all assets generated locally from the player's
own discs** (no artists, no asset budget)?

**Answer, with evidence.** Yes for the data and the pipeline, proven end to end for Tenchu 1
characters this session. Not yet for the renderer: the framework's GPU path cannot do per-pixel
lighting, normal maps or shadow maps for injected geometry, so a host renderer layer is needed
(design below). Fidelity is bounded by asset quality: automated enhancement of 400-triangle PS1
models gives "a smoother PS1 character", not Ghost of Tsushima. The plan says where automation
stops and what the practical workflow is beyond it.

Checkpoint before this work: tag `checkpoint-2026-12-01-phase6-r6a` (commit 667c666). Classic,
Enhanced and Remastered are unchanged by everything here (all new code is tools, or a research
hook that is inert unless a developer sets `SHADOW_MODEL_SPIKE`).

---

## 1. What was proven this session (Tenchu 1)

| Step | Result | Evidence |
|---|---|---|
| Runtime capture | 2 MiB RAM + 1024x512 VRAM at a quick-start point, character objects listed by the part-draw hook | `tools/assets/capture_runtime.py`; `local/assets/tenchu1/captures/m1/` |
| Runtime structures | Characters are Sony libgs data: a part list of GsCOORDINATE2 (local Q12 rotation, translation, parent pointer) + GsDOBJ → TMD; 15 parts for ninjas | `tools/assets/tmd_extract.py`; hierarchy identical to the disc file |
| RAM → glTF | Rikimaru: 15 parts, 431 triangles, 253 vertices, 24 texture/palette materials, captured pose; renders correctly in Blender | `local/assets/tenchu1/captures/m1/player_preview.png` |
| Disc container | `\TENCHU\DATA.VOL` (AFS_VOL_200): 516 files read and extracted read-only from the player's dump | `tools/assets/t1_vol.py` |
| Disc → glTF | `HUMAN/RIKIMARU.MAD` + TIM packs + motion packs → rigged GLB: 15-joint skin, textures rebuilt from TIMs, animation clips | `tools/assets/t1_formats.py`, `t1_character.py`; Blender imports an armature with actions |
| Animation | 1,692 motion clips readable across all `.AMD` packs. Rotation convention proven exact against the running game (Y·X·Z, error 5e-6); the captured in-game pose found as clip 230 frame ~27 of ACTIONS.AMD (residual 0.27 from linear vs Hermite interpolation); root height = key × rest height / 4096 (−733 vs −745 captured) | `rikimaru_clip046.png` (a leap, landing, standing) |
| Blender automation | Installed Blender 4.5.9 LTS (official, SHA-256 verified) in `local/tools/`. Headless scripts: preview renders, per-part weld + crease + Catmull-Clark enhancement (431 → 2,532 triangles, UVs and weights kept), procedural mannequin from the rig (5,648 triangles, no game data) | `tools/assets/blender_preview.py`, `blender_enhance.py`, `blender_mannequin.py` |
| glTF → game | `gltf_to_slm.py` converts any rigged GLB with joints part00..14 into per-part triangles; the hook (`model_spike.c`, `slm:` mode) hides the original parts and draws ours with the game's GTE matrices, the game's own textures, and the game's exact ordering-table formula | Level 1 route: round-trip model matches the original; enhanced and procedural models animate correctly in game (`local/reports/r6b/ingame/zoom12600*.png`) |

Facts about file formats came from the community decompilation of the Japanese Tenchu 1
(`_upstream/tenchu-decomp`, **no licence: facts only, no code used**; all our readers are written
from scratch). Every fact used was checked against the US disc or the running US game.

## 2. Data access: what the renderer and the game give us

| Need | Available? | How | Gap |
|---|---|---|---|
| Camera matrices | Yes | Look-at hook (both games); GTE H/OFX/OFY; `u_proj` in post passes | — |
| Object transforms (characters) | Yes (T1) | Part loop: per-part matrix in the GTE at the draw call; GsCOORDINATE2 hierarchy in RAM | T2: not located yet |
| Skeleton + animation | Yes (T1) | Disc `.MAD` hierarchy + `.AMD` clips; live pose in RAM each frame | Hermite in-betweens (linear today); T2 unknown |
| Depth | Partly | PGXP depth buffer (opaque 3D only), post `depth` input | No GL access from mod code; semi-transparent and near geometry excluded |
| World-space geometry | Reconstructible | Disc map files (`map.mad`, `OBJECTS.MAD`, `STAGE.CON` placements) for T1; per-vertex camera-space positions exist inside the frame-generation lists (file-static, no API) | Environment draw path not yet traced; T2 unknown |
| Collision | Yes (T1, data) | `.ACM` area maps (floors, heights, water/wood/damage flags); dynamic boxes at runtime | Exported view not built yet |
| Materials | No | Only PS1 texture page/palette/colour per primitive | Must be generated (section 5) |
| Custom shading of injected geometry | **No** | Injected triangles go through the PS1 GPU path (texture × vertex colour) | Needs a host renderer layer (section 3) |

Framework hook inventory (read from the pinned framework, file:line references in the research
notes): the only mod OpenGL hook is a present-time "HUD layer" callback, after the post chain;
there is no hook between the 3D scene and the post passes, no mod access to the depth or colour
textures, no per-draw shader override, no material tags, and post passes cannot read external
textures. Everything deeper needs our configure-time patched copy of `gpu_gl_renderer.c` /
`gl_postfx.inc` (the mechanism already used for the Smooth-motion fix) or an upstream API.

## 3. Architecture for the AAA direction (hybrid, gameplay untouched)

Game logic, AI, collision, timing and saves stay the recompiled original in every tier. What
changes is how things are **drawn**.

**Tier A — inside the PS1 pipeline (working now).** Replace parts with our own triangles through
the ordering table. Pros: zero renderer changes; PGXP, AA, HD textures, post passes, Smooth motion
all apply. Limits: PS1 shading (texture × vertex colour, no normals), integer screen coordinates,
~5k triangles per character measured fine; lighting can only be baked or computed per vertex on
the CPU each frame ("vertex PBR").

**Tier B — host scene layer (recommended next).** A configure-time patch adds one hook inside the
GL renderer after the game's 3D scene is drawn into its high-resolution surface and before the
post chain, exposing that surface's framebuffer and depth buffer. Our host renderer draws
replacement meshes there with modern shaders (PBR metal/roughness, normal maps, shadow maps for
the moon and torches, per-pixel fog), depth-tested against the game's PGXP depth. The game's own
part is hidden (as in tier A). Shadows of replaced objects can fall on the original world by
projecting into the depth buffer (screen-space shadow receiving). Cost: one renderer patch to
maintain per framework bump (anchor-checked like the existing one), our GL code (~2-4k lines).

**Tier C — selective decompilation of draw submission (the remake path).** Rewrite the game's
*drawing* functions (not its logic) in C so they submit to a host scene graph instead of the
ordering table: characters (`DrawModelArchive`-equivalent, US 0x80016E18), world construction
(`DrawConstruction`, US address to locate), props/ornaments, effects, sky, water surfaces.
With every world object coming through the scene graph, the host renderer can do real shadows,
SSR/planar water, volumetric fog, vegetation instancing and particles. The game still decides
what exists and where (positions, animation state, visibility); we only change how it is shown.
This is the only tier that can approach a modern remake look, and it is the most work.

Functions to decompile and replace for tier C (Tenchu 1; JP names from the community decomp,
US addresses where found): character draw loop (US 0x80016E18), `GsGetLs` (0x80064978), TMD
renderer `DrawTMD` (0x8005B3A0) and its 16 primitive handlers (table 0x80013E44), world prop
drawing `DrawConstruction`, map ornament drawing, sky/background, effects (blood, smoke, fire),
camera `GsSetRefView2` (0x80064058). Tenchu 2: all to be located (it has its own renderer; none
of Tenchu 1's patterns occur in GAME.EXE).

## 4. Asset extraction (local, from the player's discs)

**Tenchu 1 (proven for characters):** `DATA.VOL` → `.MAD` (characters, weapons as single TMDs,
`map.mad` terrain, `OBJECTS.MAD` props), `.AMD` animations, `.ACM` collision, `.TPD`/`.TIM`
textures, `STAGE.CON` placements → glTF/GLB (Blender reads it; OBJ export through Blender).
Next: weapons, all characters in batch, stage terrain + props assembled with their placements
(×10 terrain scale per the format notes), collision as a separate visual mesh with attribute
colours.

**Tenchu 2 (to do):** `TENCHU2/VOLUME.DAT` (175 MB): header magic 0xA0617023, 4,756 entries of
(name hash, start sector) sorted by hash. Needs the game's name hash (find in GAME.EXE) and the
model/animation formats (its renderer differs from Tenchu 1's). Recommended tool: Ghidra (free,
Apache-2.0, needs a JDK) for this reverse engineering; the maintainer has approved installing
free tools from official sources, so it will be installed when T2 work starts.

**Setup flow for players:** "Generate HD assets" in the launcher runs the extractors on the
verified disc, then the enhancement steps, into the local pack folders, exactly like R4's texture
upscaling. Nothing game-derived is ever downloaded or committed.

## 5. Modernisation steps and their honest limits

| Step | Approach | Expected quality | Status |
|---|---|---|---|
| Mesh enhancement | Per-part weld, crease detection, subdivision (done); next: curvature-preserving smoothing, silhouette-preserving decimation, optional sculpt pass | Smoother, rounder PS1 shapes; no new detail (folds, faces) | Prototype done |
| Texture upscaling | Real-ESRGAN x4plus + wrap/bleed/alpha/grain (R4) | Clean 4x; invents plausible texture, not new design | Done (R4) |
| PBR maps | Generated per texture: normal from height (luminance/Sobel, tunable strength), roughness from local variance + material guess (cloth/metal/wood/skin from palette and model part), metallic only where tagged (blades, armour) | Plausible, not authored; needs a tier B renderer to show | Planned |
| Skeleton / retargeting | Export the 15-joint rig with named bones; Blender retarget map to a humanoid rig (hips, spine, head, arms, legs; weapons on hands 13/14) so any humanoid replacement can drive from the original animations | Exact motion preservation (same keys) | Rig export done; retarget map planned |
| Procedural Japanese architecture | Blender geometry-node/Python generators (roof tiles, shoji, engawa, stone lanterns, walls, gates) fitted to the original building footprints and heights read from the map data, keeping collision | Clean stylised architecture; needs per-stage tuning | Planned |
| Vegetation | Instanced procedural trees/grass placed on ACM floor cells with a "ground" attribute, avoiding collision changes | Good with tier C only | Planned |
| AI 3D generation (Hunyuan3D) | Optional local experiment only. Licence (Tencent Hunyuan 3D 2.x community licence) excludes some territories (EU, UK, South Korea) and adds conditions; hardware: shape generation needs ~6 GB VRAM (RTX 4050 has 6 GB: borderline), texturing needs ~16 GB (not feasible here). Outputs made from game images are game-derived: local only | Hit-and-miss for stylised characters; useful as a sculpt base | Evaluate later, opt-in, not in the default pipeline |
| Community packs | Pack = manifest + GLB per character/object keyed by original file names (e.g. `HUMAN/RIKIMARU.MAD`) and joint names `part00..`; original-content packs can be shared, game-derived ones cannot | Depends on contributors | Format to define in R6b |

**Where automation stops.** Anything that adds design (faces, cloth folds, armour detail,
architecture beyond the original shapes) needs a human or a generative model. The practical
workflow: (1) generate the enhanced baseline automatically; (2) a contributor opens the exported
GLB in Blender with the original as reference, sculpts or replaces a part, keeps joint names and
part split; (3) the same converter and hook load it. Section 7's roadmap keeps every stage usable
on its own so improvements can land incrementally.

## 6. Collision and gameplay preservation

Replacement is presentation only: the game's collision (ACM floors and heights, wall probes,
runtime conflict boxes), AI sight, timing and saves come from the original code and data, which
we never modify. Risks are visual: a replacement wider than the original can clip into walls or
hide edges a player relies on. Mitigation: keep replacements within the original silhouette
(tooling: overlay the ACM collision and original mesh in Blender, report parts that exceed the
original bounds by more than a tolerance). Tier A/B/C keep replays bit-identical except where
guest RAM is written (tier A links into the game's ordering table; tier B/C will not need to).

## 7. Expanded Phase 6 roadmap (for review before implementation)

| # | Milestone | Both games? | Effort | Acceptance |
|---|---|---|---|---|
| R6b (**done 2026-12-01**, [R6B_ASSET_PIPELINE.md](R6B_ASSET_PIPELINE.md); replacement made guest-invisible instead of OT links) | Asset pipeline v1 (T1): batch extraction of all characters, weapons and animations to GLB; rig + retarget map; community pack format; launcher "Generate assets" step; tier A replacement as an opt-in Remastered option with OT writes kept out of replays where possible | T1 | M | Every T1 character exports and re-imports round-trip identical in game; replays exact with the option off |
| R6c (**done 2026-12-02**, [R6C_TENCHU2_DISCOVERY.md](R6C_TENCHU2_DISCOVERY.md); also covers T2's share of R6f: stages, objects, collision, layouts; Ghidra not needed) | T2 discovery: install Ghidra; `VOLUME.DAT` hash + extractor; locate T2 character/world draw paths and formats | T2 | L | T2 Rikimaru exported to GLB with animation |
| R6d (**in progress**, [R6D_HOST_SCENE.md](R6D_HOST_SCENE.md): first slice 2026-12-02) | Tier B host scene layer: renderer hook patch (anchor-checked), GL host renderer for replacement meshes with PBR, normal maps, moon/torch shadow maps, depth test against the game | both | L | A PBR replacement character lit and shadowed correctly in game; frame budget met |
| R6e (**done 2026-12-02**, [R6E_MATERIALS.md](R6E_MATERIALS.md)) | Material generation: PBR maps from textures (normal/roughness/metallic heuristics) + per-asset overrides | both | M | Generated maps visible under tier B |
| R6f (**done 2026-12-03**, [R6F_TENCHU1_STAGES.md](R6F_TENCHU1_STAGES.md)) | T1 stage extraction: terrain + props + placements + collision to GLB/Blender scenes (T2 done in R6c) | T1 | M | Mission 1 opens in Blender at correct scale with collision overlay |
| R6g (**in progress**, [R6G_MODERN_CHARACTERS.md](R6G_MODERN_CHARACTERS.md): skinned modern characters, first slice 2026-12-03) | Tier C (characters first): decompile/replace character draw submission into the host scene graph | T1 then T2 | L | Characters drawn only by the host renderer, identical gameplay |
| R6h | Tier C (world): construction/ornament/sky drawing → host scene graph; real shadows, volumetric fog, water surfaces from ACM water flags | T1 then T2 | XL | Mission 1 drawn by the host renderer |
| R6i | Procedural architecture and vegetation generators fitted to stage data | T1 then T2 | L | One stage rebuilt with procedural assets, collision unchanged |
| R6j | Optional AI-assisted generation (local, opt-in, licence-checked) | both | M | Documented experiment, off by default |
| R6k | Phase 6 acceptance: M checks, performance, Phase 4 manual play | both | — | User sign-off |

Effort: M = days, L = 1-3 weeks of focused work, XL = more. Phase 7 stays on hold until this
roadmap is reviewed.

## 8. Data handling and licences
- Extracted and generated assets are derived from the player's disc: they live under `local/`
  (ignored) and the repo guard blocks texture-pack paths and DuckStation texture names; the same
  rule will be extended to `*.glb`/`*.slm` under asset folders before any of it could be staged.
- Tools: Blender 4.5.9 LTS (GPL-3.0, local tool, not distributed; scripts we run in it are ours,
  MIT), Real-ESRGAN (BSD-3, R4). Ghidra (Apache-2.0) planned for T2.
- Community decompilation (`tenchu-decomp`, no licence): facts only; credited in
  THIRD_PARTY_NOTICES; no code copied.
