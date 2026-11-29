# Testing

## Verification levels (always label results)
- **B — build success**: compiled and linked from a clean tree.
- **A — automated runtime success**: a scripted run (boot gate, replay, screenshot compare)
  passed, with logs.
- **M — manual gameplay verification**: a human played it (the user, on request).
- **U — untested**.

Never upgrade a level without evidence (command, date, log path, commit).

## Reference
DuckStation running the same verified disc images is the behavioral reference (bible §4, §12).
Upstream also uses Beetle PSX oracles; we may use those tools too.

## Planned automated tests
| Test | Phase | Method |
|---|---|---|
| Input verification | 0 | `tools/verify_inputs.py` (done) |
| Repo cleanliness | 0 | `tools/check_repo_clean.py` pre-commit (done) |
| Recompiler unit tests | 0 | psxrecomp ctest via `scripts/toolchain_check.sh` |
| Boot gate | 1/2 | launch runtime, wait for title screen, screenshot via debug server |
| Replay routes | 1/2 | upstream deterministic replays; add our own per mission |
| Screenshot compare | 4 | native-res frames vs DuckStation captures, tolerance-based |
| Save compatibility | 4 | memory card created in one, loaded in the other |
| Mission editor | 4 | T2 create/save/load/play scripted |

## Results log
| Date | Commit | Test | Level | Result | Evidence |
|---|---|---|---|---|---|
| 2026-11-29 | (first commit) | verify_inputs: T1, T2, BIOS | A | PASS ×3 — 0 bad sectors, hashes match known-good | `local/reports/input_verification.json` |
| 2026-11-29 | (first commit) | check_repo_clean negative test (synthetic `.cue` + fake PS-X EXE header force-added) | A | PASS — both blocked, exit 1 | session log |
| 2026-11-29 | psxrecomp 578bd3b | Recompiler build (MSYS2 GCC 16.2, Release) | B | PASS — 718/718 steps; `psxrecomp-game --help` exit 0 | `local/reports/rc_build.log`, `rc_help.log` |
| 2026-11-29 | psxrecomp 578bd3b | Recompiler ctest | A | PARTIAL — 370/393 pass, 5 fail, 18 not run (see KI-005); executed in this run, no cache | `local/reports/rc_ctest.log` |
