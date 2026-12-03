# Roadmap

Phases follow the build bible §10. Each phase has explicit acceptance criteria; a phase is done
only when every criterion has recorded evidence in `TESTING.md` / `PROGRESS.md`.
Verification levels: **B** build success · **A** automated runtime success ·
**M** manual gameplay verification (needs the user) · **U** untested.

## Phase 0 — Research & validation  ✅ (see PROGRESS.md for evidence)
- [x] Both CUE/BIN sets located, every referenced file present and readable.
- [x] Hashes, sector headers (sync/mode/MSF), ISO9660, SYSTEM.CNF, boot EXE verified; match
      known-good upstream identities.
- [x] BIOS requirement established (SCPH-1001) and the user's BIOS verified.
- [x] Upstream projects evaluated: availability, maturity, licenses, dependencies, pins.
- [x] Toolchain installed and proven by building the pinned recompiler + its tests.
- [x] Repo hygiene: .gitignore + content-scanning pre-commit guard; documentation set.
- [x] Concrete implementation plan (this file + ARCHITECTURE.md).

## Phase 1 — Tenchu 1 native Windows build
1. Add `framework/psxrecomp` and `games/tenchu1` submodules at the pins; junction the shared
   framework. Install DuckStation (reference) locally.
2. Build emitters; `generate` T1 from the user's disc into ignored `generated/`.
3. Build `psx-runtime` (Release) → T1 executable.
4. Automated boot test: launch, reach title screen, capture screenshots via the debug/TCP
   tooling; compare against DuckStation captures of the same disc.
5. Run upstream's replay check(s) locally.
Acceptance: **B** clean build from a fresh clone + local disc; **A** boots to title/menu and
runs the replay route to completion without crash; screenshots recorded; **M** user confirms
a first mission is playable (request at that point). Known issues logged.

## Phase 2 — Tenchu 2 native Windows build
Same steps/criteria as Phase 1 for SLUS-00939 (plus: reach the mission editor menu).

## Phase 3 — Unification  (automated criteria met 2026-11-29; user walkthrough pending)
Shadow Legacy launcher: game selection, per-game pages, disc import/verify/generate/build/repair,
shared config + controller services, separate saves/profiles, diagnostics & crash logs.
Acceptance: fresh install → import either game alone → build → launch from launcher (**A**),
user walkthrough (**M**).

## Phase 4 — Fidelity
Campaign coverage for both games (every mission), cutscenes, audio, saves/memory cards,
unlockables, Tenchu 2 mission editor create/save/load/play. Deterministic input replays and
screenshot comparisons vs DuckStation where practical. Compatibility matrices filled.

### Phase 4 status (2026-11-29, end of autonomous pass)
Automated parts done: native compilation of the real game executables, deterministic replay
regression (3 routes per build flavour), native/interpreter equivalence analysis (KI-018),
FMV/audio health. Remaining items need human play: mission completion (both games), saves and
unlockables, T2 Mission Editor create/save/load, prologue language check (KI-013). Proceeding
to Phase 5 per the maintainer's instruction; these stay open in PROGRESS.md.

## Phase 5 — Enhanced mode
Internal resolution scaling (1080p/1440p/4K/opt. 8K), widescreen/ultrawide without breaking
framing/gameplay, texture filtering/AA, jitter/warp reduction, draw distance/fog, HUD scaling,
validated 60 FPS (identify frame-rate-dependent logic first; original timing stays as fallback).
Input: DualSense/Xbox/KBM, remap, dead zones, vibration, optional modern camera.

### Phase 5 completion order (maintainer: finish Phase 5 before Phase 6, 2026-11-30)
Framework support checked 2026-11-30 at the pin:
| # | Item | Framework | Our work |
|---|---|---|---|
| 5a | 8K internal resolution — **done 2026-11-30** | `internal_resolution = "5k"/"8k"` supported | Launcher option + `shadow.py` validation; perf note |
| 5b | Anisotropic filtering — **done 2026-11-30** | `[video] texture_lod` + `anisotropic_filtering` 1..16 (`PSX_TEXTURE_LOD`, `PSX_ANISO`) | Launcher option; A/B screenshots; replays |
| 5c | Master volume — **done 2026-12-01** | `host_volume_set` (host-only), no env/config hook in our launch path | Set at startup from our injected code; launcher slider |
| 5d | Stick sensitivity — **done 2026-12-01** | Mouse sensitivity only | Scale stick axes in `pad_host.c`, launcher option (player input, like dead zone) |
| 5e | Ultrawide 21:9 — **done 2026-12-01** | `aspect_ratio` up to 32:9; culls are aspect-derived | Derived 21:9 config, verify culls, HUD corners, gates, replays |
| 5f | Subtitles — **researched 2026-12-01, nothing to add** ([docs/phase5/SUBTITLES.md](docs/phase5/SUBTITLES.md)) | — | Research: what text each game has for voiced scenes; implement only where the game's own data allows |
| 5g | Optional modern camera — **done 2026-12-01** ([docs/phase5/MODERN_CAMERA.md](docs/phase5/MODERN_CAMERA.md)) | — | Per-title RE: right-stick camera, off by default (Classic untouched) |
Then the Phase 5 manual checks (PROGRESS "Waiting on the user").

