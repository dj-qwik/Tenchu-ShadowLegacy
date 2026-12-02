/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Remastered replacement models (Phase 6 R6b; docs/phase6/ASSET_PIPELINE_FEASIBILITY.md).
 * Tenchu 1 only. Inert unless SHADOW_MODEL_PACK names a folder of SLM files (built by
 * tools/shadow.py packs build from glTF models).
 *
 * Guest-invisible by design: the game draws every character exactly as on the PS1 (its code,
 * RAM, ordering table, packet buffer and CPU cycles are untouched), and the swap happens on the
 * host side when the GPU renders:
 *  1. Recording. A guarded wrap of the part draw routine (MAIN.EXE 0x8005B3A0, called from the
 *     character part loop with $ra = 0x80016E64, s2 = character, s1 = part) calls the original
 *     and notes the range of the game's packet buffer it filled (pointer at 0x800C4180 before
 *     and after) together with the part's GTE matrix and projection (already loaded by the
 *     game for that part). Characters are recognised by fingerprint: the vertex count of each
 *     part's mesh, which the pack's SLM files carry (computed from the player's disc data).
 *  2. Swapping. Link-time wraps: pgxp_get_precise_vertex() sees every 3D vertex's packet
 *     address; if it lies in a replaced part's range, the triangle being prepared is marked
 *     (latched at gr_set_precise_triangle) and its gr_draw_*_triangle call is dropped. The first
 *     dropped triangle of a range draws the whole replacement part instead: our triangles,
 *     projected with the recorded matrix, sorted back to front, with exact sub-pixel positions,
 *     PGXP depth and perspective-correct UVs, opaque, using the game's own textures (texture
 *     page / palette from the SLM) or a flat colour.
 * Needs PGXP geometry correction (the launcher arms it with this option): without it the
 * vertex lookup never runs and nothing is replaced (the originals stay).
 */
#if defined(SHADOW_LEGACY_GAME_tenchu1)
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#endif

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

/* ---- pack (SLM v2) ---- */
typedef struct { float v[3][3]; uint8_t uv[3][2]; uint16_t tsb, cba; uint8_t rgb[3], flags; } MrTri;
typedef struct { MrTri* t; uint32_t n; } MrPart;
typedef struct { uint32_t nparts; uint16_t fp[32]; MrPart part[32]; char name[64]; } MrModel;
#define MR_MAX_MODELS 64
static MrModel s_models[MR_MAX_MODELS];
static int s_nmodels = 0, s_on = 0;

static int mr_load_file(const char* path, const char* name) {
    if (s_nmodels >= MR_MAX_MODELS) return 0;
    FILE* f = fopen(path, "rb");
    if (!f) return 0;
    MrModel* m = &s_models[s_nmodels];
    memset(m, 0, sizeof *m);
    char magic[4];
    uint32_t parts = 0;
    int ok = fread(magic, 1, 4, f) == 4 && !memcmp(magic, "SLM2", 4) && fread(&parts, 4, 1, f) == 1 &&
             parts >= 1 && parts <= 32 && fread(m->fp, 2, parts, f) == parts;
    if (ok && (parts & 1)) { uint16_t pad; ok = fread(&pad, 2, 1, f) == 1; }
    for (uint32_t p = 0; ok && p < parts; p++) {
        uint32_t n = 0;
        ok = fread(&n, 4, 1, f) == 1 && n < 100000u;
        if (!ok) break;
        m->part[p].t = (MrTri*)calloc(n ? n : 1, sizeof(MrTri));
        m->part[p].n = n;
        for (uint32_t i = 0; ok && i < n; i++) {
            uint8_t r[32];
            ok = fread(r, 1, 32, f) == 32;
            MrTri* t = &m->part[p].t[i];
            for (int k = 0; k < 3; k++) {
                int16_t c[3];
                memcpy(c, r + 8 * k, 6);
                t->v[k][0] = c[0]; t->v[k][1] = c[1]; t->v[k][2] = c[2];
                t->uv[k][0] = r[8 * k + 6]; t->uv[k][1] = r[8 * k + 7];
            }
            memcpy(&t->tsb, r + 24, 2); memcpy(&t->cba, r + 26, 2);
            t->rgb[0] = r[28]; t->rgb[1] = r[29]; t->rgb[2] = r[30]; t->flags = r[31];
        }
    }
    fclose(f);
    if (!ok) return 0;
    m->nparts = parts;
    snprintf(m->name, sizeof m->name, "%s", name);
    s_nmodels++;
    return 1;
}

