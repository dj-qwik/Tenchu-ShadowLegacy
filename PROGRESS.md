# Progress

_Last updated: 2026-11-29 (session 1). Phase 3 launcher: automated criteria met; user walkthrough pending. Phases 1–2 manual play tests pending._

## Phase 3 — Unification (launcher + shared configuration)

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| One launcher for both games: game selection, per-game pages | Done | A | `local/reports/launcher/shots/` |
| Disc import + verification per game (rejects the wrong disc), BIOS import | Done | A | TESTING.md |
| Local generate/build and Repair (clean regenerate + rebuild) with streamed progress | Done (build path verified; full repair not re-run) | A | TESTING.md |
| Shared configuration: graphics mode Classic/Enhanced, internal resolution | Done — Classic verified to pass native | A | TESTING.md |
| Separate profiles with separate saves; save listing and backup | Done (UI); backup not exercised | A/U | Saves page shot |
| Launch either game from the launcher; session + exit recorded | Done | A | `launcher_e2e.py` ×2 |
| Crash reporting + diagnostics page | Done | A | `tenchu2_kill.json` |
| Premium Japanese dark-fantasy look | Redesigned to the user's mockup with supplied art; **user approved 2026-11-29 ("Looks great")** | M | `local/reports/launcher/shots/final_*` |
| **User walkthrough of the launcher** | **Pending — user** | M | — |
| Deferred: shared controller config (Phase 5), mods/texture packs (Phase 6/7), updates/rollback (Phase 7) | — | — | KI-015 |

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
1. User: try the launcher (`scripts\launch.ps1`), play both games from it, and give design feedback.
2. User: finish Tenchu 1 mission 1 + a save/load; play Tenchu 2.
3. Confirm the Japanese prologue text in Tenchu 2 against DuckStation (KI-013).
4. Phase 4 (fidelity): mission-by-mission coverage, saves, Tenchu 2 editor create/save/load,
   deterministic replays; KI-011 overlay interpreter fallback investigation.
