/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: widescreen HUD corner anchoring for Tenchu 1 and 2.
 *
 * In native-wide 16:9 the games' HUD keeps its 4:3 screen position, so it sits inset from the
 * wide frame's corners. The framework can translate individual GPU packets to the wide edges
 * (psx_mod_anchor_hud_primitive), but the title must say which packets are HUD. Tenchu draws
 * its HUD with the PsyQ libgs sprite call (GsSortSprite) into the same packet buffer as the
 * world, so no address range separates them; the callers do.
 *
 * Mechanism: a function override WRAPS the sprite call. Every call runs the original code
 * unchanged (func_override_call_original, FO_CREDIT_SELF: the original charges its own guest
 * cycles). Only when widescreen is active and the caller is one of the title's HUD functions
 * (evidence: docs/phase5/HUD_WIDESCREEN.md) do we read the packet-allocator pointer before and
 * after the call and tag each GPU command written in between: left third -> left edge, right
 * third -> right edge, middle -> stays centred. Tagging is host-side presentation state only;
 * guest RAM, registers and timing are untouched, and at 4:3 the wrap always declines.
 *
 * The table is selected per title at compile time (SHADOW_LEGACY_GAME_<id>, set by
 * patches/common/inject.cmake). Each entry is guarded by the routine's first four instruction
 * words, so other executables loaded at the same address are never wrapped.
 *
 * Tenchu 2 Mission Editor gate (2026-11-30, docs/phase5/WIDESCREEN_TENCHU.md): the game's
 * widescreen gate reads GAME.EXE's state word, so Mission Editor missions (TRIAL.EXE) presented
 * 4:3. TRIAL draws its HUD only while a mission is in play, so the TRIAL entry also notes the
 * host VBlank at which a HUD routine last drew, and a world-scene predicate reports "gameplay"
 * while that is recent. Host-side state only; the guest is untouched.
 * Briefing transitions (2026-11-30): GAME.EXE uses the same signal. Its state-word gate let the
 * briefing fly-over panels through wide and flickered on briefing/loading screens, so while
 * GAME.EXE is loaded a native-scene predicate presents 4:3 unless its HUD is being drawn.
 */
#include <stdint.h>

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

typedef struct { uint32_t lo, hi; } SlRange;

typedef struct {
    const char* id;
    uint32_t func;            /* sprite routine to wrap */
    uint32_t guard[4];        /* its first four instruction words */
    uint32_t packet_ptr_var;  /* libgs GsOUT_PACKET_P (packet bump allocator) */
    const SlRange* hud;       /* caller ($ra) ranges that are HUD code */
    int hud_count;
    int marks_scene;          /* 1: a HUD call marks a gameplay frame (editor gate) */
} SlHudTitle;

#if defined(SHADOW_LEGACY_GAME_tenchu1)
/* MAIN.EXE: GsSortSprite at 0x80062508 (reads GsOUT_PACKET_P from 0x800C4180 at 0x8006256C).
 * HUD: 0x80049CF0 (ki indicator + health), 0x80049F30 (health digits/bar, via 0x8004A14C),
 * 0x8004A1DC (item box). Gameplay callers measured: 0x80049E54..0x8004A398 only. */
static const SlRange k_hud_t1[] = {{0x80049CF0u, 0x8004A3D4u}};
static const SlHudTitle k_titles[] = {{
    "shadow.hud_anchor:tenchu1", 0x80062508u,
    {0x27BDFF50u, 0xAFB00098u, 0x00808021u, 0xAFB300A4u},
    0x800C4180u, k_hud_t1, 1, 0}};
#elif defined(SHADOW_LEGACY_GAME_tenchu2)
/* GAME.EXE: sort wrapper at 0x80017888 -> GsSortSprite 0x800703B0 (GsOUT_PACKET_P at
 * 0x800CD430, read at 0x80070414). HUD callers: 0x80054AF0 (ki indicator),
 * 0x80060A88 (item box), 0x80060F64 (digits). Gameplay callers measured: these only.
 * TRIAL.EXE (Mission Editor missions): sort wrapper 0x800182A8 -> GsSortSprite 0x8006A0E8
 * (GsOUT_PACKET_P 0x800CFC50, read at 0x8006A150). Callers measured over the editor route
 * (fn_callers, 2026-11-30): briefing 0x8005CBDC/0x8005F7xx/0x8005F9xx only; gameplay
 * 0x80040E8C/0x80040ED0 (ki + health, fn 0x80040D78), 0x8004BBD0 (mission timer,
 * fn 0x8004BA48), 0x8004BE94..0x8004C074 (item box, fn 0x8004BD68), 0x8004C514/0x8004C53C
 * (digits, fn 0x8004C404). The two wrappers differ in their second word, so neither guard
 * matches the other executable. */
static const SlRange k_hud_game[] = {{0x80054AF0u, 0x80054CA4u}, {0x80060A88u, 0x800610ECu}};
static const SlRange k_hud_trial[] = {{0x80040D78u, 0x80041044u}, {0x8004BA48u, 0x8004BC1Cu},
                                      {0x8004BD68u, 0x8004C58Cu}};
