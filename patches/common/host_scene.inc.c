/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy host scene layer (Phase 6 R6d, docs/phase6/R6D_HOST_SCENE.md). This file is
 * pasted, together with host_scene.h, into the build tree's patched copy of the framework's
 * gpu_gl_renderer.c (patches/common/fg_buffer_patch.cmake), so it uses that file's statics:
 * the VRAM surface and its depth buffer, the draw-area bracket, the native-wide target, the
 * batch flushes and the render-thread command stream. The upstream file is never modified.
 *
 * One RTH_SL_HOST command = one replacement character, drawn in the game's order (where its
 * original was) with our program: the game's VRAM texture and per-vertex lighting, plus a
 * per-pixel moon light (GGX specular, wrapped diffuse, rim), depth-tested against and written
 * into the game's PGXP depth with the game's own depth encoding.
 */

static GLuint s_slh_prog = 0, s_slh_lut = 0;
static GLint s_slh_uPart = -1, s_slh_uProj = -1, s_slh_uShift = -1, s_slh_uXoff = -1, s_slh_uXhalf = -1;
static GLint s_slh_uVram = -1, s_slh_uPal = -1, s_slh_uLut = -1, s_slh_uLight = -1, s_slh_uPbr = -1;
static GLint s_slh_uTorch = -1, s_slh_uTorchp = -1;
static GLint s_slh_uMat[SL_HS_MAXMAT], s_slh_uUseLut = -1;
static int s_slh_failed = 0;
static uint64_t s_slh_draws = 0, s_slh_skipped = 0;
static uint64_t s_slh_hd_ranges = 0, s_slh_hd_applied = 0;   /* textured ranges drawn / with an HD image */
static GLint s_slh_uHd = -1, s_slh_uHdSrc = -1, s_slh_uHdLim = -1, s_slh_uHdMode = -1;
static GLint s_slh_uMmap = -1, s_slh_uMrect = -1, s_slh_uMpar = -1;   /* R6e material maps */
static GLint s_slh_uTex = -1, s_slh_uNmap = -1, s_slh_uTexmode = -1, s_slh_uNrmon = -1, s_slh_uBase = -1, s_slh_uTpbr = -1;   /* R6g */
static uint64_t s_slh_mat_ranges = 0;                                  /* textured ranges drawn with one */
/* Per range of the current draw: its HD texture (0 none), source rectangle and alpha mode. */
static GLuint s_slh_hd_tex[SL_HS_MAXMAT + 1];
static float s_slh_hd_src[SL_HS_MAXMAT + 1][4];
static int s_slh_hd_mode[SL_HS_MAXMAT + 1];
static GLint s_slh_uAtlas = -1, s_slh_uSh = -1, s_slh_uSc = -1, s_slh_uSxl = -1, s_slh_uSyl = -1, s_slh_uSzl = -1, s_slh_uStile = -1;

/* ---- Character shadows (R6d): one light-space depth tile per character per game frame in a
 * 2048 atlas (4 x 4 tiles of 512), an orthographic view from the moon fitted to the character's
 * bounding sphere. The character samples its own tile (self-shadowing); the post pass
 * slshadow.glsl casts every tile onto the game's world through its depth (sl_shadow_post_bind).
 * Tiles are numbered on the emulation side per game frame (model_replace.c). Two sets: real
 * frames render into tiles 0..7; Smooth motion's in-between frames, whose characters are posed
 * between two real frames (sl_hs_exec_fg), render into tiles 8..15, so the real frame's set
 * stays intact for its own present. */
#define SLSH_ATLAS 2048
#define SLSH_ATLAS_H 4096       /* upper half: moon tiles (atlas tiles 0..15); lower half: torch tiles (16..31) */
#define SLSH_TILE 512
static GLuint s_slsh_tex = 0, s_slsh_fbo = 0, s_slsh_rb = 0, s_slsh_prog = 0;
static GLint s_slsh_uPart = -1, s_slsh_uC = -1, s_slsh_uXl = -1, s_slsh_uYl = -1, s_slsh_uZl = -1, s_slsh_uPp = -1;
static int s_slsh_failed = 0, s_slsh_n[2] = {0, 0};   /* tiles used: real set, in-between set */
static uint32_t s_slsh_epoch = 0xFFFFFFFFu;
static uint64_t s_slsh_mark = 0, s_slsh_tiles = 0, s_slsh_ttiles = 0;
/* per set and tile: centre + radius, x, y, z light axes (x.w = atlas tile), ground plane */
static float s_slsh_par[2][SL_HS_TILE_SET][20];
static uint64_t s_hs_fg_gen = 0, s_slsh_fg_cleared = 0;   /* in-between frames begun / set 1 cleared for */
static uint64_t s_hs_fg_interp = 0, s_hs_fg_miss = 0;     /* in-between host draws posed / not matched */
static float s_slsh_cfg[4] = {0.0f, 0.5f, 0.03f, 1.0f};   /* on, strength, bias, softness (last draw) */
/* Torch / lantern tiles (R6d): one per character that has a light within range, a perspective
 * view from the light fitted to the character (atlas tiles 16 + set * 8 + tile). Per set and
 * tile: light position + tan(half angle), x axis + atlas tile, y axis + range, z axis +
 * character radius, ground plane; count per set (tile + 1 of the highest used, 0 = none). */
static float s_slsh_tpar[2][SL_HS_TILE_SET][20];
static int s_slsh_tn[2] = {0, 0};
static uint32_t s_slsh_tmask[2] = {0, 0};
static float s_slsh_tcfg[4] = {0.0f, 0.5f, 0.0f, 0.0f};  /* -, shadow strength (last draw) */

static const char* SLSH_VS =
    "#version 330\n"
    "layout(location=0) in vec3 a_pos;\n"
    "layout(location=3) in vec4 a_info;\n"
    "layout(location=5) in vec4 a_jnt;\n"
    "layout(location=6) in vec4 a_wgt;\n"
    "uniform vec4 u_part[96];\n"
    "uniform vec4 u_c, u_xl, u_yl, u_zl;   /* sphere (view space), light axes */\n"
    "uniform vec4 u_pp;   /* perspective (torch tiles): on, tan(half angle), near, far; u_c = light */\n"
    "out float v_d;\n"
    "void main(){\n"
    "  vec3 vp = vec3(0.0);\n"
    "  if (dot(a_wgt, vec4(1.0)) > 0.0) {                 /* R6g: skinned, up to 4 joints */\n"
    "    for (int i = 0; i < 4; i++) {\n"
    "      if (a_wgt[i] <= 0.0) continue;\n"
    "      int p = int(a_jnt[i] + 0.5) * 3;\n"
    "      vec4 r0 = u_part[p], r1 = u_part[p + 1], r2 = u_part[p + 2];\n"
    "      vp += a_wgt[i] * vec3(dot(r0.xyz, a_pos) + r0.w, dot(r1.xyz, a_pos) + r1.w, dot(r2.xyz, a_pos) + r2.w);\n"
    "    }\n"
    "  } else {\n"
    "    int p = int(a_info.x + 0.5) * 3;\n"
    "    vec4 r0 = u_part[p], r1 = u_part[p + 1], r2 = u_part[p + 2];\n"
    "    vp = vec3(dot(r0.xyz, a_pos) + r0.w, dot(r1.xyz, a_pos) + r1.w, dot(r2.xyz, a_pos) + r2.w);\n"
    "  }\n"
    "  vec3 q = vp - u_c.xyz;\n"
    "  v_d = dot(q, u_zl.xyz);\n"
    "  if (u_pp.x > 0.5) {\n"
    "    float zn = clamp((v_d - u_pp.z) / (u_pp.w - u_pp.z), 0.0, 1.0) * 2.0 - 1.0;\n"
    "    gl_Position = vec4(dot(q, u_xl.xyz) / u_pp.y, dot(q, u_yl.xyz) / u_pp.y, zn * v_d, v_d);\n"
    "  } else\n"
    "    gl_Position = vec4(dot(q, u_xl.xyz) / u_c.w, dot(q, u_yl.xyz) / u_c.w, clamp(v_d / (4.0 * u_c.w), -1.0, 1.0), 1.0);\n"
    "}\n";
static const char* SLSH_FS =
    "#version 330\n"
    "in float v_d; out vec4 o;\n"
    "void main(){ o = vec4(v_d); }\n";