## Phase 6 — Remastered mode
HD texture/model replacement system, lighting/shadows/AO, fog/particles/weather, water,
bloom/tone mapping, optional RT and upscalers, high refresh rate.
Plan (2026-11-30): [docs/phase6/REMASTERED_PLAN.md](docs/phase6/REMASTERED_PLAN.md). Milestones
R0 preset (**done 2026-12-01**) · R1 120+ FPS (**done 2026-12-01**) · R2 post passes (**done 2026-12-01**) (tone map, sharpen, SSAO, depth fog) · R3 FSR 1 (**done 2026-12-01**) · R4 HD texture pipeline (**done 2026-12-01**, KI-027) ·
R5 research spikes (**done 2026-12-01**, [R5_SPIKES.md](docs/phase6/R5_SPIKES.md): models go,
water no-go for now, weather go, lighting go in screen space) · R6 follow-ups.
**Expanded vision (maintainer, 2026-12-01):** Remastered aims towards a modern remake look while
the original gameplay keeps running, using a hybrid of static recompilation and selective
decompilation of the *drawing* code, with all assets generated locally from the player's discs.
Feasibility report and the expanded milestone list R6b–R6k (for review before implementation):
[docs/phase6/ASSET_PIPELINE_FEASIBILITY.md](docs/phase6/ASSET_PIPELINE_FEASIBILITY.md). R6b done 2026-12-01 ([R6B_ASSET_PIPELINE.md](docs/phase6/R6B_ASSET_PIPELINE.md)); R6c (Tenchu 2)
done 2026-12-02: volume, characters, in-game swap, frame-exact motions, stages, objects, sky,
collision, mission variants and layouts ([R6C_TENCHU2_DISCOVERY.md](docs/phase6/R6C_TENCHU2_DISCOVERY.md));
R6d (host scene layer) started 2026-12-02: first slice working, lit replacement characters in both games with moon shadows
([R6D_HOST_SCENE.md](docs/phase6/R6D_HOST_SCENE.md)), motion interpolation in Smooth motion and HD textures; torch and lantern light and shadows (2026-12-02; Tenchu 1 bonfires and lanterns, Tenchu 2 bonfires). R6e (generated materials: surface detail, roughness and metalness maps made from the games' textures, per-asset overrides) done 2026-12-02 ([R6E_MATERIALS.md](docs/phase6/R6E_MATERIALS.md)). R6f (Tenchu 1 stages: terrain, props, placements, collision to GLB, checked against the game's camera) done 2026-12-03 ([R6F_TENCHU1_STAGES.md](docs/phase6/R6F_TENCHU1_STAGES.md)). R6g started 2026-12-03 ([R6G_MODERN_CHARACTERS.md](docs/phase6/R6G_MODERN_CHARACTERS.md)): skinned modern characters (MPFB) driven by the game's animation, drawn by the host renderer. **Direction (maintainer, 2026-12-03):** Remastered must end up looking like a modern AA/AAA game, not an enhanced PS1 title; the smoothed PS1 models and other faithful improvements belong to Enhanced. Phase 7 waits for the roadmap review. Checkpoints:
tag `checkpoint-2026-12-01-phase6-r6a` (before R6b), `checkpoint-2026-12-02-phase6-r6c` (R6c done).
Acceptance: every feature opt-in and presentation-only (replays bit-identical), perf budget met,
no retail-derived assets in git, plus Phase 4 manual play done and M checks per feature.
Maintainer decisions 2026-11-30 (plan §8): finish Phase 5 carry-over first; AI texture upscaler
allowed; RT skipped if no good method; FSR 1 instead of DLSS/FSR 2+; replacement models wanted
(own or properly licensed).

## Phase 7 — Release engineering
Mod manager, packaging (no retail data), updates & rollback, comprehensive QA.