static const SlHudTitle k_titles[] = {
    {"shadow.hud_anchor:tenchu2", 0x80017888u,
     {0x30A6FFFFu, 0x8F850620u, 0x27BDFFE8u, 0xAFBF0010u},
     0x800CD430u, k_hud_game, 2, 1},
    {"shadow.hud_anchor:tenchu2_trial", 0x800182A8u,
     {0x30A6FFFFu, 0x8F850730u, 0x27BDFFE8u, 0xAFBF0010u},
     0x800CFC50u, k_hud_trial, 3, 1}};
#endif

#if defined(SHADOW_LEGACY_GAME_tenchu1) || defined(SHADOW_LEGACY_GAME_tenchu2)

/* Host VBlank clock and the VBlank at which a scene-marking HUD routine last drew. */
static uint32_t s_vblank = 0;
static uint32_t s_hud_seen = 0;
static int s_hud_seen_valid = 0;
#define SL_SCENE_HOLD_VBLANKS 12u   /* HUD redraws every game frame (2 VBlanks); 0.2 s grace */

/* GP0 words for one command starting with word w, or 0 to stop walking (unknown/variable). */
static int sl_gp0_words(uint32_t w) {
    const uint32_t op = w >> 24;
    if (op >= 0x20u && op <= 0x3Fu) {           /* polygon */
        const int verts = (op & 0x08u) ? 4 : 3;
        const int tex = (op & 0x04u) ? 1 : 0;
        const int gour = (op & 0x10u) ? 1 : 0;
        return 1 + verts * (1 + tex) + (gour ? verts - 1 : 0);
    }
    if (op >= 0x40u && op <= 0x5Fu) {           /* line; polylines are variable-length */
        if (op & 0x08u) return 0;
        return (op & 0x10u) ? 4 : 3;
    }
    if (op >= 0x60u && op <= 0x7Fu) {           /* rectangle */
        const int tex = (op & 0x04u) ? 1 : 0;
        const int variable = ((op >> 3) & 3u) == 0;
        return 2 + tex + (variable ? 1 : 0);
    }
    if (op == 0x00u || op == 0x01u || (op >= 0xE1u && op <= 0xE6u)) return 1;
    if (op == 0x02u) return 3;
    return 0;
}

/* Horizontal extent of one drawing command (guest coordinates, drawing-offset relative). */
static int sl_cmd_x_extent(uint32_t c, uint32_t word, int32_t* lo, int32_t* hi) {
    const uint32_t op = word >> 24;
    if (op >= 0x20u && op <= 0x3Fu) {
        const int verts = (op & 0x08u) ? 4 : 3;
        const int tex = (op & 0x04u) ? 1 : 0;
        const int gour = (op & 0x10u) ? 1 : 0;
        uint32_t idx = 1;
        for (int v = 0; v < verts; v++) {
            const int32_t x = (int16_t)(psx_mod_read_word(c + idx * 4u) & 0xFFFFu);
            if (x < *lo) *lo = x;
            if (x > *hi) *hi = x;
            idx += 1u + (uint32_t)tex + ((gour && v < verts - 1) ? 1u : 0u);
        }
        return 1;
    }
    if (op >= 0x60u && op <= 0x7Fu) {
        const int tex = (op & 0x04u) ? 1 : 0;
        const uint32_t sz = (op >> 3) & 3u;
        const int32_t x = (int16_t)(psx_mod_read_word(c + 4u) & 0xFFFFu);
        int32_t w = sz == 1u ? 1 : sz == 2u ? 8 : sz == 3u ? 16
                  : (int32_t)(psx_mod_read_word(c + (2u + (uint32_t)tex) * 4u) & 0x3FFu);
        if (x < *lo) *lo = x;
        if (x + w > *hi) *hi = x + w;
        return 1;
    }
    return 0;
}

static int sl_in_hud(const SlHudTitle* t, uint32_t ra) {
    for (int i = 0; i < t->hud_count; i++)
        if (ra >= t->hud[i].lo && ra < t->hud[i].hi) return 1;
    return 0;
}