static int sl_slsh_init(void) {
    if (s_slsh_prog) return 1;
    if (s_slsh_failed) return 0;
    s_slsh_failed = 1;
    s_slsh_prog = build_program(SLSH_VS, SLSH_FS);
    if (!s_slsh_prog) return 0;
    s_slsh_uPart = p_glGetUniformLocation(s_slsh_prog, "u_part");
    s_slsh_uC = p_glGetUniformLocation(s_slsh_prog, "u_c");
    s_slsh_uXl = p_glGetUniformLocation(s_slsh_prog, "u_xl");
    s_slsh_uYl = p_glGetUniformLocation(s_slsh_prog, "u_yl");
    s_slsh_uZl = p_glGetUniformLocation(s_slsh_prog, "u_zl");
    s_slsh_uPp = p_glGetUniformLocation(s_slsh_prog, "u_pp");
    s_slsh_tex = make_tex(0x822E /* GL_R32F */, SLSH_ATLAS, SLSH_ATLAS_H, 0x1903 /* GL_RED */, GL_FLOAT);
    p_glGenRenderbuffers(1, &s_slsh_rb);
    p_glBindRenderbuffer(PSXGL_RENDERBUFFER, s_slsh_rb);
    p_glRenderbufferStorage(PSXGL_RENDERBUFFER, PSXGL_DEPTH24_STENCIL8, SLSH_ATLAS, SLSH_ATLAS_H);
    p_glBindRenderbuffer(PSXGL_RENDERBUFFER, 0);
    if (!make_fbo(&s_slsh_fbo, s_slsh_tex, s_slsh_rb)) return 0;
    s_slsh_failed = 0;
    return 1;
}

/* Axes across a light direction: z along dir (from the light towards the scene), x and y
 * across it (view space). */
static void sl_slsh_basis(const float* dir, float* x, float* y, float* z) {
    float m = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    z[0] = 0.0f; z[1] = -1.0f; z[2] = 0.0f;
    if (m >= 1e-6f) { z[0] = dir[0] / m; z[1] = dir[1] / m; z[2] = dir[2] / m; }
    float up[3] = { 0.0f, 1.0f, 0.0f };
    if (fabsf(z[1]) > 0.99f) { up[0] = 1.0f; up[1] = 0.0f; }
    x[0] = up[1] * z[2] - up[2] * z[1]; x[1] = up[2] * z[0] - up[0] * z[2]; x[2] = up[0] * z[1] - up[1] * z[0];
    const float xm = sqrtf(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]);
    for (int i = 0; i < 3; i++) x[i] /= xm;
    y[0] = z[1] * x[2] - z[2] * x[1]; y[1] = z[2] * x[0] - z[0] * x[2]; y[2] = z[0] * x[1] - z[1] * x[0];
}

/* Light axes for a draw: z from the moon towards the scene, x and y across it (view space). */
static void sl_slsh_axes(const SlHsDraw* d, float* out16, uint32_t atlas_tile) {
    float L[3] = { d->light[0], d->light[1], d->light[2] };
    float m = sqrtf(L[0] * L[0] + L[1] * L[1] + L[2] * L[2]);
    if (m < 1e-6f) { L[0] = 0.0f; L[1] = 1.0f; L[2] = 0.0f; m = 1.0f; }
    const float z[3] = { -L[0] / m, -L[1] / m, -L[2] / m };
    float up[3] = { 0.0f, 1.0f, 0.0f };
    if (fabsf(z[1]) > 0.99f) { up[0] = 1.0f; up[1] = 0.0f; }
    float x[3] = { up[1] * z[2] - up[2] * z[1], up[2] * z[0] - up[0] * z[2], up[0] * z[1] - up[1] * z[0] };
    const float xm = sqrtf(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]);
    for (int i = 0; i < 3; i++) x[i] /= xm;
    const float y[3] = { z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0] };
    const float v[20] = { d->sphere[0], d->sphere[1], d->sphere[2], d->sphere[3],
                          x[0], x[1], x[2], (float)atlas_tile, y[0], y[1], y[2], 0.0f, z[0], z[1], z[2], 0.0f,
                          d->ground[0], d->ground[1], d->ground[2], d->ground[3] };
    memcpy(out16, v, sizeof v);
}

/* Render a draw's shadow tile: real frames into set 0, Smooth motion's in-between frames into
 * set 1 (cleared once per in-between frame). */
static void sl_slsh_render(const SlHsDraw* d) {
    const int set = s_fg_drawing ? 1 : 0;
    const uint32_t t = d->tile, at = (uint32_t)set * SL_HS_TILE_SET + t;
    float* P = s_slsh_par[set][t];
    sl_slsh_axes(d, P, at);
    memcpy(s_slsh_cfg, d->shadow, sizeof s_slsh_cfg);
    GLfloat cc[4];
    glGetFloatv(GL_COLOR_CLEAR_VALUE, cc);
    p_glBindFramebuffer(PSXGL_FRAMEBUFFER, s_slsh_fbo);
    glDisable(GL_SCISSOR_TEST);
    glDisable(GL_BLEND);
    glDisable(GL_STENCIL_TEST);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDepthMask(GL_TRUE);
    /* A new game frame (set 0) or a new in-between frame (set 1): empty that set's half. */
    const int fresh = set ? s_slsh_fg_cleared != s_hs_fg_gen : d->epoch != s_slsh_epoch;
    if (fresh) {
        if (set) s_slsh_fg_cleared = s_hs_fg_gen;
        else { s_slsh_epoch = d->epoch; s_slsh_mark = s_slsh_presents; }
        s_slsh_n[set] = 0;
        s_slsh_tn[set] = 0;
        s_slsh_tmask[set] = 0;
        glViewport(0, 0, SLSH_ATLAS, SLSH_ATLAS_H);
        glEnable(GL_SCISSOR_TEST);
        glClearColor(1.0e9f, 1.0e9f, 1.0e9f, 1.0e9f);
        glClearDepth(1.0);
        for (int half = 0; half < 2; half++) {          /* this set's moon rows and torch rows */
            glScissor(0, half * (SLSH_ATLAS_H / 2) + set * (SLSH_ATLAS / 2), SLSH_ATLAS, SLSH_ATLAS / 2);
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        }
        glDisable(GL_SCISSOR_TEST);
    }
    glViewport((GLint)(at % 4u) * SLSH_TILE, (GLint)(at / 4u) * SLSH_TILE, SLSH_TILE, SLSH_TILE);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    p_glUseProgram(s_slsh_prog);
    p_glUniform4fv(s_slsh_uPart, (GLsizei)(3 * (d->nparts < SL_HS_MAXP ? d->nparts : SL_HS_MAXP)), &d->part[0][0]);
    p_glUniform4fv(s_slsh_uC, 1, &P[0]);
    p_glUniform4fv(s_slsh_uXl, 1, &P[4]);
    p_glUniform4fv(s_slsh_uYl, 1, &P[8]);
    p_glUniform4fv(s_slsh_uZl, 1, &P[12]);
    p_glUniform4f(s_slsh_uPp, 0.0f, 1.0f, 0.0f, 1.0f);
    p_glBindVertexArray(d->mesh->gl_vao);
    glDrawArrays(GL_TRIANGLES, 0, (GLsizei)d->mesh->nv);
    /* Torch / lantern tile: a perspective view from the light, fitted to the character. */
    if (d->torch[3] > 0.0f && d->torchp[0] > 0.0f) {
        const float* c = d->sphere;
        const float dir[3] = { c[0] - d->torch[0], c[1] - d->torch[1], c[2] - d->torch[2] };
        const float dist = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        if (dist > c[3] * 0.6f) {
            const uint32_t tat = 2u * SL_HS_TILE_SET + at;
            float* T = s_slsh_tpar[set][t];
            float x[3], y[3], z[3];
            sl_slsh_basis(dir, x, y, z);
            const float sn = c[3] * 1.1f / dist, th = sn < 0.95f ? sn / sqrtf(1.0f - sn * sn) : 3.0f;
            const float nearp = dist - 1.5f * c[3] > 1.0f ? dist - 1.5f * c[3] : 1.0f, farp = dist + 1.5f * c[3];
            const float v[20] = { d->torch[0], d->torch[1], d->torch[2], th,
                                  x[0], x[1], x[2], (float)tat, y[0], y[1], y[2], d->torchp[0],
                                  z[0], z[1], z[2], c[3], d->ground[0], d->ground[1], d->ground[2], d->ground[3] };
            memcpy(T, v, sizeof v);
            glViewport((GLint)(tat % 4u) * SLSH_TILE, (GLint)(tat / 4u) * SLSH_TILE, SLSH_TILE, SLSH_TILE);
            p_glUniform4fv(s_slsh_uC, 1, &T[0]);
            p_glUniform4fv(s_slsh_uXl, 1, &T[4]);
            p_glUniform4fv(s_slsh_uYl, 1, &T[8]);
            p_glUniform4fv(s_slsh_uZl, 1, &T[12]);
            p_glUniform4f(s_slsh_uPp, 1.0f, th, nearp, farp);
            glDrawArrays(GL_TRIANGLES, 0, (GLsizei)d->mesh->nv);
            p_glUniform4f(s_slsh_uPp, 0.0f, 1.0f, 0.0f, 1.0f);
            s_slsh_tmask[set] |= 1u << t;
            if ((int)t + 1 > s_slsh_tn[set]) s_slsh_tn[set] = (int)t + 1;
            s_slsh_tcfg[1] = d->torchp[1];
            s_slsh_ttiles++;
        }
    }
    p_glBindVertexArray(0);
    glDisable(GL_DEPTH_TEST);
    glClearColor(cc[0], cc[1], cc[2], cc[3]);
    p_glBindFramebuffer(PSXGL_FRAMEBUFFER, 0);
    if ((int)t + 1 > s_slsh_n[set]) s_slsh_n[set] = (int)t + 1;
    s_slsh_tiles++;
}

