# Known issues

Each entry: date verified, evidence, status. Remove an entry only with evidence that it's fixed.

| ID | Date | Area | Issue | Evidence | Status |
|---|---|---|---|---|---|
| KI-001 | 2026-11-29 | Environment | Only ~23 GB free on C:. Generated code + builds for two titles may approach this. | `Get-PSDrive C` | Open — monitor in Phase 1 |
| KI-002 | 2026-11-29 | Upstream | Neither upstream title has been play-tested end to end; T2 public package never setup-run upstream. | Upstream READMEs / catalog | Open — expected Phase 1/2 work |
| KI-003 | 2026-11-29 | Upstream | T1 repo `VERSION` (0.1.3) disagrees with its README/catalog release (v0.1.5). | `_upstream/.../VERSION` | Open — reconcile when pinning |
| KI-005 | 2026-11-29 | Toolchain gate | psxrecomp ctest @578bd3b on MSYS2 GCC 16.2: 393 tests, 370 pass, **5 fail** (`bios_emitter_fingerprint`, `aot_overlay_discovery`, `windows_rebuild_helper`, `disc_companion` [path-separator assertion `\\` vs `/`], `tas_build_cache`) and **18 Not Run** (TAS GPU/ISO tests: executable resolves to `-B`, i.e. oracle tooling not configured). All 5 are tooling/packaging tests that depend on a git work tree, generated BIOS C or Windows path handling, not recompiler codegen. Earlier run without git on PATH had 12 fails — fixed by appending git to PATH. | `local/reports/rc_ctest.log`, `toolchain.txt` | Open — triage in Phase 1 (bios fingerprint + aot overlay discovery matter for game builds) |
| KI-006 | 2026-11-29 | T1 runtime defaults | The runtime starts with `execution=ENHANCED`, 4× internal resolution, 4× supersampling and dynamic resolution 3×–5× (framework defaults), not a Classic/native baseline. | `local/reports/tenchu1/boot3/runtime_stdout.log` | Open — Classic-mode config profile in Phase 3/4 |
| KI-007 | 2026-11-29 | GPU selection | On this hybrid-GPU laptop the runtime created its OpenGL context on the Intel UHD 770, not the RTX 4050. | runtime log line "OpenGL context created (... Intel(R) UHD Graphics 770)" | Open — export `NvOptimusEnablement`/use Windows graphics preference; Phase 3/5 |
| KI-008 | 2026-11-29 | Dev build packaging | Developer builds link MinGW runtime DLLs dynamically; launching without `C:\msys64\mingw64\bin` on PATH fails with 0xC0000135 (STATUS_DLL_NOT_FOUND). | boot2 run, exit code 3221225781 | Workaround: scripts set PATH. Fix in packaging (static runtime / bundle DLLs) |
| KI-009 | 2026-11-29 | T1 tests | Upstream T1 repo ships no replay routes (only `tests/test_setup_exe_name.py`), so the "upstream replay check" can't be reproduced locally; we use our own scripted input runs. | `games/tenchu1/tests/` | Open — author deterministic replays (Phase 4) |
| KI-010 | 2026-11-29 | T1 audio | Audio output not verified (automated runs can't hear; hidden window). | — | Needs manual check (M) |
| KI-011 | 2026-11-29 | Overlay compile tier | Runtime reports "tcc tier active but no bundled toolchain ... overlay gaps -> interpreter": code in overlays not covered by static AOT runs in the dirty-RAM interpreter in dev builds. | runtime log | Open — evaluate perf/coverage; bundle toolchain or AOT in packaging |
| KI-004 | 2026-11-29 | Tooling | `verify_inputs.py` doesn't validate Mode 2 EDC/ECC per sector (hash match to known-good supersedes it for supported dumps). | Code | Accepted limitation |
