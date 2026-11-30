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

#elif defined(SHADOW_LEGACY_GAME_tenchu2)

/* Tenchu 2 (GAME.EXE, story missions). Its own polygon renderer (0x800185CC and siblings) flags a
 * vertex "too far" when SZ/16 >= the word at 0x8008CEC8 and drops polygons whose vertices all
 * carry a flag; effect/model draws skip past the same limit, map blocks are chosen within
 * limit*16 + 11400, and the fog (0x8001E858, renderer 0x80018874) fades to black over the last
 * 4000 units before limit*16, so fog follows the limit. The game sets the limit per stage
 * (table 0x80081EF0) and also reads it in logic-side code (object tests such as 0x80017F74, which
 * the game itself brackets with +300/-300). Scaling the word globally changed gameplay in a
 * frame-matched replay (player heading at frame 16300), so the word is raised only *inside* the
 * draw functions and restored on return: the mesh draw 0x80018304 (map, player and models; the
 * renderer above runs inside it) and the fog-colour helpers 0x8001E858 / 0x8006082C. Everything
 * else sees the game's own value. Object visibility keeps the original distance. Not the map-block
 * selection 0x8004A748: raised there, it chose farther blocks in place of a near one (a hill
 * vanished at frame 14800), so the blocks stay the game's and only their far polygons and fog
 * change. Training Course limit: 1375 (22,000). TRIAL.EXE (Mission Editor) uses
 * different code: not covered. */
#define SL_T2_LIMIT 0x8008CEC8u
/* Scale in percent; SHADOW_T2_DD_PCT overrides it for tuning (DRAW_DISTANCE.md). */
static uint32_t SL_T2_NUM = 150u;
#define SL_T2_DEN   100u
/* Ordering-table bound. The table holds 2048 slots (the clear loop at 0x80018560 links 2048
 * words; the game's own maximum limit is the 2047 it uses around the player draw) and a quad's
 * slot is its average vertex depth/16. A polygon is dropped only when every vertex is past the
 * limit, so one straddling it keeps far vertices: with the limit at 1791 the average stays below
 * 2048 for any polygon spanning less than ~5,400 depth units (341 slots x 3/4 = 256). */
#define SL_T2_MAX   1791u
#define SL_HAS_LOADERS 1
static int s_t2_depth = 0;

static int sl_t2_draw(struct CPUState* cpu) {
    if (s_t2_depth > 0) {                     /* nested draw: already raised */
        func_override_call_original(cpu);
        return 1;
    }
    const uint32_t v = psx_mod_read_word(SL_T2_LIMIT);
    if (v == 0u || v > SL_T2_MAX) {
        func_override_call_original(cpu);
        return 1;
    }
    uint32_t f = (uint32_t)((uint64_t)v * SL_T2_NUM / SL_T2_DEN);
    if (f > SL_T2_MAX) f = SL_T2_MAX;
    psx_mod_write_word(SL_T2_LIMIT, f);
    s_t2_depth++;
    func_override_call_original(cpu);
    s_t2_depth--;
    /* Restore the game's value unless the draw itself stored a new one. */
    if (psx_mod_read_word(SL_T2_LIMIT) == f) psx_mod_write_word(SL_T2_LIMIT, v);
    return 1;
}

static void sl_t2_register(void) {
    static const struct { const char* id; uint32_t fn; uint32_t g[4]; } k[] = {
        {"shadow.draw_distance:t2_mesh", 0x80018304u, {0x27BDFFB8u, 0xAFB3003Cu, 0x00809821u, 0xAFBF0044u}},
        {"shadow.draw_distance:t2_fog_a", 0x8001E858u, {0x27BDFFD0u, 0x3C038009u, 0x8C63CFF4u, 0x00001021u}},
        {"shadow.draw_distance:t2_fog_b", 0x8006082Cu, {0x27BDFFD0u, 0x00A03821u, 0x3C028009u, 0x8C42CFF4u}},
    };
    /* SHADOW_T2_DD_SITES: bit mask of the wraps above (diagnosis; default all). */
    const char* m = getenv("SHADOW_T2_DD_SITES");
    const unsigned long mask = m ? strtoul(m, NULL, 0) : 0x7ul;
    for (unsigned i = 0; i < sizeof k / sizeof k[0]; i++)
        if (mask & (1ul << i))
            (void)func_override_add_guarded(k[i].id, k[i].fn, sl_t2_draw, k[i].g, 4, FO_CREDIT_SELF);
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
#elif defined(SL_HAS_LOADERS)
    if (!s_enabled) return;
    const char* pct = getenv("SHADOW_T2_DD_PCT");
    if (pct) {
        const long v = strtol(pct, NULL, 10);
        if (v >= 100 && v <= 300) SL_T2_NUM = (uint32_t)v;
    }
    sl_t2_register();
#endif
}