/* Post passes that declare `uniform sampler2D u_slshadow` get the atlas (unit 7) and its tiles:
 * u_slsh_n (tiles, strength, bias, softness; tiles 0 when the atlas is stale) and
 * u_slsh[5 * tile] (centre + radius, light x, y, z axes with the atlas tile in x.w, ground
 * plane; view space with y down). A generated present takes the in-between set when the frame
 * drew one, else the real set. Called by the patched post executor for every pass it runs. */
static void sl_shadow_post_bind(GLuint prog) {
    const GLint ls = p_glGetUniformLocation(prog, "u_slshadow");
    if (ls < 0) return;
    const int set = !s_slsh_present_real && s_slsh_n[1] > 0 && s_slsh_fg_cleared == s_hs_fg_gen;
    const int n = s_slsh_n[set];
    const int valid = s_slsh_tex && n > 0 && (set || s_slsh_presents - s_slsh_mark <= 1);
    p_glActiveTexture(PSXGL_TEXTURE0 + 7);
    glBindTexture(GL_TEXTURE_2D, s_slsh_tex);
    p_glUniform1i(ls, 7);
    p_glActiveTexture(PSXGL_TEXTURE0);
    const GLint ln = p_glGetUniformLocation(prog, "u_slsh_n");
    if (ln >= 0) p_glUniform4f(ln, valid ? (float)n : 0.0f, s_slsh_cfg[1], s_slsh_cfg[2], s_slsh_cfg[3]);
    const GLint lt = p_glGetUniformLocation(prog, "u_slsh");
    if (lt >= 0 && valid) p_glUniform4fv(lt, 5 * n, &s_slsh_par[set][0][0]);
    /* Torch tiles (u_sltl_n: tiles, shadow strength; u_sltl[5 * tile]; a tile not drawn this
     * frame has range 0). */
    const int tn = valid ? s_slsh_tn[set] : 0;
    const GLint ltn = p_glGetUniformLocation(prog, "u_sltl_n");
    if (ltn >= 0) p_glUniform4f(ltn, (float)tn, s_slsh_tcfg[1], 0.0f, 0.0f);
    const GLint ltt = p_glGetUniformLocation(prog, "u_sltl");
    if (ltt >= 0 && tn > 0) {
        for (int k = 0; k < tn; k++)
            if (!(s_slsh_tmask[set] >> k & 1u)) s_slsh_tpar[set][k][11] = 0.0f;
        p_glUniform4fv(ltt, 5 * tn, &s_slsh_tpar[set][0][0]);
    }
}

static const char* SLH_VS =
    "#version 330\n"
    "layout(location=0) in vec3 a_pos;\n"
    "layout(location=1) in vec3 a_nrm;\n"
    "layout(location=2) in vec2 a_uv;\n"
    "layout(location=3) in vec4 a_info;\n"
    "layout(location=4) in vec3 a_tint;\n"
    "layout(location=5) in vec4 a_jnt;\n"
    "layout(location=6) in vec4 a_wgt;\n"
    "uniform vec4 u_part[" "96" "];   /* 32 parts x 3 rows: R row (xyz) and translation (w) */\n"
    "uniform vec3 u_proj;            /* h, ofx, ofy */\n"
    "uniform float u_shift, u_xoff, u_xhalf;\n"
    "uniform sampler2D u_lut;        /* the game's lighting table (Gouraud, per vertex) */\n"
    "uniform int u_uselut;\n"
    "out vec3 v_vpos; out vec3 v_nrm; out vec2 v_uv; out vec3 v_col;\n"
    "flat out int v_mat;\n"
    "out float gl_ClipDistance[1];\n"
    "void main(){\n"
    "  vec3 vp = vec3(0.0), nr = vec3(0.0);\n"
    "  if (dot(a_wgt, vec4(1.0)) > 0.0) {                 /* R6g: skinned (linear blend, up to 4 joints) */\n"
    "    for (int i = 0; i < 4; i++) {\n"
    "      if (a_wgt[i] <= 0.0) continue;\n"
    "      int p = int(a_jnt[i] + 0.5) * 3;\n"
    "      vec4 r0 = u_part[p], r1 = u_part[p + 1], r2 = u_part[p + 2];\n"
    "      vp += a_wgt[i] * vec3(dot(r0.xyz, a_pos) + r0.w, dot(r1.xyz, a_pos) + r1.w, dot(r2.xyz, a_pos) + r2.w);\n"
    "      nr += a_wgt[i] * vec3(dot(r0.xyz, a_nrm), dot(r1.xyz, a_nrm), dot(r2.xyz, a_nrm));\n"
    "    }\n"
    "  } else {\n"
    "    int p = int(a_info.x + 0.5) * 3;\n"
    "    vec4 r0 = u_part[p], r1 = u_part[p + 1], r2 = u_part[p + 2];\n"
    "    vp = vec3(dot(r0.xyz, a_pos) + r0.w, dot(r1.xyz, a_pos) + r1.w, dot(r2.xyz, a_pos) + r2.w);\n"
    "    nr = vec3(dot(r0.xyz, a_nrm), dot(r1.xyz, a_nrm), dot(r2.xyz, a_nrm));\n"
    "  }\n"
    "  v_vpos = vp;\n"
    "  v_nrm = nr;\n"
    "  v_uv = a_uv;\n"
    "  v_mat = int(floor(a_info.y + 0.5));\n"
    "  int shade = int(floor(a_info.z + 0.5));\n"
    "  v_col = a_tint / 128.0;                                /* PS1 modulation: 128 = 1.0 */\n"
    "  if (u_uselut != 0 && shade >= 0) v_col *= texelFetch(u_lut, ivec2(shade, 0), 0).rgb * 255.0 / 128.0;\n"
    "  float z = max(vp.z, 1.0);\n"
    "  gl_ClipDistance[0] = vp.z - 32.0;\n"
    "  float sx = u_proj.y + u_proj.x * vp.x / z, sy = u_proj.z + u_proj.x * vp.y / z;\n"
    "  float ps = u_shift + 0.015625;\n"
    "  float zn = 1.0 - 512.0 / (min(z, 65535.0) + 256.0);   /* the renderer's PGXP depth */\n"
    "  gl_Position = vec4(((sx + ps + u_xoff) / u_xhalf - 1.0) * z, ((sy + ps) / 256.0 - 1.0) * z, zn * z, z);\n"
    "}\n";

