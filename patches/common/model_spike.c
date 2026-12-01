/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Phase 6 R5a research spike (Tenchu 1 only; inert unless SHADOW_MODEL_SPIKE is set; never set
 * by the launcher). Proves the entry point a replacement-model system would use:
 *
 *   MAIN.EXE 0x80016E18.. loops over a character's rigid parts (count at obj+0x64, part
 *   pointer list at obj+0x68). For each visible part it builds the part's world matrix
 *   (0x80064978), loads it into the GTE (0x80063244: SetRotMatrix + SetTransMatrix) and calls
 *   0x8005B3A0(part+0x64, GsOT*, z offset), which sorts the part's primitives into the
 *   ordering table. At that call ($ra = 0x80016E64) s2 = character object, s1 = part index.
 *
 * SHADOW_MODEL_SPIKE=survey            count parts drawn per character (mod_counters)
 * SHADOW_MODEL_SPIKE=hide:OBJ:MASK     skip parts in MASK (hex bit mask) of character OBJ (hex)
 * SHADOW_MODEL_SPIKE=inject:OBJ:MASK   as hide, and draw a test triangle in each skipped part's
 *                                      own space instead (projected with the GTE matrix the game
 *                                      just loaded, linked into the game's ordering table from
 *                                      a mod GPU-DMA arena)
 * Changes guest RAM (OT links) when hiding/injecting: experiments only, replays will diverge.
 */
#if defined(SHADOW_LEGACY_GAME_tenchu1)
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

static int s_mode = 0;               /* 0 off, 1 survey, 2 hide, 3 inject */
static uint32_t s_obj = 0, s_mask = 0;
static uint32_t s_arena = 0, s_off = 0;
#define SPIKE_ARENA 65536u
static uint32_t s_seen[8];
static int s_nseen = 0;
static const char* const kObjNames[8] = {
    "shadow.model.obj0", "shadow.model.obj1", "shadow.model.obj2", "shadow.model.obj3",
    "shadow.model.obj4", "shadow.model.obj5", "shadow.model.obj6", "shadow.model.obj7"};

static int32_t s16(uint32_t v) { return (int32_t)(int16_t)(v & 0xFFFFu); }

/* Project a part-space point with the GTE state the game loaded (RT Q12, TR, H, OFX/OFY Q16). */
static int project(const struct CPUState* cpu, int32_t vx, int32_t vy, int32_t vz,
                   int32_t* sx, int32_t* sy, int32_t* sz) {
    const uint32_t* c = cpu->gte_ctrl;
    const int32_t r11 = s16(c[0]), r12 = s16(c[0] >> 16), r13 = s16(c[1]), r21 = s16(c[1] >> 16);
    const int32_t r22 = s16(c[2]), r23 = s16(c[2] >> 16), r31 = s16(c[3]), r32 = s16(c[3] >> 16);
    const int32_t r33 = s16(c[4]);
    const int64_t x = (((int64_t)r11 * vx + (int64_t)r12 * vy + (int64_t)r13 * vz) >> 12) + (int32_t)c[5];
    const int64_t y = (((int64_t)r21 * vx + (int64_t)r22 * vy + (int64_t)r23 * vz) >> 12) + (int32_t)c[6];
    const int64_t z = (((int64_t)r31 * vx + (int64_t)r32 * vy + (int64_t)r33 * vz) >> 12) + (int32_t)c[7];
    if (z < 16) return 0;
    const int64_t h = (int64_t)(c[26] & 0xFFFFu);
    *sx = (int32_t)(((int64_t)(int32_t)c[24] + ((h * x) << 16) / z) >> 16);
    *sy = (int32_t)(((int64_t)(int32_t)c[25] + ((h * y) << 16) / z) >> 16);
    *sz = (int32_t)z;
    return *sx > -1024 && *sx < 1024 && *sy > -1024 && *sy < 1024;
}

