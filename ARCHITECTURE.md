# Architecture

Status: **Phase 0 decision record** (2026-11-29). Items marked *planned* do not exist yet.

## 1. Decision: build on PSXRecomp, one shared framework pin

Evidence (full detail in `docs/phase0/UPSTREAM_EVALUATION.md`):

- Per-title PSXRecomp repos exist for **both** games
  (`alexbeavs-ps1-ports/tenchu-stealth-assassins-recomp`,
  `.../tenchu-2-birth-of-the-stealth-assassins-recomp`). Both pin the **same** framework commit:
  psxrecomp `578bd3bedd48e2403a5d3de1cdc3eb260065ed7d` ("pin I 0.1.23"),
  recomp-ui `5302f1fc0823afb1a9c4554036902bb5b48fd896`.
- Their expected disc identities match the user's dumps **exactly** (size, MD5, SHA-1, boot EXE
  SHA-256) and both require the SCPH-1001 BIOS, which the user's BIOS matches (SHA-256).
- PSXRecomp is a true static MIPS→C recompiler (no CPU emulator as the primary path; a small
  dirty-RAM interpreter only for runtime-written code and an overlay pipeline). It already
  includes subsystems we need later: OpenGL renderer (+ experimental Vulkan), widescreen,
  projection scaling, frame-rate work, DuckStation-format HD texture packs, post effects,
  input routing, replay/TAS tooling, memory-card saves, mod packages.
- Upstream maturity is *early*: each title has one automated replay route that runs without a
  crash (memory comparison, not a play test). No full-game completion is claimed. Tenchu 2 has
  had no setup run or play test from its public package.

Therefore: **favor the shared PSXRecomp architecture** (bible §2). Don't duplicate working
upstream systems; contribute fixes as patches on top of pinned commits.

Rejected / reference-only:
| Candidate | Why not primary |
|---|---|
| Heromachine/Tenchu-SA-Recomp (RecompOne, C#) | No license (all rights reserved); depends on an unpublished private RecompOne fork; Tenchu 1 only; never run on Windows. Useful *facts* only (overlay chain RUN→MENU→MAIN→ENDING). |
| Fuuzetsu/tenchu-decomp | Targets the **Japanese** release (SLPS-01901), Tenchu 1 only; no license. Valuable as research reference (names, structs, VOL archive format, mission-editor notes) — facts only, no code copying. |
| RecompOne (BlackLabelHQ) | Not needed given PSXRecomp coverage of both titles; to re-evaluate only if PSXRecomp fails a title. |
| Unreal Engine | No evidence of need (bible §9). |

## 2. Component layout (planned, Phase 1–3)

```
Tenchu-ShadowLegacy/            (this repo, MIT for our files)
├─ games/tenchu1                submodule → tenchu-stealth-assassins-recomp @ 9831d33 (PolyForm NC)  [Phase 1: added]
│     ├─ psxrecomp              nested submodule @ 578bd3b (+ lib/retcomm-rbengine @ b29bdde, MIT)
│     └─ recomp-ui              nested submodule @ 5302f1f (MIT)
├─ games/tenchu2                submodule → tenchu-2-...-recomp @ dab97c4 (PolyForm NC)  [Phase 2: added]
│     ├─ psxrecomp              nested submodule @ 578bd3b (same pin as Tenchu 1, + rbengine @ b29bdde)
│     └─ recomp-ui              nested submodule @ 5302f1f
├─ patches/common               our MIT patch layer injected via CMAKE_PROJECT_INCLUDE (e.g. GPU preference)
├─ launcher/                    our Shadow Legacy launcher (MIT), C++20 — Phase 3: added
├─ third_party/imgui            submodule, Dear ImGui v1.93.0 (MIT)
├─ patches/<game>/              our game-specific compatibility & enhancement modules
├─ tools/                       MIT Python tools: verify_inputs, check_repo_clean, …
└─ local/ (ignored)             user discs/BIOS links, generated C, builds, saves, reports
```

If we must change upstream title repos, we fork them under `dj-qwik/` and repoint the
submodule, keeping the upstream commit as the fork base.

## 3. Runtime shape

- Each game is built to its **own native executable** (`psx-runtime` target, renamed per title).
  The bible allows separate internal executables. Separate processes keep save data, crash
  domains and per-game patches isolated.
- The **launcher** is the single user-facing app: disc import + verification
  (`verify_inputs` logic), local generate/build/repair, profiles, shared config, mods/texture
  packs, diagnostics. It starts the selected game's executable and passes configuration.
- **Shared services**: config schema (TOML), controller mapping (SDL), logging/crash reports,
  graphics presets → mapped onto each runtime's existing settings (`settings.toml`).
- **Graphics modes** map to PSXRecomp renderer settings:
  Classic = native res, 4:3, original timing (default, the fidelity baseline);
  Enhanced = internal-res scaling, widescreen, texture filtering, validated 60 FPS;
  Remastered = HD texture packs + advanced passes. See `RENDERER.md`.

## 3b. Launcher (Phase 3, implemented)
```
ShadowLegacy.exe (C++20, SDL2 + OpenGL 3.3 + Dear ImGui v1.93.0, MIT)
   │  UI only: pages, theme, task panel. Spawns the CLI and parses its stream.
   ▼
tools/shadow.py (Python, MIT) — the single source of truth for actions
   status · import-bios · import-disc · build [--repair] · launch [--wait]
   config get|set · profile list|add|use|remove · diagnostics
   │  streams log lines + "@@progress <stage> <pct>" + "@@result <json>"
   ▼
verify_inputs.py · psxrecomp_cli.py generate · cmake/ninja (MSYS2) · game exe
```
- State: `local/launcher/config.json` (BIOS path, registered discs + verification record, profile,
  graphics mode, internal resolution, last session per game); crash reports in
  `local/launcher/crashes/`; per-run game log `local/launcher/last_run_<game>.log`.
- Profiles: `default` → `local/saves/<game>`; others → `local/saves/profiles/<name>/<game>`.
- Graphics modes: Classic → `PSX_INTERNAL_RESOLUTION=native`; Enhanced → configured value
  (default 2x); Remastered shown as planned.
- Art: all scenery drawn procedurally; fonts loaded from the user's Windows install at runtime.
- Test hooks: `--screenshot <png> --page <p>` (render + exit), `--auto play:<game>
  --exit-after-task` (drives the real launch path).

## 4. Owned-input pipeline (per game, on the player's PC)
1. Import CUE → `verify_inputs` (serial, hashes, sectors, filesystem, boot EXE, track count).
2. Verify SCPH-1001 BIOS.
3. Generate native C locally with `psxrecomp_cli.py generate` (never distributed).
4. Compile with the bundled toolchain → game executable; apply our patches.
5. Unlock the game in the launcher. Repair = re-verify + regenerate + rebuild.

## 5. Toolchain
MSYS2 MINGW64 (GCC 16.2, CMake 4.5, Ninja 1.13, Python 3.14), matching upstream release CI.
MSVC 14.44 is available as a secondary compiler for the launcher if desired. Launcher UI
technology is chosen in Phase 3 (candidates: recomp-ui (MIT, already integrated with the
runtimes) re-skinned, or SDL3 + Dear ImGui (MIT) custom launcher).

## 6. Licensing model
Our files: MIT. PSXRecomp + per-title repos: PolyForm Noncommercial 1.0.0 → distribution of the
combined collection is noncommercial only. recomp-ui: MIT. OpenBIOS (bundled by psxrecomp): MIT,
but the Tenchu builds require the retail SCPH-1001 BIOS. See `THIRD_PARTY_NOTICES.md`.
