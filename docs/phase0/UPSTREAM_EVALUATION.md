# Phase 0 — Upstream evaluation (2026-11-29)

All repos shallow-cloned to `_upstream/` (ignored) and read locally. HEADs at review time:

| Repo | HEAD | Date | License | Verdict |
|---|---|---|---|---|
| alexbeavs-ps1-ports/tenchu-stealth-assassins-recomp | `9831d3362a32` | 2026-11-16 | PolyForm NC 1.0.0 | **Use** (pinned submodule) |
| alexbeavs-ps1-ports/tenchu-2-birth-of-the-stealth-assassins-recomp | `dab97c447eec` | 2026-11-16 | PolyForm NC 1.0.0 | **Use** (pinned submodule) |
| Alexbeav/psxrecomp (framework, pinned by both titles) | `578bd3bedd48` | 2026-11-14 | PolyForm NC 1.0.0 (Matthew Stan) | **Use** (shared pin) |
| RetroPortingToolKit/recomp-ui (pinned by both titles) | `5302f1fc0823` | — | MIT | Use (launcher candidate) |
| alexbeavs-ps1-ports/psxrecomp-ports | `29a586612658` | — | PolyForm NC 1.0.0 | Reference: catalog + kit template |
| Heromachine/Tenchu-SA-Recomp | `818853516b37` | — | **none** (all rights reserved) | Reference only (facts) |
| Fuuzetsu/tenchu-decomp | `78c1d9725eb5` | — | **none** (all rights reserved) | Reference only (facts) |
| alexbeavs-ps1-ports.github.io/psxrecomp-ports | — | — | — | Catalog page; content mirrors psxrecomp-ports README |

Not yet examined in depth: RetComM Launcher (TechnicallyComputers), recomp-net,
retcomm-rbengine (nested psxrecomp submodules, not needed for single-player builds), RecompOne.

## Per-title PSXRecomp repos
- Scaffolded from psxrecomp `tools/new_project_layout`. Contain `game.toml` (disc identity, EXE
  header values, recompiler/runtime settings), Ghidra-derived function seeds, symbol maps
  (T1: `symbols.toml` → `psx_symbols.h`), mods dir, CI (GitHub Actions, MSYS2 MINGW64 on Windows).
- T1 `game.toml`: load 0x80011000, entry 0x8001A578, text 0x3B800, stack 0x801FFFF0, renderer
  opengl, 4:3, digital pad default, `bios_hle=false`, `openbios=false` (retail BIOS required).
- T2 `game.toml`: load 0x80012000, entry 0x8002E4BC, text 0x24800, analog pad default, same BIOS
  policy.
- Status (their README): Windows/Linux/macOS packages pass CI; one replay route runs to the end
  without a crash (memory comparison, not a play test). Not claimed: full-game completion, audio
  fidelity. T2 catalog note: no setup run or play test from the public package.
- Version skew: T1 `VERSION` 0.1.3 vs catalog/README release v0.1.5 — to reconcile in Phase 1.

## PSXRecomp framework (pin 578bd3b)
- Static MIPS→C recompiler (C++20) + runtime (C99/C++17) + recompiled BIOS backends
  (OpenBIOS and retail SCPH-1001 coexist; Tenchu titles force SCPH-1001).
- Dependencies: SDL3 3.4.10 (fetched, SHA-pinned) or SDL2 fallback; vendored fmt, toml11,
  ELFIO, rabbitizer; libchdr (vendored archive); OpenGL; optional Vulkan (needs glslc);
  Python ≥3.9 for the CLI/overlay pipeline; gcc on PATH for overlay compilation in dev
  (TinyCC bundled for players).
- Relevant existing docs for later phases: `WIDESCREEN.md`, `NATIVE-WIDE-PROJECTION.md`,
  `FRAME_RATE.md`, `HD_TEXTURE_PACKS.md`, `DUCKSTATION_TEXTURE_FORMAT.md`, `POST_EFFECTS.md`,
  `STABLE_TEXTURE_FILTERING.md`, `PROJECTION_SCALE.md`, `MOD_PACKAGES.md`, `PLAYER_REPLAYS.md`,
  `TAS_*`, `CONTROLLER_MODE.md`, `INPUT_ROUTES.md`, `ORIGINAL_DISC_POLICY.md`.
- Oracle methodology upstream uses Beetle PSX; our bible asks for DuckStation comparisons — we
  will use DuckStation as the behavioral reference and may also use upstream's Beetle tooling.
- Its in-tree `CLAUDE.md` is maintainers' guidance for the framework itself, not for us.

## psxrecomp-ports (catalog / kit template)
- "Owned-input build kit" model: ships no disc/BIOS/generated code; player PC extracts boot EXE,
  generates and compiles locally using a hash-pinned SDK (WinLibs GCC 16.1 UCRT, CMake, Ninja,
  Python 3.13 embeddable, SDL 3.4.10, prebuilt psxrecomp generators). This matches the bible's
  mandatory owned-input setup and is our model for the launcher's build pipeline.
- Kits are intentionally "bare" (no widescreen/per-game fixes yet).

## Heromachine/Tenchu-SA-Recomp (facts only)
- .NET 10 launcher for a C#-emitting RecompOne fork that is not published. T1 only, v0.1.0,
  not tested on Windows. Facts: boot chain `SLUS_007.06` → `\TENCHU\RUN.EXE` → `MENU.EXE` /
  `MAIN.EXE` / `ENDING.EXE` (PS-X EXE overlays; RUN at 0x80110000, others at 0x80011000);
  code reached via RAM jump tables; pad ISR depends on the interrupt chain.

## Fuuzetsu/tenchu-decomp (facts only)
- JP *Tenchu: Shinobi Gaisen* (SLPS-01901), not USA, no Tenchu 2. MAIN/MENU/TRIAL fully
  byte-matched. Research docs on the AFS/"IX" archive format, `TENCHU.VOL`/`DATA.VOL`, asset
  types (.TMD .TIM .VAB …), frame-count tuning constants, and TRIAL.EXE (JP mission editor).
  Useful for asset pipeline and frame-rate analysis by reference; no code copying (no license).
