# Progress

_Last updated: 2026-11-29 (session 1). Phases 1 and 2: automated criteria met; manual play tests pending._

## Phase 2 — Tenchu 2 native Windows build

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| Pinned submodules (title @dab97c4, same framework/ui/rbengine pins as T1) | Done | — | `.gitmodules`, BUILD.md |
| Generate native C from the user's disc | Done — 19 files / 18.9 MB, 586 dispatch entries | B | `local/reports/tenchu2/generate.log` |
| Build Windows x64 executable (with patch layer) | Done — 382 steps, 385 s | B | `local/reports/tenchu2/build-RelWithDebInfo.log` |
| Boot: BIOS → Activision → intro FMV → title; RTX 4050; audio | Done — 0 audio underruns / 150 s | A | `local/reports/tenchu2/boot1/` |
| Title menu START / MISSION EDITOR / OPTIONS | Done | A | `local/reports/tenchu2/menu1/` |
| Story: prologue → mission select (Rikimaru, The Training Course) → cutscene → gameplay with movement | Done | A | `local/reports/tenchu2/story1/`, `story2/` |
| Mission Editor: Run Mission → Custom Missions (built-in Shiunsai tests) → briefing → mission plays; in-game timer matches wall clock (24 s ↔ 24 s) | Done | A | `local/reports/tenchu2/editor5/`, `editor8/` |
| Mission Editor: Edit Mission / create / save / load | Not yet tested | U | Phase 4 |
| **Manual play test** | **Pending — user** | M | — |

## Phase 1 — Tenchu 1 native Windows build

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| Pinned submodules, generate (27 shards), build (403/403) | Done | B | BUILD.md, `local/reports/t1/`, `local/reports/tenchu1/` |
| Boot → title → menus → Level 1 gameplay with movement | Done | A | `local/reports/tenchu1/{boot3,menu1,mission1b}/` |
| Menu audio glitch (KI-012) fixed: discrete GPU + 2× | Done | A + M | user: "Audio is clean" |
| DuckStation reference (portable) boots the disc | Done | A | TESTING.md |
| Mission 1 played through; save/load | **Pending — user** | M | — |

## Phase 0 — COMPLETE (2026-11-29)
Disc/BIOS verification, upstream evaluation (PSXRecomp), licensing, toolchain, repo hygiene, docs.

## Next steps
1. User: play Tenchu 2 (`scripts\play_tenchu2.ps1`) and finish Tenchu 1 mission 1 + a save/load.
2. Confirm the Japanese prologue text in Tenchu 2 against DuckStation (KI-013).
3. Phase 3: Shadow Legacy launcher (game selection, import/verify/generate/build, shared config).
4. KI-011 overlay interpreter fallback investigation (performance headroom for Phase 5).
