# SPDX-License-Identifier: MIT
# Launch a locally built Shadow Legacy title (developer build).
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\play.ps1 -Game tenchu1|tenchu2 [-Build RelWithDebInfo] [-InternalResolution 2x]
# -InternalResolution: 1x..32x | native | 720p | 1080p | ... ; "" = use the in-game
#   Internal Resolution mod's saved choice (framework default 4x).
#   Default 2x: on the reference laptop (i5-13500HX + RTX 4050) 3x and above run Tenchu 1's
#   title/menus slightly below 60 Hz, which starves the audio (KI-012).
param(
  [Parameter(Mandatory = $true)][ValidateSet("tenchu1", "tenchu2")][string]$Game,
  [string]$Build = "RelWithDebInfo",
  [string]$InternalResolution = "2x"
)
$titles = @{
  tenchu1 = @{ exe = "Tenchu_Stealth_Assassins_Recompiled.exe";
               cue = "Tenchu - Stealth Assassins (USA) (Rev 1).cue" }
  tenchu2 = @{ exe = "tenchu_2_birth_of_the_stealth_assassins.exe";
               cue = "Tenchu 2 - Birth of the Stealth Assassins (USA).cue" }
}
$t = $titles[$Game]
$root = Split-Path -Parent $PSScriptRoot
$exe  = Join-Path $root "local\b\$Game-$Build\$($t.exe)"
$gameToml = Join-Path $root "games\$Game\game.toml"
$disc = Join-Path $root "games\$Game\disc\$($t.cue)"
$bios = Join-Path $root "scph1001.bin"
$saves = Join-Path $root "local\saves\$Game"
foreach ($p in $exe, $gameToml, $disc, $bios) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing: $p (see BUILD.md)" } }
New-Item -ItemType Directory -Force $saves | Out-Null
$env:PATH = "C:\msys64\mingw64\bin;$env:PATH"   # MinGW runtime DLLs for developer builds
if ($InternalResolution) { $env:PSX_INTERNAL_RESOLUTION = $InternalResolution } else { Remove-Item Env:PSX_INTERNAL_RESOLUTION -ErrorAction SilentlyContinue }
& $exe --game $gameToml --disc $disc --bios $bios --memcard-dir $saves --no-launcher
