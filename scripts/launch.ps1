# SPDX-License-Identifier: MIT
# Start the TENCHU: SHADOW LEGACY launcher (developer build).
#   powershell -ExecutionPolicy Bypass -File scripts\launch.ps1
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "local\b\launcher\ShadowLegacy.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "Launcher not built: see BUILD.md (scripts/build_launcher.sh)" }
$env:PATH = "C:\msys64\mingw64\bin;$env:PATH"   # SDL2.dll + MinGW runtime for developer builds (KI-008)
Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe)
