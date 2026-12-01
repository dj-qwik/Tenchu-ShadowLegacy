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

## Phase 6 — Remastered mode
HD texture/model replacement system, lighting/shadows/AO, fog/particles/weather, water,
bloom/tone mapping, optional RT and upscalers, high refresh rate.
Plan (2026-11-30): [docs/phase6/REMASTERED_PLAN.md](docs/phase6/REMASTERED_PLAN.md). Milestones
R0 preset · R1 120+ FPS · R2 post passes (tone map, sharpen, SSAO, depth fog) · R3 FSR 1 ·
R4 HD texture pipeline · R5 research spikes (models, water, weather, lighting) · R6 follow-ups.
Acceptance: every feature opt-in and presentation-only (replays bit-identical), perf budget met,
no retail-derived assets in git, plus Phase 4 manual play done and M checks per feature.
Proposed deviations (RT, DLSS/FSR 2+, model content) await the maintainer's decision.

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

## Risks
- **Disk space**: ~23 GB free; upstream caps local generated output at 20 GiB per title. Monitor
  sizes in Phase 1; may need the user to free space.
- **Upstream maturity**: neither title has been play-tested end to end upstream. Expect runtime
  bugs; fixes go into the framework (faithful-core) or title patches, upstreamed when possible.
- **Upstream churn**: frequent framework pins; we bump deliberately only.
