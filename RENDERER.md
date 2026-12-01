# Renderer

Status: Classic and Enhanced presets implemented (2026-11-29); 16:9 widescreen implemented
(experimental, opt-in); PGXP anti-wobble implemented (experimental, opt-in); Smooth motion 60+ FPS presentation implemented (experimental, opt-in); Remastered in progress
(Phase 6: bloom, post passes and FSR 1 upscaling done 2026-12-01; HD textures next). PSXRecomp's OpenGL renderer is the baseline; Vulkan is experimental.

## Presets (launcher → `tools/shadow.py launch_args`, applied as runtime env overrides)
| Mode | Internal resolution | Anti-aliasing | Textures | Status |
|---|---|---|---|---|
| Classic | native (`PSX_INTERNAL_RESOLUTION=native`) | off (`PSX_AA_MODE=off`) | nearest (`PSX_TEXTURE_FILTER=0`) | Implemented, verified (log shows Native 1x) |
| Enhanced | config `internal_resolution` (default 2x) | config `antialiasing`: off / fxaa (default) / fxaa_hq | config `texture_filtering`: nearest / bilinear (default) | Implemented; T1 Level 1 at 2x+FXAA+bilinear: 16.68 ms frames, same as baseline |
| Remastered | as Enhanced; with Upscaling FSR, display ÷ 1.5 or ÷ 2 (`fsr_internal_resolution`) | as Enhanced | as Enhanced | Enhanced + bloom, AO, depth fog, filmic tone mapping, sharpening, FSR 1 (`PSX_POST_SHADER` chain from `remastered_passes`); details and measurements in docs/phase6/REMASTERED_PLAN.md §9 |

Measured on the reference laptop (RTX 4050, T1 Level 1, 2x): FXAA + bilinear cost nothing
measurable (frame 16.682 ms both; GPU scene ≈15.4 ms both — the GL timer includes pacing waits,
so it is not a headroom figure). Bilinear visibly smooths world textures; HUD stays sharp.

## Widescreen 16:9 (implemented 2026-11-29, experimental, off by default)
Launcher Settings → Aspect ratio (Enhanced only; Classic is always 4:3). Full method and
evidence: [docs/phase5/WIDESCREEN_TENCHU.md](docs/phase5/WIDESCREEN_TENCHU.md).
- **Why the first attempt showed nothing**: `aspect_ratio = "16:9"` alone selects the
  framework's native-wide path, but it only engages on frames classified as gameplay, and Tenchu
  tags no sprites. Fix: `[widescreen] gte_game_mode = true` (GTE frames = gameplay). No mod
  plugin was needed (ROADMAP Deviations).
- **Per-title cull sites** in `patches/<game>/widescreen.toml`, merged into a derived
  `games/<game>/shadow.game*.toml` by `tools/shadow_config.py`, compiled into the native shard by
  `scripts/aot_static.sh`. All sites use the framework's guarded helpers, identity at 4:3.
  - T1: object screen tests (`slti_sites` ×4), clip-box bounds and full-screen fade quads
    (`signed_x_bound`), and a mission-state gate (player object present), so menus, character
    select, mission intro and item select stay 4:3. T1's map has no view cull (fixed block
    neighbourhood), so nothing pops at the edges.
  - T2: world-mesh vertex outcodes (`bgez_sites` ×12, `bias_lower_sites` ×14, `bltz_sites` ×2)
    that left black holes at the wide edges, object tests (`slti_sites` ×32), fade quads, and a
    state gate so title, menus and briefing text stay 4:3.
- **Verified (A)**: derived 4:3 replays are bit-identical (T1 1 route, T2 2 routes: in_sync,
  0 RAM pages). At 16:9 the wide frames fill edge to edge, and frame-matched A/B shows the
  widened sites only change the revealed strips. HUD stays at its 4:3 position, unstretched.
  FMV, menus and title are 4:3. Guest timing is identical at 16:9. Guest RAM differs because
  objects in the strips count as on-screen (KI-021).
