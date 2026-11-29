# SPDX-License-Identifier: MIT
# Launch the locally built Tenchu: Stealth Assassins native build (developer build).
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\play_tenchu1.ps1 [-Build RelWithDebInfo] [-InternalResolution 2x]
# -InternalResolution: 1x..32x | native | 720p | 1080p | ... ; "" = use the in-game
#   Internal Resolution mod's saved choice (framework default 4x).
#   Default 2x: on the reference laptop (i5-13500HX + RTX 4050) 3x and above run the
#   title/menus slightly slower than 60 Hz, which starves the audio (KI-012).
param([string]$Build = "RelWithDebInfo", [string]$InternalResolution = "2x")
$root = Split-Path -Parent $PSScriptRoot
$exe  = Join-Path $root "local\b\tenchu1-$Build\Tenchu_Stealth_Assassins_Recompiled.exe"
$game = Join-Path $root "games\tenchu1\game.toml"
$disc = Join-Path $root "games\tenchu1\disc\Tenchu - Stealth Assassins (USA) (Rev 1).cue"
$bios = Join-Path $root "scph1001.bin"
$saves = Join-Path $root "local\saves\tenchu1"
foreach ($p in $exe, $game, $disc, $bios) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing: $p (see BUILD.md)" } }
New-Item -ItemType Directory -Force $saves | Out-Null
$env:PATH = "C:\msys64\mingw64\bin;$env:PATH"   # MinGW runtime DLLs for developer builds
if ($InternalResolution) { $env:PSX_INTERNAL_RESOLUTION = $InternalResolution } else { Remove-Item Env:PSX_INTERNAL_RESOLUTION -ErrorAction SilentlyContinue }
& $exe --game $game --disc $disc --bios $bios --memcard-dir $saves --no-launcher
