/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Remastered host scene layer (Phase 6 R6d, docs/phase6/R6D_HOST_SCENE.md): the data one
 * replacement-character draw carries from model_replace.c (emulation thread) to the renderer
 * (host_scene.inc.c, pasted into the patched gpu_gl_renderer.c; render thread). Plain C, no
 * framework types, so both sides include it.
 */
#ifndef SHADOW_LEGACY_HOST_SCENE_H
#define SHADOW_LEGACY_HOST_SCENE_H
#include <stdint.h>

#define SL_HS_MAXP 32
#define SL_HS_MAXMAT 32
#define SL_HS_MAGIC 0x35484C53u            /* "SLH5" */
#define SL_HS_SHADOW_TILES 16              /* moon: 4 x 4 tiles of 512 in the atlas' upper half */
#define SL_HS_TILE_SET 8                   /* per set: real frames use tiles 0..7, Smooth motion's
                                            * in-between frames 8..15 (shadows per game frame);
                                            * torch tiles: the same numbering in the lower half */

/* One vertex of a host mesh (static, built when the pack loads). */
typedef struct {
    float pos[3];      /* in its part's space (the GTE matrix maps it to view space) */
    float nrm[3];      /* smooth normal in the part's space (0,0,0 = use the face normal) */
    float uv[2];       /* texel coordinates 0..255 in the material's texture page */
    float info[4];     /* part, material (-1 untextured), lighting index (-1 none), 0 */
    float tint[3];     /* PS1 modulation 0..255 (128 = texture as is) */
    float jnt[4];      /* R6g skinned meshes (SLM4): up to 4 joints (parts) and their weights; */
    float wgt[4];      /* all weights 0 = rigid, follows info[0] alone */
} SlHsVertex;

/* A run of a mesh's vertices that share one material (meshes are sorted by material), with
 * that material's UV bounds (inclusive texels; the HD texture lookup's footprint) and its
 * generated material map, if the pack has one (R6e, tools/assets/materials.py): RGBA8, R/G
 * slope along u/v (128 flat, +-127 = +-2), B roughness, A metalness, over map_rect. */
typedef struct {
    int32_t mat;       /* -1 untextured */
    uint32_t first, count;
    int32_t lim[4];    /* u0, v0, u1, v1 */
    const uint8_t* map;        /* NULL: none */
    uint32_t map_w, map_h;
    float map_rect[4];         /* covered page texels: x0, y0, width, height */
    float map_par[4];          /* normal strength, roughness scale, metalness scale, 0 (per material) */
    /* R6g (SLM4): the material's own images instead of the game's VRAM texture (RGBA8; NULL none) */
    const uint8_t* tex; uint32_t tex_w, tex_h;      /* base colour (alpha: cut-out) */
    const uint8_t* nrm; uint32_t nrm_w, nrm_h;      /* tangent-space normal map (OpenGL) */
    float base[4];                                  /* base colour factor */
    float pbr[4];                                   /* roughness, metalness, alpha cut-off, 0 */
} SlHsRange;

/* A host mesh: built once by model_replace.c, uploaded to GL lazily by the renderer. The
 * renderer owns the gl_* fields (render thread only). */
typedef struct {
    const SlHsVertex* v;
    uint32_t nv;       /* vertex count (triangles x 3) */
    uint32_t nrange;
    SlHsRange range[SL_HS_MAXMAT + 1];
    uint32_t gl_vao, gl_vbo, gl_ready;
    uint32_t gl_map[SL_HS_MAXMAT + 1];       /* the ranges' material maps (0 none) */
    uint32_t gl_tex[SL_HS_MAXMAT + 1], gl_nrm[SL_HS_MAXMAT + 1];   /* R6g own images (0 none) */
    uint32_t skinned;                        /* R6g: vertices in bind space with joint weights */
} SlHsMesh;

/* One character draw, recorded into the render-thread command stream. */
typedef struct {
    uint32_t magic;
    uint32_t nparts, nmat, flags;            /* flags bit 0: lut valid */
    SlHsMesh* mesh;
    float h, ofx, ofy, pad0;                 /* projection plane, screen offset incl. drawing offset (VRAM px) */
    int32_t bbox[4];                         /* screen bounds x0, y0, x1, y1 (VRAM px), for the dirty rect */
    uint32_t epoch, tile;                    /* game frame (model_replace's count) and shadow tile in it */
    float sphere[4];                         /* bounding sphere in view space: centre, radius */
    float shadow[4];                         /* on (>0), strength, bias (x radius), softness (texels) */
    float ground[4];                         /* the ground under it: down direction (view space), plane offset */
    float light[4];                          /* towards the moon, GTE view space (y down), w = strength */
    float pbr[4];                            /* roughness, specular, rim, diffuse */
    float torch[4];                          /* nearest torch / lantern (view space), w = weight (0 none) */
    float torchp[4];                         /* its range, shadow strength, light strength, 0 */
    float matcfg[4];                         /* material maps (R6e): on, normal, roughness, metalness scales */
    float part[SL_HS_MAXP][12];              /* rows of R (/4096 applied) with translation in [3], [7], [11] */
    int32_t mat[SL_HS_MAXMAT][2];            /* texture page word (tsb), palette word (cba) */
    uint32_t lut[256];                       /* the game's lighting table (0x00BBGGRR) */
} SlHsDraw;

/* Renderer side (patched gpu_gl_renderer.c): record or run one draw, in the game's order. */
void sl_host_scene_submit(const SlHsDraw* d);
/* 1 when the patched renderer with the host layer is linked in (weak elsewhere). */
int sl_host_scene_available(void);

#endif
