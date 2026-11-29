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

## Games (Phase 1+)
Planned: submodules → emitters → `psxrecomp_cli.py generate --config game.toml --disc <cue>` →
`cmake -S games/tenchu1 -B local/b/t1 -G Ninja -DCMAKE_BUILD_TYPE=Release` →
`cmake --build local/b/t1 --target psx-runtime`. Documented here once verified.
