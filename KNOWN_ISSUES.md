# Known issues

Each entry: date verified, evidence, status. Remove an entry only with evidence that it's fixed.

| ID | Date | Area | Issue | Evidence | Status |
|---|---|---|---|---|---|
| KI-001 | 2026-11-29 | Environment | Only ~23 GB free on C:. Generated code + builds for two titles may approach this. | `Get-PSDrive C` | Open — monitor in Phase 1 |
| KI-002 | 2026-11-29 | Upstream | Neither upstream title has been play-tested end to end; T2 public package never setup-run upstream. | Upstream READMEs / catalog | Open — expected Phase 1/2 work |
| KI-003 | 2026-11-29 | Upstream | T1 repo `VERSION` (0.1.3) disagrees with its README/catalog release (v0.1.5). | `_upstream/.../VERSION` | Open — reconcile when pinning |
| KI-005 | 2026-11-29 | Toolchain gate | psxrecomp ctest @578bd3b on MSYS2 GCC 16.2: 393 tests, 370 pass, **5 fail** (`bios_emitter_fingerprint`, `aot_overlay_discovery`, `windows_rebuild_helper`, `disc_companion` [path-separator assertion `\\` vs `/`], `tas_build_cache`) and **18 Not Run** (TAS GPU/ISO tests: executable resolves to `-B`, i.e. oracle tooling not configured). All 5 are tooling/packaging tests that depend on a git work tree, generated BIOS C or Windows path handling, not recompiler codegen. Earlier run without git on PATH had 12 fails — fixed by appending git to PATH. | `local/reports/rc_ctest.log`, `toolchain.txt` | Open — triage in Phase 1 (bios fingerprint + aot overlay discovery matter for game builds) |
| KI-004 | 2026-11-29 | Tooling | `verify_inputs.py` doesn't validate Mode 2 EDC/ECC per sector (hash match to known-good supersedes it for supported dumps). | Code | Accepted limitation |
