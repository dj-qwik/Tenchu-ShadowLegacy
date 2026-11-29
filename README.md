# TENCHU: SHADOW LEGACY — The Recompiled Collection

*Unofficial, noncommercial fan project by Monkey Business Software.*

Native Windows x64 static recompilations of the first two Tenchu PlayStation games, unified under
one launcher:

| Game | Serial | Status |
|---|---|---|
| Tenchu: Stealth Assassins (1998) | SLUS-00706 | Native build boots to Level 1 gameplay in automated tests; manual play test pending |
| Tenchu 2: Birth of the Stealth Assassins (2000) | SLUS-00939 | Native build reaches story gameplay and runs Mission Editor custom missions in automated tests; manual play test pending |

**There is no release yet** — only developer builds made from your own disc. See [PROGRESS.md](PROGRESS.md) for verified status and
[ROADMAP.md](ROADMAP.md) for the plan.

## What you will need (as a player, once releases exist)
- Your own BIN/CUE dump of the game(s) you own. Either game can be imported on its own.
  Currently supported dumps are listed in [GAME_COMPATIBILITY.md](GAME_COMPATIBILITY.md).
- Your own dump of a **SCPH-1001** PlayStation BIOS (required by the upstream recompilation).
- Windows 10 or 11, x64.

This project never ships or downloads game data or BIOS files. Native game code is generated
locally on your PC from your own disc.

## The launcher (developer build)
After building (see [BUILD.md](BUILD.md)):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\launch.ps1
```
Import your BIOS and disc(s), build each game locally, then play — all from one window.

## Verify your dumps
```powershell
python tools/verify_inputs.py --cue "path\to\game.cue" --bios "path\to\scph1001.bin"
```
It checks hashes, every sector header, the filesystem, the boot executable and the BIOS, and
explains any rejection. It never modifies your files.

## Building
See [BUILD.md](BUILD.md). Architecture: [ARCHITECTURE.md](ARCHITECTURE.md).

## Legal
Original project code is MIT ([LICENSE](LICENSE)). It builds on PSXRecomp and the per-title
recompilation projects, which are PolyForm Noncommercial 1.0.0 — so the collection as a whole is
**noncommercial only**. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Tenchu and related
names are trademarks of their owners; this project is not affiliated with or endorsed by them.
