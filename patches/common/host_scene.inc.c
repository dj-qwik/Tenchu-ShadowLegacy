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
static GLint s_slh_uMat[SL_HS_MAXMAT], s_slh_uUseLut = -1;
static int s_slh_failed = 0;
static uint64_t s_slh_draws = 0, s_slh_skipped = 0;

static const char* SLH_VS =
    "#version 330\n"
    "layout(location=0) in vec3 a_pos;\n"
    "layout(location=1) in vec3 a_nrm;\n"
    "layout(location=2) in vec2 a_uv;\n"
    "layout(location=3) in vec4 a_info;\n"
    "layout(location=4) in vec3 a_tint;\n"
    "uniform vec4 u_part[" "96" "];   /* 32 parts x 3 rows: R row (xyz) and translation (w) */\n"
    "uniform vec3 u_proj;            /* h, ofx, ofy */\n"
    "uniform float u_shift, u_xoff, u_xhalf;\n"
    "uniform sampler2D u_lut;        /* the game's lighting table (Gouraud, per vertex) */\n"
    "uniform int u_uselut;\n"
    "out vec3 v_vpos; out vec3 v_nrm; out vec2 v_uv; out vec3 v_col;\n"
    "flat out int v_mat;\n"
    "out float gl_ClipDistance[1];\n"
    "void main(){\n"
    "  int p = int(a_info.x + 0.5) * 3;\n"
    "  vec4 r0 = u_part[p], r1 = u_part[p + 1], r2 = u_part[p + 2];\n"
    "  vec3 vp = vec3(dot(r0.xyz, a_pos) + r0.w, dot(r1.xyz, a_pos) + r1.w, dot(r2.xyz, a_pos) + r2.w);\n"
    "  v_vpos = vp;\n"
    "  v_nrm = vec3(dot(r0.xyz, a_nrm), dot(r1.xyz, a_nrm), dot(r2.xyz, a_nrm));\n"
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
    "out vec4 frag;\n"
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
    "  vec3 col = v_col;\n"
    "  vec3 base = col * 0.5;                               /* untextured: the colour itself */\n"
    "  if (v_mat >= 0) {\n"
    "    int t = texel(u_mat[v_mat], ivec2(floor(v_uv)));\n"
    "    if (t == 0) discard;                               /* PS1: texel 0 is transparent */\n"
    "    base = rgb15(t) * col;\n"
    "  }\n"
    "  base = min(base, vec3(1.0));\n"
    "  vec3 n = v_nrm;\n"
    "  if (dot(n, n) < 1e-6) n = cross(dFdx(v_vpos), dFdy(v_vpos));\n"
    "  n = normalize(n);\n"
    "  vec3 V = normalize(-v_vpos);\n"
    "  if (dot(n, V) < 0.0) n = -n;                         /* double-sided, face the camera */\n"
    "  vec3 L = normalize(u_light.xyz); float s = u_light.w;\n"
    "  vec3 moon = vec3(0.62, 0.72, 1.0);\n"
    "  float ndl = dot(n, L), NdL = max(ndl, 0.0), NdV = max(dot(n, V), 1e-3);\n"
    "  vec3 H = normalize(L + V); float NdH = max(dot(n, H), 0.0);\n"
    "  float r = clamp(u_pbr.x, 0.05, 1.0), a = r * r, a2 = a * a;\n"
    "  float d = NdH * NdH * (a2 - 1.0) + 1.0, D = a2 / (3.14159 * d * d);\n"
    "  float k = (r + 1.0) * (r + 1.0) / 8.0;\n"
    "  float G = NdL / (NdL * (1.0 - k) + k) * NdV / (NdV * (1.0 - k) + k);\n"
    "  float F = 0.04 + 0.96 * pow(1.0 - max(dot(H, V), 0.0), 5.0);\n"
    "  float spec = D * G * F / (4.0 * NdL * NdV + 1e-4) * NdL;\n"
    "  float wrap = clamp((ndl + 0.35) / 1.35, 0.0, 1.0);\n"
    "  float rim = pow(1.0 - NdV, 3.0) * NdL;\n"
    "  vec3 lit = base * (1.0 + s * (u_pbr.w * (moon * wrap - 0.35)))\n"
    "           + s * moon * (u_pbr.y * spec + u_pbr.z * rim);\n"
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
    for (int i = 0; i < 5; i++) p_glEnableVertexAttribArray((GLuint)i);
    p_glBindVertexArray(0);
    m->gl_ready = 1;
    return 1;
}

/* Draw the bound mesh with the program's current target uniforms (caller binds the target). */
static void sl_hs_draw_now(const SlHsDraw* d) {
    glDrawArrays(GL_TRIANGLES, 0, (GLsizei)d->mesh->nv);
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
    {   /* the drawn area, for the renderer's VRAM coherency (pack / readback) */
        int xs[4] = { d->bbox[0], d->bbox[2], d->bbox[2], d->bbox[0] };
        int ys[4] = { d->bbox[1], d->bbox[1], d->bbox[3], d->bbox[3] };
        mark_prim_dirty(xs, ys, 4, 1);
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
    p_glActiveTexture(PSXGL_TEXTURE0);
    p_glBindVertexArray(d->mesh->gl_vao);
    glDisable(GL_BLEND);
    glDisable(GL_STENCIL_TEST);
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
    glDisable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    p_glBindVertexArray(0);
    hr_end();
    s_slh_draws++;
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
