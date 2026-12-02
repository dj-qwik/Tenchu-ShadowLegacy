/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Tenchu 2: keep the intro movies and menus at full speed in Enhanced / Remastered (user report
 * 2026-12-01: "audio glitchy in the menu"; KNOWN_ISSUES KI-012).
 *
 * MENU.EXE (logos, intro FMVs, title and menus) runs in the runtime's interpreter on purpose
 * (patches/tenchu2/aot/overlays.json explains why), so those screens are CPU-heavy. Enhanced's
 * per-instruction PGXP tracking and the widescreen bookkeeping took the emulation to ~55 fps
 * there and the audio underran (Classic: 60 fps, no underruns; Enhanced with PGXP off and 4:3:
 * 59.8 fps, no underruns; measured 2026-12-01). Neither is of use on those screens: they have no
 * 3D and their art is 4:3.
 *
 * Detection, host side only: the interpreter's instruction counter (g_dirty_ram_insns_run).
 * MENU.EXE runs 120k-300k interpreted instructions per frame, gameplay (GAME.EXE, compiled)
 * 0-13k. Above 60k per vblank on average over 16 vblanks the menu mode starts, below 20k it
 * ends. While it is on: PGXP tracking is suspended (the runtime's counted suppression bracket)
 * and menu_budget_active() asks the widescreen gate (hud_anchor.c) for 4:3.
 * Presentation only: the guest is never touched, so replays are unaffected.
 */
#if defined(SHADOW_LEGACY_GAME_tenchu2)
#include <stdint.h>
#include <stdlib.h>

#include "mod_plugins.h"

extern uint64_t g_dirty_ram_insns_run;          /* runtime dirty_ram_interp.c */
void pgxp_suppress_begin(void);                  /* runtime pgxp.h */
void pgxp_suppress_end(void);
int pgxp_enabled(void);
uint32_t pgxp_test_suppress_depth(void);

#define MB_WINDOW 16
#define MB_ENTER 60000u
#define MB_LEAVE 20000u

static uint64_t s_last = 0;
static uint32_t s_hist[MB_WINDOW];
static uint32_t s_pos = 0, s_filled = 0;
static int s_menu = 0, s_suppressing = 0, s_on = 1;

int menu_budget_active(void) { return s_menu; }

static void mb_set(int menu) {
    if (menu == s_menu) return;
    s_menu = menu;
    if (menu && pgxp_enabled() && !s_suppressing) { pgxp_suppress_begin(); s_suppressing = 1; }
    if (!menu && s_suppressing) { pgxp_suppress_end(); s_suppressing = 0; }
    psx_mod_counter_add(menu ? "shadow.menu_budget.enter" : "shadow.menu_budget.leave", 1);
}

static void mb_vblank(void) {
    if (!s_on) return;
    const uint64_t now = g_dirty_ram_insns_run;
    const uint64_t d = now >= s_last ? now - s_last : 0;
    s_last = now;
    s_hist[s_pos++ % MB_WINDOW] = d > 0xFFFFFFFFu ? 0xFFFFFFFFu : (uint32_t)d;
    if (s_filled < MB_WINDOW) { s_filled++; return; }
    uint64_t sum = 0;
    for (int i = 0; i < MB_WINDOW; i++) sum += s_hist[i];
    const uint64_t avg = sum / MB_WINDOW;
    if (!s_menu && avg > MB_ENTER) mb_set(1);
    else if (s_menu && avg < MB_LEAVE) mb_set(0);
}

/* A new session (boot, state load) starts the measurement afresh; a suppression bracket opened
 * before is closed if the runtime did not already reset it. */
static void mb_activate(void) {
    if (s_suppressing) {
        if (pgxp_test_suppress_depth() > 0) pgxp_suppress_end();
        s_suppressing = 0;
    }
    s_menu = 0; s_filled = 0; s_pos = 0; s_last = g_dirty_ram_insns_run;
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_menu_budget) {
    const char* off = getenv("SHADOW_MENU_BUDGET");
    s_on = !(off && off[0] == '0');
    (void)psx_mod_register_activation_plugin("shadow.menu_budget", mb_activate);
    (void)psx_mod_register_vblank_plugin("shadow.menu_budget", mb_vblank);
}

#endif
