# Renderer

Status: Classic and Enhanced presets implemented (2026-11-29); widescreen, PGXP, 60 FPS and
Remastered are planned. PSXRecomp's OpenGL renderer is the baseline; Vulkan is experimental.

## Presets (launcher → `tools/shadow.py launch_args`, applied as runtime env overrides)
| Mode | Internal resolution | Anti-aliasing | Textures | Status |
|---|---|---|---|---|
| Classic | native (`PSX_INTERNAL_RESOLUTION=native`) | off (`PSX_AA_MODE=off`) | nearest (`PSX_TEXTURE_FILTER=0`) | Implemented, verified (log shows Native 1x) |
| Enhanced | config `internal_resolution` (default 2x) | config `antialiasing`: off / fxaa (default) / fxaa_hq | config `texture_filtering`: nearest / bilinear (default) | Implemented; T1 Level 1 at 2x+FXAA+bilinear: 16.68 ms frames, same as baseline |
| Remastered | — | — | — | Planned (Phase 6) |

Measured on the reference laptop (RTX 4050, T1 Level 1, 2x): FXAA + bilinear cost nothing
measurable (frame 16.682 ms both; GPU scene ≈15.4 ms both — the GL timer includes pacing waits,
so it is not a headroom figure). Bilinear visibly smooths world textures; HUD stays sharp.

## Widescreen — findings and plan
- Setting `[video] aspect_ratio = "16:9"` alone logs "widescreen 16:9 (native-wide …)" but no wide
  frames are produced (`wide_frames=0`, `screenshot_wide_hires`: "no wide surface"). In this
  framework pin, widescreen is owned by the title's mod catalog: a trusted plugin must call
  `psx_mod_set_fixed_display_aspect()` (or the adaptive variant).
- A correct Tenchu widescreen needs per-title work (framework docs WIDESCREEN.md,
  NATIVE-WIDE-PROJECTION.md, ADAPTIVE_SCREEN_MASKS.md):
  1. a title mod package (`mods/preloaded/packages/<id>/<ver>/manifest.toml`) with a trusted
     static plugin that sets the aspect — upstream title CMakeLists must pass
     `PRELOADED_MODS_DIR`, so we need either an upstream change or our own CMake injection;
  2. widening the games' frustum/cull tests (`[widescreen.cull]` sites, found by disassembly of
     MAIN.EXE / GAME.EXE) to avoid pop-in at the new edges;
  3. HUD anchoring (`psx_mod_anchor_hud_primitive`) and screen-mask tagging for fades/bars;
  4. keeping FMV and menus 4:3.
  This is the next Phase 5 work item (no widescreen ships until framing, culling and HUD are
  verified — bible §5).

## Other Enhanced-mode items
| Item | Mechanism | Per-title work | Status |
|---|---|---|---|
| Reduce wobble / texture warp | PGXP (`psx.enhancement.pgxp`) | Build the runtime with the `PGXP` flag (changes overlay flavour → AOT shard must be rebuilt to match); validate per game | Planned |
| Draw distance / fog | `[[draw_distance.clamp]]` (main EXE only), `fov_scale` | Ghidra on MAIN/GAME.EXE; Tenchu's EXEs are secondary, so applicability is unclear | Investigate |
| 60 FPS | Presentation interpolation or `frame_generation` (no logic change) | None for presentation; true 60 Hz logic would need game patches after frame-rate-dependent logic is mapped | Planned; must not change gameplay timing (bible §6) |
| HUD scaling | Only with widescreen paths | With widescreen | Planned |

## Rules
- Classic stays pixel-comparable to DuckStation at native resolution; it is the regression
  reference for every later mode.
- No widescreen hack ships unless framing, culling, HUD and gameplay balance are verified.
- Higher frame rates require prior identification of frame-rate-dependent logic.
