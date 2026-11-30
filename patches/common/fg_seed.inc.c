/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy (KI-024): inserted by patches/common/fg_buffer_patch.cmake into the build
 * tree's patched copy of the pinned framework's gpu_gl_renderer.c, just before fg_generate.
 *
 * Smooth motion's redraw method starts every in-between frame from the newer real frame's
 * image and copies the strips along a view's edges from it, reading the displayed buffer's
 * live surface. Tenchu starts drawing its next frame into that same buffer one VBlank after
 * the flip (clear first, nearest polygons last), while the in-between frames are still being
 * shown, so later in-between frames picked up a half-drawn future frame: black chunks where
 * near walls should be, enemies at their next position (trails). The seed is a copy of the
 * displayed buffer as it was at the flip (taken right after the real frame is composed, as
 * reprojection's snapshot is); in-between frames read that instead. Same pixels as before
 * for games that never draw into the displayed buffer.
 */
static GLuint s_sl_seed_hr_tex = 0, s_sl_seed_hr_fbo = 0, s_sl_seed_w_tex = 0, s_sl_seed_w_fbo = 0;
static int    s_sl_seed_hr_w = 0, s_sl_seed_hr_h = 0, s_sl_seed_w_w = 0, s_sl_seed_w_h = 0;
static int    s_sl_seed_li = -1, s_sl_seed_S = 0, s_sl_seed_x0 = 0, s_sl_seed_y0 = 0, s_sl_seed_iw = -1;
static GLuint s_sl_seed_src_hr = 0, s_sl_seed_src_w = 0;   /* the real surfaces it copies */
static uint64_t s_sl_seed_flip = 0, s_sl_seed_used = 0, s_sl_seed_fallback = 0;
/* In-between frames drawn after the game had started drawing into their source buffer (the
 * ones that read a half-drawn image before this fix). */
static uint64_t s_sl_seed_exposed = 0;

static void sl_seed_free(void) {
    if (s_sl_seed_hr_fbo) p_glDeleteFramebuffers(1, &s_sl_seed_hr_fbo);
    if (s_sl_seed_hr_tex) glDeleteTextures(1, &s_sl_seed_hr_tex);
    if (s_sl_seed_w_fbo) p_glDeleteFramebuffers(1, &s_sl_seed_w_fbo);
    if (s_sl_seed_w_tex) glDeleteTextures(1, &s_sl_seed_w_tex);
    s_sl_seed_hr_fbo = s_sl_seed_hr_tex = s_sl_seed_w_fbo = s_sl_seed_w_tex = 0;
    s_sl_seed_hr_w = s_sl_seed_hr_h = s_sl_seed_w_w = s_sl_seed_w_h = 0;
    s_sl_seed_li = -1;
}

/* (Re)allocate one seed target of w x h. 1 when usable. */
static int sl_seed_target(GLuint *tex, GLuint *fbo, int *cw, int *ch, int w, int h) {
    if (*fbo && *cw == w && *ch == h) return 1;
    if (*fbo) p_glDeleteFramebuffers(1, fbo);
    if (*tex) glDeleteTextures(1, tex);
    *fbo = *tex = 0; *cw = *ch = 0;
    *tex = make_tex(GL_RGBA8, w, h, GL_RGBA, GL_UNSIGNED_BYTE);
    if (!make_fbo(fbo, *tex, 0)) { glDeleteTextures(1, tex); *tex = 0; *fbo = 0; return 0; }
    *cw = w; *ch = h;
    return 1;
}

/* At a planned flip, after the real frame was composed: copy list li's buffer disp. */
static void sl_seed_take(int li, const int disp[4], int wide) {
    static int off = -1;   /* SHADOW_FG_SEED=0: the framework's behaviour, for A/B diagnosis */
    if (off < 0) { const char *e = getenv("SHADOW_FG_SEED"); off = e && e[0] == '0'; }
    s_sl_seed_li = -1;
    if (off || li < 0 || li >= 4 || !s_raster_ok || s_hiw) return;
    const int S = s_hr_scale;
    const int dy = disp[1] < 0 ? 0 : disp[1];
    const int dh = disp[1] + disp[3] > VRAM_H ? VRAM_H - dy : disp[1] + disp[3] - dy;
    if (S <= 0 || dh <= 0 || disp[2] <= 0) return;
    int iw = -1;
    if (wide) {
        for (int i = 0; i < WIDE_MAX_SURF; i++)
            if (s_wide_fbo[i] && s_wide_base[i] == disp[0]) { iw = i; break; }
        if (iw < 0 || g_wide_w <= 0) return;
    }
    flush_line_batch(); flush_flat_batch(); flush_tex_batch();
    if (!sl_seed_target(&s_sl_seed_hr_tex, &s_sl_seed_hr_fbo, &s_sl_seed_hr_w, &s_sl_seed_hr_h,
                        disp[2] * S, dh * S)) return;
    fg_blit2(s_hr_fbo, s_sl_seed_hr_fbo, disp[0] * S, dy * S, 0, 0, disp[2] * S, dh * S);
    if (iw >= 0) {
        if (!sl_seed_target(&s_sl_seed_w_tex, &s_sl_seed_w_fbo, &s_sl_seed_w_w, &s_sl_seed_w_h,
                            g_wide_w * S, dh * S)) return;
        fg_blit2(s_wide_fbo[iw], s_sl_seed_w_fbo, 0, dy * S, 0, 0, g_wide_w * S, dh * S);
    }
    s_sl_seed_src_hr = s_hr_fbo;
    s_sl_seed_src_w = iw >= 0 ? s_wide_fbo[iw] : 0;
    s_sl_seed_iw = iw;
    s_sl_seed_x0 = disp[0] * S; s_sl_seed_y0 = dy * S;
    s_sl_seed_S = S;
    s_sl_seed_flip = s_fg_flips;
    s_sl_seed_li = li;
}

/* 1 when the seed holds list li's buffer as it was at the flip being generated. */
static int sl_seed_valid(int li) {
    return li >= 0 && li == s_sl_seed_li && s_sl_seed_flip == s_fg_flips && s_sl_seed_S == s_hr_scale;
}

/* fg_blit2 from a real surface of the newer frame's buffer, taken from the seed instead
 * when it holds that surface (same coordinates as on the real surface). */
static void sl_seed_blit(int li, GLuint src, GLuint dst, int sx, int sy, int dx, int dy, int w, int h) {
    if (sl_seed_valid(li) && src) {
        if (src == s_sl_seed_src_hr && s_sl_seed_hr_fbo) {
            fg_blit2(s_sl_seed_hr_fbo, dst, sx - s_sl_seed_x0, sy - s_sl_seed_y0, dx, dy, w, h);
            return;
        }
        if (src == s_sl_seed_src_w && s_sl_seed_w_fbo) {
            fg_blit2(s_sl_seed_w_fbo, dst, sx, sy - s_sl_seed_y0, dx, dy, w, h);
            return;
        }
    }
    fg_blit2(src, dst, sx, sy, dx, dy, w, h);
}

