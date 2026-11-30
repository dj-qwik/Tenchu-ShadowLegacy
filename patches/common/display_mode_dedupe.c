/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: forward the renderer's display-mode hook only when the mode really changed.
 *
 * Both Tenchu titles write GP1(08h) (display mode) every game frame with the same value
 * (libgpu PutDispEnv). The pinned runtime calls gr_display_mode_changed() on every write, and
 * with the render thread on that is a sync point ("display_mode_changed"): the emulation
 * thread takes the GL context, and Smooth motion (frame generation) discards its recorded
 * frames, so it never generates one (frame_gen noplan_why "older list invalid";
 * docs/phase5/SMOOTH_MOTION.md).
 *
 * The hook's only consumers are the OpenGL backends' depth24_upload_policy (re-evaluated
 * from cpu_raster_required on every draw as well) and that sync. Rewriting an unchanged mode
 * has no effect on hardware, so skipping the hook for it changes nothing guest-visible.
 * Linked with -Wl,--wrap=gr_display_mode_changed (patches/common/inject.cmake): every call
 * from gpu.c reaches this function; a changed mode (or the first call) reaches the original.
 */
#include <stdint.h>

#include "mod_plugins.h"

void __real_gr_display_mode_changed(void);
void gpu_observer_video_state(uint32_t* out);

static uint32_t s_last_mode = 0xFFFFFFFFu;

void __wrap_gr_display_mode_changed(void) {
    uint32_t st[5];
    gpu_observer_video_state(st);
    if (st[0] == s_last_mode) {
        psx_mod_counter_add("shadow.display_mode.unchanged", 1);
        return;
    }
    s_last_mode = st[0];
    psx_mod_counter_add("shadow.display_mode.changed", 1);
    __real_gr_display_mode_changed();
}