- **21:9 ultrawide** (2026-12-01): the same derived fragments at `aspect_ratio = "21:9"`
  (margin 120 vs 53 at 16:9; every site is aspect-derived, so no new sites). Verified like 16:9:
  frame-matched shots fill edge to edge, HUD in the corners, gates unchanged (TESTING.md).
- **HUD in the wide corners** (2026-11-30): a guarded wrap of each title's libgs sprite call
  tags packets from the HUD functions left/right by screen third; inert at 4:3, game state
  unchanged. [docs/phase5/HUD_WIDESCREEN.md](docs/phase5/HUD_WIDESCREEN.md).
- **T2 Mission Editor missions** (2026-11-30): wide too. TRIAL.EXE keeps no usable state
  word, so a world-scene predicate reports gameplay while TRIAL's HUD is being drawn
  (`hud_anchor.c`, package `shadow.widescreen`); its HUD is anchored to the corners.
- **T2 briefing transitions** (2026-11-30): in GAME.EXE too, wide only while the HUD is drawn
  (a native-scene predicate forces 4:3 otherwise), which removes the wide fly-over panels and the
  briefing/loading-screen flicker. In-engine cutscenes without a HUD present 4:3.
- **Not yet**: 21:9, and manual play-through (M). See KI-022.

## PGXP anti-wobble (implemented 2026-11-29, experimental, off by default)
Launcher Settings → "Anti-wobble (PGXP)" (Enhanced only). Sub-pixel vertex positions and
perspective-correct textures; game logic untouched (precise culling stays off). Full method and
evidence: [docs/phase5/PGXP_TENCHU.md](docs/phase5/PGXP_TENCHU.md).
- One build serves on and off: the PGXP hook flavour replays bit-identically with PGXP off
  and armed (T1 + both T2 routes: in_sync, 0 RAM pages).
- Coverage in gameplay: T1 100% precise vertices / 0 mixed triangles; T2 100% / 0.01% with CPU
  mode (86.8% / 5.4% without it, hence CPU mode is on).
- Open: KI-023 (manual play; NCLIP sign disagreement with culling off).

## Other Enhanced-mode items
| Item | Mechanism | Per-title work | Status |
|---|---|---|---|
| Reduce wobble / texture warp | PGXP hook flavour (`-DSHADOW_LEGACY_PGXP=ON`, default build) + `[video] geometry_correction`, `perspective_texturing`, `pgxp_cpu_mode` | None beyond validation; no AOT rebuild needed | **Implemented (experimental, off by default)** — see below |
| Draw distance / fog | `[mod_immediate]` selector on the map distance tests + fog (DQB) pre-hook, package `shadow.draw-distance` | Per title RE | **T1 done** (opt-in, ~+27%); **T2 done** (story missions, ~+30%: draw-limit word raised inside the draw functions only) — [docs/phase5/DRAW_DISTANCE.md](docs/phase5/DRAW_DISTANCE.md) |
| 60+ FPS | Framework Smooth motion (`PSX_FRAME_GEN`, render thread) + our three framework fixes | None per title | **Done (presentation, experimental)** — logic stays 30 Hz; [docs/phase5/SMOOTH_MOTION.md](docs/phase5/SMOOTH_MOTION.md) |
| Distant textures (mipmaps + anisotropic) | Framework `texture_lod` / `anisotropic_filtering` via `PSX_TEXTURE_LOD` / `PSX_ANISO` (GL) | None | **Done (opt-in, 2026-11-30)** — launcher "Distant textures"; replays in sync with 16x |
| 5K / 8K internal resolution | Framework presets `5k` / `8k` | None | **Done (options)**; 8K runs, full-speed frame rate unmeasured |
| HUD corner anchoring | Wrap of the libgs sprite call (`hud_anchor.c`) | HUD caller addresses per title | **Done** (16:9) |

## Rules
- Classic stays pixel-comparable to DuckStation at native resolution; it is the regression
  reference for every later mode.
- No widescreen hack ships unless framing, culling, HUD and gameplay balance are verified.
- Higher frame rates require prior identification of frame-rate-dependent logic.