static void mr_load_pack(const char* dir) {
#ifdef _WIN32
    char pat[1024];
    snprintf(pat, sizeof pat, "%s\\*.slm", dir);
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        char path[1200];
        snprintf(path, sizeof path, "%s\\%s", dir, fd.cFileName);
        if (mr_load_file(path, fd.cFileName)) psx_mod_counter_add("shadow.models.loaded", 1);
        else psx_mod_counter_add("shadow.models.load_failed", 1);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
#else
    (void)dir;
#endif
}

/* ---- character recognition (fingerprint = per-part mesh vertex counts) ---- */
typedef struct { uint32_t obj, part0_tmd; int model; } MrObj;
static MrObj s_objs[32];
static int s_nobjs = 0;

static int mr_model_for(uint32_t obj) {
    const uint32_t lst = psx_mod_read_word(obj + 0x68u);
    const uint32_t p0 = psx_mod_read_word(lst);
    const uint32_t tmd0 = psx_mod_read_word(p0 + 0x64u + 8u);
    for (int i = 0; i < s_nobjs; i++)
        if (s_objs[i].obj == obj && s_objs[i].part0_tmd == tmd0) return s_objs[i].model;
    const uint32_t n = psx_mod_read_half(obj + 0x64u);
    int found = -1;
    for (int m = 0; m < s_nmodels && found < 0; m++) {
        if (s_models[m].nparts != n) continue;
        int same = 1;
        for (uint32_t k = 0; k < n && same; k++) {
            const uint32_t part = psx_mod_read_word(lst + 4u * k);
            const uint32_t tmd = psx_mod_read_word(part + 0x64u + 8u);
            same = psx_mod_read_word(tmd + 4u) == s_models[m].fp[k];
        }
        if (same) found = m;
    }
    MrObj* o = &s_objs[s_nobjs < 32 ? s_nobjs++ : (int)(obj % 32u)];
    o->obj = obj; o->part0_tmd = tmd0; o->model = found;
    psx_mod_counter_add(found >= 0 ? "shadow.models.matched" : "shadow.models.unmatched", 1);
    return found;
}

/* ---- recorded part draws ---- */
typedef struct {
    uint32_t lo, hi;                  /* packet buffer range the game filled */
    uint32_t hash;                    /* FNV-1a of those packet words when recorded */
    int checked;                      /* 0 not yet, 1 still the same packets, -1 reused since */
    uint32_t epoch;                   /* game frame (counted by part draws) it was recorded in */
    int model, part, emitted;
    int32_t rt[9], tr[3], h, ofx, ofy;
} MrRange;
#define MR_RANGES 128
static MrRange s_rng[MR_RANGES];
static uint32_t s_rng_next = 0, s_lo_all = 0xFFFFFFFFu, s_hi_all = 0;
/* Game frames, counted without any guest hook: a new frame starts when a (character, part)
 * already drawn in the current one is drawn again. The packet buffer is double-buffered, so
 * only ranges of the current and the previous frame can still describe live packets. */
static uint32_t s_epoch = 1;
static uint32_t s_seen_obj[64], s_seen_part[64];
static int s_nseen = 0;

static void mr_note_epoch(uint32_t obj, uint32_t part) {
    for (int i = 0; i < s_nseen; i++)
        if (s_seen_obj[i] == obj && s_seen_part[i] == part) { s_epoch++; s_nseen = 0; break; }
    if (s_nseen < 64) { s_seen_obj[s_nseen] = obj; s_seen_part[s_nseen] = part; s_nseen++; }
}

static int32_t s16v(uint32_t v) { return (int32_t)(int16_t)(v & 0xFFFFu); }

/* The packet buffer is double-buffered by the game, so a range recorded two frames ago covers
 * memory that now holds other primitives (a sword, a wall). A range is trusted only while its
 * packet words are unchanged since recording (checked once, when the GPU first reaches it). */
static uint32_t mr_hash(uint32_t lo, uint32_t hi) {
    uint32_t h = 2166136261u;
    for (uint32_t a = lo; a < hi; a += 4u) { h ^= psx_mod_read_word(a); h *= 16777619u; }
    return h;
}

