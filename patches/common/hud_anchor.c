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
} SlHudTitle;

#if defined(SHADOW_LEGACY_GAME_tenchu1)
/* MAIN.EXE: GsSortSprite at 0x80062508 (reads GsOUT_PACKET_P from 0x800C4180 at 0x8006256C).
 * HUD: 0x80049CF0 (ki indicator + health), 0x80049F30 (health digits/bar, via 0x8004A14C),
 * 0x8004A1DC (item box). Gameplay callers measured: 0x80049E54..0x8004A398 only. */
static const SlRange k_hud[] = {{0x80049CF0u, 0x8004A3D4u}};
static const SlHudTitle k_title = {
    "shadow.hud_anchor:tenchu1", 0x80062508u,
    {0x27BDFF50u, 0xAFB00098u, 0x00808021u, 0xAFB300A4u},
    0x800C4180u, k_hud, 1};
#elif defined(SHADOW_LEGACY_GAME_tenchu2)
/* GAME.EXE: sort wrapper at 0x80017888 -> GsSortSprite 0x800703B0 (GsOUT_PACKET_P at
 * 0x800CD430, read at 0x80070414). HUD callers: 0x80054AF0 (ki indicator),
 * 0x80060A88 (item box), 0x80060F64 (digits). Gameplay callers measured: these only. */
static const SlRange k_hud[] = {{0x80054AF0u, 0x80054CA4u}, {0x80060A88u, 0x800610ECu}};
static const SlHudTitle k_title = {
    "shadow.hud_anchor:tenchu2", 0x80017888u,
    {0x30A6FFFFu, 0x8F850620u, 0x27BDFFE8u, 0xAFBF0010u},
    0x800CD430u, k_hud, 2};
#endif

#if defined(SHADOW_LEGACY_GAME_tenchu1) || defined(SHADOW_LEGACY_GAME_tenchu2)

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

static int sl_in_hud(uint32_t ra) {
    for (int i = 0; i < k_title.hud_count; i++)
        if (ra >= k_title.hud[i].lo && ra < k_title.hud[i].hi) return 1;
    return 0;
}

static int sl_hud_wrap(struct CPUState* cpu) {
    const uint32_t ra = cpu->gpr[31];
    /* 4:3, menus (gated to 4:3) and non-HUD callers: decline, the original runs as always. */
    if (psx_mod_widescreen_x_margin() <= 0 || !sl_in_hud(ra) ||
        psx_mod_read_word(ra - 8u) != (0x0C000000u | ((k_title.func & 0x0FFFFFFFu) >> 2))) {
        psx_mod_counter_add("shadow.hud.decline", 1);
        return 0;
    }
    const uint32_t p0 = psx_mod_read_word(k_title.packet_ptr_var);

    func_override_call_original(cpu);

    const uint32_t p1 = psx_mod_read_word(k_title.packet_ptr_var);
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

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_hud_anchor) {
    (void)func_override_add_guarded(k_title.id, k_title.func, sl_hud_wrap, k_title.guard, 4,
                                    FO_CREDIT_SELF);
}

#endif
