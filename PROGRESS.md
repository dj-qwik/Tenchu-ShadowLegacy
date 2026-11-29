# Progress

_Last updated: 2026-11-29 (session 1). Current phase: **Phase 0 complete → Phase 1 next.**_

## Phase 0 — Research & validation: COMPLETE

| Criterion | Result | Level | Evidence |
|---|---|---|---|
| Locate both CUE/BIN sets; every referenced track present/readable | Each CUE has 1 FILE / 1 TRACK MODE2/2352; both BINs present | A | `tools/verify_inputs.py` |
| Hashes / revision | T1 = SLUS-00706 **Rev 1** (FS date 1999-07-14; file labelled "v1.1"), T2 = SLUS-00939; size/MD5/SHA-1/CRC32 and boot-EXE SHA-256 match upstream known-good identities exactly | A | `local/reports/input_verification.json` |
| Sector format / completeness | 294,626 and 316,341 sectors; 0 bad sync, 0 bad mode, 0 bad MSF; filesystem size ≤ image size | A | same |
| Filesystem / boot | ISO9660 OK; `SYSTEM.CNF` → `SLUS_007.06` / `SLUS_009.39`; PS-X EXE headers match upstream `game.toml` | A | same |
| BIOS requirement | Both upstream titles require retail **SCPH-1001** (OpenBIOS disabled). User's `scph1001.bin` SHA-256 `71af94d1…` matches | A | same |
| Upstream projects | Evaluated all 6 sources; chose PSXRecomp shared pin `578bd3b` | — | `docs/phase0/UPSTREAM_EVALUATION.md`, `ARCHITECTURE.md` |
| Licenses | PolyForm NC (framework + titles) → noncommercial collection; our code MIT; two repos unlicensed → facts only | — | `THIRD_PARTY_NOTICES.md` |
| Dev environment | MSYS2 MINGW64 installed; pinned recompiler builds; binary loads; ctest 370/393 pass (KI-005) | B/A | `local/reports/toolchain.txt` |
| Repo hygiene | `.gitignore` verified with `git check-ignore`; content-scanning pre-commit guard negative-tested | A | `TESTING.md` |
| Implementation plan | Phases 1–7 with acceptance criteria | — | `ROADMAP.md` |

Original user files were only read, never modified.

## Next session: start Phase 1 (Tenchu 1)
1. Add submodules: `framework/psxrecomp` @578bd3b, `games/tenchu1` @9831d33 (+ junction).
2. `tools/ci/build_emitters.sh`; regenerate SCPH-1001 BIOS backend (`tools/regen_bios.sh`
   with the user's BIOS copied/linked into an ignored `bios/` path).
3. `psxrecomp_cli.py generate --config game.toml --project-root . --disc <T1 cue>`; record
   generated size (disk budget, KI-001).
4. Configure + build `psx-runtime` Release; launch; automated boot gate + screenshots.
5. Install DuckStation for reference captures.
6. Triage KI-005 tests that touch the game path.