static int mr_part_draw(struct CPUState* cpu) {
    if (cpu->gpr[31] != 0x80016E64u || !s_nmodels) return 0;          /* original runs */
    const uint32_t obj = cpu->gpr[18], part = cpu->gpr[17] & 0xFFFFu;
    const int model = mr_model_for(obj);
    if (model < 0 || part >= s_models[model].nparts) return 0;
    const uint32_t* c = cpu->gte_ctrl;
    MrRange r;
    r.model = model; r.part = (int)part; r.emitted = 0;
    r.rt[0] = s16v(c[0]); r.rt[1] = s16v(c[0] >> 16); r.rt[2] = s16v(c[1]); r.rt[3] = s16v(c[1] >> 16);
    r.rt[4] = s16v(c[2]); r.rt[5] = s16v(c[2] >> 16); r.rt[6] = s16v(c[3]); r.rt[7] = s16v(c[3] >> 16);
    r.rt[8] = s16v(c[4]);
    r.tr[0] = (int32_t)c[5]; r.tr[1] = (int32_t)c[6]; r.tr[2] = (int32_t)c[7];
    r.ofx = (int32_t)c[24]; r.ofy = (int32_t)c[25]; r.h = (int32_t)(c[26] & 0xFFFFu);
    r.lo = psx_mod_read_word(0x800C4180u);
    func_override_call_original(cpu);                                 /* the game draws as always */
    r.hi = psx_mod_read_word(0x800C4180u);
    if (r.hi > r.lo && r.hi - r.lo < 0x10000u) {
        r.hash = mr_hash(r.lo, r.hi);
        r.checked = 0;
        mr_note_epoch(obj, part);
        r.epoch = s_epoch;
        s_rng[s_rng_next++ % MR_RANGES] = r;
        if ((r.lo & 0x1FFFFFFFu) < s_lo_all) s_lo_all = r.lo & 0x1FFFFFFFu;
        if ((r.hi & 0x1FFFFFFFu) > s_hi_all) s_hi_all = r.hi & 0x1FFFFFFFu;
        psx_mod_counter_add("shadow.models.parts_recorded", 1);
    }
    return 1;
}

static MrRange* mr_find(uint32_t addr) {
    const uint32_t a = addr & 0x1FFFFFFFu;
    if (a < s_lo_all || a >= s_hi_all) return NULL;
    for (uint32_t k = 0; k < MR_RANGES && k < s_rng_next; k++) {
        MrRange* r = &s_rng[(s_rng_next - 1u - k) % MR_RANGES];   /* most recent first */
        if (a >= (r->lo & 0x1FFFFFFFu) && a < (r->hi & 0x1FFFFFFFu)) {
            if (r->epoch + 1u < s_epoch) return NULL;   /* two frames old: that buffer was reused */
            if (r->checked == 0) {
                r->checked = mr_hash(r->lo, r->hi) == r->hash ? 1 : -1;
                if (r->checked < 0) psx_mod_counter_add("shadow.models.stale_ranges", 1);
            }
            return r->checked > 0 ? r : NULL;     /* newest range here was reused: not ours */
        }
    }
    return NULL;
}

/* ---- facade wraps ---- */
extern int __real_pgxp_get_precise_vertex(uint32_t addr, uint32_t packet_word, int32_t int_x, int32_t int_y,
                                          int32_t* x16, int32_t* y16, uint16_t* sz);
extern void __real_gr_set_precise_triangle(int e, int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2);
extern void gr_set_depth_triangle(int e, float z0, float z1, float z2);           /* not wrapped */
extern void gr_set_perspective_triangle(int e, float q0, float q1, float q2);    /* not wrapped */
extern void __real_gr_set_semi_transparency(int enabled, int mode);
extern void __real_gr_set_texture_window(uint32_t raw);
extern void __real_gr_draw_flat_triangle(int x0, int y0, int x1, int y1, int x2, int y2, uint16_t color);
extern void __real_gr_draw_gouraud_triangle(int x0, int y0, uint16_t c0, int x1, int y1, uint16_t c1,
                                            int x2, int y2, uint16_t c2);
extern void __real_gr_draw_textured_triangle(int x0, int y0, int u0, int v0, int x1, int y1, int u1, int v1,
                                             int x2, int y2, int u2, int v2, uint16_t clut_x, uint16_t clut_y,
                                             uint16_t texpage);
extern void __real_gr_draw_shaded_textured_triangle(int x0, int y0, int u0, int v0, uint32_t c0,
                                                    int x1, int y1, int u1, int v1, uint32_t c1,
                                                    int x2, int y2, int u2, int v2, uint32_t c2,
                                                    uint16_t clut_x, uint16_t clut_y, uint16_t texpage, int raw);

static MrRange* s_pending = NULL;   /* set by a vertex lookup of the triangle being prepared */
static MrRange* s_skip = NULL;      /* latched for the next gr_draw_*_triangle */
static int s_raw_n = 0;             /* vertex lookups since the last latch */
static int32_t s_raw_x = 0, s_raw_y = 0, s_skip_raw_x = 0, s_skip_raw_y = 0;   /* first vertex, packet coords */
static int s_semi_e = 0, s_semi_m = 0;
static uint32_t s_texwin = 0;

