#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Phase 0 toolchain gate: build the pinned PSXRecomp recompiler with the MSYS2 MINGW64
# toolchain, prove the binary loads (--help), then run its ctest suite.
# Usage (from PowerShell):
#   $env:MSYSTEM='MINGW64'; C:\msys64\usr\bin\bash.exe -l scripts/toolchain_check.sh <psxrecomp-dir>
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PATH=/mingw64/bin:$PATH:/c/Program\ Files/Git/cmd   # git appended, never ahead of mingw64
SRC="${1:?psxrecomp checkout path}/recompiler"
B="$ROOT/local/b/rc"
R="$ROOT/local/reports"
mkdir -p "$B" "$R"
{
  echo "date: $(date -Iseconds)"
  echo "gcc: $(gcc --version | head -1)"
  echo "cmake: $(cmake --version | head -1)"
  echo "ninja: $(ninja --version)"
  echo "psxrecomp: $(git -C "$SRC/.." rev-parse HEAD 2>/dev/null)"
} > "$R/toolchain.txt"
cmake -S "$SRC" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$R/rc_configure.log" 2>&1; echo "configure=$?" | tee -a "$R/toolchain.txt"
cmake --build "$B" -j 12 > "$R/rc_build.log" 2>&1; echo "build=$?" | tee -a "$R/toolchain.txt"
"$B/psxrecomp-game.exe" --help > "$R/rc_help.log" 2>&1; echo "help=$?" | tee -a "$R/toolchain.txt"
( cd "$B" && ctest --output-on-failure -j 8 > "$R/rc_ctest.log" 2>&1; echo "ctest=$?" | tee -a "$R/toolchain.txt" )
tail -n 6 "$R/rc_ctest.log"
