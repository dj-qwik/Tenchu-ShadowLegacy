# Asset pipeline

Status: **planning only**.

## Principles
- Retail assets are read only from the player's own verified disc, at runtime or into ignored
  local caches. Nothing extracted is committed or packaged.
- Replacement assets (HD textures, models, audio) are user-installed mods/packs; we ship only
  original or properly licensed content.

## Known disc structure (from Phase 0 verification)
- Tenchu 1: `SYSTEM.CNF` → `SLUS_007.06`; further PS-X EXE overlays under `\TENCHU\`
  (`RUN.EXE`, `MENU.EXE`, `MAIN.EXE`, `ENDING.EXE` — per reference research, to be confirmed
  against our disc in Phase 1). Data in `.VOL` archives (AFS-style "IX" records per the
  JP decomp research; USA layout to be confirmed).
- Tenchu 2: `SYSTEM.CNF` → `SLUS_009.39`; structure to be catalogued in Phase 2.

## Planned
1. Read-only disc catalog tool (file list, sizes, types) for both discs → local report.
2. Texture replacement: adopt PSXRecomp's DuckStation-compatible HD texture-pack format so
   community packs/tools work.
3. Model replacement: design in Phase 6 (TMD-level hooks), after fidelity is established.
