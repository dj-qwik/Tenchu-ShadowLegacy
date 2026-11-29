# Changelog

Format: Keep a Changelog. Versions are project checkpoints, not playable releases, until stated.

## [0.0.1] — 2026-11-29 — Phase 0 checkpoint
### Added
- Build bible stored at `docs/build-bible/`.
- `tools/verify_inputs.py`: read-only BIN/CUE + BIOS verifier (CUE/FILE presence, sector
  sync/mode/MSF, whole-track hashes, ISO9660, SYSTEM.CNF, boot EXE header/hash, track count,
  known-good identity) and `tools/known_inputs.json`.
- `tools/check_repo_clean.py`: content-scanning pre-commit guard against retail data, BIOS,
  generated code and secrets; comprehensive `.gitignore`.
- `scripts/toolchain_check.sh`: builds the pinned PSXRecomp recompiler and runs its tests.
- Full documentation set; upstream evaluation in `docs/phase0/`.
### Decided
- PSXRecomp (pin `578bd3b`) as the shared recompilation framework for both games.
- MSYS2 MINGW64 toolchain. Our code MIT; collection noncommercial due to PolyForm NC deps.
