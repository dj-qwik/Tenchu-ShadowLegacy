# HD textures (Phase 6 R4)

Remastered can show AI-upscaled versions of the games' own textures. The packs are made on the
player's PC from the player's disc and never leave it: dumps and upscales are derived from the
games' copyrighted art, so they live in `local/texture-packs/<serial>/` (ignored by git, blocked
by `tools/check_repo_clean.py`, never packaged).

## How it fits together
- **Framework**: PSXRecomp's DuckStation-compatible pack system (built-in package
  `psx.enhancement.hd-textures`, docs `psxrecomp/docs/HD_TEXTURE_PACKS.md`): dump originals while
  playing, show `replacements/` images (OpenGL) matched by DuckStation names (hash of texture +
  palette). Both titles work with it unchanged; no title code was needed.
- **Launcher / `tools/shadow.py`**: Settings → Remastered effects → **HD textures** (show the
  pack) and **Collect textures** (dump while playing). On every launch `apply_hd_textures` writes
  the feature into the build's `mods/state.toml` (the runtime's own mod selection file, keeping
  every other entry), with the pack folder as its `pack` resource. Classic never touches
  textures; replacements are Remastered only.
- **Upscaler**: `tools/texture_upscale.py` (MIT) around the local Real-ESRGAN ncnn tool
  (`local/tools/realesrgan/`, BSD-3-Clause, downloaded with the maintainer's approval on
  2026-12-01: `realesrgan-ncnn-vulkan-20220424-windows.zip`, 45,474,481 bytes, SHA-256
  `abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d`, from the official
  xinntao/Real-ESRGAN release v0.2.5.0). The game page's **Upscale N new** button runs it
  (`shadow.py textures upscale <game>`); `shadow.py textures status <game>` reports counts.

## Player workflow
1. Settings → Remastered, **Collect textures: On**. Play the levels you want improved.
2. Exit the game (the last textures are written on exit). The game page shows "N collected".
3. Click **Upscale N new** (about 0.4 s per texture on the RTX 4050).
4. Settings → **HD textures: On**, Collect textures Off, Play.

## The upscale (`tools/texture_upscale.py`)
- Model **realesrgan-x4plus** (4x). The anime model was compared and rejected: it erased fine
  texture noise entirely (a gravel tile became flat grey). Sheet: `local/reports/r4/cmp/models_sheet.png`.
- **Wrap**: each texture is tiled 3x3, upscaled, and the centre kept, so repeating wall and
  floor tiles stay seamless.
- **Bleed**: transparent pixels take their opaque neighbours' colour first (no dark halos on
  cut-outs); transparency itself is scaled separately and cut at 50% (PS1 transparency is on/off).
- **Grain restore**: Real-ESRGAN denoises, which flattened Tenchu 1's ground dirt (25% of its
  texel-scale detail kept). When an upscale keeps less than 70% (`--keep`) of the fine detail a
  bicubic upscale has, the original's grain is added back until it does (8 of 173 T1 textures,
  3 of 175 T2).
- The GPU is picked by name (the tool defaults to Vulkan device 0, the Intel iGPU here).

## Results (2026-12-01)
| | Tenchu 1 (Level 1 route) | Tenchu 2 (Training Course + Mission Editor routes) |
|---|---|---|
| Collected | 173 textures | 175 textures (story route 135, editor route 86, overlapping) |
| Upscale time | 65 s | 82 s |
| Draws using a replacement | 2,910,707 of 2,977,647 (97.8%) | story 2,511,959 of 2,586,471 (97.1%) |
| Replays with the pack on | in sync, 0 RAM pages | story and editor: cycle +0, **2 RAM pages differ** (KI-027) |
| Cost (Level 1, 2x, 60 fps both) | render thread 337 → 374 ms/s; GPU 5.2 → 7.3 W | — |

Before/after crops: `local/reports/r4/t1_sheet.png`, `t2_sheet.png`. Foliage, wood, faces and
cloth gain real detail; some flat ground textures come out smoother than the original even
with the grain restore (taste; raise `--keep` for grainier results).

## Known limits
- Host-drawn characters (Remastered → Character lighting, R6d) use the pack too, per material
  (docs/phase6/R6D_HOST_SCENE.md). Quick-start points never match replacements (the pack keys
  textures by their uploads, which a restored save state does not replay): test HD from boot.
- **KI-027 (Tenchu 2)**: with HD textures on (and with Collect on in the story route), the
  routes end with 2 RAM pages different from the recording, cycle count identical. Tenchu 2
  copies the screen back into RAM (GP0 C0h reads of rows y = 240.. at story frame 13,580, seen
  with the `c0_history` debug command); with HD textures the framework draws the game's native
  VRAM with its CPU rasteriser, so the grabbed pixels differ slightly from the GPU path the
  recording used. Most likely only that picture data differs; not proven page by page (the
  debug server's frame-exact RAM ring does not cover these regions).
- Matching needs the game's own texture uploads: after loading a runtime save state, upload-keyed
  replacements return only when the game uploads the texture again (memory-card saves and normal
  play are unaffected).
- Only textures seen while collecting are replaced; each level must be visited once with
  Collect on. Movies are never replaced.
- **Text and garbling fixes (2026-12-01/02, user reports: garbled text in both games, an opaque
  light shaft over Rikimaru on Tenchu 1's character select).** Four causes, four fixes:
  1. *Semi-transparency lost.* Dumps carry three alpha levels: 0, 255 and 143 for pixels with the
     PS1's semi-transparency bit (title letters, light shafts, menu boxes are blended). The
     upscaler snapped alpha to 0/255, so blended parts became solid. Alpha is now snapped back to
     the original's own levels.
  2. *Colour fill showing through.* Transparent areas get the neighbours' colour before upscaling
     (no dark fringes when smoothed); blended text showed that fill as patterned boxes. It is now
     kept only within one original texel of visible pixels, black beyond.
  3. *Overlapping copies.* The runtime composites every replacement of an upload that overlaps a
     draw; an upload collected with several sub-rectangles (text revealed letter by letter, faces
     sampled in parts) got several separately upscaled copies stacked. Only the largest
     rectangle of each upload (same content and palette) gets a replacement.
  4. *AI upscaling is poor on thin letters.* Text-like textures (mostly transparent with
     white / grey strokes, or a thin strip of text with a coloured caption) keep the game's own
     pixels, and so do blended grey caption overlays (mostly semi-transparent, at least 96 px
     wide and twice as wide as tall: Tenchu 1's "TENCHU" / "STEALTH ASSASSINS" / "START",
     whose upscaled letter boxes showed rough dark edges against the fire). Square world tiles,
     which Tenchu 2 often marks semi-transparent, and coloured art stay HD.
  `shadow.native_textures()` lists 3 and 4 (cached in `texture-classes.json`); the upscaler skips
  them, the launcher does not count them as new, and replacements made earlier move to
  `replacements-native/` at launch (kept, not deleted). The 2026-12-01 "dynamic" rule (every
  upload with several rectangles) was too broad (faces, cloth, the loading orbs lost their HD
  look) and is replaced; its folder is sorted back automatically. On this PC: Tenchu 1 43 of 237
  collected files native, Tenchu 2 107 of 469.
- With HD textures on, the system checks every movie frame upload against the pack; in one heavy
  Tenchu 2 intro movie that costs ~2 fps (KI-029).