static const char* SLH_FS =
    "#version 330\n"
    "in vec3 v_vpos; in vec3 v_nrm; in vec2 v_uv; in vec3 v_col;\n"
    "flat in int v_mat;\n"
    "uniform usampler2D u_vram, u_pal;\n"
    "uniform ivec4 u_mat[32];        /* page x, page y, depth (0 4-bit, 1 8-bit, 2 15-bit), clut x | clut y << 16 */\n"
    "uniform vec4 u_light;           /* towards the moon, view space (y down); w strength */\n"
    "uniform vec4 u_pbr;             /* roughness, specular, rim, diffuse */\n"
    "uniform vec4 u_torch;           /* nearest torch / lantern (view space), w = weight (0 none) */\n"
    "uniform vec4 u_torchp;          /* range, shadow strength, light strength */\n"
    "uniform sampler2D u_atlas;      /* character shadow tiles: light-space depth */\n"
    "uniform vec4 u_sh;              /* on, strength, bias (x radius), softness (texels) */\n"
    "uniform vec4 u_sc, u_sxl, u_syl, u_szl;   /* this character's tile: sphere, light axes */\n"
    "uniform vec2 u_stile;           /* tile origin in the atlas, texels */\n"
    "uniform sampler2D u_hd;         /* this range's HD replacement (R4 packs), when u_hdmode != 0 */\n"
    "uniform vec4 u_hdsrc;           /* its source rectangle in page texels: origin u, v, width, height */\n"
    "uniform ivec4 u_hdlim;          /* the range's UV bounds (inclusive texels) */\n"
    "uniform int u_hdmode;           /* the framework's alpha mode: 1 Beetle, 2/3 Duck, 4 composed, 5 indexed */\n"
    "uniform sampler2D u_mmap;       /* R6e material map: slope u, v (0.5 flat), roughness, metalness */\n"
    "uniform vec4 u_mrect;           /* its page texels: x0, y0, width, height */\n"
    "uniform vec4 u_mpar;            /* on (> 0; 2 / 3 / 4: debug normal / roughness / metalness), normal, roughness, metalness scales */\n"
    "uniform sampler2D u_tex, u_nmap;  /* R6g: the material's own base colour and normal map (uv 0..1) */\n"
    "uniform int u_texmode, u_nrmon;   /* 1: base colour image (alpha cut-out at u_tpbr.z), 2: colour only */\n"
    "uniform vec4 u_base, u_tpbr;      /* base colour factor; roughness, metalness, cut-off, 0 */\n"
    "out vec4 frag;\n"
    "float sl_shadow(vec3 vp){\n"
    "  if (u_sh.x <= 0.0) return 1.0;\n"
    "  vec3 p = vp - u_sc.xyz;\n"
    "  vec2 l = vec2(dot(p, u_sxl.xyz), dot(p, u_syl.xyz)) / u_sc.w;\n"
    "  if (abs(l.x) >= 1.0 || abs(l.y) >= 1.0) return 1.0;\n"
    "  float d = dot(p, u_szl.xyz), bias = u_sh.z * u_sc.w;\n"
    "  vec2 t = u_stile + (l * 0.5 + 0.5) * 512.0; float lit = 0.0;\n"
    "  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++)\n"
    "    lit += (d - texelFetch(u_atlas, ivec2(t + vec2(i, j) * u_sh.w), 0).r > bias) ? 0.0 : 1.0;\n"
    "  return lit / 9.0;\n"
    "}\n"
    "int vram(ivec2 p){ return int(texelFetch(u_vram, ivec2(p.x & 1023, p.y & 511), 0).r); }\n"
    "int pal(ivec2 p){ return int(texelFetch(u_pal, ivec2(p.x & 1023, p.y & 511), 0).r); }\n"
    "int texel(ivec4 m, ivec2 uv){\n"
    "  uv &= 255; ivec2 c = ivec2(m.w & 0xFFFF, m.w >> 16);\n"
    "  if (m.z == 0) { int w = vram(ivec2(m.x + (uv.x >> 2), m.y + uv.y)); return pal(c + ivec2((w >> ((uv.x & 3) * 4)) & 15, 0)); }\n"
    "  if (m.z == 1) { int w = vram(ivec2(m.x + (uv.x >> 1), m.y + uv.y)); return pal(c + ivec2((w >> ((uv.x & 1) * 8)) & 255, 0)); }\n"
    "  return vram(ivec2(m.x + uv.x, m.y + uv.y));\n"
    "}\n"
    "vec3 rgb15(int t){ return vec3(t & 31, (t >> 5) & 31, (t >> 10) & 31) / 31.0; }\n"
    "void main(){\n"
    "  vec3 dpx = dFdx(v_vpos), dpy = dFdy(v_vpos);           /* before any discard */\n"
    "  vec2 dux = dFdx(v_uv), duy = dFdy(v_uv);\n"
    "  vec4 mm = vec4(0.5, 0.5, u_pbr.x, 0.0);\n"
    "  if (u_mpar.x > 0.0) mm = texture(u_mmap, (v_uv - u_mrect.xy) / u_mrect.zw);\n"
    "  vec4 tx = vec4(1.0), nt = vec4(0.5, 0.5, 1.0, 1.0);\n"
    "  if (u_texmode == 1) tx = texture(u_tex, v_uv);\n"
    "  if (u_nrmon != 0) nt = texture(u_nmap, v_uv);\n"
    "  vec3 col = v_col;\n"
    "  vec3 base = col * 0.5;                               /* untextured: the colour itself */\n"
    "  if (u_texmode != 0) {                                /* R6g: own material */\n"
    "    if (tx.a < u_tpbr.z) discard;\n"
    "    base = tx.rgb * u_base.rgb * col;\n"
    "  } else if (v_mat >= 0 && u_hdmode != 0) {\n"
    "    vec2 sz = vec2(textureSize(u_hd, 0));\n"
    "    vec2 lo = (vec2(u_hdlim.xy) - u_hdsrc.xy) / u_hdsrc.zw + 0.5 / sz;\n"
    "    vec2 hi = (vec2(u_hdlim.zw) + 1.0 - u_hdsrc.xy) / u_hdsrc.zw - 0.5 / sz;\n"
    "    vec2 tc = clamp((v_uv - u_hdsrc.xy) / u_hdsrc.zw, lo, max(lo, hi));\n"
    "    vec4 hd;\n"
    "    if (u_hdmode == 5) {                               /* indexed: red = CLUT index */\n"
    "      ivec2 at = clamp(ivec2(floor(tc * sz)), ivec2(0), ivec2(sz) - 1);\n"
    "      hd = texelFetch(u_hd, at, 0);\n"
    "      ivec4 m = u_mat[v_mat];\n"
    "      int t = hd.a < 0.5 ? 0 : pal(ivec2(m.w & 0xFFFF, m.w >> 16) + ivec2(int(hd.r * 255.0 + 0.5), 0));\n"
    "      if (t == 0) discard;\n"
    "      hd = vec4(rgb15(t), 1.0);\n"
    "    } else {\n"
    "      hd = texture(u_hd, tc);\n"
    "      if (u_hdmode == 1) { if (hd.a == 0.0 || texel(u_mat[v_mat], ivec2(floor(v_uv))) == 0) discard; }\n"
    "      else if (u_hdmode == 2) { if (hd.a < 0.5) discard; }\n"
    "      else if (u_hdmode == 4) { if (hd.a == 0.0) discard; }\n"
    "      else if (all(equal(hd, vec4(0.0)))) discard;\n"
    "    }\n"
    "    base = hd.rgb * col;\n"
    "  } else if (v_mat >= 0) {\n"
    "    int t = texel(u_mat[v_mat], ivec2(floor(v_uv)));\n"
    "    if (t == 0) discard;                               /* PS1: texel 0 is transparent */\n"
    "    base = rgb15(t) * col;\n"
    "  }\n"
    "  base = min(base, vec3(1.0));\n"
    "  vec3 n = v_nrm;\n"
    "  if (dot(n, n) < 1e-6) n = cross(dpx, dpy);\n"
    "  n = normalize(n);\n"
    "  vec3 V = normalize(-v_vpos);\n"
    "  if (dot(n, V) < 0.0) n = -n;                         /* double-sided, face the camera */\n"
    "  float rough = u_texmode != 0 ? u_tpbr.x : u_pbr.x, metal = u_texmode != 0 ? u_tpbr.y : 0.0;\n"
    "  if (u_nrmon != 0) {                                  /* R6g: tangent-space normal map (OpenGL) */\n"
    "    vec3 tn = nt.xyz * 2.0 - 1.0;\n"
    "    vec3 tp = cross(dpy, n), bp = cross(n, dpx);\n"
    "    vec3 T = tp * dux.x + bp * duy.x, B = tp * dux.y + bp * duy.y;\n"
    "    float im = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-30));\n"
    "    vec3 np = T * im * tn.x - B * im * tn.y + n * tn.z;\n"
    "    if (dot(np, np) > 1e-8) n = normalize(np);\n"
    "  }\n"
    "  if (u_mpar.x > 0.0) {                                /* R6e: the material map */\n"
    "    vec2 sl = (mm.rg * 255.0 - 128.0) / 127.0 * 2.0 * u_mpar.y;   /* height slope along u, v */\n"
    "    vec3 tp = cross(dpy, n), bp = cross(n, dpx);       /* cotangent frame (no stored tangents) */\n"
    "    vec3 T = tp * dux.x + bp * duy.x, B = tp * dux.y + bp * duy.y;\n"
    "    float im = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-30));\n"
    "    vec3 np = n - (T * sl.x + B * sl.y) * im;\n"
    "    if (dot(np, np) > 1e-8) n = normalize(np);\n"
    "    rough = mm.b * u_mpar.z; metal = clamp(mm.a * u_mpar.w, 0.0, 1.0);\n"
    "  }\n"
    "  vec3 L = normalize(u_light.xyz); float s = u_light.w;\n"
    "  vec3 moon = vec3(0.62, 0.72, 1.0);\n"
    "  float ndl = dot(n, L), NdL = max(ndl, 0.0), NdV = max(dot(n, V), 1e-3);\n"
    "  vec3 H = normalize(L + V); float NdH = max(dot(n, H), 0.0);\n"
    "  float r = clamp(rough, 0.05, 1.0), a = r * r, a2 = a * a;\n"
    "  float d = NdH * NdH * (a2 - 1.0) + 1.0, D = a2 / (3.14159 * d * d);\n"
    "  float k = (r + 1.0) * (r + 1.0) / 8.0;\n"
    "  float G = NdL / (NdL * (1.0 - k) + k) * NdV / (NdV * (1.0 - k) + k);\n"
    "  vec3 F0 = mix(vec3(0.04), clamp(base * 2.0, 0.0, 1.0), metal);   /* metals: tinted reflection */\n"
    "  vec3 F = F0 + (1.0 - F0) * pow(1.0 - max(dot(H, V), 0.0), 5.0);\n"
    "  vec3 spec = D * G * F / (4.0 * NdL * NdV + 1e-4) * NdL;\n"
    "  float wrap = clamp((ndl + 0.35) / 1.35, 0.0, 1.0);\n"
    "  float rim = pow(1.0 - NdV, 3.0) * NdL;\n"
    "  float sh = sl_shadow(v_vpos);\n"
    "  vec3 lit = base * (1.0 + s * (u_pbr.w * (1.0 - 0.6 * metal) * (moon * wrap * sh - 0.35)))\n"
    "           + s * moon * (u_pbr.y * spec + u_pbr.z * rim) * sh;\n"
    "  lit *= mix(1.0 - 0.5 * u_sh.y, 1.0, sh);\n"
    "  if (u_torch.w > 0.0) {                               /* warm light from the nearest flame */\n"
    "    vec3 Lt = u_torch.xyz - v_vpos; float dt = length(Lt);\n"
    "    float at = clamp(1.0 - dt / u_torchp.x, 0.0, 1.0); at *= at;\n"
    "    float tw = clamp((dot(n, Lt / max(dt, 1.0)) + 0.3) / 1.3, 0.0, 1.0);\n"
    "    lit += base * vec3(1.0, 0.62, 0.32) * (u_torchp.z * at * tw);\n"
    "  }\n"
    "  if (u_mpar.x > 1.5) lit = u_mpar.x < 2.5 ? n * vec3(0.5, -0.5, -0.5) + 0.5 : vec3(u_mpar.x < 3.5 ? rough : metal);\n"
    "  frag = vec4(clamp(lit, 0.0, 1.0), 0.0);\n"
    "}\n";