int __wrap_pgxp_get_precise_vertex(uint32_t addr, uint32_t packet_word, int32_t int_x, int32_t int_y,
                                   int32_t* x16, int32_t* y16, uint16_t* sz) {
    if (s_on && addr != 0xFFFFFFFFu) {
        if (s_raw_n++ == 0) { s_raw_x = int_x; s_raw_y = int_y; }
        MrRange* r = mr_find(addr);
        if (r) s_pending = r;
    }
    return __real_pgxp_get_precise_vertex(addr, packet_word, int_x, int_y, x16, y16, sz);
}

void __wrap_gr_set_precise_triangle(int e, int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2) {
    s_skip = s_pending;
    s_skip_raw_x = s_raw_x; s_skip_raw_y = s_raw_y;
    s_pending = NULL;
    s_raw_n = 0;
    __real_gr_set_precise_triangle(e, x0, y0, x1, y1, x2, y2);
}

void __wrap_gr_set_semi_transparency(int enabled, int mode) {
    s_semi_e = enabled; s_semi_m = mode;
    __real_gr_set_semi_transparency(enabled, mode);
}

void __wrap_gr_set_texture_window(uint32_t raw) {
    s_texwin = raw;
    __real_gr_set_texture_window(raw);
}

typedef struct { float sx[3], sy[3], z[3], depth; const MrTri* t; } MrOut;
static MrOut* s_out = NULL;
static uint32_t s_out_cap = 0;

static int mr_cmp(const void* a, const void* b) {
    const float da = ((const MrOut*)a)->depth, db = ((const MrOut*)b)->depth;
    return da < db ? 1 : da > db ? -1 : 0;                 /* far first */
}

static uint16_t bgr15(const uint8_t rgb[3]) {
    return (uint16_t)((rgb[0] >> 3) | ((rgb[1] >> 3) << 5) | ((rgb[2] >> 3) << 10));
}

static void mr_emit(MrRange* r, int offx, int offy) {
    const MrPart* p = &s_models[r->model].part[r->part];
    if (p->n > s_out_cap) {
        free(s_out);
        s_out_cap = p->n + 256u;
        s_out = (MrOut*)malloc(s_out_cap * sizeof(MrOut));
        if (!s_out) { s_out_cap = 0; return; }
    }
    uint32_t n = 0;
    /* screen = GTE offset + projection, plus the GPU drawing offset the game's packets get */
    const float ofx = (float)r->ofx / 65536.0f + (float)offx, ofy = (float)r->ofy / 65536.0f + (float)offy;
    const float h = (float)r->h;
    for (uint32_t i = 0; i < p->n; i++) {
        const MrTri* t = &p->t[i];
        MrOut* o = &s_out[n];
        int ok = 1;
        for (int k = 0; k < 3 && ok; k++) {
            const float vx = t->v[k][0], vy = t->v[k][1], vz = t->v[k][2];
            const float x = (r->rt[0] * vx + r->rt[1] * vy + r->rt[2] * vz) / 4096.0f + (float)r->tr[0];
            const float y = (r->rt[3] * vx + r->rt[4] * vy + r->rt[5] * vz) / 4096.0f + (float)r->tr[1];
            const float z = (r->rt[6] * vx + r->rt[7] * vy + r->rt[8] * vz) / 4096.0f + (float)r->tr[2];
            if (z < 32.0f) { ok = 0; break; }
            o->sx[k] = ofx + h * x / z;
            o->sy[k] = ofy + h * y / z;
            o->z[k] = z > 65535.0f ? 65535.0f : z;
            ok = fabsf(o->sx[k]) < 2000.0f && fabsf(o->sy[k]) < 2000.0f;
        }
        if (!ok) continue;
        o->depth = o->z[0] + o->z[1] + o->z[2];
        o->t = t;
        n++;
    }
    qsort(s_out, n, sizeof(MrOut), mr_cmp);
    __real_gr_set_semi_transparency(0, s_semi_m);
    __real_gr_set_texture_window(0);
    for (uint32_t i = 0; i < n; i++) {
        const MrOut* o = &s_out[i];
        const MrTri* t = o->t;
        int ix[3], iy[3];
        int32_t fx[3], fy[3];
        float q[3], qmax = 0.0f;
        for (int k = 0; k < 3; k++) {
            ix[k] = (int)lrintf(o->sx[k]); iy[k] = (int)lrintf(o->sy[k]);
            fx[k] = (int32_t)lrintf(o->sx[k] * 65536.0f); fy[k] = (int32_t)lrintf(o->sy[k] * 65536.0f);
            q[k] = 1.0f / o->z[k];
            if (q[k] > qmax) qmax = q[k];
        }
        gr_set_depth_triangle(1, o->z[0], o->z[1], o->z[2]);
        __real_gr_set_precise_triangle(1, fx[0], fy[0], fx[1], fy[1], fx[2], fy[2]);
        if (t->flags & 1u) {
            gr_set_perspective_triangle(1, q[0] / qmax, q[1] / qmax, q[2] / qmax);
            const uint32_t col = t->rgb[0] | ((uint32_t)t->rgb[1] << 8) | ((uint32_t)t->rgb[2] << 16);   /* PS1 modulation, 0x80 = 1.0 */
            __real_gr_draw_shaded_textured_triangle(ix[0], iy[0], t->uv[0][0], t->uv[0][1], col,
                                                    ix[1], iy[1], t->uv[1][0], t->uv[1][1], col,
                                                    ix[2], iy[2], t->uv[2][0], t->uv[2][1], col,
                                                    (uint16_t)((t->cba & 0x3Fu) * 16u), (uint16_t)(t->cba >> 6),
                                                    t->tsb, 0);
        } else {
            gr_set_perspective_triangle(0, 0.0f, 0.0f, 0.0f);
            const uint16_t c = bgr15(t->rgb);
            __real_gr_draw_gouraud_triangle(ix[0], iy[0], c, ix[1], iy[1], c, ix[2], iy[2], c);
        }
    }
    gr_set_perspective_triangle(0, 0.0f, 0.0f, 0.0f);
    __real_gr_set_semi_transparency(s_semi_e, s_semi_m);
    __real_gr_set_texture_window(s_texwin);
    psx_mod_counter_add("shadow.models.tris_drawn", n);
}

