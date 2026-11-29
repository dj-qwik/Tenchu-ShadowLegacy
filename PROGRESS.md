# Progress

_Last updated: 2026-11-29 (session 1). Current phase: **Phase 1 (Tenchu 1) — automated criteria met; awaiting manual play test.**_

## Phase 1 — Tenchu 1 native Windows build

| Criterion | Status | Level | Evidence |
|---|---|---|---|
| Pinned submodules (title, framework, recomp-ui, rbengine) | Done | — | `.gitmodules`, BUILD.md |
| Generate native C locally from the user's disc | Done — 27 shards / 1.01 M lines | B | `local/reports/t1/generate.log` |
| Build Windows x64 executable | Done — 403/403, 380 s | B | `local/reports/tenchu1/build-RelWithDebInfo.log` |
| Boots through BIOS, logos, FMV to title | Done | A | `local/reports/tenchu1/boot3/` |
| Reaches menus, stage select, items | Done | A | `local/reports/tenchu1/menu1/` |
| Enters Level 1 gameplay; character responds to input; stable | Done (~60 s of gameplay) | A | `local/reports/tenchu1/mission1b/` |
| Upstream replay route | Not available upstream (KI-009) | — | — |
| DuckStation reference installed (portable) and boots the disc | Done | A | TESTING.md |
| **Manual play test of mission 1 (controls, audio, stealth kills, completion)** | **Pending — user** | M | — |

User play test 1 (2026-11-29): "audio seems glitchy at the startup menu". Diagnosed as audio
underruns from the runtime running below 60 Hz on the iGPU at 4× resolution (KI-012). Fixed by
forcing the discrete GPU (KI-007) and defaulting to 2× in the play script; automated run
boot → menus → Level 1 showed 0 underruns. Awaiting the user's re-test by ear.

Not yet verified: audio by ear after the fix, saving/loading, mission completion, other missions,
cutscenes beyond the intro, Release build. Open perf item: KI-011 (overlay interpreter fallback).

## Phase 0 — COMPLETE (2026-11-29)
Disc/BIOS verification (both dumps match known-good, 0 bad sectors), upstream evaluation
(PSXRecomp chosen), licensing (noncommercial collection, our code MIT), MSYS2 toolchain proven,
repo hygiene guard, documentation set. Details: `docs/phase0/`, TESTING.md.

## Next steps
1. User: play mission 1 with `scripts\play_tenchu1.ps1`; report audio, controls, any glitches/crashes.
2. Release build (`scripts/build_game.sh tenchu1 Release`) + timing/perf notes.
3. Address KI-007 (discrete GPU) and KI-011 (overlay interpreter tier) if they affect play.
4. Start Phase 2 (Tenchu 2) in parallel: same flow with `games/tenchu2`.
