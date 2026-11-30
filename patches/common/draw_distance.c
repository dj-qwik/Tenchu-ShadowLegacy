/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: optional extended draw distance (docs/phase5/DRAW_DISTANCE.md).
 *
 * Off unless SHADOW_DRAW_DISTANCE=1 (set by tools/shadow.py from the launcher setting; read once
 * at startup). Off, nothing is selected or wrapped: the game runs its original code.
 *
 * Tenchu 1 (MAIN.EXE) map renderer 0x8003B3E4 visits the 16000-unit map blocks within +-2 of
 * the camera's block; 0x8003AC1C rejects a block unless every axis offset is < 30001 and its
 * camera depth minus radius < 17001; map packets stop at 25,600 bytes per frame. Distance is
 * hidden by GTE depth cueing to black (FarColor 0), whose coefficients the game sets once per
 * mission through 0x8005B390 (ctc2 a0 -> DQA, ctc2 a1 -> DQB). Enabled:
 *  - mod-immediate group 7 (patches/tenchu1/draw_distance.toml) selects the variant with axis
 *    limit 32,767, far depth 30,001 and a 32,767-byte budget. The instruction bytes stay original; the
 *    generated code switches on the selector, which the framework only accepts during offline
 *    activation (this package's activation callback) and resets to 0 every session;
 *  - a guarded pre-hook on the fog setter lowers DQB so the fog starts and ends farther out
 *    (DQA is already near its 16-bit limit). Target: full black at the new block edge.
 *
 * Activation needs a resolved package: patches/<game>/mods/shadow.draw-distance is staged into
 * <exe>/mods/bundled by patches/common/inject.cmake.
 */
#include <stdint.h>
#include <stdlib.h>

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

#define SL_DD_GROUP 7u
static int s_enabled = 0;

#if defined(SHADOW_LEGACY_GAME_tenchu1)

#define SL_FOG_FUNC 0x8005B390u
/* DQB' = DQB * NUM / DEN. With the mission-1 values (H 300, DQA -32500, DQB 0x02F282E0) the
 * fog runs from depth ~12.9k to black at ~19.6k (depth cut-off 17k). The +-2 block radius then
 * ends the map between ~24k and ~40k along an axis, so full black must come before ~24-25k or
 * hard block edges show (seen at x3/4: black at ~31k). x6/7 gives ~15.1k..~25.0k
 * (DRAW_DISTANCE.md). */
#define SL_FOG_NUM 6
#define SL_FOG_DEN 7
#define SL_HAS_SITES 1

static int sl_fog_entry(struct CPUState* cpu) {
    if (psx_mod_immediate_selector(SL_DD_GROUP) != 1u) return 0;   /* only with the wider map */
    const int32_t dqb = (int32_t)cpu->gpr[5];
    cpu->gpr[5] = (uint32_t)(int32_t)((int64_t)dqb * SL_FOG_NUM / SL_FOG_DEN);
    psx_mod_counter_add("shadow.draw_distance.fog_scaled", 1);
    return 0;   /* the game's setter runs with the farther fog */
}

#endif

/* Registered for every title so the bundled package always resolves; titles without sites
 * select nothing. */
static void sl_dd_activate(void) {
#if defined(SL_HAS_SITES)
    if (!s_enabled) return;
    if (psx_mod_set_immediate_selector(SL_DD_GROUP, 1u))
        psx_mod_counter_add("shadow.draw_distance.selected", 1);
    else
        psx_mod_counter_add("shadow.draw_distance.select_refused", 1);
#endif
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_draw_distance) {
    const char* e = getenv("SHADOW_DRAW_DISTANCE");
    s_enabled = e && e[0] == '1';
    (void)psx_mod_register_activation_plugin("shadow.draw_distance", sl_dd_activate);
#if defined(SL_HAS_SITES)
    if (!s_enabled) return;
    static const uint32_t fog_guard[4] = {0x48C4D800u, 0x48C5E000u, 0x03E00008u, 0x00000000u};
    (void)func_override_add_guarded("shadow.draw_distance:fog", SL_FOG_FUNC, sl_fog_entry,
                                    fog_guard, 4, FO_CREDIT_SELF);
#endif
}
