# R6d — Host scene layer (started 2026-12-02)

Goal (roadmap R6d): draw replacement meshes with modern shaders (PBR, normal maps, shadow
maps for the moon and torches) inside the game's frame, depth-tested against the game's own
scene, within the frame budget. Presentation only: the game's code, RAM and timing stay as
they are, so replays stay bit-identical.

## Where the host draw goes (design)
Findings from the pinned framework's GL renderer (`runtime/src/gpu_gl_renderer.c`):
- The game's 3D scene is drawn into the high-resolution VRAM surface (`s_hr_fbo`, plus the
  native-wide surface in widescreen). With PGXP depth on, opaque 3D polygons write a real GL
  depth buffer, encoded `zn = 1 - 512 / (SZ + 256)` from the GTE's view-space depth.
- The HUD is drawn *after* the characters into the same buffer, so the host draw cannot run
  at present time (it would cover the HUD). It runs **in the game's draw order**, at the point
  where the original character is drawn, which is where the tier-A swap already sits.
- Draws reach GL through the render thread as recorded commands, and Smooth motion keeps the
  draw commands of each frame to redraw in-between frames.

So R6d adds, in the configure-time patched copy of `gpu_gl_renderer.c` (same anchor-checked
mechanism as the Smooth-motion fix; configuration fails if an anchor moves):
1. A command `RTH_SL_HOST` carrying one character draw (its mesh, every part's GTE matrix,
   the projection, materials, the game's lighting table, the moon direction).
2. Its execution: flush the renderer's pending batches (painter order), then draw the mesh
   with our own program into the same targets the game's triangles use (the VRAM surface with
   the draw-area scissor, and the native-wide surface in widescreen), with the same screen
   mapping and depth encoding, depth test and depth write on.
3. Recording on the emulation thread, replay on the render thread, and a place in Smooth
   motion's kept commands (redrawn at the newer frame's pose in in-between frames).

`model_replace.c` keeps recognising characters as before; with the host layer on, the opaque
triangles of a replacement go to one `RTH_SL_HOST` draw and only semi-transparent ones still
take the PS1 path.

## Shading (v1)
Per pixel, in the GTE's view space: the game's own texture (texture page / palette from VRAM,
4/8/15-bit, texel 0 transparent) times the game's per-vertex lighting (Tenchu 2's lighting
table x the model's tint), then a moon light: Cook-Torrance GGX specular (roughness, F0 0.04),
a wrapped diffuse term and a faint rim, with the moon direction the Moonlight option already
computes (`modern_camera.c`). Normals: from the pack's `NRM3` chunk (smooth, computed in bind
pose by `gltf_to_slm.py` and rotated into each vertex's part space like its position); flat
from screen derivatives for older packs without it.

