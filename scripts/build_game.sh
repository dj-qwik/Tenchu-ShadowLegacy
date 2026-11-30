#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Configure + build one title's runtime from its already-generated C.
# Usage: scripts/build_game.sh <game-id> [Release|RelWithDebInfo]
#   game-id: tenchu1 | tenchu2   (source: games/<id>, build: local/b/<id>-<type>)
# Logs: local/reports/<id>/configure-<type>.log, build-<type>.log
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="${1:?game id}"; TYPE="${2:-RelWithDebInfo}"
# Optional: BUILD_SUFFIX (separate build dir, e.g. "-noaot") and EXTRA_CMAKE (e.g. "-DSHADOW_LEGACY_NO_AOT=ON").
# PGXP: the runtime is built as the PGXP hook flavour by default (docs/phase5/PGXP_TENCHU.md):
# bit-identical to the base flavour while PGXP is off, so one build serves both settings.
# PGXP=0 builds the base flavour.
SRC="$ROOT/games/$ID"; B="$ROOT/local/b/$ID-$TYPE${BUILD_SUFFIX:-}"; R="$ROOT/local/reports/$ID"
if [ "${PGXP:-1}" = "1" ]; then EXTRA_CMAKE="${EXTRA_CMAKE:-} -DSHADOW_LEGACY_PGXP=ON"; else EXTRA_CMAKE="${EXTRA_CMAKE:-} -DSHADOW_LEGACY_PGXP=OFF"; fi
export PATH="/mingw64/bin:$PATH:/c/Program Files/Git/cmd"
mkdir -p "$B" "$R"
start=$(date +%s)
cmake -S "$SRC" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE="$TYPE" \
  -DCMAKE_PROJECT_INCLUDE="$ROOT/patches/common/inject.cmake" ${EXTRA_CMAKE:-} > "$R/configure-$TYPE${BUILD_SUFFIX:-}.log" 2>&1
echo "configure=$?"
# JOBS: parallel compiles. The AOT overlay shard has 40-65 MB translation units; keep this
# low (4) on 16 GB machines or gcc can exhaust memory.
cmake --build "$B" --target psx-runtime -j "${JOBS:-12}" > "$R/build-$TYPE${BUILD_SUFFIX:-}.log" 2>&1
rc=$?
echo "build=$rc seconds=$(( $(date +%s) - start ))"
ls -la "$B"/*.exe 2>/dev/null
exit $rc
