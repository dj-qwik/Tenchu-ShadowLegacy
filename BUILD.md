# Build

Status: Phase 0 — only the toolchain gate and project tools build so far. Game build steps are
added in Phase 1 once verified.

## Prerequisites (Windows 10/11 x64)
1. **MSYS2** (`winget install MSYS2.MSYS2`), then in a MINGW64 shell:
   ```sh
   pacman -Syu
   pacman -S --needed mingw-w64-x86_64-toolchain mingw-w64-x86_64-cmake mingw-w64-x86_64-ninja \
     mingw-w64-x86_64-ccache mingw-w64-x86_64-SDL2 mingw-w64-x86_64-pkgconf \
     mingw-w64-x86_64-vulkan-headers mingw-w64-x86_64-shaderc \
     mingw-w64-x86_64-python mingw-w64-x86_64-python-pip
   ```
   Verified versions (2026-11-29): GCC 16.2.0, CMake 4.5.1, Ninja 1.13.2, Python 3.14.10,
   glslc 2026.4.
2. **Git for Windows** (`winget install Git.Git`).
3. Put `C:\msys64\mingw64\bin` **first** on PATH in any shell that builds or runs the tools
   (another toolchain's `libstdc++-6.dll` earlier on PATH makes binaries silently fail to load).

From PowerShell, run MSYS2 commands with:
```powershell
$env:MSYSTEM='MINGW64'; $env:CHERE_INVOKING='1'; C:\msys64\usr\bin\bash.exe -l <script.sh> [args]
```
Put commands in a script file rather than an inline `-lc "..."` string: PowerShell expands `$VAR`
inside double quotes before bash sees it.

## Your inputs (never committed)
Place your dumps anywhere (the maintainer's live in the repo root, ignored by git) and verify:
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\verify_inputs.py --cue "<T1>.cue" --cue "<T2>.cue" --bios scph1001.bin --json local\reports\input_verification.json
```

## Toolchain gate
```powershell
$env:MSYSTEM='MINGW64'; $env:CHERE_INVOKING='1'; C:\msys64\usr\bin\bash.exe -l scripts/toolchain_check.sh <path-to-psxrecomp-checkout>
```
Builds the pinned PSXRecomp recompiler into `local/b/rc`, runs `psxrecomp-game --help`, then
ctest. Logs: `local/reports/rc_*.log`, summary `local/reports/toolchain.txt`.

## Repo hygiene (before every commit/push)
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\check_repo_clean.py --install   # once per clone
C:\msys64\mingw64\bin\python3.exe -I tools\check_repo_clean.py
```

## Tenchu 1 (verified 2026-11-29)
All commands from the repo root in PowerShell. `$m` runs a command in MINGW64 with the PATH policy:
```powershell
$env:MSYSTEM='MINGW64'; $env:CHERE_INVOKING='1'; $m = 'C:\msys64\usr\bin\bash.exe'
```
1. Submodules (pinned): `games/tenchu1` @9831d33 → its `psxrecomp` @578bd3b, `recomp-ui` @5302f1f,
   and the framework's `lib/retcomm-rbengine` @b29bdde (required: PSX_REWIND is ON).
   ```powershell
   git submodule update --init games/tenchu1
   git -C games/tenchu1 submodule update --init psxrecomp recomp-ui
   git -C games/tenchu1/psxrecomp submodule update --init lib/retcomm-rbengine
   ```
2. Generate native C from your disc (builds the emitters on first run; copies the disc into the
   ignored `games/tenchu1/disc/`; writes ignored `games/tenchu1/generated/`, ~33 MB, 27 shards):
   ```powershell
   cd games/tenchu1; & $m -l ../../scripts/msys.sh python3 psxrecomp/psxrecomp_cli.py generate --config game.toml --project-root . --disc "<path>\Tenchu - Stealth Assassins (USA) (v1.1).cue" --no-toolchain-download; cd ../..
   ```
3. Build (RelWithDebInfo = debug TCP server on, needed by tests; ~6.5 min on this machine):
   ```powershell
   & $m -l scripts/build_game.sh tenchu1 RelWithDebInfo
   ```
   Output: `local/b/tenchu1-RelWithDebInfo/Tenchu_Stealth_Assassins_Recompiled.exe`.
   `build_game.sh` injects our patch layer (`-DCMAKE_PROJECT_INCLUDE=patches/common/inject.cmake`),
   currently the discrete-GPU preference exports.
4. Play: `powershell -ExecutionPolicy Bypass -File scripts\play_tenchu1.ps1 [-InternalResolution 2x]`
   (developer builds need `C:\msys64\mingw64\bin` on PATH for MinGW DLLs; the script sets it and
   defaults to 2× internal resolution, see KI-012).
5. Optional: `& $m -l scripts/compile_overlays.sh tenchu1` compiles captured overlay code to native
   DLLs in `<exe>/cache` (KI-011).
5. Automated test: see TESTING.md (`tools/boot_gate.py`).

## Native game code (AOT static shard) — required for full native execution
Each title's real game lives in secondary executables on the disc. Compile them from your disc
with our profiles in `patches/<game>/aot/overlays.json`, then rebuild (the patch layer links the
shard automatically when `games/<game>/generated/overlays_static.c` exists):
```powershell
& $m -l scripts/aot_static.sh tenchu1 static     # ~5-10 min; writes games/tenchu1/generated/overlays_static*.c (~250 MB C)
$env:JOBS='4'; & $m -l scripts/build_game.sh tenchu1 RelWithDebInfo   # ~7.5 min; keep JOBS low (RAM)
```
`scripts/aot_static.sh <game> extract` runs discovery only (inventory check, no compile).
When `patches/<game>/widescreen.toml` exists, `aot_static.sh` compiles from the derived config
`games/<game>/shadow.game.toml` (written by `tools/shadow_config.py`; ignored by the
submodule through its local `info/exclude`) so the widescreen cull sites are in the native code.
They are identity at 4:3, so the same build serves 4:3 and 16:9. After editing a fragment's
`[widescreen.cull]` / `signed_x_bound` sites, re-run `aot_static.sh` and rebuild. Gate-only
changes (`gameplay_state_*`) are runtime config and need no rebuild.
Pass `-DSHADOW_LEGACY_NO_AOT=ON` (edit build_game.sh) to build without the shard for comparison.

**PGXP hook flavour (default).** `build_game.sh` and the launcher's Build configure with
`-DSHADOW_LEGACY_PGXP=ON` (our patch layer adds `PSX_PGXP=1`, `PSX_OVERLAY_FLAVOR=2`). The
generated C and the AOT shard already contain the hook sites, so nothing is regenerated. While
PGXP is not armed the build replays bit-identically to the base flavour (~5% slower in headless
fast replays). `PGXP=0 & $m -l scripts/build_game.sh <game>` builds the base flavour. Switching
flavour recompiles everything (~14-18 min). Arming is runtime config (`shadow_config.py --pgxp`).

**Other patch-layer pieces** (`patches/common/inject.cmake`, each with an opt-out cache flag):
`hud_anchor.c` (16:9 HUD corners; `SHADOW_LEGACY_NO_HUD_ANCHOR`), `display_mode_dedupe.c`
linked with `--wrap=gr_display_mode_changed` (`SHADOW_LEGACY_NO_DISPLAY_MODE_DEDUPE`), and a
build-tree patched copy of the framework's `gpu_gl_renderer.c` (`fg_buffer_patch.cmake`;
`SHADOW_LEGACY_NO_FG_PATCH`), `draw_distance.c` with its mod package
(`SHADOW_LEGACY_NO_DRAW_DISTANCE`), and `clean_exit.c` linked with `--wrap=exit` (render thread stopped
before exit, KI-032; `SHADOW_LEGACY_NO_CLEAN_EXIT`). Per-title config fragments (`patches/<game>/widescreen.toml`,
`draw_distance.toml`) are compiled into the AOT shard: after editing one, re-run
`aot_static.sh <game> static` and rebuild. The submodules are never modified. If a framework bump changes the
patched text, configuration stops with a message naming the file to re-check.

## Tenchu 2 (verified 2026-11-29)
Same flow with `games/tenchu2` (upstream @dab97c4, identical framework/ui/rbengine pins):
```powershell
git submodule update --init games/tenchu2
git -C games/tenchu2 submodule update --init psxrecomp recomp-ui
git -C games/tenchu2/psxrecomp submodule update --init lib/retcomm-rbengine
cd games/tenchu2; & $m -l ../../scripts/msys.sh python3 psxrecomp/psxrecomp_cli.py generate --config game.toml --project-root . --disc "<path>\Tenchu 2 - Birth of the Stealth Assassins (USA).cue" --no-toolchain-download; cd ../..
& $m -l scripts/build_game.sh tenchu2 RelWithDebInfo
```
Output: `local/b/tenchu2-RelWithDebInfo/tenchu_2_birth_of_the_stealth_assassins.exe`.
Play: `powershell -ExecutionPolicy Bypass -File scripts\play_tenchu2.ps1` (or `scripts\play.ps1 -Game tenchu2`).

## Launcher (verified 2026-11-29)
```powershell
git submodule update --init third_party/imgui
& $m -l scripts/build_launcher.sh            # -> local/b/launcher/ShadowLegacy.exe (~4 MB, ~1 min)
powershell -ExecutionPolicy Bypass -File scripts\launch.ps1
```
The launcher drives `tools/shadow.py`, which you can also use directly, e.g.
`C:\msys64\mingw64\bin\python3.exe -I tools\shadow.py status`.
First-run flow in the launcher: Import BIOS → Import Disc (per game, verified) → Build → Play.

The framework lives inside each title repo (`games/<id>/psxrecomp`), the layout upstream's CLI and
`game.toml` paths assume. Both titles pin the same framework commit.
