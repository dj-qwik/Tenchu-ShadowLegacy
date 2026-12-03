# Asset pipeline

Status (2026-12-02): **working for both games.** Tenchu 1: characters, weapons, animations,
in-game model swap (R6b). Tenchu 2: everything Tenchu 1 has plus stages, objects, collision,
mission variants and layouts (R6c). Plan and milestones:
[docs/phase6/ASSET_PIPELINE_FEASIBILITY.md](docs/phase6/ASSET_PIPELINE_FEASIBILITY.md).

## Principles
- Retail assets are read only from the player's own verified disc, into ignored local folders
  (`local/assets/<game>/`). Nothing extracted or generated from it is committed or packaged.
- Replacement assets (HD textures, models) are generated on the player's PC or user-installed
  packs; we ship only original or properly licensed content.
- Every format reader is our own code (MIT), worked out on the disc and checked against the
  running game.

## For players
Launcher → game page → **3D assets → Generate**, then Settings → Remastered → Character models
(Original / Enhanced / Mannequin), and HD textures (docs/phase6/HD_TEXTURES.md).

## Tools (`tools/assets/`, run with `C:\msys64\mingw64\bin\python3.exe -I`)
| Game | Tool | What |
|---|---|---|
| T1 | `t1_vol.py`, `t1_batch.py`, `t1_character.py`, `t1_generate.py` | DATA.VOL, characters / weapons / animations to GLB, Generate step |
| T2 | `t2_vol.py` | VOLUME.DAT list / extract (name hash) |
| T2 | `t2_character.py`, `t2_batch.py`, `t2_generate.py` | characters, weapons, items to GLB; Generate step and packs |
| T2 | `t2_motion.py` | motions: list, frame-exact `verify` against a capture, `export` (JSON + GLB) |
| T2 | `t2_motion_capture.py` | records a character's poses from a replay (ground truth) |
| T2 | `t2_stage.py` | stages: geometry, objects, sky, mission variants (`--variant`, `--evening`, `--all-variants`) |
| T2 | `t2_collision.py` | collision: the game's floor query, coloured-surface export, variants |
| T2 | `t2_layout.py` | mission layouts: start, named actors, routes, stage of each mission |
| both | `gltf_to_slm.py`, `packs.py`, `blender_enhance.py`, `blender_mannequin.py`, `blender_preview.py` | replacement packs and previews |
| T1 | `t1_stage.py` | stages: terrain, placed props, collision overlay to GLB; `--camera` adds the game's view (R6f, docs/phase6/R6F_TENCHU1_STAGES.md) |
| T1 | `t1_modern.py`, `blender_modern.py`, `modern_characters.json` | modern Remastered characters with MPFB, fitted to the game's skeleton, as SLM4 (R6g, docs/phase6/R6G_MODERN_CHARACTERS.md) |
| both | `materials.py` | generated material maps (surface detail, roughness, metalness) for each pack model, with overrides (R6e, docs/phase6/R6E_MATERIALS.md) |
| both | `tools/texture_upscale.py` | HD texture packs |

Formats: Tenchu 1 in docs/phase6/R6B_ASSET_PIPELINE.md, Tenchu 2 in
docs/phase6/R6C_TENCHU2_DISCOVERY.md.

## Next
R6d (host scene layer) is in progress with lit, shadowed characters; R6e (generated materials,
docs/phase6/R6E_MATERIALS.md) done 2026-12-02; R6f (Tenchu 1 stages, docs/phase6/R6F_TENCHU1_STAGES.md) done 2026-12-03. Next: R6g.