static void inject(struct CPUState* cpu, uint32_t part) {
    /* A tall diamond (two triangles) in part space, coloured by part index. */
    static const int32_t v[4][3] = {{0, -140, 0}, {60, 0, 0}, {0, 140, 0}, {-60, 0, 0}};
    int32_t sx[4], sy[4], sz[4];
    for (int i = 0; i < 4; i++)
        if (!project(cpu, v[i][0], v[i][1], v[i][2], &sx[i], &sy[i], &sz[i])) return;
    const uint32_t ot = cpu->gpr[5];                      /* GsOT* */
    const uint32_t len = psx_mod_read_word(ot) & 0x1Fu, org = psx_mod_read_word(ot + 4u);
    if (len < 1u || len > 14u || org < 0x80000000u || org >= 0x80200000u) return;
    const uint32_t n = 1u << len, base = cpu->gpr[6] & 0xFFFFu;   /* entries, z offset */
    int32_t zi = (sz[0] + sz[1] + sz[2] + sz[3]) / 4;
    uint32_t k = (uint32_t)(zi >> (14 - (int)len));
    if (base + k >= n) k = n - 1u - (base < n ? base : n - 1u);
    const uint32_t slot = org + 4u * (base + k);
    const uint32_t col = (part * 37u % 255u) | ((255u - part * 17u % 255u) << 8) | (0xC0u << 16);
    for (int t = 0; t < 2; t++) {
        if (s_off + 20u > SPIKE_ARENA) s_off = 0;
        const uint32_t p = s_arena + s_off;
        s_off += 20u;
        const int a = 0, b = t ? 2 : 1, c = t ? 3 : 2;
        psx_mod_write_word(p + 4u, 0x20000000u | col);                       /* flat triangle */
        psx_mod_write_word(p + 8u, ((uint32_t)(sy[a] & 0xFFFF) << 16) | (uint32_t)(sx[a] & 0xFFFF));
        psx_mod_write_word(p + 12u, ((uint32_t)(sy[b] & 0xFFFF) << 16) | (uint32_t)(sx[b] & 0xFFFF));
        psx_mod_write_word(p + 16u, ((uint32_t)(sy[c] & 0xFFFF) << 16) | (uint32_t)(sx[c] & 0xFFFF));
        const uint32_t prev = psx_mod_read_word(slot);
        psx_mod_write_word(p, (4u << 24) | (prev & 0x00FFFFFFu));             /* tag: 4 words, next */
        psx_mod_write_word(slot, (prev & 0xFF000000u) | (p & 0x00FFFFFFu));
    }
    psx_mod_counter_add("shadow.model.injected", 1);
}

static int sl_part_draw(struct CPUState* cpu) {
    if (cpu->gpr[31] != 0x80016E64u) return 0;            /* not the character part loop */
    const uint32_t obj = cpu->gpr[18], part = cpu->gpr[17] & 0xFFFFu;
    psx_mod_counter_add("shadow.model.parts", 1);
    int known = 0;
    for (int i = 0; i < s_nseen; i++) known |= s_seen[i] == obj;
    if (!known && s_nseen < 8) { psx_mod_counter_add(kObjNames[s_nseen], obj); s_seen[s_nseen++] = obj; }
    if (s_mode >= 2 && obj == s_obj && part < 32u && ((s_mask >> part) & 1u)) {
        psx_mod_counter_add("shadow.model.hidden", 1);
        if (s_mode == 3 && s_arena) inject(cpu, part);
        return 1;                                         /* handled: the original part is not drawn */
    }
    return 0;
}

static void sl_spike_activate(void) {
    if (s_mode == 3 && !s_arena) {
        s_arena = psx_mod_alloc_gpu_dma_memory(SPIKE_ARENA, 4u);
        psx_mod_counter_add(s_arena ? "shadow.model.arena" : "shadow.model.arena_failed", 1);
    }
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_model_spike) {
    const char* e = getenv("SHADOW_MODEL_SPIKE");
    (void)psx_mod_register_activation_plugin("shadow.model_spike", sl_spike_activate);
    if (!e || !e[0]) return;
    if (!strncmp(e, "survey", 6)) s_mode = 1;
    else if (!strncmp(e, "hide:", 5)) s_mode = 2;
    else if (!strncmp(e, "inject:", 7)) s_mode = 3;
    if (s_mode >= 2) {
        const char* p = strchr(e, ':') + 1;
        char* q = NULL;
        s_obj = (uint32_t)strtoul(p, &q, 16);
        if (q && *q == ':') s_mask = (uint32_t)strtoul(q + 1, NULL, 16);
    }
    if (!s_mode) return;
    static const uint32_t guard[4] = {0x27BDFFF0u, 0xAFBF0008u, 0xAFB0000Cu, 0x8C840008u};
    if (func_override_add_guarded("shadow.model:part_draw", 0x8005B3A0u, sl_part_draw, guard, 4,
                                  FO_CREDIT_SELF) < 0)
        psx_mod_counter_add("shadow.model.register_failed", 1);
}
#endif
