# Renderer

Status: **planning only** — nothing implemented or tested by this project yet.

## Baseline
PSXRecomp's runtime renders the PS1 GPU command stream with an **OpenGL** renderer (default in
both title `game.toml`s) and an experimental **Vulkan** renderer (built when glslc is present).
We start from the OpenGL path as the Classic-mode fidelity baseline. Direct3D is not planned
unless Vulkan/GL prove inadequate on target hardware (documented evaluation required first).

## Mode mapping (targets, bible §5)
| Mode | Intent | Expected building blocks (upstream docs to evaluate) |
|---|---|---|
| Classic | Original aspect, frame rate, textures, lighting, fog, dithering | native-res path, 4:3 |
| Enhanced | 1080p/1440p/4K/8K, widescreen/ultrawide, filtering/AA, perspective-correct where feasible, reduced jitter, draw distance/fog, HUD scaling, validated 60 FPS | `PROJECTION_SCALE.md`, `WIDESCREEN.md`, `NATIVE-WIDE-PROJECTION.md`, `ADAPTIVE_SCREEN_MASKS.md`, `STABLE_TEXTURE_FILTERING.md`, `FRAME_RATE.md`, `FRAME_GENERATION.md` |
| Remastered | HD textures/models, lighting, shadows, AO, volumetric fog, particles, water, bloom/tonemap, optional RT and upscalers, 120 FPS+ | `HD_TEXTURE_PACKS.md`, `DUCKSTATION_TEXTURE_FORMAT.md`, `POST_EFFECTS.md`, `RENDER_PASSES.md` |

## Rules
- Classic stays pixel-comparable to DuckStation at native resolution; it's the regression
  reference for every later mode.
- No widescreen hack ships unless framing, culling, HUD and gameplay balance are verified.
- Higher frame rates require prior identification of frame-rate-dependent logic (bible §6).
