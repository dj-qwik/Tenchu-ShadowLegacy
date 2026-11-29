#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build the Shadow Legacy launcher into local/b/launcher.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="/mingw64/bin:$PATH:/c/Program Files/Git/cmd"
B="$ROOT/local/b/launcher"; R="$ROOT/local/reports/launcher"
mkdir -p "$B" "$R"
cmake -S "$ROOT/launcher" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$R/configure.log" 2>&1
echo "configure=$?"
cmake --build "$B" -j 12 > "$R/build.log" 2>&1
rc=$?
echo "build=$rc"
[ $rc -ne 0 ] && grep -E "error|Error" "$R/build.log" | head -n 30
ls -la "$B"/*.exe 2>/dev/null
exit $rc