static int sl_hs_program(void) {
    if (s_slh_prog) return 1;
    if (s_slh_failed) return 0;
    s_slh_prog = build_program(SLH_VS, SLH_FS);
    if (!s_slh_prog) { s_slh_failed = 1; return 0; }
    s_slh_uPart = p_glGetUniformLocation(s_slh_prog, "u_part");
    s_slh_uProj = p_glGetUniformLocation(s_slh_prog, "u_proj");
    s_slh_uShift = p_glGetUniformLocation(s_slh_prog, "u_shift");
    s_slh_uXoff = p_glGetUniformLocation(s_slh_prog, "u_xoff");
    s_slh_uXhalf = p_glGetUniformLocation(s_slh_prog, "u_xhalf");
    s_slh_uVram = p_glGetUniformLocation(s_slh_prog, "u_vram");
    s_slh_uPal = p_glGetUniformLocation(s_slh_prog, "u_pal");
    s_slh_uLut = p_glGetUniformLocation(s_slh_prog, "u_lut");
    s_slh_uUseLut = p_glGetUniformLocation(s_slh_prog, "u_uselut");
    s_slh_uLight = p_glGetUniformLocation(s_slh_prog, "u_light");
    s_slh_uPbr = p_glGetUniformLocation(s_slh_prog, "u_pbr");
    s_slh_uTorch = p_glGetUniformLocation(s_slh_prog, "u_torch");
    s_slh_uTorchp = p_glGetUniformLocation(s_slh_prog, "u_torchp");
    s_slh_uAtlas = p_glGetUniformLocation(s_slh_prog, "u_atlas");
    s_slh_uSh = p_glGetUniformLocation(s_slh_prog, "u_sh");
    s_slh_uSc = p_glGetUniformLocation(s_slh_prog, "u_sc");
    s_slh_uSxl = p_glGetUniformLocation(s_slh_prog, "u_sxl");
    s_slh_uSyl = p_glGetUniformLocation(s_slh_prog, "u_syl");
    s_slh_uSzl = p_glGetUniformLocation(s_slh_prog, "u_szl");
    s_slh_uStile = p_glGetUniformLocation(s_slh_prog, "u_stile");
    s_slh_uHd = p_glGetUniformLocation(s_slh_prog, "u_hd");
    s_slh_uHdSrc = p_glGetUniformLocation(s_slh_prog, "u_hdsrc");
    s_slh_uHdLim = p_glGetUniformLocation(s_slh_prog, "u_hdlim");
    s_slh_uHdMode = p_glGetUniformLocation(s_slh_prog, "u_hdmode");
    s_slh_uMmap = p_glGetUniformLocation(s_slh_prog, "u_mmap");
    s_slh_uMrect = p_glGetUniformLocation(s_slh_prog, "u_mrect");
    s_slh_uMpar = p_glGetUniformLocation(s_slh_prog, "u_mpar");
    s_slh_uTex = p_glGetUniformLocation(s_slh_prog, "u_tex");
    s_slh_uNmap = p_glGetUniformLocation(s_slh_prog, "u_nmap");
    s_slh_uTexmode = p_glGetUniformLocation(s_slh_prog, "u_texmode");
    s_slh_uNrmon = p_glGetUniformLocation(s_slh_prog, "u_nrmon");
    s_slh_uBase = p_glGetUniformLocation(s_slh_prog, "u_base");
    s_slh_uTpbr = p_glGetUniformLocation(s_slh_prog, "u_tpbr");
    for (int i = 0; i < SL_HS_MAXMAT; i++) {
        char nm[16];
        snprintf(nm, sizeof nm, "u_mat[%d]", i);
        s_slh_uMat[i] = p_glGetUniformLocation(s_slh_prog, nm);
    }
    glGenTextures(1, &s_slh_lut);
    glBindTexture(GL_TEXTURE_2D, s_slh_lut);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 256, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glBindTexture(GL_TEXTURE_2D, 0);
    return 1;
}

/* An RGBA8 image as a mip-mapped, repeating texture (unpack state kept). */
static GLuint sl_hs_upload_rgba(const uint8_t* px, uint32_t w, uint32_t h) {
    if (!px || !w || !h) return 0;
    GLint align = 4, row = 0, skr = 0, skp = 0;
    glGetIntegerv(GL_UNPACK_ALIGNMENT, &align);
    glGetIntegerv(PSXGL_UNPACK_ROW_LENGTH, &row);
    glGetIntegerv(0x0CF3, &skr);
    glGetIntegerv(0x0CF4, &skp);
    GLuint t = 0;
    glGenTextures(1, &t);
    glBindTexture(GL_TEXTURE_2D, t);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glPixelStorei(PSXGL_UNPACK_ROW_LENGTH, 0);
    glPixelStorei(0x0CF3, 0);
    glPixelStorei(0x0CF4, 0);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)w, (GLsizei)h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
    glPixelStorei(GL_UNPACK_ALIGNMENT, align);
    glPixelStorei(PSXGL_UNPACK_ROW_LENGTH, row);
    glPixelStorei(0x0CF3, skr);
    glPixelStorei(0x0CF4, skp);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    if (p_glGenerateMipmap) {
        p_glGenerateMipmap(GL_TEXTURE_2D);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    } else {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    return t;
}

