# R6e — Generated materials (2026-12-02)

Goal (roadmap R6e): PBR maps made from the games' own textures (normal, roughness, metalness
by heuristics) with per-asset overrides, visible on the characters the host scene layer draws
(R6d, [R6D_HOST_SCENE.md](R6D_HOST_SCENE.md)). Presentation only, like the rest of R6d.

## How it works
1. **Generate (offline, with the pack).** `tools/assets/materials.py`, called by `packs.py build`
   for every model: for each textured material of the model's glTF (named `tex_<TSB>_<CBA>`,
   with its texture page image, as the extractors export it), one map over the material's UV
   footprint (plus 2 texels), at up to 4x the game texture's resolution (at most 1,024 per side).
   It is written beside the model as `<name>.slmat`. A model whose export has no texture image
   gets no file. Pillow only; about 19 s for the whole Enhanced pack (322 models, both games).
2. **Load (game).** `model_replace.c` reads the `.slmat` with the `.slm` and, when it builds the
   model's host mesh, decodes the map of each material range (stb_image, already linked into the
   runtime), matched by the pack's own texture page and palette words. A palette the game swaps
   at run time (enemy colour variants) keeps the map: the map follows the texel layout.
3. **Draw (renderer).** The host mesh uploads each map with the mesh (RGBA8, mip-mapped) and the
   host fragment shader samples it at the fragment's page coordinates:
   - **Surface detail:** the map holds the height's slope along u and v (a derivative map, not
     a tangent-space normal map), applied with a cotangent frame built from screen derivatives
     of the view position and the UVs. So the meshes need no stored tangents, mirrored UVs work,
     and the strength scales at run time.
   - **Roughness** replaces the global roughness of the GGX moon specular.
   - **Metalness** tints the specular with the surface colour and weakens the diffuse term.
   The torch light uses the same perturbed normal.

### Map contents (heuristics)
- **Height:** the texture's luminance, stretched to the material's own range (the games keep
  textures dark and brighten them with lighting), upscaled bicubic, softened (0.6 texel), plus a
  coarser layer (2 texels) for folds and seams. Transparent texels (index 0) are filled with the
  mean, so cut-outs do not make edges.
- **Roughness:** 0.85 (cloth) minus up to 0.3 for skin tones (hue, saturation, brightness) and
  minus up to 0.55 for metal.
- **Metalness:** only near-white, colourless texels relative to the model's brightest texels, at
  most 0.6. The first version also flagged Rikimaru's grey hair; grey hair and white cloth look
  like steel to colour rules, so this stays weak unless an override says otherwise.

### Per-asset overrides
`<pack>/materials.json` (optional, read at build time):

```json
{"format": 1,
 "*": {"normal": 1.0},
 "tenchu2": {"GAME/ACTOR/RIKIMARU.MDL": {"*": {"normal": 1.4},
                                          "tex_0015_75D8": {"roughness": 0.3, "metallic": 0.9}}},
 "tenchu1": {"HUMAN/RIKIMARU.MAD": {"tex_0017_78DA": {"normal_map": "maps/rikimaru_chest_n.png"}}}}
```

Per material (or `"*"` for all of a model's materials, or the pack-wide `"*"`), all optional:
`normal` (strength, 0 = flat), `roughness` / `metallic` (fixed 0..1 instead of the heuristics),
`skip` (no map), `normal_map` / `roughness_map` / `metallic_map` (images inside the pack covering
the material's whole 256 x 256 texture page at any resolution; normal maps tangent space,
OpenGL convention, green up; roughness and metalness from the red channel).

### File format (SLMT v1, little-endian)
`"SLMT"`, u32 1, u32 count; per map: u16 tsb, u16 cba (as in the SLM's triangles), u16 x0, y0,
w, h (covered page texels), f32 normal strength, roughness scale, metalness scale, 0; u32 PNG
length, PNG (RGBA: R / G slope along u / v, 128 flat, ±127 = ±2; B roughness; A metalness).

### Settings
Launcher: Settings → Remastered → Assets → **Character materials**: Generated (default) / Plain;
it acts with Character lighting. `SHADOW_HOST_MATERIALS` = `0` (off) or "normal,roughness,
metalness" scales (tests); `SHADOW_HOST_MATDEBUG` = 1 / 2 / 3 shows the perturbed normal /
roughness / metalness on mapped ranges. `frame_gen` `sl_host[7]` counts textured ranges drawn
with a map; counters `shadow.host.material_files`, `shadow.host.material_maps`.

## Results (A, 2026-12-02)
- **Coverage (Enhanced pack):** Tenchu 1 24 of 55 models with maps (354 maps), Tenchu 2 178
  of 267 (831 maps); 7 MB and 28 MB of `.slmat` (local, ignored). The others: 29 Tenchu 1 and
  89 Tenchu 2 models were exported without their texture images, and 2 Tenchu 1 models (crow,
  rat) have no textured materials.
- **Tenchu 2, Training Course (3x):** the normal debug view shows the folds and seams of
  Rikimaru's back and trousers, which the plain view lacks; the roughness view marks his arms,
  hands and face smoother than his clothes, lined up with the texture. Lit, his cloth loses
  the even plastic sheen it had (rougher), and the folds show at the "strong" setting
  (`SHADOW_HOST_MATERIALS=2.5,1,1`).
- **Tenchu 1, mission 2 quick start (3x):** the same on his chain-mail sleeves and cloth; skin
  and sword smoother.
- **Frame rate (Tenchu 2 Training Course, 16:9, 3x, 3 alternating runs):** 151.5 fps with maps
  vs 151.0 without (p95 9.3 vs 9.2 ms).
- **Replays** (pack + Character lighting + materials on): see TESTING.md.
- Shots: `local/reports/r6e/` (`t2_training_cmp.png`: plain / generated / strong;
  `t2_training_dbg.png`: normals without / with maps, roughness; `t1_m2_cmp.png`).

## Limits
- Heuristic maps from 4- and 8-bit textures: painted highlights become bumps, and colour cannot
  tell steel from grey hair or white cloth (overrides fix single assets).
- Models exported without texture images get no maps (see coverage); collecting their textures
  (from the game's VRAM at run time, which `tools/assets/capture_runtime.py` already captures)
  would cover them.
- Maps come from the game's textures, not from HD texture packs; with an HD pack the colour is
  HD and the surface detail is from the original texture.
- Only host-drawn characters (R6d); the world keeps its look until the world is drawn by the host
  (R6h).
- Not checked in play (M).