## Status (2026-12-02: first slice working)
| Step | State |
|---|---|
| Renderer hook (`RTH_SL_HOST`: record, render-thread replay, Smooth motion) | **done** |
| Host mesh program: game screen mapping and depth, 4:3 and native-wide targets | **done** |
| PBR moon lighting (GGX specular, wrapped diffuse, rim) over the game's own texture and per-vertex lighting | **done** |
| Smooth normals in packs (`NRM3` chunk, `gltf_to_slm.py`) | **done** |
| Launcher option (Remastered → Assets → Character lighting) | **done** (off by default) |
| Character motion interpolated in Smooth motion's in-between frames | **done** (2026-12-02) |
| Moon shadows of the characters (shadow-map atlas + post pass) | **done** (2026-12-02) |
| Torch / lantern shadows | later (needs the games' light positions) |
| HD texture replacements on host-drawn characters | **done** (2026-12-02) |
| Normal maps / generated materials | R6e |
| Tenchu 1 (per-part draws gathered per character) | **done** (2026-12-02) |

## Results (2026-12-02)
- Training Course (Tenchu 2, enhanced pack, 3x): Rikimaru drawn by the host layer at the same
  place and pose as the PS1 path, HUD intact, his sword (still drawn by the game) and the floor
  sorted against him through the shared depth buffer; per-pixel moonlight on shoulders, arms
  and cloth folds. The first try looked faceted: the game's lighting index was a `flat` input
  of the fragment shader (one light level per triangle); it is now looked up per vertex and
  interpolated, like the PS1's Gouraud shading. Smooth normals are now the default in packs
  (the Blender-enhanced exports carry flat ones).
- 16:9: correct in the native-wide surface. Render thread + Smooth motion: drawn in every real
  and generated frame of a burst while walking (no flicker).
- Frame rate (presented frames per second, 16:9, 3x, enhanced pack): 158 with the host layer
  vs 104 through the PS1 path (one draw call instead of thousands of PS1 triangles); with
  Smooth motion 158 vs 113, and 1,159 vs 728 generated frames in the same window.
- Replay (Tenchu 2 story route with the pack and the host layer on): in sync, 17,400 / 17,400
  frames, RAM identical. The layer is presentation only.

## Character shadows (2026-12-02)
Each host-drawn character also renders its depth, seen from the moon, into one 512-texel tile
of a 2048 x 2048 R32F atlas (16 tiles: 8 per real frame, 8 for Smooth motion's in-between frame): an orthographic view fitted to the
character's bounding sphere, along the Moonlight direction. A post pass
(`patches/common/postfx/slshadow.glsl`, chain slot after Lighting, on with Character lighting)
rebuilds each pixel's view position from the game's depth and darkens it where a character
stands between it and the moon (3x3 PCF, strength 0.5 by default; `SHADOW_HOST_SHADOWS` =
`0` or `strength,bias,softness` for tests). The patched post executor binds the atlas for
passes that declare `u_slshadow`; tiles are numbered on the emulation side, so Smooth
motion's redraws reuse them, and a pass sees no tiles when the atlas is older than one real
present (menus, cutscene cuts).

Two findings on the way:
- **Screen centre (framework, both games).** The post chain rebuilt view positions around
  the GTE screen offset alone. Both Tenchus leave it at 0,0 and centre the picture with the
  GPU drawing offset (160,120 inside the drawing buffer), so every depth-rebuilt position
  (Moonlight, AO, depth fog, shadows) was shifted by half a screen; for shadows that put the
  footprint 1.5 character radii to the side. Our patched post executor now adds the drawing
  offset when the GTE offset is 0,0, latched on every offset/area change while it lies
  strictly inside the drawing area (2D drawing between frames puts it at the buffer corner).
  Measured: Tenchu 1 and 2 both 160,120 after the fix. Presentation only.
- **Floor without depth (Tenchu 2).** The game draws the floor nearest the camera without a
  PGXP depth (z = 0 in the depth input). There the pass uses the ground plane under the
  character instead (the root part's down axis and its lowest point, sent with each draw)
  and intersects the view ray with it.

Results (Training Course, 3x): Rikimaru's shadow falls on the walkway and the wooden wall and
on his own legs, in 16:9, 4:3 and with Smooth motion; frame rate the same with shadows on and
off (157.7 presented fps, p95 frame time 9.0 ms both). Replays in sync: Tenchu 2 story route
17,400 / 17,400 frames, Tenchu 1 15,000 / 15,000, RAM identical. Shots:
`local/reports/r6d/shadow/`.

## Motion interpolation in Smooth motion (2026-12-02)
Smooth motion's in-between frames move each PS1 vertex between its two real-frame screen
positions; a host-drawn character carries part matrices instead, so it used to show the next
real frame's pose until that frame arrived. Now each in-between draw is matched to the same
character in the other real frame (same mesh, same occurrence in the game's draw order) and
its part matrices are blended at the frame's phase, in view space (camera and limb motion
together): rotation by quaternion slerp, per-axis scale and translation linearly; the
bounding sphere, ground plane and moon direction likewise. No match, a different part count
or a jump of more than two radii (new character, camera cut) draws the real pose as before.
Shadows follow the blended pose: in-between frames render their own tiles (atlas tiles
8..15; real frames 0..7, so the real frame's set stays intact for its own present), and the
post pass takes the in-between set on generated presents. `SHADOW_HOST_INTERP=0` turns the
blend off (A/B tests); `frame_gen` reports `sl_host` = [draws, skipped, posed, unmatched].

Results (Training Course, 16:9, 3x, render thread + Smooth motion, walking): 2,100 of 2,100
in-between host draws posed, 0 unmatched. In a 12-frame burst, the in-between frames now
approach the real frame they lead up to step by step (mean difference in the character's
region 13.6, 12.9, 11.6, 9.3, 6.5 towards it; without the blend 14.2, 13.6, 13.3, 12.3: the
character holds the next pose while the world moves). Frame rate unchanged (157.6 vs 157.8
presented fps, 1,156 vs 1,155 generated frames). Replays in sync. Strips:
`local/reports/r6d/interp/`.

## HD textures on host-drawn characters (2026-12-02)
With an R4 texture pack on (Remastered → HD textures), host-drawn characters now use its
images too. Each host mesh is sorted by material when the pack loads (`model_replace.c`), with
each material's UV bounds; per draw the renderer asks the framework's HD system for each
material's replacement (`gpu_hd_textures_acquire_gl_draw`, the lookup the PS1 path makes per
triangle; here once per material over its whole footprint) and draws the mesh range by range,
sampling the replacement (mip-mapped, clamped to the material's bounds) with the framework's
alpha rules, including indexed replacements resolved through the live palette. Materials
without a replacement keep the game's VRAM texture. `frame_gen` reports the textured ranges
drawn and those with an HD image (`sl_host` [4], [5]).

Results (Tenchu 2 story replay route, Training Course frames 15,000 / 16,200 / 17,000, 4:3,
2x, with the R4 pack): 29,852 of 32,565 textured character ranges drawn with an HD image
(92%); cloth folds smooth where the game texture is blocky, no misplaced or garbled regions;
the PS1 path's own HD draws match as before (91%). Smooth motion and frame rate unchanged
(157.8 / 157.9 fps). Replays: in sync without the pack; with it, the 2 RAM pages of KI-027
exactly as before. Shots: `local/reports/r6d/hd/`.

Testing note: quick-start points (save states) never match HD replacements, on either path:
the pack identifies textures by their uploads, which a restored state does not replay. HD
checks need a run from boot (the replay routes, `tools/fg_shots.py`).

## Tenchu 1 (2026-12-02)
Tenchu 1 draws a character part by part (15 parts for people, fewer for animals), one recorded
range per part with that part's GTE matrix. The game builds a whole frame before the GPU draws
it, so when the GPU reaches the first triangle of any part, every part of that character in
that game frame is already recorded: `model_replace.c` gathers them (same character, same game
frame) into one host draw with a matrix per part, and the other parts' triangles are dropped
without drawing. A part the game did not draw that frame is collapsed behind the camera (and,
in Smooth motion's blend, takes the redrawn frame's matrix). Everything else is shared with
Tenchu 2: depth, moonlight, shadows, motion interpolation and HD textures. Tenchu 1 packs
(SLM2) carry no normals and no semi-transparent triangles: smooth normals are computed when the
mesh is built (face normals summed per shared position within a part), and the whole character
is host-drawn. The game's own blob shadow under the character stays (it is world geometry).

Results (A): missions 1, 2, 4, 6 and 9 quick starts (16:9 and 4:3, 3x, enhanced pack):
characters at the game's place and pose, smoothly moonlit, 0 triangles left on the PS1 path,
no draw ever missing a part; on mission 2 Rikimaru's moon shadow lies on the ground next to the
game's blob shadow; mission 4's fight draws both fighters (9 in-between draws fell back to the
real pose as characters came and went). Frame rate (alternating runs on mission 2; this
laptop's GPU clock varies): host layer 108-158 fps vs PS1 path 78-90. Replay route
(boot to level 1) with the R4 Tenchu 1 texture pack: 2,064 host draws, 39,742 of 41,461 textured
ranges with an HD image (96%), shadow on the wall behind Rikimaru; the replay in sync 15,000 /
15,000, RAM identical. Shots: `local/reports/r6d/t1/`.

Limits (v1, KNOWN_ISSUES KI-031): real frames carry up to 8
shadow-casting characters; shadows are
cast by host-drawn characters only (not by the world or by original-path objects) and only
from the moon; windowed high-resolution mode (8K on 16K-limit GPUs) not supported; Smooth
motion's reprojection mode does not redraw host meshes; bloom does not take host meshes as
sources; semi-transparent triangles of a replacement still take the PS1 path.