static int sl_hs_mesh(SlHsMesh* m) {
    if (m->gl_ready) return 1;
    if (!m->v || !m->nv) return 0;
    p_glGenVertexArrays(1, &m->gl_vao);
    p_glGenBuffers(1, &m->gl_vbo);
    p_glBindVertexArray(m->gl_vao);
    p_glBindBuffer(PSXGL_ARRAY_BUFFER, m->gl_vbo);
    p_glBufferData(PSXGL_ARRAY_BUFFER, (ptrdiff_t)(m->nv * sizeof(SlHsVertex)), m->v, 0x88E4 /* GL_STATIC_DRAW */);
    const GLsizei st = (GLsizei)sizeof(SlHsVertex);
    p_glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, pos));
    p_glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, nrm));
    p_glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, uv));
    p_glVertexAttribPointer(3, 4, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, info));
    p_glVertexAttribPointer(4, 3, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, tint));
    p_glVertexAttribPointer(5, 4, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, jnt));
    p_glVertexAttribPointer(6, 4, GL_FLOAT, GL_FALSE, st, (const void*)offsetof(SlHsVertex, wgt));
    for (int i = 0; i < 7; i++) p_glEnableVertexAttribArray((GLuint)i);
    p_glBindVertexArray(0);
    /* R6e: the ranges' material maps (decoded by model_replace.c), mip-mapped, clamped. */
    for (uint32_t i = 0; i < m->nrange && i <= SL_HS_MAXMAT; i++) {
        const SlHsRange* rg = &m->range[i];
        m->gl_map[i] = 0;
        if (!rg->map || !rg->map_w || !rg->map_h) continue;
        GLuint t = 0;
        GLint align = 4, row = 0, skr = 0, skp = 0;
        /* Tightly packed rows: the renderer's own uploads leave other unpack state (its VRAM
         * row length of 1024 would read far past this buffer). */
        glGetIntegerv(GL_UNPACK_ALIGNMENT, &align);
        glGetIntegerv(PSXGL_UNPACK_ROW_LENGTH, &row);
        glGetIntegerv(0x0CF3 /* GL_UNPACK_SKIP_ROWS */, &skr);
        glGetIntegerv(0x0CF4 /* GL_UNPACK_SKIP_PIXELS */, &skp);
        glGenTextures(1, &t);
        glBindTexture(GL_TEXTURE_2D, t);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        glPixelStorei(PSXGL_UNPACK_ROW_LENGTH, 0);
        glPixelStorei(0x0CF3, 0);
        glPixelStorei(0x0CF4, 0);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)rg->map_w, (GLsizei)rg->map_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, rg->map);
        glPixelStorei(GL_UNPACK_ALIGNMENT, align);
        glPixelStorei(PSXGL_UNPACK_ROW_LENGTH, row);
        glPixelStorei(0x0CF3, skr);
        glPixelStorei(0x0CF4, skp);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        if (p_glGenerateMipmap) {
            p_glGenerateMipmap(GL_TEXTURE_2D);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        } else {
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        }
        glBindTexture(GL_TEXTURE_2D, 0);
        m->gl_map[i] = t;
    }
    for (uint32_t i = 0; i < m->nrange && i <= SL_HS_MAXMAT; i++) {   /* R6g: own images */
        const SlHsRange* rg = &m->range[i];
        m->gl_tex[i] = rg->tex ? sl_hs_upload_rgba(rg->tex, rg->tex_w, rg->tex_h) : 0;
        m->gl_nrm[i] = rg->nrm ? sl_hs_upload_rgba(rg->nrm, rg->nrm_w, rg->nrm_h) : 0;
    }
    m->gl_ready = 1;
    return 1;
}

/* Look up the HD replacement of each textured range (R4 packs, the framework's lookup the PS1
 * path makes per triangle; here per material, its whole UV footprint). None without a pack. */
static void sl_hs_hd_acquire(const SlHsDraw* d) {
    const SlHsMesh* m = d->mesh;
    for (uint32_t i = 0; i < m->nrange && i <= SL_HS_MAXMAT; i++) {
        s_slh_hd_tex[i] = 0; s_slh_hd_mode[i] = 0;
        const SlHsRange* rg = &m->range[i];
        if (rg->mat < 0 || (uint32_t)rg->mat >= d->nmat) continue;
        s_slh_hd_ranges++;
        if (!s_hd_native_authority) continue;
        const int tsb = d->mat[rg->mat][0], cba = d->mat[rg->mat][1];
        GpuHdTextureImage hd;
        memset(&hd, 0, sizeof hd);
        if (gpu_hd_textures_acquire_gl_draw((uint16_t)tsb, (uint16_t)((cba & 0x3F) * 16),
                                            (uint16_t)((cba >> 6) & 0x1FF), rg->lim, 0, 0, &hd)) {
            const GLuint tex = hd_gl_texture(&hd);
            if (tex && hd.source_width && hd.source_height) {
                s_slh_hd_tex[i] = tex;
                s_slh_hd_mode[i] = hd.alpha_mode > 0 ? hd.alpha_mode : 2;
                s_slh_hd_src[i][0] = (float)hd.origin_u; s_slh_hd_src[i][1] = (float)hd.origin_v;
                s_slh_hd_src[i][2] = (float)hd.source_width; s_slh_hd_src[i][3] = (float)hd.source_height;
                s_slh_hd_applied++;
                gpu_hd_textures_note_applied();
            }
        }
        gpu_hd_textures_release_image(&hd);
    }
}

/* Draw the bound mesh range by range with the program's current target uniforms (caller binds
 * the target): each textured range with its HD replacement, if any (texture unit 4). */
static void sl_hs_draw_now(const SlHsDraw* d) {
    const SlHsMesh* m = d->mesh;
    if (!m->nrange) { glDrawArrays(GL_TRIANGLES, 0, (GLsizei)m->nv); return; }
    for (uint32_t i = 0; i < m->nrange && i <= SL_HS_MAXMAT; i++) {
        const SlHsRange* rg = &m->range[i];
        p_glUniform1i(s_slh_uHdMode, s_slh_hd_mode[i]);
        if (rg->tex || rg->base[3] > 0.0f) {          /* R6g: own material */
            p_glActiveTexture(PSXGL_TEXTURE0 + 6);
            glBindTexture(GL_TEXTURE_2D, m->gl_tex[i]);
            p_glActiveTexture(PSXGL_TEXTURE0 + 7);
            glBindTexture(GL_TEXTURE_2D, m->gl_nrm[i]);
            p_glActiveTexture(PSXGL_TEXTURE0);
            p_glUniform1i(s_slh_uTexmode, m->gl_tex[i] ? 1 : 2);
            p_glUniform1i(s_slh_uNrmon, m->gl_nrm[i] ? 1 : 0);
            p_glUniform4fv(s_slh_uBase, 1, rg->base);
            p_glUniform4fv(s_slh_uTpbr, 1, rg->pbr);
        } else {
            p_glUniform1i(s_slh_uTexmode, 0);
            p_glUniform1i(s_slh_uNrmon, 0);
        }
        const int mapped = d->matcfg[0] > 0.0f && m->gl_map[i] != 0;
        if (mapped) {
            p_glActiveTexture(PSXGL_TEXTURE0 + 5);
            glBindTexture(GL_TEXTURE_2D, m->gl_map[i]);
            p_glActiveTexture(PSXGL_TEXTURE0);
            p_glUniform4fv(s_slh_uMrect, 1, rg->map_rect);
            p_glUniform4f(s_slh_uMpar, d->matcfg[0], rg->map_par[0] * d->matcfg[1], rg->map_par[1] * d->matcfg[2],
                          rg->map_par[2] * d->matcfg[3]);
        } else {
            p_glUniform4f(s_slh_uMpar, 0.0f, 0.0f, 0.0f, 0.0f);
        }
        if (s_slh_hd_mode[i]) {
            p_glActiveTexture(PSXGL_TEXTURE0 + 4);
            glBindTexture(GL_TEXTURE_2D, s_slh_hd_tex[i]);
            p_glActiveTexture(PSXGL_TEXTURE0);
            p_glUniform4fv(s_slh_uHdSrc, 1, s_slh_hd_src[i]);
            p_glUniform4i(s_slh_uHdLim, rg->lim[0], rg->lim[1], rg->lim[2], rg->lim[3]);
        }
        glDrawArrays(GL_TRIANGLES, (GLint)rg->first, (GLsizei)rg->count);
    }
}

