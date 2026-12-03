# R6g — Modern characters drawn by the host renderer (started 2026-12-03)

Roadmap R6g: characters drawn only by the host renderer, identical gameplay. Maintainer direction
(2026-12-03): Remastered must look like a modern AA/AAA game, not an enhanced PS1 title; the
smoothed PS1 models belong to Enhanced. So R6g covers both the drawing (the host renderer owns the
characters) and what is drawn (modern characters that follow the game's animation).

## Where we started (measured)
With Character lighting on, every recognised character was already host-drawn, with no
character triangles left on the original path (Tenchu 1 missions 2 and 4, Tenchu 2 Training
Course and Lord Toda's camp). Tenchu 2's ~18 unrecognised models drawn through the same routine
are, per R6c, stage objects and the sky (R6h). The gap was the characters themselves: rigid PS1
parts, smoothed.

## Engine: skinned meshes with their own images (SLM4)
- `tools/assets/gltf_to_slm.py convert_v4` / `--skinned` and `tools/assets/blender_modern.py` write
  SLM4: vertices in bind space with up to 4 joint weights, each joint's inverse bind (PS1 space),
  materials with their own base-colour and normal-map images (PNG/JPEG), roughness, metalness and
  alpha cut-out. Joints are the game's parts, so the game's animation drives the body.
- `model_replace.c` loads SLM4, matches it by the original model's fingerprint only when the host
  layer is on (the PS1 path cannot draw it), builds the host mesh (images decoded with the
  runtime's stb_image) and, per draw, multiplies each live part matrix by its inverse bind.
- `host_scene.inc.c`: linear-blend skinning in the character and shadow-tile vertex shaders;
  per-range own images (base colour with cut-out, tangent-space normal map through the cotangent
  frame, material roughness / metalness). Everything else is shared: game lighting per part,
  moonlight, torch light, moon and torch shadows, Smooth motion's in-between poses.
- Check: the original Rikimaru converted to SLM4 draws in the same pose and place as the existing
  pack (`local/reports/r6g/v4_cmp.png`).

## Modern characters from MPFB
- MPFB 2.0.18 installed from the official Blender extensions platform into the project's portable
  Blender (`local/tools/blender-4.5.9-windows-x64/portable`), with the CC0 MakeHuman system asset
  pack (skins, eyes, eyebrows, hair; its clothes are modern suits, so outfits are generated).
- `tools/assets/t1_modern.py <NAME>` reads the character's joint pivots, height and fingerprint
  from the player's disc and runs `blender_modern.py`: MPFB human (macro settings, skin, eyes,
  eyebrows, hair per `tools/assets/modern_characters.json`) with the "game_engine" rig -> outfit
  from the body's own surface (generated cloth and chain-mail images with normal maps) -> the rig
  placed, turned and stretched onto the game's pivots, baked as the rest pose -> bone weights
  merged into the game's 15 parts -> SLM4 in `local/packs/modern/tenchu1/`.
- Rikimaru (first slice): fit error 0.0 mm on all 15 pivots, 46,092 triangles, 14 materials,
  33.5 MB; built in 7 s.

## Results (A, 2026-12-03)
- In game (mission 2 quick start, 16:9, 3x, Character lighting): the MPFB body in the game's
  crouched stance, bending at the joints, fingers visible, holding the game's sword, lit by the
  game's lights and casting its own moon shadow (`local/reports/r6g/modern_m2_zoom.png`).
- Frame rate: 130.8 vs 151.4 presented fps against the Enhanced Rikimaru (3 runs each; 46k
  triangles drawn three times: character, moon tile, torch tile).
- Replays: see TESTING.md.

## Not done yet
- The outfit reads as a skin-tight suit, with skin showing at the hips; next: draped garments
  (cloth simulation over the body), a proper wrap mask, belt, arm and leg guards, hair colour.
- Only Rikimaru; then the other Tenchu 1 characters and Tenchu 2 (its skeleton per model).
- Remastered default: the host renderer as the standard for characters and the Enhanced models
  moved to Enhanced mode (launcher).
- The game's own blob shadow under characters stays (it is world geometry).
- Level of detail for distant characters.
