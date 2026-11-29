# SPDX-License-Identifier: MIT
# Convenience wrapper: see scripts\play.ps1.
param([string]$Build = "RelWithDebInfo", [string]$InternalResolution = "2x")
& (Join-Path $PSScriptRoot "play.ps1") -Game tenchu2 -Build $Build -InternalResolution $InternalResolution
