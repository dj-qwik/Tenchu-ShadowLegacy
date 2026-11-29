#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Compile the overlays a title's runtime has captured (overlay_captures.json next to
# the exe) into native DLLs with gcc, into <exe dir>/cache, where the runtime loads them.
# Without this, developer builds run overlay code (Tenchu's MENU/MAIN) in the slow
# interpreter tier. Usage: scripts/compile_overlays.sh <game-id> [build-type]
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="${1:?game id}"; TYPE="${2:-RelWithDebInfo}"
G="$ROOT/games/$ID"; B="$ROOT/local/b/$ID-$TYPE"; R="$ROOT/local/reports/$ID"
export PATH="/mingw64/bin:$PATH:/c/Program Files/Git/cmd"
mkdir -p "$R"
python3 "$G/psxrecomp/tools/compile_overlays.py" \
  --captures "$B/overlay_captures.json" \
  --game-toml "$G/game.toml" \
  --recompiler "$G/psxrecomp/recompiler/build/psxrecomp-game.exe" \
  --runtime-include "$G/psxrecomp/runtime/include" \
  --project-root "$G" \
  --out-dir "$B/cache" \
  --compiler gcc --jobs 8 > "$R/compile_overlays.log" 2>&1
rc=$?
echo "compile_overlays=$rc"
tail -n 8 "$R/compile_overlays.log"
find "$B/cache" -name '*.dll' | wc -l | sed 's/^/dlls=/'
exit $rc
