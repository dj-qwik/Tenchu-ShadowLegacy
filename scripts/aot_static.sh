#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build a title's static (AOT) overlay shard from the player's own disc, using our profile
# in patches/<id>/aot/overlays.json (upstream title repos ship none). Output lands in the
# title's ignored generated/ dir; patches/common/inject.cmake links it when present.
# Usage: scripts/aot_static.sh <game-id> [extract|static] [extra pipeline args...]
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="${1:?game id}"; MODE="${2:-static}"; shift 2 2>/dev/null || shift $#
G="$ROOT/games/$ID"; R="$ROOT/local/reports/$ID"
export PATH="/mingw64/bin:$PATH:/c/Program Files/Git/cmd"
export PYTHONUTF8=1
CUE=$(ls "$G"/disc/*.cue | head -n 1)
WORK="$ROOT/local/aot-work/$ID-$MODE"
rm -rf "$WORK"; mkdir -p "$R"
# Our widescreen cull sites (patches/<id>/widescreen.toml) must be compiled into the shard: use
# the derived config (upstream game.toml + fragments; identity at 4:3) when a fragment exists.
TOML="$G/game.toml"
if [ -f "$ROOT/patches/$ID/widescreen.toml" ]; then
  TOML=$(python3 "$ROOT/tools/shadow_config.py" "$ID" | tr -d '\r') || exit 1
  echo "config=$TOML"
fi
ARGS=(--profile "$ROOT/patches/$ID/aot/overlays.json" --game-toml "$TOML" --disc "$CUE"
      --recompiler "$G/psxrecomp/recompiler/build/psxrecomp-game.exe" --work-dir "$WORK"
      --gcc gcc --workers 8)
if [ "$MODE" = "static" ]; then
  ARGS+=(--out-dir "$G/generated")
  # Must match the generated game C's continuation-passing mode (as psxrecomp_cli generate does).
  if grep -q "g_psx_cps_mode = 1" "$G"/generated/*_dispatch.c 2>/dev/null; then ARGS+=(--cps); echo "cps=on"; fi
fi
cd "$G"
python3 psxrecomp/tools/aot_overlay_pipeline.py "$MODE" "${ARGS[@]}" "$@" > "$R/aot_$MODE.log" 2>&1
rc=$?
echo "aot_$MODE=$rc"
tail -n 25 "$R/aot_$MODE.log"
exit $rc
