# SPDX-License-Identifier: MIT
# Launch the locally built Tenchu: Stealth Assassins native build (developer build).
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\play_tenchu1.ps1 [-Build RelWithDebInfo]
param([string]$Build = "RelWithDebInfo")
$root = Split-Path -Parent $PSScriptRoot
$exe  = Join-Path $root "local\b\tenchu1-$Build\Tenchu_Stealth_Assassins_Recompiled.exe"
$game = Join-Path $root "games\tenchu1\game.toml"
$disc = Join-Path $root "games\tenchu1\disc\Tenchu - Stealth Assassins (USA) (Rev 1).cue"
$bios = Join-Path $root "scph1001.bin"
$saves = Join-Path $root "local\saves\tenchu1"
foreach ($p in $exe, $game, $disc, $bios) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing: $p (see BUILD.md)" } }
New-Item -ItemType Directory -Force $saves | Out-Null
$env:PATH = "C:\msys64\mingw64\bin;$env:PATH"   # MinGW runtime DLLs for developer builds
& $exe --game $game --disc $disc --bios $bios --memcard-dir $saves --no-launcher