static int sl_hud_wrap(const SlHudTitle* t, struct CPUState* cpu) {
    const uint32_t ra = cpu->gpr[31];
    const int hud = sl_in_hud(t, ra) &&
                    psx_mod_read_word(ra - 8u) == (0x0C000000u | ((t->func & 0x0FFFFFFFu) >> 2));
    if (hud && t->marks_scene) {
        s_hud_seen = s_vblank;
        s_hud_seen_valid = 1;
    }
    /* 4:3, menus (gated to 4:3) and non-HUD callers: decline, the original runs as always. */
    if (psx_mod_widescreen_x_margin() <= 0 || !hud) {
        psx_mod_counter_add("shadow.hud.decline", 1);
        return 0;
    }
    const uint32_t p0 = psx_mod_read_word(t->packet_ptr_var);

    func_override_call_original(cpu);

    const uint32_t p1 = psx_mod_read_word(t->packet_ptr_var);
    if (p1 <= p0 || p1 - p0 > 0x400u) {         /* nothing written, or not a plain bump */
        psx_mod_counter_add("shadow.hud.no_packets", 1);
        return 1;
    }
    /* Pass 1: the drawing commands this call wrote, and their combined horizontal extent
     * (coordinates are relative to the libgs drawing offset, the screen centre). One edge per
     * call keeps a multi-command sprite together. */
    uint32_t cmds[16];
    int n_cmds = 0;
    int32_t lo = 0x7FFFFFFF, hi = -0x7FFFFFFF;
    for (uint32_t a = p0; a < p1 && n_cmds < 16;) {
        const uint32_t n = psx_mod_read_word(a) >> 24;
        if (n == 0u || n > 16u) break;
        uint32_t c = a + 4u;
        const uint32_t end = a + 4u + n * 4u;
        while (c < end && n_cmds < 16) {
            const uint32_t word = psx_mod_read_word(c);
            const int size = sl_gp0_words(word);
            if (size <= 0) break;
            if (sl_cmd_x_extent(c, word, &lo, &hi)) cmds[n_cmds++] = c;
            c += (uint32_t)size * 4u;
        }
        a = end;
    }
    if (n_cmds == 0) {
        psx_mod_counter_add("shadow.hud.no_commands", 1);
        return 1;
    }
    uint32_t dw = psx_mod_display_width();
    if (dw == 0u || dw > 1024u) dw = 320u;
    const int32_t third = (int32_t)(dw / 6u);
    const int32_t cx2 = lo + hi;                 /* twice the centre */
    const int edge = cx2 < -2 * third ? -1 : cx2 > 2 * third ? 1 : 0;
    /* Pass 2: tag each command (the framework keys on the word before the GP0 command). */
    for (int i = 0; i < n_cmds; i++) psx_mod_anchor_hud_primitive(cmds[i] - 4u, edge);
    const int tagged = n_cmds;
    psx_mod_counter_add(edge < 0 ? "shadow.hud.left" : edge > 0 ? "shadow.hud.right"
                                                                 : "shadow.hud.centre",
                        (uint32_t)tagged);
    return 1;
}

static int sl_hud_wrap_0(struct CPUState* cpu) { return sl_hud_wrap(&k_titles[0], cpu); }
#if defined(SHADOW_LEGACY_GAME_tenchu2)
static int sl_hud_wrap_1(struct CPUState* cpu) { return sl_hud_wrap(&k_titles[1], cpu); }

/* Gameplay = a HUD routine drew within the last SL_SCENE_HOLD_VBLANKS (GAME or TRIAL). */
static int sl_hud_recent(void) {
    return s_hud_seen_valid && s_vblank - s_hud_seen <= SL_SCENE_HOLD_VBLANKS;
}

/* Native-wide consults the world-scene predicate before the title's state-word gate: nonzero
 * presents wide. Pure (no guest access). */
static int sl_world_scene(void) { return sl_hud_recent(); }

/* Native-scene predicate (checked first of all): nonzero forces 4:3. While GAME.EXE is loaded
 * and its HUD is not being drawn (briefing text, the fly-over panels, loading screens) the frame
 * is presented 4:3. GAME's state-word gate could not separate the fly-overs from gameplay and
 * flickered (its word is a stack slot, rewritten within a frame). Reads two code words. */
int menu_budget_active(void);   /* menu_budget.c: MENU.EXE (intro, menus) is running */
static int sl_native_scene(void) {
    if (menu_budget_active()) return 1;   /* 4:3 art; skips the widescreen work on those screens */
    const SlHudTitle* g = &k_titles[0];
    if (psx_mod_read_word(g->func) != g->guard[0] || psx_mod_read_word(g->func + 4u) != g->guard[1])
        return 0;   /* not GAME.EXE: defer */
    return !sl_hud_recent();
}

/* Host clock for the editor gate (package shadow.widescreen; host state only). The runtime
 * clears the world-scene predicate at every session start, so activation installs it. */
static void sl_vblank(void) { s_vblank++; }
void gpu_ws_set_native_scene_predicate(int (*predicate)(void));   /* runtime gpu.h */
static void sl_ws_editor_activate(void) {
    s_hud_seen_valid = 0;
    psx_mod_set_world_scene_predicate(sl_world_scene);
    gpu_ws_set_native_scene_predicate(sl_native_scene);
    psx_mod_counter_add("shadow.ws_editor.activated", 1);
}
#endif

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_hud_anchor) {
    (void)func_override_add_guarded(k_titles[0].id, k_titles[0].func, sl_hud_wrap_0,
                                    k_titles[0].guard, 4, FO_CREDIT_SELF);
#if defined(SHADOW_LEGACY_GAME_tenchu2)
    (void)func_override_add_guarded(k_titles[1].id, k_titles[1].func, sl_hud_wrap_1,
                                    k_titles[1].guard, 4, FO_CREDIT_SELF);
    (void)psx_mod_register_activation_plugin("shadow.ws_editor", sl_ws_editor_activate);
    (void)psx_mod_register_vblank_plugin("shadow.ws_editor", sl_vblank);
#endif
}

#endif
