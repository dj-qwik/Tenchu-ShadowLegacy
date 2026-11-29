#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run a command inside the MSYS2 MINGW64 environment with the project's PATH policy:
# /mingw64/bin first (avoid foreign libstdc++), Git for Windows appended (never ahead).
# Usage from PowerShell:
#   $env:MSYSTEM='MINGW64'; $env:CHERE_INVOKING='1'; C:\msys64\usr\bin\bash.exe -l scripts/msys.sh <cmd> [args...]
export PATH="/mingw64/bin:$PATH:/c/Program Files/Git/cmd"
export PYTHONUTF8=1
exec "$@"