static void sl_hs_exec(const void* payload, uint32_t bytes) {
    if (bytes < sizeof(SlHsDraw)) return;
    const SlHsDraw* d = (const SlHsDraw*)payload;
    if (d->magic != SL_HS_MAGIC || !d->mesh || !s_raster_ok) return;
    if (hiw_on()) { s_slh_skipped++; return; }        /* windowed 8K mode: not supported (v1) */
    flush_flat_batch();                               /* painter order: everything before us */
    flush_tex_batch();
    hiw_flush_queue();
    /* The texture pages and palettes we sample must be current in the raw VRAM mirror. */
    for (uint32_t i = 0; i < d->nmat && i < SL_HS_MAXMAT; i++) {
        const int tsb = d->mat[i][0], cba = d->mat[i][1];
        int depth = (tsb >> 7) & 3; if (depth > 2) depth = 2;
        flush_pack_if_sampling((tsb & 0xF) * 64, ((tsb >> 4) & 1) * 256, depth, (cba & 0x3F) * 16, (cba >> 6) & 0x1FF);
    }
    if (!sl_hs_program() || !sl_hs_mesh(d->mesh)) { s_slh_skipped++; return; }
    const int shadowed = d->shadow[0] > 0.0f && d->tile < SL_HS_TILE_SET && d->sphere[3] > 1.0f &&
                         sl_slsh_init();
    if (shadowed) sl_slsh_render(d);
    sl_hs_hd_acquire(d);
    if (d->matcfg[0] > 0.0f && !s_fg_drawing)
        for (uint32_t i = 0; i < d->mesh->nrange && i <= SL_HS_MAXMAT; i++) s_slh_mat_ranges += d->mesh->gl_map[i] != 0;
    {   /* The drawn area, for the renderer's VRAM coherency (pack / readback): mark_prim_dirty's
         * bookkeeping without its stencil-rebuild request, which would wipe the world's 3D marks
         * (the post passes' mask) over the whole box. Our draw leaves no mask-bit stencil. */
        int x0 = d->bbox[0], y0 = d->bbox[1], x1 = d->bbox[2], y1 = d->bbox[3];
        if (x0 < s_area_x1) x0 = s_area_x1;
        if (y0 < s_area_y1) y0 = s_area_y1;
        if (x1 > s_area_x2) x1 = s_area_x2;
        if (y1 > s_area_y2) y1 = s_area_y2;
        if (x1 >= x0 && y1 >= y0) {
            rect_add(&s_pack_dirty, x0, y0, x1, y1);
            if (!cpu_vram_authoritative()) { rect_add(&s_cpu_dirty, x0, y0, x1, y1); s_gpu_dirty = 1; }
            coh_record(GL_COH_DRAW, x0, y0, x1, y1);
        }
    }
    hr_begin(1);
    p_glUseProgram(s_slh_prog);
    p_glUniform4fv(s_slh_uPart, (GLsizei)(3 * (d->nparts < SL_HS_MAXP ? d->nparts : SL_HS_MAXP)), &d->part[0][0]);
    p_glUniform3f(s_slh_uProj, d->h, d->ofx, d->ofy);
    p_glUniform1f(s_slh_uShift, s_shift_hr);
    p_glUniform1f(s_slh_uXoff, 0.0f);
    p_glUniform1f(s_slh_uXhalf, 512.0f);
    p_glUniform4f(s_slh_uLight, d->light[0], d->light[1], d->light[2], d->light[3]);
    p_glUniform4f(s_slh_uPbr, d->pbr[0], d->pbr[1], d->pbr[2], d->pbr[3]);
    p_glUniform4f(s_slh_uTorch, d->torch[0], d->torch[1], d->torch[2], d->torch[3]);
    p_glUniform4f(s_slh_uTorchp, d->torchp[0] > 1.0f ? d->torchp[0] : 1.0f, d->torchp[1], d->torchp[2], 0.0f);
    for (uint32_t i = 0; i < d->nmat && i < SL_HS_MAXMAT; i++) {
        const int tsb = d->mat[i][0], cba = d->mat[i][1];
        int depth = (tsb >> 7) & 3; if (depth > 2) depth = 2;
        p_glUniform4i(s_slh_uMat[i], (tsb & 0xF) * 64, ((tsb >> 4) & 1) * 256, depth,
                      ((cba & 0x3F) * 16) | (((cba >> 6) & 0x1FF) << 16));
    }
    p_glActiveTexture(PSXGL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, s_raw_tex); p_glUniform1i(s_slh_uVram, 0);
    p_glActiveTexture(PSXGL_TEXTURE0 + 1);
    glBindTexture(GL_TEXTURE_2D, s_raw_tex); p_glUniform1i(s_slh_uPal, 1);
    p_glActiveTexture(PSXGL_TEXTURE0 + 2);
    glBindTexture(GL_TEXTURE_2D, s_slh_lut);
    if (d->flags & 1u)
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 256, 1, GL_RGBA, GL_UNSIGNED_BYTE, d->lut);
    p_glUniform1i(s_slh_uLut, 2);
    p_glUniform1i(s_slh_uUseLut, (d->flags & 1u) ? 1 : 0);
    p_glActiveTexture(PSXGL_TEXTURE0 + 3);
    glBindTexture(GL_TEXTURE_2D, shadowed ? s_slsh_tex : 0);
    p_glUniform1i(s_slh_uAtlas, 3);
    p_glUniform1i(s_slh_uHd, 4);
    p_glUniform1i(s_slh_uMmap, 5);
    p_glUniform1i(s_slh_uTex, 6);
    p_glUniform1i(s_slh_uNmap, 7);
    /* Self-shadowing is left to the post pass (slshadow.glsl), which shadows the characters with
     * the world: doing it here as well darkened them twice. The shader keeps the term (u_sh.x). */
    if (shadowed && 0) {
        const float* P = s_slsh_par[s_fg_drawing ? 1 : 0][d->tile];
        p_glUniform4f(s_slh_uSh, 1.0f, d->shadow[1], d->shadow[2], d->shadow[3]);
        p_glUniform4fv(s_slh_uSc, 1, P);
        p_glUniform4fv(s_slh_uSxl, 1, P + 4);
        p_glUniform4fv(s_slh_uSyl, 1, P + 8);
        p_glUniform4fv(s_slh_uSzl, 1, P + 12);
        const uint32_t at = (uint32_t)P[7];
        p_glUniform2f(s_slh_uStile, (float)(at % 4u * SLSH_TILE), (float)(at / 4u * SLSH_TILE));
    } else {
        p_glUniform4f(s_slh_uSh, 0.0f, 0.0f, 0.0f, 1.0f);
    }
    p_glActiveTexture(PSXGL_TEXTURE0);
    p_glBindVertexArray(d->mesh->gl_vao);
    GLint sl_wmask = 0xFF;
    glGetIntegerv(GL_STENCIL_WRITEMASK, &sl_wmask);
    glDisable(GL_BLEND);
    /* Clear the 3D mark (stencil bit 0x02, the post passes' mask) where the character is drawn:
     * world passes (its shadows, moonlight, AO) then leave it alone; it has its own lighting. */
    glEnable(GL_STENCIL_TEST);
    glStencilFunc(GL_ALWAYS, 0, 0x02);
    glStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
    glStencilMask(0x02);
    glEnable(0x3000 /* GL_CLIP_DISTANCE0 */);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    sl_hs_draw_now(d);
    /* Native-wide surface: the same draw with the wide projection, as the batches mirror. */
    if (g_wide_cur && s_ws_ablate != 1) {
        wide_target_begin(wide_dx(), s_slh_uXoff, s_slh_uXhalf);
        sl_hs_draw_now(d);
        wide_target_end(s_slh_uXoff, s_slh_uXhalf);
    }
    glDisable(0x3000);
    glStencilMask((GLuint)sl_wmask);
    glDisable(GL_STENCIL_TEST);
    glDisable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    p_glBindVertexArray(0);
    for (int u = 5; u <= 7; u++) {                    /* material maps and own images: not left bound */
        p_glActiveTexture(PSXGL_TEXTURE0 + (GLenum)u);
        glBindTexture(GL_TEXTURE_2D, 0);
    }
    p_glActiveTexture(PSXGL_TEXTURE0);
    hr_end();
    s_slh_draws++;
}

/* ---- Smooth motion (R6d): characters posed between two real frames. The world's in-between
 * frames move each PS1 vertex between its two real-frame screen positions; a host-drawn
 * character instead blends its part matrices (view space, so camera and limb motion together):
 * rotation by quaternion slerp, per-axis scale and translation linearly. Each in-between draw
 * of list b is matched to the same character in the other real frame (list a): the same mesh,
 * the same occurrence in the game's draw order. No match (new or vanished character, camera
 * cut) draws b's pose as it is. */
static SlHsDraw s_hs_mix;

/* Begun by the patched fg_replay for each in-between frame. */
static void sl_hs_fg_begin(void) {
    s_hs_fg_gen++;
    s_slsh_n[1] = 0;
}

/* The k-th host draw of `mesh` in list L, or NULL. */
static const SlHsDraw* sl_hs_nth(const FgList* L, const SlHsMesh* mesh, int k) {
    for (uint32_t i = 0; i < L->n; i++) {
        FgRec h;
        memcpy(&h, L->buf + L->off[i], sizeof h);
        if (h.op != RTH_SL_HOST || h.bytes < sizeof(SlHsDraw)) continue;
        const SlHsDraw* o = (const SlHsDraw*)(L->buf + L->off[i] + sizeof h);
        if (o->magic != SL_HS_MAGIC || o->mesh != mesh) continue;
        if (k-- == 0) return o;
    }
    return NULL;
}

