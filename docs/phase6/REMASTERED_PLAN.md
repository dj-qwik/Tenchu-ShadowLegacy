# Phase 6 — Remastered mode: plan

Status: plan (2026-11-30); **R0-R2 done 2026-12-01** (see §9). Verification levels as in ROADMAP.md:
**B** build · **A** automated runtime · **M** manual play · **U** untested.

## 1. What the bible asks for
Bible §5 "Remastered Mode" and §10 Phase 6 ("replacement texture and model systems, lighting
upgrades and advanced rendering"):
1. HD replacement textures, enhanced character models and environmental assets.
2. Dynamic lighting, high-resolution shadows and ambient occlusion.
3. Volumetric fog, enhanced particles and weather effects.
4. Water and reflection improvements, optional bloom and tone mapping.
5. Optional ray tracing; DLSS, FSR or other suitable upscaling.
6. High refresh rate targeting 120 FPS or higher.

Two caveats from the bible govern this phase. These are "targets, not existing verified
features": prioritise fidelity and stability over post-processing. And it warns against jumping to
cosmetics while fundamental gameplay remains broken (see §4).

## 2. What the pinned framework already gives us
Surveyed 2026-11-30 in `games/tenchu1/psxrecomp` (same pin for T2). Upstream docs:
`docs/HD_TEXTURE_PACKS.md`, `POST_EFFECTS.md`, `FRAME_GENERATION.md`, `RENDER_PASSES.md`.

| Bible item | Framework today | Gap for us |
|---|---|---|
| HD textures | **Implemented**: dump + replace, DuckStation-compatible names (XXH3 of texture + CLUT), `mods/texture-packs/<game-id>/{replacements,dumps}`, built-in package `psx.enhancement.hd-textures`, plugin calls `psx_mod_set_hd_texture_pack` etc. OpenGL only for display. | Per-title validation (hash stability, animated/palette-cycled textures, VRAM-upload textures), a pack workflow, launcher UI. |
| Models | **Absent**. Plugins can tag primitives and inject tagged GT3 packets (`mod_plugins.h`), but no mesh replacement. | Research spike before any commitment (§5 R5). |
| Lighting / shadows / AO | Not present. PGXP depth (`[video] pgxp_depth_buffer`) and a 3D/HUD mask are readable by post passes. | Screen-space passes are feasible; real dynamic lights need per-title scene knowledge. |
| Fog / particles / weather | Our T1/T2 fog hooks (draw distance). Nothing generic. | Depth-based fog pass is feasible; particles/weather need per-title RE. |
| Water / reflections | Not present. | Per-title identification of water primitives (texpage tags). |
| Bloom / tone mapping | **Bloom implemented** (`[video] bloom = 0..2`). User `.pfx` pass chain (GLSL, inputs `source/depth/mask/history`, rgba16f), OpenGL only. No tone-mapping shader. | Write tone-map / sharpen / AO / fog as `.pfx` passes (no C changes). |
| Upscaling | Internal resolution up to 8K and dynamic; xBR texture filter. No FSR/DLSS. | FSR 1 (spatial, MIT shaders) as a `.pfx` pass is feasible; DLSS/FSR 2+ need motion vectors (see deviations). |
| Ray tracing | Absent. | Out of reach without real 3D scene data; propose deviation. |
| 120+ FPS | **Smooth motion** generates up to 15 in-between frames per game frame; VRR / panel max refresh; we already ship it (Phase 5, logic stays 30 Hz). | Verify at 120/144 Hz; launcher option for target rate. |

Consequence: Remastered is **OpenGL-only** for now (Vulkan has no post passes and cannot show
replacement textures). That matches our default renderer.

## 3. Ground rules for this phase
- Every Remastered feature is **presentation-only** and opt-in. Proof per feature: the three
  replay routes stay bit-identical with the feature on (in_sync, 0 RAM pages), the same standard as
  Phase 5. Anything that changes guest state needs its own documented exception.
- **No retail-derived assets in git or release packages.** Texture dumps and any upscales made
  from them are derived from copyrighted game data: they stay in the user's local `mods/` tree
  (ignored). We ship tools and pipelines, never packs. `check_repo_clean.py` gets a rule for
  texture-pack folders and image types under `mods/texture-packs/`.
- Performance budget on the reference laptop (RTX 4050): 1440p internal, all Remastered passes
  on, Smooth motion on, no dropped game frames. Measured per milestone.
- Classic stays untouched; Enhanced settings stay as they are. Remastered = Enhanced + the
  Phase 6 features with Remastered defaults.

## 4. Gate: what must happen before Phase 6 is *accepted*
The bible's "no cosmetics while gameplay is broken" rule. Nothing is known broken, but Phase 4
manual play is still open (PROGRESS "Waiting on the user" 1–3: T1 Level 1 + save/load, T2
Training Course, T2 Mission Editor create/save/load/play).
- Phase 6 **work** can start now, because every item is opt-in presentation that cannot affect
  gameplay (replay proof).
- Phase 6 **acceptance** requires those Phase 4 manual items done, plus M checks of each
  Remastered feature.

## 5. Milestones (recommended order: cheapest, most certain first)
| # | Milestone | Content | Acceptance | Risk |
|---|---|---|---|---|
| R0 | Remastered preset | Launcher mode "Remastered" (OpenGL forced; Enhanced settings + Remastered section); `shadow.py launch_args` maps it to framework env/config; diagnostics show active passes | B; launcher e2e screenshot; replays bit-identical with preset on (A) | Low |
| R1 | 120+ FPS | Smooth motion at 120/144 Hz: verify with `PSX_HOST_REFRESH_HZ` overrides, measure generated-frame rate and GPU time; launcher "Target refresh" option (60/120/144/display max) | A: measured generated rate ≥ 120 on the laptop panel or override; replays bit-identical | Low |
| R2 | Post-processing set | `.pfx` passes in `patches/common/postfx/`: tone mapping (ACES-like, rgba16f), contrast-adaptive sharpening, SSAO from PGXP depth + mask (3D only, HUD untouched), depth fog tint; bloom from framework. Each a launcher toggle | A: replays bit-identical; before/after frame-matched screenshots (`ws_ab.py`-style) per title; perf within budget | Medium (depth only covers opaque 3D; PGXP required) |
| R3 | FSR 1 upscaling | EASU + RCAS as `.pfx` (AMD FidelityFX FSR 1 shaders, MIT; license recorded in THIRD_PARTY_NOTICES): render at lower internal resolution, upscale to display | A: screenshot comparison vs native internal res; perf gain measured | Low–medium |
| R4 | HD texture pipeline | Enable framework dump/replace per title; validate hash stability (palette cycling, VRAM uploads, T2 mission editor); `tools/shadow.py textures dump|status|install`; launcher "Texture packs" page (bible §8); local upscale tool for the user's own dumps (method = decision D2) | A: dump→replace round trip shows replacements in both games (screenshots, counters); replays bit-identical; repo guard blocks pack files | Medium (hash churn on animated textures) |
| R5 | Research spikes | One report each, go/no-go with evidence: (a) model replacement via tagged-packet injection for the player characters; (b) water identification + reflection pass; (c) weather/particle injection; (d) "dynamic lighting" beyond screen space | Report in `docs/phase6/`, decision recorded in ROADMAP | High; may become deviations |
| R6 | Spike follow-ups | Only those R5 marks "go" | Per spike | — |

## 6. Proposed deviations (to record in ROADMAP once confirmed)
- **Ray tracing**: no real scene geometry, materials or lights exist beyond the PS1 primitive
  stream; RT would be a fake. Propose: not planned; screen-space AO/fog instead.
- **DLSS / FSR 2+**: need motion vectors and a jittered render; DLSS also needs NVIDIA's SDK
  (proprietary, RTX-only). Propose: FSR 1 (spatial) now; temporal upscaling only if R5 finds
  per-vertex motion data (Smooth motion's projection could provide it).
- **Enhanced character models / environmental assets**: no art pipeline and no artist. The
  system (if R5a is go) can be built; content is out of scope for us.

## 7. Phase 5 carry-over (not Phase 6, listed so it is not lost)
Bible §5/§7 items still open: ultrawide 21:9, anisotropic filtering (check the framework),
optional modern camera, stick sensitivity, volume and subtitle options. Plus the Phase 5 manual
checks in PROGRESS "Waiting on the user" 4–10.

## 8. Maintainer decisions (2026-11-30)
- **D1 — order**: finish the Phase 5 carry-over (§7) before starting Phase 6.
- **D2 — texture upscaler**: use a better, larger AI upscaler (e.g. Real-ESRGAN class). Disk
  freed (C: 45 GB free on 2026-11-30). Each download is still named (file, source, size, licence)
  when it happens; the model and tool stay local, outside git.
- **D3 — deviations**:
  - Ray tracing: skip it if there is no good way to do it (accepted as proposed).
  - FSR 1 instead of DLSS / FSR 2+: accepted.
  - Models: **not** accepted as "system only". The maintainer wants replacement models: made by
    us, or reusing others' work where needed. Conditions we apply: reused models must carry a
    licence that allows our noncommercial use and redistribution (or be shipped as a separate
    user download that we only point to); no models ripped from other commercial games; credit in
    THIRD_PARTY_NOTICES. Models made from the retail games' own meshes are retail-derived and stay
    local like texture dumps. R5a therefore covers the replacement system *and* a content route
    (tooling to export a reference mesh locally, author/import a replacement, and pack it).

## 9. Progress
### R0 — Remastered preset (done 2026-12-01)
- Launcher Settings → Presentation → **Remastered** is selectable. It runs every Enhanced setting
  (resolution, AA, textures, widescreen, PGXP, Smooth motion, draw distance) plus a "Remastered
  effects" section. The Games badge and game page name the mode.
- First effect: the framework's built-in bloom (`PSX_BLOOM`, OpenGL post chain), Off / Low 0.5 /
  Medium 1.0 (default) / High 1.6. Later milestones add their passes to the same section and to
  `remastered_passes()` in `tools/shadow.py`.
- OpenGL: both upstream `game.toml` files already select `renderer = "opengl"` and the derived
  configs keep it, so nothing extra is forced.
- Outside Remastered, `PSX_BLOOM` is not set (framework default 0): Classic and Enhanced unchanged.
- Diagnostics shows the mode and active passes ("remastered (bloom medium)"); the launch log line
  lists them too.
- Verification: unit tests (14/14) for the env mapping; composed-frame capture (`present_shot`,
  which includes post passes; `screenshot`/`screenshot_hires` are taken before them) of T1 frame
  11550 with bloom 0 vs 1.6: debug `bloom` reports strength 1.6 and 10,494 passes run (0 when off),
  bright areas glow (mean brightness 30.6 -> 31.2 on this dark night scene); replays with
  `PSX_BLOOM=1.6`: see TESTING.md. Launcher screenshots `local/reports/launcher/shots/*_r0.png`.
- Test-harness note: back-to-back runs on the same debug port can connect to the previous
  process while it exits (two "connection reset" failures on 2026-12-01); use a new port per run.

### R1 — 120+ FPS (done 2026-12-01)
- Smooth motion already targets the display's refresh rate (and the panel maximum with variable
  refresh); the framework has no rate cap, and a cap below the panel would need its own pacing
  (judder if faked with `PSX_HOST_REFRESH_HZ`). So R1 measures what is delivered and adds a
  "Display sync" option instead of a "Target refresh" list (deviation from the plan's wording,
  same goal).
- Measured with `tools/fg_probe.py` (Smooth motion on, T1 route frames 11400-12600, guest steady
  at 59.9 fps, 30 game frames/s), frames presented per second = real + generated:

  | Display | Presented/s | Generated/s | Real/s |
  |---|---|---|---|
  | 165 Hz panel (the laptop) | 138 | 113 | 25 |
  | 144 Hz (simulated, `PSX_HOST_REFRESH_HZ`) | 120 | 95 | 25 |
  | 120 Hz (simulated) | 101 | 76 | 25 |
  | Variable refresh on the 165 Hz panel (`PSX_VSYNC=2`) | 138 | 113 | 25 |

  About 4.7 generated frames per second are rejected on purpose (the camera fit fails, "few
  inliers"); the real frame shows instead. Acceptance (>= 120 on the laptop panel) met.
- Launcher (Enhanced/Remastered): "Display sync": Match display refresh (default, the player's
  own setting is untouched) or Variable refresh (G-Sync/FreeSync only; `PSX_VSYNC=2`).
- Replays with Smooth motion + variable refresh: see TESTING.md.

### R2 — Post-processing set (done 2026-12-01)
Four passes in `patches/common/postfx/` (MIT, our own GLSL), chained by `tools/shadow.py` into one
user preset (`local/postfx/remastered.pfx`, `PSX_POST_SHADER`) in this order; each is a launcher
switch under Remastered effects:
- **Ambient occlusion** (default on): crease SSAO from the framework's depth input. For each
  direction both opposite neighbours must be nearer than the pixel (corners, contacts); a plain
  slope cancels. Radius is a fraction of the screen height scaled by 1/depth (the cameras sit
  ~4,000-9,000 units away; a fixed pixel radius did nothing). 3D pixels only (mask).
- **Depth fog** "Night mist" (default off): blue-grey tint by view depth (3,500-16,000), 35%.
- **Tone mapping** "Filmic" (default on): ACES fit (Narkowicz's published curve), exposure 1.1,
  normalised so black and white stay put, saturation 1.06. Whole image.
- **Sharpening** Low/High (default Low): contrast-adaptive, written from the published idea of
  AMD CAS (no AMD code). Whole image.
Findings that shaped it:
- The depth input is empty unless the PGXP depth buffer is on (`PSX_PGXP_DEPTH=1`); AO and fog
  turn it (and PGXP) on. The depth buffer alone changed nothing visible (A/B 0.35 mean diff =
  animation noise).
- The 3D mask only marks polygons whose position PGXP proved. Masking colour passes left a
  bright band on part of Tenchu 2's Training Course path, so tone mapping and sharpening run on
  the whole image (they keep the HUD close to original). AO keeps the mask and simply does not
  reach the unmarked floor polygons.
- The first SSAO counted every nearer neighbour and striped sloped floors; the crease form fixed it.
- Exposure 1.6 washed the games out (mission 4 brightness 52.7 -> 67.9); 1.1 keeps the night look
  (final: m1 30.5 -> 26.0, m4 52.7 -> 51.5, m8 33.3 -> 28.1, T2 47.2 -> 49.5).
Verification: composed frames (`present_shot`) from quick-start points T1 m1/m4/m8 and T2
training, off vs on and per pass; debug views of depth/mask/crease and of the AO factor;
`local/reports/r2/`. Performance and replays: TESTING.md.

### R3 — FSR 1 upscaling (done 2026-12-01)
- Launcher Remastered effects → **Upscaling**: Off (default) / FSR Quality / FSR Performance. The
  internal resolution becomes the integer scale of the 240-line picture nearest to display ÷ 1.5
  (Quality) or ÷ 2 (Performance), rounding down at a tie (`fsr_internal_resolution` in
  `tools/shadow.py`; the 1200-line laptop panel gives 3x = 720 lines and 2x = 480). It replaces
  the Internal resolution setting while on.
- Passes (our own GLSL, MIT; written from AMD's published FSR 1 algorithm, no AMD code — the plan
  said to vendor AMD's MIT shaders; writing them avoided a download and a second licence, same
  algorithm): `fsr_easu` first in the chain (12-tap edge-directed Lanczos-2-like kernel, clamped to
  the 2x2 neighbourhood), `fsr_rcas` after tone mapping (5-tap robust sharpening, 1 stop).
- The framework runs post passes on the window-sized image, after it has already scaled the
  game's picture up (bilinear with AA on). EASU needs the original pixels, so
  `patches/common/fsr_grid.c` wraps the present calls (`--wrap=gl_renderer_present_vram`,
  `_present_wide_fbo`, `gl_renderer_present`) and sets the live uniform `u_grid` = displayed
  native size × internal scale (wide width for native-wide frames; 0 for 24-bit movie frames,
  which the pass copies). The scale-up maps the window edges to the first and last pixel centres,
  so pixel i is read back at uv i / (grid − 1). No guest state is touched.
- Measured at a 1440×1080 window (content-matched frames from 24-frame bursts, because the
  debug server has no pause: each variant's frame paired with the 5x frame it matches best;
  PSNR against 5x, the full-resolution reference; "detail" = mean neighbour difference):

  | Scene | Plain 3x | 3x + EASU | 3x + FSR | Plain 2x | 2x + FSR Perf. |
  |---|---|---|---|---|---|
  | T1 m1 | 35.50 dB | 37.05 | 36.81 | 33.03 | 33.81 |
  | T1 m4 | 31.88 | 33.11 | 32.82 | 28.44 | 29.44 |
  | T1 m8 | 33.59 | 34.73 | 34.46 | 30.62 | 31.08 |
  | T2 training | 34.45 | — | 34.09 | — | — |

  RCAS at 0.25 stops (near AMD's maximum) pushed detail to 1.5x the reference and lost PSNR; at
  1 stop detail is 7-11% above the reference. Tenchu 2's heavy dithering makes FSR score
  slightly below the plain scale-up there while looking crisper; no artifacts seen.
- Performance (T1 m4, Smooth motion on, 15 s each, NVIDIA counters): presents/s identical in
  every mode (~91 in this windowed test; GPU ~27% busy, so not GPU-bound on the RTX 4050).
  GPU power / clock: 5x 22.5-22.9 W / 2.2-2.3 GHz; FSR Quality (3x) 18.4-18.7 W / 1.8 GHz; plain
  3x 16.0 W / 1.7 GHz. So on this laptop FSR's gain is ~19% less GPU power at the same frame
  rate; on a weaker GPU it is frame rate (not measured: no such GPU selectable here).
- Replays, unit tests: TESTING.md. Comparison crops: `local/reports/r3/burst/sheet_*.png`.

### R4 — HD texture pipeline (done 2026-12-01; details in [HD_TEXTURES.md](HD_TEXTURES.md))
- The framework's DuckStation-compatible pack system works on both titles unchanged; the
  launcher switches it per launch through the runtime's `mods/state.toml` (Settings → Remastered
  effects → HD textures / Collect textures; game page → HD textures row, Open Pack, Upscale).
- Local AI upscale (decision D2): Real-ESRGAN ncnn x4plus (BSD-3, downloaded with approval) in
  `tools/texture_upscale.py` with wrap, bleed, binary alpha and grain restore.
- Round trip verified in both games: T1 173 / T2 175 textures collected, upscaled 4x, 97-98% of
  texture draws then use them. T1 replay in sync with 0 RAM pages; T2 routes cycle-identical
  but 2 RAM pages differ (KI-027: the game's screen grab reads CPU-rasterised VRAM). Cost at
  Level 1: render thread +11%, GPU +2 W, 60 fps unchanged.
- Repo guard: `texture-packs/` paths and DuckStation texture names are blocked; `.gitignore`
  covers packs and the upscaler anywhere.
- Hash stability: the T2 Mission Editor route matched its textures from a pack collected in
  the same session's routes; palette-cycled and animated textures were not specifically
  checked (none flagged as unmatched; 2-3% of draws stay original).

### R5 — research spikes (done 2026-12-01; report [R5_SPIKES.md](R5_SPIKES.md))
Models go (T1 character part loop and draw call located; parts hidden and replaced by injected
geometry), water no-go for now (needs per-texture material tags), weather go (prototype pass),
lighting go in screen space (prototype normals). R6 candidates are listed in the report.

### R6a — Lighting and weather (2026-12-01)
- Remastered effects → **Lighting**: Off (original, default) / Moonlight; **Weather**: Off
  (original, default) / Rain / Snow. Both are post passes from the R5 spikes
  (`patches/common/postfx/light.glsl`, `weather.glsl`) and turn on PGXP + its depth buffer.
- Moonlight: per-pixel normals rebuilt from the PGXP view depth; a fixed world direction (high,
  from one side) is turned into the current view every frame by the existing look-at hook
  (`modern_camera.c`, `SHADOW_LIGHTING=1`) and sent as the live uniform `u_light`, so the
  moon stays put while the camera moves. Faces towards it brighten with a cool tint, faces away
  darken slightly, a faint rim on silhouettes. 3D pixels only.
- Weather: rain streaks or snowflakes in four depth layers (they fall in front of far walls and
  behind near ones), sized in 240-line units; snowflakes sized to match the game's own mission-10
  snow. 3D pixels only: the HUD stays clean, and so does the sky (no depth or 3D mark there).
- Captures: T1 missions 1/5/10 and the T2 Training Course, `local/reports/r6/caps/`.
- Performance (T1 m4, Smooth motion, 1440x1080 window): presents/s unchanged (90.6-90.9 both
  ways); GPU power within run-to-run noise (14.8-17.2 W off, 16.2-16.4 W on).
- Replays with Moonlight + Rain (`SHADOW_LIGHTING=1`, the generated preset, PGXP depth): T1 route and both T2 routes in sync, 0 RAM pages. The first T2 runs diverged by 2 pages because the build's `mods/state.toml` still had HD textures on from a launcher Play (KI-027); with it off the controls and the feature runs are exact. `replay_check.py` now warns when that state is on.
