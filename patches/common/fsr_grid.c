/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * FSR 1 upscaling (Remastered, docs/phase6/REMASTERED_PLAN.md R3): tell the fsr_easu post pass
 * the real size of the game picture it is upscaling. The framework scales that picture to the
 * window before any post pass runs, so the pass needs the source grid to find the original
 * pixels again. Link-time wraps of the three present entry points (called from main.cpp) set
 * the live post uniform u_grid per present:
 *   15-bit VRAM present:   display w x h native px  x internal scale
 *   native-wide present:   wide width x display h   x internal scale
 *   24-bit present (FMV):  0 0  (the pass copies the picture unchanged)
 * Presentation only: nothing here touches guest state. Inert unless SHADOW_FSR=1.
 */
#include <stdint.h>
#include <stdlib.h>

extern void psx_host_set_post_uniform(const char *name, float x, float y, float z, float w);
extern int gr_scale(void);
extern int ws_nw_present_width(void);

void __real_gl_renderer_present_vram(int disp_x, int disp_y, int w, int h, int linear, int force_4_3);
int __real_gl_renderer_present_wide_fbo(int disp_x, int disp_y, int disp_h, int linear);
void __real_gl_renderer_present(const uint32_t *pixels, int src_w, int src_h, int linear,
                                int force_4_3, int content_w, uint64_t guest_cycle,
                                uint64_t guest_frame, uint64_t guest_epoch,
                                uint64_t stream_generation, int stream_lba, int delivered_lba,
                                uint32_t decode_serial);

static int s_on = -1;
static float s_last[2] = { -1.0f, -1.0f };

static void fsr_grid(float gw, float gh) {
    if (s_on < 0) {
        const char *e = getenv("SHADOW_FSR");
        s_on = (e && e[0] == '1') ? 1 : 0;
    }
    if (!s_on || (gw == s_last[0] && gh == s_last[1])) return;
    s_last[0] = gw; s_last[1] = gh;
    psx_host_set_post_uniform("u_grid", gw, gh, 0.0f, 0.0f);
}

static float scale(void) {
    const int s = gr_scale();
    return (float)(s > 0 ? s : 1);
}

void __wrap_gl_renderer_present_vram(int disp_x, int disp_y, int w, int h, int linear, int force_4_3) {
    fsr_grid((float)w * scale(), (float)h * scale());
    __real_gl_renderer_present_vram(disp_x, disp_y, w, h, linear, force_4_3);
}

int __wrap_gl_renderer_present_wide_fbo(int disp_x, int disp_y, int disp_h, int linear) {
    fsr_grid((float)ws_nw_present_width() * scale(), (float)disp_h * scale());
    return __real_gl_renderer_present_wide_fbo(disp_x, disp_y, disp_h, linear);
}

void __wrap_gl_renderer_present(const uint32_t *pixels, int src_w, int src_h, int linear,
                                int force_4_3, int content_w, uint64_t guest_cycle,
                                uint64_t guest_frame, uint64_t guest_epoch,
                                uint64_t stream_generation, int stream_lba, int delivered_lba,
                                uint32_t decode_serial) {
    fsr_grid(0.0f, 0.0f);
    __real_gl_renderer_present(pixels, src_w, src_h, linear, force_4_3, content_w, guest_cycle,
                               guest_frame, guest_epoch, stream_generation, stream_lba,
                               delivered_lba, decode_serial);
}
