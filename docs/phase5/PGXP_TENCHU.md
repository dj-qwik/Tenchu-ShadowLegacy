# PGXP (anti-wobble) for Tenchu 1 and 2

Status: implemented 2026-11-29, experimental, off by default (Launcher Settings → Enhanced →
"Anti-wobble (PGXP)"). Automated verification below; manual play pending.

## What PGXP is here
PlayStation geometry is projected by the GTE to whole-pixel screen positions, so 3D polygons
snap between pixels as the camera moves ("wobble"), and textures are mapped affinely, so large
floor and wall textures bend along their diagonal. The pinned framework (PSXRecomp 578bd3b)
implements the PGXP technique clean-room (framework `docs/ENHANCEMENTS.md` G1.10-G1.12): it
shadows the GTE's full-precision projections through registers and memory and hands them to the
GPU per vertex, validated against the exact packet words the game drew with. A vertex it cannot
prove draws the original way.

Three pieces:
1. **The hook build flavour.** The generated C and our AOT shard already contain `PGXP_*()` hook
   sites; they compile to nothing unless the runtime is built with `PSX_PGXP=1` (overlay flavour
   2). Upstream title CMakeLists do not pass the framework's `PGXP` option, so our patch layer
   (`patches/common/inject.cmake`) adds the same two defines when `-DSHADOW_LEGACY_PGXP=ON`.
   Nothing is regenerated: the shard is compiled inside the same target, so it gets the define.
   (The earlier plan expected an AOT shard rebuild; not needed.) `scripts/build_game.sh` and the
   launcher's Build both build this flavour by default (`PGXP=0` for the base flavour).
2. **Arming** through the derived config (`tools/shadow_config.py --pgxp` →
   `shadow.game[.16x9].pgxp.toml`): `[video] geometry_correction`, `perspective_texturing` and
   `pgxp_cpu_mode` = true. Hook-build defaults apply otherwise: no tolerance clamp
   (`pgxp_tolerance = -1`), dataflow only (`pgxp_position_fallback = false`).
3. **Not armed: precise culling.** The framework's `culling` option changes the NCLIP results the
   game computes (its control flow), so it would be a gameplay change; it stays off.

Classic mode never arms PGXP.

## Verification (2026-11-29, RTX 4050 laptop, 2x internal resolution)
Builds: `local/b/<game>-RelWithDebInfo-pgxp` (B: T1 821 s, T2 1069 s, JOBS 4/3).

**Guest state is untouched (A).** Every recorded route replays bit-identically on the PGXP build,
with PGXP off and with it armed (final settings incl. CPU mode): T1 boot→Level 1 (15,000 frames),
T2 Mission Editor (15,500) and T2 story/Training Course (17,400): in_sync, 0 differing RAM pages,
all digests match. (The `av` marker at frame 720 is present on the normal build too.)
Reports: `local/reports/replays/*_pgxpbuild_{off,on}.json`, `*_pgxp_final.json`.

**Coverage (A)**, framework counters (`geom_correction`) over a gameplay window, from
`tools/ws_ab.py --geom`:

| Window | Precise vertices | Mixed triangles | Perspective-correct textured tris |
|---|---|---|---|
| T1 Level 1, frames 11403-11671 | 100.0% (145,611) | 0.00% of 48,537 | 100.0% |
| T2 Training Course, 15003-17102, without CPU mode | 86.8% | 5.37% of 553,342 | 83.6% |
| T2 Training Course, with CPU mode (shipped) | 100.0% (1,660,026; 65 value mismatches) | 0.01% | 83.6% (the rest have no depth: 2D/HUD) |

Without CPU mode, T2 rebuilds part of its world vertices with integer CPU math, which the
dataflow tracker does not follow; those vertices drew native next to precise neighbours (the
seam class). CPU-mode propagation closes it, and it is shadow-only (replays above prove the
guest is unchanged).

**Visual (A, frame-matched pairs, 640×480 captures):** T1 rooftop tiles and stone kerbs and T2's
wooden walkways lose the diagonal affine kink and draw straight; no seams or holes seen in the
pairs. HUD and 2D are untouched. `local/reports/<game>/pgxp_{off,on,cpu}/`.

**Cost:** headless fast replay of the T1 route: normal build 130 s, PGXP build off 137 s (+5%),
armed 166 s / 151 s (final, CPU mode). T2: off 206/238 s, armed with CPU mode 225/266 s.
Real-time frame rate: see TESTING.md.

**Known, not fixed:** with culling off, ~4% of NCLIP tests disagree in sign with the precise
positions (T1 4,410 of 114,995; T2 23,747 of 617,724): a face the game culls or keeps on the
integer winding. On Ridge Racer this showed as thin gaps in far geometry; none seen in our
pairs. Tracked in KI-023 together with manual play.

## Tools
- `tools/ws_ab.py --geom --shot screenshot_hires` (4:3 captures + coverage counters per shot;
  `SHADOW_BUILD_SUFFIX=-pgxp` runs a sibling build tree).
- `tools/replay_check.py play --config-name shadow.game.pgxp.toml`.