## Deviations from the bible
| Date | Bible item | Deviation | Reason |
|---|---|---|---|
| 2026-11-29 | §3 "one cohesive application" | One launcher + one native executable per game | Explicitly allowed by bible; matches upstream runtime shape; isolates crashes/saves. |
| 2026-11-29 | ARCHITECTURE (ours) "one shared framework checkout" | Framework is a nested submodule per title, same pinned commit | A junction from the title repo to a shared checkout breaks git (relative gitdir pointer), and upstream's CLI/`game.toml` assume `<title>/psxrecomp`. Shared *version*, not shared *directory*; costs ~400 MB disk. |
| 2026-11-29 | §8/§13 "only original or licensed art" | Launcher ships maintainer-supplied fan art, including franchise-character likenesses | Maintainer's explicit decision after the risk was raised. Mitigation: art isolated in `launcher/art/` behind a manifest with a procedural fallback, so it can be pulled before any public release if needed. Revisit at Phase 7 release review. |
| 2026-11-29 | §13 licensing assumption | Collection is noncommercial-only | Required by PolyForm NC on PSXRecomp + title repos. Our own code remains MIT. |
| 2026-11-29 | Framework's intended widescreen route (title mod-catalog trusted plugin) | Aspect selected through `[video] aspect_ratio` in a derived `shadow.game*.toml` (upstream `game.toml` + `patches/<game>/widescreen.toml`) | Same native-wide renderer path, no compiled plugin inside an upstream CMake target, no upstream edits. Cull sites use the framework's guarded helpers (identity at 4:3), so one build serves both aspects. See docs/phase5/WIDESCREEN_TENCHU.md. |
| 2026-11-30 | Rule "pin upstream, no upstream edits" (ours) | Three pinned-framework Smooth-motion defects are fixed in our build only (the third, KI-024, added the same day: in-between frames read a buffer the game was already redrawing): a link-time wrap (`--wrap=gr_display_mode_changed`) and a configure-time patched copy of `gpu_gl_renderer.c` in the build tree | The submodule stays at its pin and clean; the patched copy is generated from the pinned file and configuration fails if its anchor text changes, so a bump re-checks it. Both are presentation-only (replays bit-identical). Report upstream and drop them when fixed there. See docs/phase5/SMOOTH_MOTION.md. |
| 2026-11-30 | Bible §6 "60 FPS" | 60+ FPS is presentation (generated in-between frames); game logic stays 30 Hz | Changing logic rate changes gameplay timing; the frame-rate-dependent logic is unmapped. Interpolation keeps gameplay identical (replays bit-identical). |

| 2026-11-30 | Bible §5 "optional ray tracing" | Not planned unless a sound method appears | PS1 primitive stream has no scene geometry, materials or lights; maintainer: skip if no good way. |
| 2026-11-30 | Bible §5 "DLSS, FSR or other upscaling" | FSR 1 (spatial) only | Temporal upscalers need motion vectors; DLSS needs NVIDIA's proprietary SDK. Maintainer accepted. |
| 2026-12-01 | Bible §5 "enhanced character models and environmental assets" (original plan: user-supplied models) | Assets are extracted from the player's own disc and modernised locally (automated pipeline), with community packs as an option | Maintainer has no artists or asset budget; derived assets stay local, like texture packs. |
| 2026-12-02 | Feasibility plan R6c "install Ghidra" | Not installed; the decoding used our own read-only tools (`mips_scan.py --dis`, RAM dumps and write traces through the debug server, frame-exact comparisons) | Every format was resolved with them, and each result was checked against the running game, which a static decompiler alone would not give. Ghidra stays an option for larger decompilation in R6g/R6h. |
| 2026-12-01 | Rule "no upstream edits" for the renderer | Tier B of the feasibility report needs one configure-time patched hook in the GL renderer (scene surface + depth before post) | The framework has no mid-frame hook; patched copy is anchor-checked like the Smooth-motion fix (confirmed at R6d: `RTH_SL_HOST` command, and the included `gl_postfx.inc` patched the same way for the shadow atlas). |
| 2026-12-02 | Rule "pin upstream, no upstream edits" (ours) | A fifth framework defect fixed in our build only: `exit()` runs exit handlers and static destructors while the render thread still presents (KI-032) | `patches/common/clean_exit.c` wraps `exit()` at link time and stops the render thread first through the framework's own stop; no upstream source touched. Report upstream with the others. |
| 2026-12-02 | Rule "pin upstream, no upstream edits" (ours) | A fourth framework defect fixed in our build only: the post chain's screen centre (`u_proj`) ignored the GPU drawing offset, which both Tenchus use to centre the picture, so depth-rebuilt positions were half a screen off | Same anchor-checked patched copy; presentation only (replays bit-identical). Report upstream with the others. See docs/phase6/R6D_HOST_SCENE.md. |
| 2026-12-01 | Bible §5 "water" | Water reflections not planned for now (R5b no-go); HD water textures through R4 instead | Water is ordinary textured polygons; post passes cannot tell it apart without per-texture material tags, which the pinned framework lacks. Revisit if upstream adds them. |
| 2026-12-01 | Bible §5 "dynamic lighting" | Screen-space lighting only (R5d) | The games light by baked vertex colours; no light or normal data exists beyond what the depth buffer gives. |
| 2026-12-01 | Our plan R3 "AMD FidelityFX FSR 1 shaders" | Own GLSL implementation of the published EASU/RCAS algorithms, fed the source size by link-time present wraps (`fsr_grid.c`) | No download or extra licence; the framework's post chain only sees the window-sized image, so the pass needs the real grid either way. Same algorithm and presets. |

## Risks
- **Disk space**: ~23 GB free; upstream caps local generated output at 20 GiB per title. Monitor
  sizes in Phase 1; may need the user to free space.
- **Upstream maturity**: neither title has been play-tested end to end upstream. Expect runtime
  bugs; fixes go into the framework (faithful-core) or title patches, upstreamed when possible.
- **Upstream churn**: frequent framework pins; we bump deliberately only.