/* Drop a marked original triangle; the first one of its part draws the replacement. x0/y0:
 * the original's first vertex as drawn, so drawn minus packet coordinates = drawing offset. */
static int mr_take(int x0, int y0) {
    MrRange* r = s_skip;
    s_skip = NULL;
    if (!r) return 0;
    if (!r->emitted) { r->emitted = 1; mr_emit(r, x0 - s_skip_raw_x, y0 - s_skip_raw_y); }
    return 1;
}

void __wrap_gr_draw_flat_triangle(int x0, int y0, int x1, int y1, int x2, int y2, uint16_t color) {
    if (mr_take(x0, y0)) return;
    __real_gr_draw_flat_triangle(x0, y0, x1, y1, x2, y2, color);
}
void __wrap_gr_draw_gouraud_triangle(int x0, int y0, uint16_t c0, int x1, int y1, uint16_t c1,
                                     int x2, int y2, uint16_t c2) {
    if (mr_take(x0, y0)) return;
    __real_gr_draw_gouraud_triangle(x0, y0, c0, x1, y1, c1, x2, y2, c2);
}
void __wrap_gr_draw_textured_triangle(int x0, int y0, int u0, int v0, int x1, int y1, int u1, int v1,
                                      int x2, int y2, int u2, int v2, uint16_t clut_x, uint16_t clut_y,
                                      uint16_t texpage) {
    if (mr_take(x0, y0)) return;
    __real_gr_draw_textured_triangle(x0, y0, u0, v0, x1, y1, u1, v1, x2, y2, u2, v2, clut_x, clut_y, texpage);
}
void __wrap_gr_draw_shaded_textured_triangle(int x0, int y0, int u0, int v0, uint32_t c0,
                                             int x1, int y1, int u1, int v1, uint32_t c1,
                                             int x2, int y2, int u2, int v2, uint32_t c2,
                                             uint16_t clut_x, uint16_t clut_y, uint16_t texpage, int raw) {
    if (mr_take(x0, y0)) return;
    __real_gr_draw_shaded_textured_triangle(x0, y0, u0, v0, c0, x1, y1, u1, v1, c1, x2, y2, u2, v2, c2,
                                            clut_x, clut_y, texpage, raw);
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_model_replace) {
    const char* dir = getenv("SHADOW_MODEL_PACK");
    if (!dir || !dir[0]) return;
    mr_load_pack(dir);
    if (!s_nmodels) return;
    s_on = 1;
    static const uint32_t guard[4] = {0x27BDFFF0u, 0xAFBF0008u, 0xAFB0000Cu, 0x8C840008u};
    if (func_override_add_guarded("shadow.models:part_draw", 0x8005B3A0u, mr_part_draw, guard, 4,
                                  FO_CREDIT_SELF) < 0)
        psx_mod_counter_add("shadow.models.register_failed", 1);
    else
        psx_mod_counter_add("shadow.models.enabled", (uint32_t)s_nmodels);
}

#endif