static void sl_quat_of(const float m[9], float q[4]) {   /* rotation matrix (rows) -> x, y, z, w */
    const float tr = m[0] + m[4] + m[8];
    if (tr > 0.0f) {
        const float s = sqrtf(tr + 1.0f) * 2.0f;
        q[3] = 0.25f * s; q[0] = (m[7] - m[5]) / s; q[1] = (m[2] - m[6]) / s; q[2] = (m[3] - m[1]) / s;
    } else if (m[0] > m[4] && m[0] > m[8]) {
        const float s = sqrtf(1.0f + m[0] - m[4] - m[8]) * 2.0f;
        q[3] = (m[7] - m[5]) / s; q[0] = 0.25f * s; q[1] = (m[1] + m[3]) / s; q[2] = (m[2] + m[6]) / s;
    } else if (m[4] > m[8]) {
        const float s = sqrtf(1.0f + m[4] - m[0] - m[8]) * 2.0f;
        q[3] = (m[2] - m[6]) / s; q[0] = (m[1] + m[3]) / s; q[1] = 0.25f * s; q[2] = (m[5] + m[7]) / s;
    } else {
        const float s = sqrtf(1.0f + m[8] - m[0] - m[4]) * 2.0f;
        q[3] = (m[3] - m[1]) / s; q[0] = (m[2] + m[6]) / s; q[1] = (m[5] + m[7]) / s; q[2] = 0.25f * s;
    }
}

static void sl_mat_of(const float q[4], float m[9]) {
    const float x = q[0], y = q[1], z = q[2], w = q[3];
    m[0] = 1 - 2 * (y * y + z * z); m[1] = 2 * (x * y - z * w);     m[2] = 2 * (x * z + y * w);
    m[3] = 2 * (x * y + z * w);     m[4] = 1 - 2 * (x * x + z * z); m[5] = 2 * (y * z - x * w);
    m[6] = 2 * (x * z - y * w);     m[7] = 2 * (y * z + x * w);     m[8] = 1 - 2 * (x * x + y * y);
}

/* One part's matrix (rows of R with translation in [3], [7], [11]) at phase w between a and b. */
static void sl_part_mix(const float* a, const float* b, float w, float* o) {
    float ra[9], rb[9], sa[3], sb[3];
    for (int c = 0; c < 3; c++) {          /* columns: model axes, their lengths the scale */
        sa[c] = sqrtf(a[c] * a[c] + a[4 + c] * a[4 + c] + a[8 + c] * a[8 + c]);
        sb[c] = sqrtf(b[c] * b[c] + b[4 + c] * b[4 + c] + b[8 + c] * b[8 + c]);
        if (sa[c] < 1e-6f || sb[c] < 1e-6f) {   /* degenerate (a Tenchu 1 part not drawn in one of
                                                 * the frames is collapsed): the redrawn frame's */
            for (int i = 0; i < 12; i++) o[i] = b[i];
            return;
        }
        for (int r = 0; r < 3; r++) { ra[3 * r + c] = a[4 * r + c] / sa[c]; rb[3 * r + c] = b[4 * r + c] / sb[c]; }
    }
    float qa[4], qb[4], q[4];
    sl_quat_of(ra, qa); sl_quat_of(rb, qb);
    float d = qa[0] * qb[0] + qa[1] * qb[1] + qa[2] * qb[2] + qa[3] * qb[3];
    if (d < 0.0f) { d = -d; for (int i = 0; i < 4; i++) qb[i] = -qb[i]; }
    float ka = 1.0f - w, kb = w;
    if (d < 0.9995f) {
        const float th = acosf(d), s = sinf(th);
        ka = sinf((1.0f - w) * th) / s; kb = sinf(w * th) / s;
    }
    float qm = 0.0f;
    for (int i = 0; i < 4; i++) { q[i] = ka * qa[i] + kb * qb[i]; qm += q[i] * q[i]; }
    qm = sqrtf(qm);
    for (int i = 0; i < 4; i++) q[i] /= qm;
    float rm[9];
    sl_mat_of(q, rm);
    for (int r = 0; r < 3; r++) {
        for (int c = 0; c < 3; c++) o[4 * r + c] = rm[3 * r + c] * (sa[c] + (sb[c] - sa[c]) * w);
        o[4 * r + 3] = a[4 * r + 3] + (b[4 * r + 3] - a[4 * r + 3]) * w;
    }
}

static void sl_norm3(float* v) {
    const float m = sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (m > 1e-6f) { v[0] /= m; v[1] /= m; v[2] /= m; }
}

/* An in-between frame's host draw: record r of list b, drawn at phase t (0 = list a's pose,
 * 1 = b's). Called by the patched fg_replay. */
static void sl_hs_exec_fg(const void* payload, uint32_t bytes, const FgList* a, const FgList* b,
                          uint32_t r, double t) {
    static int on = -1;   /* SHADOW_HOST_INTERP=0: off (A/B tests) */
    if (on < 0) { const char* e = getenv("SHADOW_HOST_INTERP"); on = !(e && e[0] == '0'); }
    if (!on || bytes < sizeof(SlHsDraw) || !a || t >= 0.999) { sl_hs_exec(payload, bytes); return; }
    const SlHsDraw* d = (const SlHsDraw*)payload;
    if (d->magic != SL_HS_MAGIC) return;
    int k = 0;   /* d's occurrence among b's draws of its mesh */
    for (uint32_t i = 0; i < r && i < b->n; i++) {
        FgRec h;
        memcpy(&h, b->buf + b->off[i], sizeof h);
        if (h.op != RTH_SL_HOST || h.bytes < sizeof(SlHsDraw)) continue;
        const SlHsDraw* o = (const SlHsDraw*)(b->buf + b->off[i] + sizeof h);
        if (o->magic == SL_HS_MAGIC && o->mesh == d->mesh) k++;
    }
    const SlHsDraw* o = sl_hs_nth(a, d->mesh, k);
    float dc = 0.0f;
    if (o) for (int c = 0; c < 3; c++) dc += (o->sphere[c] - d->sphere[c]) * (o->sphere[c] - d->sphere[c]);
    const float rr = o && o->sphere[3] > d->sphere[3] ? o->sphere[3] : d->sphere[3];
    if (!o || o->nparts != d->nparts || dc > 4.0f * rr * rr) {   /* no match, or moved > 2 radii */
        s_hs_fg_miss++;
        sl_hs_exec(payload, bytes);
        return;
    }
    const float w = (float)t;
    memcpy(&s_hs_mix, d, sizeof s_hs_mix);
    for (uint32_t p = 0; p < d->nparts && p < SL_HS_MAXP; p++) sl_part_mix(o->part[p], d->part[p], w, s_hs_mix.part[p]);
    for (int c = 0; c < 4; c++) {
        s_hs_mix.sphere[c] = o->sphere[c] + (d->sphere[c] - o->sphere[c]) * w;
        s_hs_mix.ground[c] = o->ground[c] + (d->ground[c] - o->ground[c]) * w;
        s_hs_mix.light[c] = o->light[c] + (d->light[c] - o->light[c]) * w;
    }
    if (o->torch[3] > 0.0f && d->torch[3] > 0.0f) {      /* the same light, moving with the camera */
        float dd = 0.0f;
        for (int c = 0; c < 3; c++) dd += (o->torch[c] - d->torch[c]) * (o->torch[c] - d->torch[c]);
        if (dd < 0.04f * d->torchp[0] * d->torchp[0])
            for (int c = 0; c < 4; c++) s_hs_mix.torch[c] = o->torch[c] + (d->torch[c] - o->torch[c]) * w;
    }
    sl_norm3(s_hs_mix.ground);
    sl_norm3(s_hs_mix.light);
    s_hs_mix.bbox[0] = o->bbox[0] < d->bbox[0] ? o->bbox[0] : d->bbox[0];   /* dirty rect: both */
    s_hs_mix.bbox[1] = o->bbox[1] < d->bbox[1] ? o->bbox[1] : d->bbox[1];
    s_hs_mix.bbox[2] = o->bbox[2] > d->bbox[2] ? o->bbox[2] : d->bbox[2];
    s_hs_mix.bbox[3] = o->bbox[3] > d->bbox[3] ? o->bbox[3] : d->bbox[3];
    s_hs_fg_interp++;
    sl_hs_exec(&s_hs_mix, (uint32_t)sizeof s_hs_mix);
}

int sl_host_scene_available(void) { return 1; }

void sl_host_scene_submit(const SlHsDraw* d) {
    if (rth_record_mode()) {
        void* p = rt_cmd_begin(RTH_SL_HOST, rth_prim_flags(), (uint32_t)sizeof *d);
        if (p) { memcpy(p, d, sizeof *d); rt_cmd_commit(); return; }
        gl_rth_acquire("sl_host_oversize");
    } else {
        GL_RT_SYNC("sl_host");
    }
    sl_hs_exec(d, (uint32_t)sizeof *d);
}
