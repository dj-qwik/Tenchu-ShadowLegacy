# Launcher artwork

Processed images loaded by `ShadowLegacy.exe` through `manifest.json`. Every slot is optional:
missing images fall back to procedurally drawn scenery and text.

| Slot | File | Size | Source (in `incoming/`, local only) |
|---|---|---|---|
| Home background | `bg_home_1.jpg` | 1920×1080 | Moonlit Bamboo Ninja Sanctuary |
| Tenchu 1 card | `card_tenchu1.jpg` | 1280×824 | Moonlit Shinobi Overlooking the Castle (focus 0.35) |
| Tenchu 2 card | `card_tenchu2.jpg` | 1280×824 | Dawn's Crimson Castle Guardian (focus 0.6) |
| Tenchu 1 details | `bg_game_tenchu1.jpg` | 1920×1080 | Moonlit Ninja Above the Castle |
| Tenchu 2 details | `bg_game_tenchu2.jpg` | 1920×1080 | Moonlit Ninja Over the Mountain Fortress |
| Settings | `bg_settings.jpg` | 1920×1080 | Moonlit Bamboo Ninja Shrine |
| Saves | `bg_saves.jpg` | 1920×1080 | Moonlit Kunoichi Over the Mountain Fortress |
| Diagnostics | `bg_diagnostics.jpg` | 1920×1080 | Moonlit Feudal Japan Landscape |
| Credits & Legal | `bg_about.jpg` | 1920×1080 | Moonlit Ninja Duel Among Crimson Leaves |
| Title calligraphy | `logo_tenchu.png` | transparent | Dramatic Black Calligraphy with Red Enso (black strokes recoloured to bone white) |
| Studio logo | `studio_logo.png` | transparent | Monkey Business Software logo |

Artwork supplied by Monkey Business Software (2026-11-29). It is fan art and is **not** covered
by the project's MIT license. Characters and names depicted are trademarks of their owners.

Regenerate or swap art:
```powershell
C:\msys64\mingw64\bin\python3.exe -I tools\prepare_art.py --page settings=<image> --card tenchu1=<image>@0.4 ...
```
`--home` (repeat + `--rotate` for a random home background per launch), `--page <page>=<img>`
(games, game:tenchu1, game:tenchu2, settings, saves, diagnostics, about), `--card <game>=<img>[@focus]`,
`--logo`, `--logo-ink r,g,b|none`, `--studio`. Unspecified slots keep their current files.
