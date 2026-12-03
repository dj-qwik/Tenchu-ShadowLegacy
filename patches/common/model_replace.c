/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Remastered replacement models (Phase 6 R6b Tenchu 1, R6c Tenchu 2;
 * docs/phase6/ASSET_PIPELINE_FEASIBILITY.md, docs/phase6/R6C_TENCHU2_DISCOVERY.md).
 * Inert unless SHADOW_MODEL_PACK names a folder of SLM files (built by tools/shadow.py packs
 * build from glTF models).
 *
 * Guest-invisible by design: the game draws every character exactly as on the PS1 (its code,
 * RAM, ordering table, packet buffer and CPU cycles are untouched), and the swap happens on the
 * host side when the GPU renders:
 *  1. Recording. A guarded wrap of the game's character draw routine calls the original and
 *     notes the range of the game's packet buffer it filled (packet pointer before and after)
 *     together with the GTE matrices and projection the game used:
 *     - Tenchu 1 draws a character part by part (MAIN.EXE 0x8005B3A0, called from the part
 *       loop with $ra = 0x80016E64, s2 = character, s1 = part; packet pointer 0x800C4180): one
 *       range per part, with that part's matrix (already loaded in the GTE).
 *     - Tenchu 2 transforms each part's vertices with that part's matrix (GAME.EXE 0x800185CC
 *       or 0x80018A78, a0 = the part record inside the loaded model), then draws the whole
 *       continuous mesh at once (0x80018DB0, a0 = model, s3 = draw object; packet pointer
 *       0x800CD430): one range per character, with every part's matrix, and per-vertex colours
 *       from the game's lighting table (pointer 0x8008CED8), as the game does.
 *     Characters are recognised by fingerprint: the vertex count of each part's mesh, which
 *     the pack's SLM files carry (computed from the player's disc data).
 *  2. Swapping. Link-time wraps: pgxp_get_precise_vertex() sees every 3D vertex's packet
 *     address; if it lies in a replaced range, the triangle being prepared is marked (latched
 *     at gr_set_precise_triangle) and its gr_draw_*_triangle call is dropped. The first dropped
 *     triangle of a range draws the whole replacement instead: our triangles, each vertex
 *     projected with its part's recorded matrix, sorted back to front, with exact sub-pixel
 *     positions, PGXP depth and perspective-correct UVs, using the game's own textures (texture
 *     page / palette from the SLM) or a flat colour.
 * Needs PGXP geometry correction (the launcher arms it with this option): without it the
 * vertex lookup never runs and nothing is replaced (the originals stay).
 */
#if defined(SHADOW_LEGACY_GAME_tenchu1) || defined(SHADOW_LEGACY_GAME_tenchu2)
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
#include "host_scene.h"

#define MR_MAXP 32

/* ---- pack (SLM v2: rigid parts, Tenchu 1; SLM v3: per-vertex parts, Tenchu 2) ---- */
typedef struct {
    float v[3][3];
    uint8_t uv[3][2], part[3], shade[3], rgb[3][3];
    uint8_t vflags;                   /* bit k: vertex k takes the game's lighting (shade index) */
    uint8_t flags;                    /* bit 0 textured, bit 1 semi-transparent (mode from tsb) */
    uint8_t mat;                      /* SLM3: original material (live tsb / cba), 0xFF none */
    uint16_t tsb, cba;
} MrTri;
typedef struct { MrTri* t; uint32_t n; int8_t (*nrm)[3][3]; } MrList;   /* nrm: SLM3 NRM3 chunk (R6d) */
typedef struct {
    uint32_t nparts, version;
    uint32_t npolys, uvhash, nmat;    /* SLM3: original polygon count, UV-layout hash, materials */
    uint16_t mat_poly[MR_MAXP];       /* SLM3: first original polygon of each material */
    uint16_t fp[MR_MAXP];
    MrList part[MR_MAXP];             /* SLM2 */
    MrList all;                       /* SLM3 */
    char name[64];
    SlHsMesh* hs;                     /* R6d host scene mesh (opaque triangles), built on first use */
    int hs_failed;
    uint16_t hs_tsb[SL_HS_MAXMAT], hs_cba[SL_HS_MAXMAT];   /* its materials: SLM ones first, then static */
    uint32_t hs_nmat;
    uint8_t* slmat;                   /* R6e: its .slmat file (material maps, PNGs decoded on use) */
    uint32_t slmat_n;
    uint8_t* slm4;                    /* R6g: an SLM4 file (skinned, own images; host renderer only) */
    uint32_t slm4_n;
    float inv[MR_MAXP][12];           /* R6g: each joint's inverse bind (PS1 space) */
} MrModel;
#define MR_MAX_MODELS 1024     /* Tenchu 2's generated packs hold 267 models (characters, weapons, items) */
static MrModel s_models[MR_MAX_MODELS];
static int s_host_ready = 0;          /* the host scene layer draws characters (SLM4 needs it) */
static int s_nmodels = 0, s_on = 0;

static int mr_read_tris(FILE* f, MrList* l, int v3, uint32_t nparts) {
    uint32_t n = 0;
    if (fread(&n, 4, 1, f) != 1 || n >= 200000u) return 0;
    l->t = (MrTri*)calloc(n ? n : 1, sizeof(MrTri));
    l->n = n;
    if (!l->t) return 0;
    for (uint32_t i = 0; i < n; i++) {
        uint8_t r[56];
        const size_t sz = v3 ? 56 : 32;
        if (fread(r, 1, sz, f) != sz) return 0;
        MrTri* t = &l->t[i];
        const int vs = v3 ? 16 : 8;
        for (int k = 0; k < 3; k++) {
            const uint8_t* q = r + vs * k;
            int16_t c[3];
            memcpy(c, q, 6);
            t->v[k][0] = c[0]; t->v[k][1] = c[1]; t->v[k][2] = c[2];
            t->uv[k][0] = q[6]; t->uv[k][1] = q[7];
            if (v3) {
                t->part[k] = q[8] < nparts ? q[8] : 0;
                t->shade[k] = q[9];
                t->rgb[k][0] = q[10]; t->rgb[k][1] = q[11]; t->rgb[k][2] = q[12];
                if (q[13] & 1u) t->vflags |= (uint8_t)(1u << k);
            }
        }
        const uint8_t* tail = r + 3 * vs;
        memcpy(&t->tsb, tail, 2); memcpy(&t->cba, tail + 2, 2);
        if (v3) {
            t->flags = tail[4];
            t->mat = tail[5];
        } else {
            t->mat = 0xFF;
            for (int k = 0; k < 3; k++) { t->rgb[k][0] = tail[4]; t->rgb[k][1] = tail[5]; t->rgb[k][2] = tail[6]; }
            t->flags = tail[7] & 1u;
        }
    }
    return 1;
}

/* R6e: the model's generated material maps, <name>.slmat beside <name>.slm (tools/assets/
 * materials.py), kept encoded until its host mesh is built. */
static void mr_load_slmat(MrModel* m, const char* slm_path) {
    char p[1200];
    const size_t n = strlen(slm_path);
    if (n < 4 || n + 3 >= sizeof p) return;
    memcpy(p, slm_path, n - 4);
    memcpy(p + n - 4, ".slmat", 7);
    FILE* f = fopen(p, "rb");
    if (!f) return;
    fseek(f, 0, SEEK_END);
    const long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz > 12 && sz < (64L << 20)) {
        m->slmat = (uint8_t*)malloc((size_t)sz);
        if (m->slmat && fread(m->slmat, 1, (size_t)sz, f) == (size_t)sz && !memcmp(m->slmat, "SLMT", 4)) {
            m->slmat_n = (uint32_t)sz;
            psx_mod_counter_add("shadow.host.material_files", 1);
        } else { free(m->slmat); m->slmat = NULL; }
    }
    fclose(f);
}

/* R6g: SLM4 (tools/assets/gltf_to_slm.py convert_v4): kept whole; the host mesh is built from it
 * on first use. Header: "SLM4", parts, fingerprint, inverse binds. */
static int mr_load_slm4(MrModel* m, FILE* f, const char* path, const char* name) {
    fseek(f, 0, SEEK_END);
    const long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz < 16 || sz > (256L << 20)) return 0;
    uint8_t* b = (uint8_t*)malloc((size_t)sz);
    if (!b || fread(b, 1, (size_t)sz, f) != (size_t)sz) { free(b); return 0; }
    uint32_t parts = 0;
    memcpy(&parts, b + 4, 4);
    uint32_t off = 8u + 2u * parts + ((parts & 1u) ? 2u : 0u);
    if (parts < 1 || parts > MR_MAXP || off + 48u * parts > (uint32_t)sz) { free(b); return 0; }
    memcpy(m->fp, b + 8, 2u * parts);
    memcpy(m->inv, b + off, 48u * parts);
    m->nparts = parts;
    m->version = 4u;
    m->slm4 = b;
    m->slm4_n = (uint32_t)sz;
    snprintf(m->name, sizeof m->name, "%s", name);
    (void)path;
    return 1;
}

static int mr_load_file(const char* path, const char* name) {
    if (s_nmodels >= MR_MAX_MODELS) return 0;
    FILE* f = fopen(path, "rb");
    if (!f) return 0;
    MrModel* m = &s_models[s_nmodels];
    memset(m, 0, sizeof *m);
    {
        char mg[4];
        if (fread(mg, 1, 4, f) == 4 && !memcmp(mg, "SLM4", 4)) {
            const int ok4 = mr_load_slm4(m, f, path, name);
            fclose(f);
            if (ok4) { s_nmodels++; psx_mod_counter_add("shadow.models.skinned_loaded", 1); }
            return ok4;
        }
        fseek(f, 0, SEEK_SET);
    }
    char magic[4];
    uint32_t parts = 0;
    int ok = fread(magic, 1, 4, f) == 4 && (!memcmp(magic, "SLM2", 4) || !memcmp(magic, "SLM3", 4)) &&
             fread(&parts, 4, 1, f) == 1 && parts >= 1 && parts <= MR_MAXP && fread(m->fp, 2, parts, f) == parts;
    const int v3 = ok && magic[3] == '3';
    if (ok && (parts & 1)) { uint16_t pad; ok = fread(&pad, 2, 1, f) == 1; }
    if (ok && v3) {
        uint32_t h[3];
        ok = fread(h, 4, 3, f) == 3 && h[2] <= MR_MAXP;
        if (ok) { m->npolys = h[0]; m->uvhash = h[1]; m->nmat = h[2]; }
        for (uint32_t i = 0; ok && i < m->nmat; i++) {
            uint16_t e[4];
            ok = fread(e, 2, 4, f) == 4;
            m->mat_poly[i] = e[2];
        }
    }
    if (ok && v3) ok = mr_read_tris(f, &m->all, 1, parts);
    if (ok && v3) {   /* optional trailing NRM3 chunk: a normal per vertex (packs built since R6d) */
        char tag[4];
        uint32_t nn = 0;
        if (fread(tag, 1, 4, f) == 4 && !memcmp(tag, "NRM3", 4) && fread(&nn, 4, 1, f) == 1 && nn == 3u * m->all.n) {
            m->all.nrm = (int8_t (*)[3][3])calloc(m->all.n ? m->all.n : 1, sizeof *m->all.nrm);
            for (uint32_t i = 0; m->all.nrm && i < m->all.n; i++)
                for (int k = 0; k < 3; k++) {
                    int8_t q[4];
                    if (fread(q, 1, 4, f) != 4) { free(m->all.nrm); m->all.nrm = NULL; break; }
                    memcpy(m->all.nrm[i][k], q, 3);
                }
        }
    }
    for (uint32_t p = 0; ok && !v3 && p < parts; p++) ok = mr_read_tris(f, &m->part[p], 0, parts);
    fclose(f);
    if (!ok) return 0;
    m->nparts = parts;
    m->version = v3 ? 3u : 2u;
    snprintf(m->name, sizeof m->name, "%s", name);
    mr_load_slmat(m, path);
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
        const size_t nl = strlen(fd.cFileName);   /* "*.slm" also matches .slmat via 8.3 names */
        if (nl < 4 || _stricmp(fd.cFileName + nl - 4, ".slm") != 0) continue;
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
typedef struct { uint32_t obj, check; int model; } MrObj;
#define MR_OBJS 512
static MrObj s_objs[MR_OBJS];
static int s_nobjs = 0, s_obj_next = 0;

static int mr_cached(uint32_t obj, uint32_t check) {
    for (int i = 0; i < s_nobjs; i++)
        if (s_objs[i].obj == obj && s_objs[i].check == check) return s_objs[i].model;
    return -2;
}

static int mr_cache(uint32_t obj, uint32_t check, int found) {
    MrObj* o = &s_objs[s_nobjs < MR_OBJS ? s_nobjs++ : (s_obj_next++ % MR_OBJS)];
    o->obj = obj; o->check = check; o->model = found;
    psx_mod_counter_add(found >= 0 ? "shadow.models.matched" : "shadow.models.unmatched", 1);
    return found;
}

/* ---- recorded draws ---- */
typedef struct { int32_t rt[9], tr[3]; } MrMat;
typedef struct {
    uint32_t lo, hi;                  /* packet buffer range the game filled */
    uint32_t hash;                    /* FNV-1a of those packet words when recorded */
    int checked;                      /* 0 not yet, 1 still the same packets, -1 reused since */
    uint32_t epoch;                   /* game frame (counted by draws) it was recorded in */
    int model, part, emitted;         /* part >= 0: one rigid part (SLM2); -1: whole mesh (SLM3) */
    uint32_t obj;                     /* the character drawn (Tenchu 1: groups its parts) */
    int hosted;                       /* Tenchu 1: 1 when the host layer drew its whole character */
    uint32_t shade_tab;               /* Tenchu 2: the game's lighting table (0 = none) */
    uint32_t light;                   /* Tenchu 1: the game's mean vertex colour for this part (0x00BBGGRR,
                                       * 0 = none): its lighting, applied to the replacement */
    uint32_t plight[MR_MAXP];         /* Tenchu 1 host draws: each part's light */
    uint16_t live_tsb[MR_MAXP], live_cba[MR_MAXP];   /* Tenchu 2: materials as loaded now */
    int32_t h, ofx, ofy;
    uint32_t nmat;
    MrMat mat[MR_MAXP];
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

static void mr_gte_matrix(const struct CPUState* cpu, MrMat* m) {
    const uint32_t* c = cpu->gte_ctrl;
    m->rt[0] = s16v(c[0]); m->rt[1] = s16v(c[0] >> 16); m->rt[2] = s16v(c[1]); m->rt[3] = s16v(c[1] >> 16);
    m->rt[4] = s16v(c[2]); m->rt[5] = s16v(c[2] >> 16); m->rt[6] = s16v(c[3]); m->rt[7] = s16v(c[3] >> 16);
    m->rt[8] = s16v(c[4]);
    m->tr[0] = (int32_t)c[5]; m->tr[1] = (int32_t)c[6]; m->tr[2] = (int32_t)c[7];
}

static void mr_gte_projection(const struct CPUState* cpu, MrRange* r) {
    const uint32_t* c = cpu->gte_ctrl;
    r->ofx = (int32_t)c[24]; r->ofy = (int32_t)c[25]; r->h = (int32_t)(c[26] & 0xFFFFu);
}

/* The packet buffer is double-buffered by the game, so a range recorded two frames ago covers
 * memory that now holds other primitives (a sword, a wall). A range is trusted only while its
 * packet words are unchanged since recording (checked once, when the GPU first reaches it). */
static uint32_t mr_hash(uint32_t lo, uint32_t hi) {
    uint32_t h = 2166136261u;
#if defined(SHADOW_LEGACY_GAME_tenchu2)
    /* Tenchu 2 relinks its ordering table after drawing (0x80018560 rewrites each packet's
     * link word), so only the packet bodies are compared: walk the packets by their length
     * byte and skip the link words. */
    for (uint32_t a = lo; a < hi;) {
        const uint32_t len = psx_mod_read_word(a) >> 24;
        h ^= len; h *= 16777619u;
        for (uint32_t k = 1; k <= len && a + 4u * k < hi; k++) { h ^= psx_mod_read_word(a + 4u * k); h *= 16777619u; }
        a += 4u * (len + 1u);
    }
#else
    for (uint32_t a = lo; a < hi; a += 4u) { h ^= psx_mod_read_word(a); h *= 16777619u; }
#endif
    return h;
}

static int mr_debug_cmd(const char* args, char* reply, int cap);
static void mr_reg_cmd(void) {      /* "shadow.models" (developers; "tex": live vs pack textures) */
    static int done = 0;
    if (!done) { done = 1; psx_mod_register_command("shadow.models", mr_debug_cmd); }
}
static int s_debug;
static int s_t1_light = 1;            /* SHADOW_T1_GAME_LIGHT=0: off (A/B tests) */
static int s_sort_tex = 0;            /* SHADOW_MODEL_SORT=tex: texture-first order (A/B tests) */
static int s_fg_ids = 1;              /* SHADOW_MODEL_FG_IDS=0: no Smooth motion identities (A/B) */

/* Tenchu 1 lights its characters per vertex (the GTE's colour for each corner, in the packets
 * it writes): without it a replacement showed its texture at full brightness, washed out in the
 * lantern-lit rooms (Echigoya's pale face became a white hole, user report 2026-12-03). The mean
 * colour of the part's textured / shaded primitives carries the scene's tint and the part's
 * brightness. Packets are walked by their tags in the range the part draw filled. */
static uint32_t mr_part_light(uint32_t lo, uint32_t hi) {
    uint32_t sum[3] = {0, 0, 0}, n = 0;
    for (uint32_t a = lo; a + 4u < hi;) {
        const uint32_t len = psx_mod_read_word(a) >> 24;
        if (len == 0u || len > 16u) { a += 4u; continue; }
        const uint32_t w0 = psx_mod_read_word(a + 4u), code = w0 >> 24;
        int at[4] = {-1, -1, -1, -1};
        if ((code & 0xFCu) == 0x34u) { at[0] = 0; at[1] = 3; at[2] = 6; }                     /* GT3 */
        else if ((code & 0xFCu) == 0x3Cu) { at[0] = 0; at[1] = 3; at[2] = 6; at[3] = 9; }       /* GT4 */
        else if ((code & 0xFCu) == 0x30u) { at[0] = 0; at[1] = 2; at[2] = 4; }                  /* G3 */
        else if ((code & 0xFCu) == 0x38u) { at[0] = 0; at[1] = 2; at[2] = 4; at[3] = 6; }       /* G4 */
        else if ((code & 0xF4u) == 0x24u || (code & 0xF8u) == 0x20u || (code & 0xF8u) == 0x28u) at[0] = 0;   /* F/FT */
        if (at[0] >= 0 && !((code & 0x04u) && (code & 0x01u))) {    /* raw textures ignore the colour */
            for (int k = 0; k < 4; k++) {
                if (at[k] < 0 || (uint32_t)at[k] + 1u > len) continue;
                const uint32_t c = psx_mod_read_word(a + 4u + 4u * (uint32_t)at[k]);
                sum[0] += c & 0xFFu; sum[1] += c >> 8 & 0xFFu; sum[2] += c >> 16 & 0xFFu; n++;
            }
        }
        a += 4u * (len + 1u);
    }
    if (!n) return 0;
    return (sum[0] / n) | ((sum[1] / n) << 8) | ((sum[2] / n) << 16);
}

static void mr_store(MrRange* r, uint32_t obj, uint32_t part) {
    static int cmd_done = 0;
    (void)cmd_done; mr_reg_cmd();
    if (!(r->hi > r->lo && r->hi - r->lo < 0x20000u)) return;
    r->hash = mr_hash(r->lo, r->hi);
    r->checked = 0;
    r->emitted = 0;
    r->obj = obj;
    r->hosted = 0;
    r->light = (s_t1_light && r->part >= 0) ? mr_part_light(r->lo, r->hi) : 0u;
    if (r->light) psx_mod_counter_add("shadow.models.game_lit", 1);
    mr_note_epoch(obj, part);
    r->epoch = s_epoch;
    s_rng[s_rng_next++ % MR_RANGES] = *r;
    if ((r->lo & 0x1FFFFFFFu) < s_lo_all) s_lo_all = r->lo & 0x1FFFFFFFu;
    if ((r->hi & 0x1FFFFFFFu) > s_hi_all) s_hi_all = r->hi & 0x1FFFFFFFu;
    psx_mod_counter_add("shadow.models.parts_recorded", 1);
}

static MrRange s_work;   /* the draw being recorded (one at a time: the guest is single-threaded) */

#if defined(SHADOW_LEGACY_GAME_tenchu1)
#if defined(SHADOW_LEGACY_HOST_SCENE)
static void mr_cam_note(void);   /* torch lights: the camera of each game frame */
#endif
static int mr_model_for(uint32_t obj) {
    const uint32_t lst = psx_mod_read_word(obj + 0x68u);
    const uint32_t p0 = psx_mod_read_word(lst);
    const uint32_t tmd0 = psx_mod_read_word(p0 + 0x64u + 8u);
    const int c = mr_cached(obj, tmd0);
    if (c != -2) return c;
    const uint32_t n = psx_mod_read_half(obj + 0x64u);
    int found = -1;
    for (int m = 0; m < s_nmodels && found < 0; m++) {
        if (s_models[m].nparts != n) continue;
        if (s_models[m].version != 2u && !(s_models[m].version == 4u && s_host_ready)) continue;
        int same = 1;
        for (uint32_t k = 0; k < n && same; k++) {
            const uint32_t part = psx_mod_read_word(lst + 4u * k);
            const uint32_t tmd = psx_mod_read_word(part + 0x64u + 8u);
            same = psx_mod_read_word(tmd + 4u) == s_models[m].fp[k];
        }
        if (same) found = m;
    }
    return mr_cache(obj, tmd0, found);
}

static int mr_part_draw(struct CPUState* cpu) {
    if (cpu->gpr[31] != 0x80016E64u || !s_nmodels) return 0;          /* original runs */
    const uint32_t obj = cpu->gpr[18], part = cpu->gpr[17] & 0xFFFFu;
    const int model = mr_model_for(obj);
    if (model < 0 || part >= s_models[model].nparts) return 0;
    MrRange* r = &s_work;
    r->model = model; r->part = (int)part; r->shade_tab = 0; r->nmat = 1;
    mr_gte_matrix(cpu, &r->mat[0]);
    mr_gte_projection(cpu, r);
    r->lo = psx_mod_read_word(0x800C4180u);
    func_override_call_original(cpu);                                 /* the game draws as always */
    r->hi = psx_mod_read_word(0x800C4180u);
    mr_store(r, obj, part);
#if defined(SHADOW_LEGACY_HOST_SCENE)
    mr_cam_note();
#endif
    return 1;
}
#endif

#if defined(SHADOW_LEGACY_GAME_tenchu2)
/* Part matrices seen by the vertex transforms since the last mesh draw, by part record. */
typedef struct { uint32_t rec; MrMat m; } MrPend;
static MrPend s_pend[MR_MAXP];
static int s_npend = 0;

static int mr_t2_xform(struct CPUState* cpu) {
    if (!s_nmodels) return 0;
    if (s_npend < MR_MAXP) { s_pend[s_npend].rec = cpu->gpr[4]; mr_gte_matrix(cpu, &s_pend[s_npend].m); s_npend++; }
    return 0;                                                          /* original runs */
}

static int mr_t2_model_for(uint32_t obj, uint32_t mdl) {
    (void)obj;                                        /* recognition depends on the loaded model only */
    const uint32_t magic = psx_mod_read_word(mdl);
    const int c = mr_cached(mdl, magic);
    if (c != -2) return c;
    int found = -1;
    /* The first word differs per model; the half-word at +4 is 0 on the disc and the game sets
     * bit 15 in it at run time, so only the low bits are checked. */
    if ((psx_mod_read_half(mdl + 4u) & 0x7FFFu) == 0u) {
        const uint32_t n = psx_mod_read_half(mdl + 6u), npolys = psx_mod_read_half(mdl + 10u);
        const uint32_t poff = psx_mod_read_word(mdl + 12u);
        uint32_t uvhash = 0;
        int have_hash = 0;
        for (int m = 0; m < s_nmodels && found < 0; m++) {
            const MrModel* md = &s_models[m];
            if (md->version != 3u || md->nparts != n || (md->npolys && md->npolys != npolys)) continue;
            int same = 1;
            for (uint32_t k = 0; k < n && same; k++)
                same = psx_mod_read_word(mdl + 0x10u + 16u * k + 8u) == md->fp[k];
            if (same && md->uvhash) {   /* variants / left-right pieces share vertex counts: the shape decides */
                if (!have_hash) {       /* UV layout, then every vertex position (as gltf_to_slm.t2_original) */
                    uint32_t hh = 2166136261u;
                    for (uint32_t i = 0; i < npolys; i++)
                        for (uint32_t w = 4; w <= 8; w += 4) { hh ^= psx_mod_read_word(poff + 28u * i + w); hh *= 16777619u; }
                    for (uint32_t k = 0; k < n; k++) {
                        const uint32_t cnt = psx_mod_read_word(mdl + 0x10u + 16u * k + 8u);
                        const uint32_t vp = psx_mod_read_word(mdl + 0x10u + 16u * k + 12u);
                        for (uint32_t i = 0; i < cnt && i < 4096u; i++) {
                            hh ^= psx_mod_read_word(vp + 8u * i); hh *= 16777619u;
                            hh ^= psx_mod_read_word(vp + 8u * i + 4u) & 0xFFFFu; hh *= 16777619u;
                        }
                    }
                    uvhash = hh; have_hash = 1;
                }
                same = uvhash == md->uvhash;
            }
            if (same) found = m;
        }
    }
    return mr_cache(mdl, magic, found);
}

static int mr_t2_draw(struct CPUState* cpu) {
    const uint32_t ra = cpu->gpr[31];
    const int npend = s_npend;
    s_npend = 0;
    static int cmd_done = 0;
    (void)cmd_done; mr_reg_cmd();
    if (!s_nmodels || (ra != 0x8001851Cu && ra != 0x800184D4u)) return 0;
    const uint32_t mdl = cpu->gpr[4], obj = cpu->gpr[19];
    const int model = mr_t2_model_for(obj, mdl);
    if (model < 0) return 0;
    MrRange* r = &s_work;
    r->model = model; r->part = -1; r->nmat = s_models[model].nparts;
    for (uint32_t k = 0; k < r->nmat; k++) {
        const uint32_t rec = mdl + 0x10u + 16u * k;
        int i = npend - 1;
        while (i >= 0 && s_pend[i].rec != rec) i--;
        if (i < 0) { psx_mod_counter_add("shadow.models.no_matrix", 1); return 0; }
        r->mat[k] = s_pend[i].m;
    }
    mr_gte_projection(cpu, r);
    r->shade_tab = psx_mod_read_word(0x8008CED8u);
    {   /* the original's texture page / palette per material, as loaded now */
        const MrModel* md = &s_models[model];
        const uint32_t poff = psx_mod_read_word(mdl + 12u);
        for (uint32_t i = 0; i < md->nmat; i++) {
            const uint32_t w = psx_mod_read_word(poff + 28u * md->mat_poly[i]);
            r->live_cba[i] = (uint16_t)(w & 0xFFFFu); r->live_tsb[i] = (uint16_t)(w >> 16);
        }
    }
    r->lo = psx_mod_read_word(0x800CD430u);
    func_override_call_original(cpu);                                 /* the game draws as always */
    r->hi = psx_mod_read_word(0x800CD430u);
    mr_store(r, obj, 0);
    return 1;
}
#endif

static int s_debug = 0;   /* SHADOW_MODEL_DEBUG (developers): 1 record only, 2 drop without drawing */

static MrRange* mr_find(uint32_t addr) {
    const uint32_t a = addr & 0x1FFFFFFFu;
    if (a < s_lo_all || a >= s_hi_all || s_debug == 1) return NULL;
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

/* Developer view (TCP {"cmd":"mod_cmd","name":"shadow.models"}): the last dropped triangles. */
typedef struct { uint32_t addr, lo, hi, epoch, now; } MrDrop;
static MrDrop s_drops[64];
static uint32_t s_ndrops = 0, s_hit_addr = 0, s_skip_addr = 0, s_first_addr = 0, s_skip_first = 0;

/* "shadow.models tex": per recent Tenchu 1 part, the texture page / palette words in the game's
 * own packets (live) and in the replacement (pack), to spot textures the game switches at run time. */
static int mr_debug_tex(char* reply, int cap) {
    int n = snprintf(reply, (size_t)cap, "epoch=%u", s_epoch);
    for (uint32_t k = 0; k < MR_RANGES && k < s_rng_next && n < cap - 160; k++) {
        const MrRange* r = &s_rng[(s_rng_next - 1u - k) % MR_RANGES];
        if (r->part < 0 || r->epoch + 1u < s_epoch) continue;
        const MrModel* md = &s_models[r->model];
        n += snprintf(reply + n, (size_t)(cap - n), " | %s p%d live", md->name, r->part);
        uint32_t seen[16]; int ns = 0;
        for (uint32_t a = r->lo; a + 4u < r->hi && n < cap - 40;) {
            const uint32_t len = psx_mod_read_word(a) >> 24;
            if (len == 0u || len > 16u) { a += 4u; continue; }
            const uint32_t code = psx_mod_read_word(a + 4u) >> 24;
            int ti = -1;
            if ((code & 0xF4u) == 0x24u) ti = 4;          /* FT3 / FT4: uv1 + tpage */
            else if ((code & 0xF4u) == 0x34u) ti = 5;     /* GT3 / GT4 */
            if (ti > 0 && (uint32_t)ti <= len) {
                const uint32_t cba = psx_mod_read_word(a + 12u) >> 16;          /* uv0 + clut (both kinds) */
                const uint32_t tsb = psx_mod_read_word(a + 4u + 4u * (uint32_t)ti) >> 16;
                const uint32_t key = tsb << 16 | cba;
                int dup = 0;
                for (int i = 0; i < ns; i++) dup |= seen[i] == key;
                if (!dup && ns < 16) { seen[ns++] = key; n += snprintf(reply + n, (size_t)(cap - n), " %04X/%04X", tsb, cba); }
            }
            a += 4u * (len + 1u);
        }
        n += snprintf(reply + n, (size_t)(cap - n), " pack");
        ns = 0;
        const MrList* l = &md->part[r->part];
        for (uint32_t i = 0; i < l->n && n < cap - 40; i++) {
            const uint32_t key = (uint32_t)l->t[i].tsb << 16 | l->t[i].cba;
            int dup = 0;
            for (int j = 0; j < ns; j++) dup |= seen[j] == key;
            if (!dup && ns < 16) { seen[ns++] = key; n += snprintf(reply + n, (size_t)(cap - n), " %04X/%04X", l->t[i].tsb, l->t[i].cba); }
        }
    }
    return 0;
}

static int mr_debug_cmd(const char* args, char* reply, int cap) {
    if (args && !strncmp(args, "tex", 3)) return mr_debug_tex(reply, cap);
    int n = snprintf(reply, (size_t)cap, "epoch=%u ranges=%u drops=%u |", s_epoch, s_rng_next, s_ndrops);
    for (uint32_t k = 0; k < 8 && k < s_rng_next && n < cap - 48; k++) {
        const MrRange* r = &s_rng[(s_rng_next - 1u - k) % MR_RANGES];
        n += snprintf(reply + n, (size_t)(cap - n), " R%08X-%08X/%u/%d", r->lo, r->hi, r->epoch, r->checked);
    }
    n += snprintf(reply + n, (size_t)(cap - n), " |");
    for (uint32_t k = 0; k < 8 && k < s_ndrops && n < cap - 48; k++) {
        const MrDrop* d = &s_drops[(s_ndrops - 1u - k) % 64u];
        n += snprintf(reply + n, (size_t)(cap - n), " %08X@%08X-%08X/%u/%u", d->addr, d->lo, d->hi, d->epoch, d->now);
    }
    return 0;
}

static MrRange* s_pending = NULL;   /* set by a vertex lookup of the triangle being prepared */
static MrRange* s_skip = NULL;      /* latched for the next gr_draw_*_triangle */
static int s_raw_n = 0;             /* vertex lookups since the last latch */
static int32_t s_raw_x = 0, s_raw_y = 0, s_skip_raw_x = 0, s_skip_raw_y = 0;   /* first vertex, packet coords */
static int s_semi_e = 0, s_semi_m = 0;
static uint32_t s_lp_addr = 0, s_lp_addr_l = 0;   /* light probe: last vertex's packet address */
static uint32_t s_texwin = 0;

int __wrap_pgxp_get_precise_vertex(uint32_t addr, uint32_t packet_word, int32_t int_x, int32_t int_y,
                                   int32_t* x16, int32_t* y16, uint16_t* sz) {
    s_lp_addr = addr;
    if (s_on && addr != 0xFFFFFFFFu) {
        if (s_raw_n++ == 0) { s_raw_x = int_x; s_raw_y = int_y; s_first_addr = addr; }
        MrRange* r = mr_find(addr);
        if (r) { s_pending = r; s_hit_addr = addr; }
    }
    return __real_pgxp_get_precise_vertex(addr, packet_word, int_x, int_y, x16, y16, sz);
}

void __wrap_gr_set_precise_triangle(int e, int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2) {
    s_skip = s_pending;
    s_lp_addr_l = s_lp_addr;
    s_skip_addr = s_hit_addr;
    s_skip_first = s_first_addr;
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

/* ---- Light probe (developers; docs/phase6/R6D_HOST_SCENE.md "Torch and lantern shadows").
 * SHADOW_LIGHT_PROBE=1: TCP mod_cmd "shadow.lights" lists every semi-transparent textured draw by
 * (texture page, palette, mode, kind) with its screen box, UV box, PGXP depth range and packet
 * address ("rect=x0,y0,x1,y1" filters, "reset" clears); 2 also lists opaque ones. "shadow.sprites"
 * lists the game's sprite-sort calls by caller and palette with the GTE registers the caller left
 * (the view-space position of a projected point). Found the games' fire and lantern sprites. ---- */
static int lp_cmd(const char* args, char* reply, int cap);
static float s_tdbg[9];   /* last torch pick: sphere, light, weight (developer view) */
static char s_tdbg_c[1024]; static int s_tdbg_n = 0;   /* its candidates */
static int lp_cmd2(const char* args, char* reply, int cap);
static int s_lp_on;
static void lp_register(void) {
    static int done = 0;
    if (s_lp_on > 0 && !done) { done = 1; psx_mod_register_command("shadow.lights", lp_cmd); psx_mod_register_command("shadow.sprites", lp_cmd2); }
}
typedef struct { uint32_t key; uint16_t clx, cly, tp; uint8_t mode, kind; uint32_t n, nd;
                 int x0, y0, x1, y1, u0, v0, u1, v1; float z0, z1; uint32_t addr; } LpEnt;
static LpEnt s_lp[1024];
static int s_lp_on = -1, s_lp_n = 0;
static float s_lp_z[3]; static int s_lp_ze = 0;
static void lp_note(int kind, const int* x, const int* y, const int* u, const int* v, int nv,
                    uint16_t clx, uint16_t cly, uint16_t tp) {
    if (s_lp_on < 0) {
        const char* e = getenv("SHADOW_LIGHT_PROBE"); s_lp_on = e ? atoi(e) : 0;
    }
    lp_register();
    if (!s_lp_on || (!s_semi_e && s_lp_on < 2)) return;
    const uint32_t key = ((uint32_t)tp << 16) ^ ((uint32_t)clx << 6) ^ ((uint32_t)cly << 20) ^ (uint32_t)(s_semi_m << 2) ^ (uint32_t)kind;
    LpEnt* e = NULL;
    for (int i = 0; i < s_lp_n; i++) if (s_lp[i].key == key && s_lp[i].tp == tp && s_lp[i].clx == clx && s_lp[i].cly == cly && s_lp[i].mode == (s_semi_e ? s_semi_m : 9) && s_lp[i].kind == kind) { e = &s_lp[i]; break; }
    if (!e) {
        if (s_lp_n >= 1024) return;
        e = &s_lp[s_lp_n++]; memset(e, 0, sizeof *e);
        e->key = key; e->tp = tp; e->mode = (uint8_t)(s_semi_e ? s_semi_m : 9); e->clx = clx; e->cly = cly; e->kind = (uint8_t)kind;
        e->x0 = e->y0 = e->u0 = e->v0 = 1 << 30; e->x1 = e->y1 = e->u1 = e->v1 = -(1 << 30); e->z0 = 1e9f; e->z1 = -1e9f;
    }
    e->n++; e->addr = s_lp_addr_l;
    for (int k = 0; k < nv; k++) {
        if (x[k] < e->x0) e->x0 = x[k]; if (x[k] > e->x1) e->x1 = x[k];
        if (y[k] < e->y0) e->y0 = y[k]; if (y[k] > e->y1) e->y1 = y[k];
        if (u[k] < e->u0) e->u0 = u[k]; if (u[k] > e->u1) e->u1 = u[k];
        if (v[k] < e->v0) e->v0 = v[k]; if (v[k] > e->v1) e->v1 = v[k];
    }
    if (kind == 0 && s_lp_ze) {
        e->nd++;
        for (int k = 0; k < 3; k++) { if (s_lp_z[k] < e->z0) e->z0 = s_lp_z[k]; if (s_lp_z[k] > e->z1) e->z1 = s_lp_z[k]; }
    }
}
static int lp_cmd(const char* args, char* reply, int cap) {
    if (args && strstr(args, "reset")) { s_lp_n = 0; snprintf(reply, (size_t)cap, "reset"); return 0; }
    int n = snprintf(reply, (size_t)cap, "n=%d", s_lp_n);
    int rx0 = -99999, ry0 = -99999, rx1 = 99999, ry1 = 99999;
    const char* rr = args ? strstr(args, "rect=") : NULL;
    if (rr) sscanf(rr + 5, "%d,%d,%d,%d", &rx0, &ry0, &rx1, &ry1);
    for (int i = 0; i < s_lp_n && n < cap - 160; i++) {
        const LpEnt* e = &s_lp[i];
        if (e->x1 < rx0 || e->x0 > rx1 || e->y1 < ry0 || e->y0 > ry1 || e->x1 - e->x0 > rx1 - rx0 + 40) continue;
        n += snprintf(reply + n, (size_t)(cap - n), " |%c tp=%04X clut=%u,%u m=%u n=%u nd=%u xy=%d,%d..%d,%d uv=%d,%d..%d,%d z=%.0f..%.0f a=%08X",
                      e->kind ? 'R' : 'T', e->tp, e->clx, e->cly, e->mode, e->n, e->nd, e->x0, e->y0, e->x1, e->y1,
                      e->u0, e->v0, e->u1, e->v1, e->z0, e->z1, e->addr);
    }
    return 0;
}
/* Sprite sort calls (the library's sprite sort: Tenchu 1 0x80062508, Tenchu 2 0x800703B0;
 * a0 = sprite, a2 = priority): caller, sprite fields and the GTE registers the caller left. */
typedef struct { uint32_t ra, ra2, pri, attr; int16_t x, y, cx, cy; uint16_t tp; uint32_t sz3, sxy2, mac[3], tr[3], ir[3]; int nseen_min, nseen_max; } LpSpr;
static LpSpr s_lps[64]; static uint32_t s_nlps = 0, s_aggn[64]; static int s_nagg = 0;
static int lp_sprite_sort(struct CPUState* cpu) {
    if (s_lp_on > 0) {
        lp_register();
        const uint32_t sp = cpu->gpr[4];
        s_nlps++;
        LpSpr* q = NULL;
        const uint32_t ra = cpu->gpr[31]; const uint16_t tp = psx_mod_read_half(sp + 12);
        const int16_t cx = (int16_t)psx_mod_read_half(sp + 16), cy = (int16_t)psx_mod_read_half(sp + 18);
        const uint32_t ra2 = psx_mod_read_word(cpu->gpr[29] + 16u);   /* a wrapper's caller (Tenchu 2) */
        for (int i = 0; i < s_nagg; i++) if (s_lps[i].ra == ra && s_lps[i].ra2 == ra2 && s_lps[i].tp == tp && s_lps[i].cx == cx && s_lps[i].cy == cy) { q = &s_lps[i]; break; }
        if (!q) { if (s_nagg >= 64) return 0; q = &s_lps[s_nagg++]; s_aggn[q - s_lps] = 0; q->nseen_min = 999; q->nseen_max = -1; }
        if (s_nseen < q->nseen_min) q->nseen_min = s_nseen; if (s_nseen > q->nseen_max) q->nseen_max = s_nseen;
        s_aggn[q - s_lps]++;
        q->ra = cpu->gpr[31]; q->ra2 = ra2; q->pri = cpu->gpr[6]; q->attr = psx_mod_read_word(sp);
        q->x = (int16_t)psx_mod_read_half(sp + 4); q->y = (int16_t)psx_mod_read_half(sp + 6);
        q->tp = psx_mod_read_half(sp + 12); q->cx = (int16_t)psx_mod_read_half(sp + 16); q->cy = (int16_t)psx_mod_read_half(sp + 18);
        q->sz3 = cpu->gte_data[19]; q->sxy2 = cpu->gte_data[14];
        for (int k = 0; k < 3; k++) { q->mac[k] = cpu->gte_data[25 + k]; q->ir[k] = cpu->gte_data[9 + k]; q->tr[k] = cpu->gte_ctrl[5 + k]; }
    }
    return 0;
}
static int lp_cmd2(const char* args, char* reply, int cap) {
    if (args && strstr(args, "reset")) { s_nagg = 0; s_nlps = 0; snprintf(reply, (size_t)cap, "reset"); return 0; }
    int n = snprintf(reply, (size_t)cap, "cands %s calls=%u torch=sph %.0f,%.0f,%.0f r%.0f light %.0f,%.0f,%.0f w%.2f n%.0f", s_tdbg_c, s_nlps,
                     s_tdbg[0], s_tdbg[1], s_tdbg[2], s_tdbg[3], s_tdbg[4], s_tdbg[5], s_tdbg[6], s_tdbg[7], s_tdbg[8]);
    (void)0;
    for (int k = 0; k < s_nagg && n < cap - 200; k++) {
        const LpSpr* q = &s_lps[k];
        n += snprintf(reply + n, (size_t)(cap - n), " |n=%u ra=%08X ra2=%08X pri=%u attr=%08X xy=%d,%d tp=%04X clut=%d,%d sz3=%u sxy=%d,%d mac=%d,%d,%d ir=%d,%d,%d tr=%d,%d,%d nseen=%d..%d",
                      s_aggn[k], q->ra, q->ra2, q->pri, q->attr, q->x, q->y, q->tp, q->cx, q->cy, q->sz3, (int16_t)(q->sxy2 & 0xFFFF), (int16_t)(q->sxy2 >> 16),
                      (int)q->mac[0], (int)q->mac[1], (int)q->mac[2], (int16_t)q->ir[0], (int16_t)q->ir[1], (int16_t)q->ir[2],
                      (int)q->tr[0], (int)q->tr[1], (int)q->tr[2], q->nseen_min, q->nseen_max);
    }
    return 0;
}
extern void __real_gr_set_depth_triangle(int e, float z0, float z1, float z2);
void __wrap_gr_set_depth_triangle(int e, float z0, float z1, float z2) {
    s_lp_ze = e; s_lp_z[0] = z0; s_lp_z[1] = z1; s_lp_z[2] = z2;
    __real_gr_set_depth_triangle(e, z0, z1, z2);
}
extern void __real_gr_draw_textured_rect(int x, int y, int w, int h, int u, int v, uint16_t clut_x, uint16_t clut_y, uint16_t texpage);
void __wrap_gr_draw_textured_rect(int x, int y, int w, int h, int u, int v, uint16_t clut_x, uint16_t clut_y, uint16_t texpage) {
    const int X[2] = {x, x + w}, Y[2] = {y, y + h}, U[2] = {u, u + w}, V[2] = {v, v + h};
    lp_note(1, X, Y, U, V, 2, clut_x, clut_y, texpage);
    __real_gr_draw_textured_rect(x, y, w, h, u, v, clut_x, clut_y, texpage);
}
extern void __real_gr_draw_textured_rect_scaled(int x, int y, int w, int h, int u0, int v0, int u1, int v1, uint16_t clut_x, uint16_t clut_y, uint16_t texpage);
void __wrap_gr_draw_textured_rect_scaled(int x, int y, int w, int h, int u0, int v0, int u1, int v1, uint16_t clut_x, uint16_t clut_y, uint16_t texpage) {
    const int X[2] = {x, x + w}, Y[2] = {y, y + h}, U[2] = {u0, u1}, V[2] = {v0, v1};
    lp_note(2, X, Y, U, V, 2, clut_x, clut_y, texpage);
    __real_gr_draw_textured_rect_scaled(x, y, w, h, u0, v0, u1, v1, clut_x, clut_y, texpage);
}

typedef struct { float sx[3], sy[3], z[3], depth; const MrTri* t; uint32_t key; float cx[3], cy[3]; } MrOut;
/* Smooth motion (frame generation) moves each vertex between two real frames by its projection
 * identity and camera-space position (gpu.c reports them for the game's own triangles). The
 * replacement's triangles are drawn inside the dropped original's draw, so they inherited that one
 * triangle's identities or none, and held the newer pose while the world moved: limbs popped at
 * the game's 30 fps, or tore into slivers (user report 2026-12-03). Each replacement vertex now gets
 * its own identity (character, part, triangle, corner; top byte 0xA5) and its camera-space
 * position; the patched camera fit (fg_objects_patch.cmake) treats these as moving objects only. */
extern void gl_renderer_fg_source(const uint32_t id[3], const int32_t pc[9], const int32_t h[3],
                                  const int32_t x[3], const int32_t y[3]);
extern int gl_renderer_frame_generation(void);
static MrOut* s_out = NULL;

/* ---- R6d host scene layer (SHADOW_HOST_SCENE=1; docs/phase6/R6D_HOST_SCENE.md) ----
 * A replacement's opaque triangles become one RTH_SL_HOST draw per character (our shader,
 * per-pixel moon light, depth against the game); its semi-transparent ones keep the PS1 path.
 * Tenchu 2 draws a character as one mesh; Tenchu 1 part by part (gathered per character). */
static int s_hs_on = 0;
#if defined(SHADOW_LEGACY_HOST_SCENE)       /* set by inject.cmake when the patched renderer and
                                              * modern_camera.c (moon direction) are linked in */
extern float sl_moon_view[4];
static float s_host_pbr[4] = {0.55f, 0.6f, 0.35f, 0.55f};    /* roughness, specular, rim, diffuse */
static float s_host_strength = 0.8f;
static float s_host_shadow[4] = {1.0f, 0.5f, 0.03f, 1.0f};   /* on, strength, bias (x radius), softness */
static uint32_t s_hs_epoch = 0xFFFFFFFFu, s_hs_tile = 0;     /* shadow tiles, numbered per game frame */

/* ---- Torch and lantern light (R6d; docs/phase6/R6D_HOST_SCENE.md) ----
 * Light sources in the GTE view space of the game frame being drawn. Tenchu 1:
 *  - Bonfires: entries of the game's map-object table (0x800BE5B0, 36-byte entries, the list
 *    ends at a zero draw routine; a bonfire's draw routine is 0x8004B6DC, which draws its flame
 *    sprite at the entry's world position, +4/+8/+12). Brought into view space with the camera
 *    of that frame (position 0x800B5CD8, rotation 0x800C4128: v = R (p - c) / 4096, as the
 *    game's own screen-position routine 0x80038D14 does), saved when the frame's characters are
 *    recorded; the light sits a flame's height above the entry.
 *  - Lantern glows: the sprites the game sorts from 0x800173B0; the sprite sort (0x80062508) is
 *    entered with the glow's view-space centre in the GTE (MAC1..3).
 * Tenchu 2: bonfire flames, sorted through the sprite wrapper 0x80017888 (return 0x800178A0) by
 * the flame routines of the game's stage module at 0x8004E7xx / 0x8004E944 (their calls return
 * to 0x8004E928 / 0x8004EB24); the sort is entered with the flame's view-space position in the
 * GTE (MAC1..3, the point the routine projected: the object's position raised by the flame's
 * size). The call instruction before the return address is checked, so other code loaded there
 * is never taken for a flame.
 * Each host-drawn character takes the strongest light within range (weight 1 - distance /
 * range): its shadow from that light (a perspective tile, host_scene.inc.c) and a warm light on
 * it. Read-only: guest RAM and the GTE registers are only read. */
static int s_torch_on = 0;
/* shadow strength, range, light strength, flame height (Tenchu 1 only); ranges 10-15
 * character radii (a Tenchu 1 character's bounding radius is about 900 view units, Tenchu 2's 300) */
#if defined(SHADOW_LEGACY_GAME_tenchu1)
static float s_torch[4] = {0.6f, 9000.0f, 0.6f, 450.0f};
#else
static float s_torch[4] = {0.6f, 4500.0f, 0.6f, 0.0f};
#endif
#if defined(SHADOW_LEGACY_GAME_tenchu1)
typedef struct { uint32_t epoch; int32_t c[3]; int16_t R[9]; } MrCam;
static MrCam s_cam[4];
static void mr_cam_note(void) {
    MrCam* k = &s_cam[s_epoch & 3u];
    if (!s_torch_on || k->epoch == s_epoch) return;
    k->epoch = s_epoch;
    for (uint32_t i = 0; i < 3u; i++) k->c[i] = (int32_t)psx_mod_read_word(0x800B5CD8u + 4u * i);
    for (uint32_t i = 0; i < 9u; i++) k->R[i] = (int16_t)psx_mod_read_half(0x800C4128u + 2u * i);
}
#endif
typedef struct { uint32_t epoch; float v[3]; } MrLamp;
static MrLamp s_lamp[32];
static uint32_t s_nlamp = 0;
static void mr_lamp_note(const struct CPUState* cpu) {
    if (!s_torch_on) return;
#if defined(SHADOW_LEGACY_GAME_tenchu1)
    if (cpu->gpr[31] != 0x800173B0u) return;
#else
    if (cpu->gpr[31] != 0x800178A0u) return;
    const uint32_t by = psx_mod_read_word(cpu->gpr[29] + 16u);    /* the wrapper's caller */
    if ((by != 0x8004EB24u && by != 0x8004E928u) || psx_mod_read_word(by - 8u) != 0x0C005E22u) return;
#endif
    MrLamp* l = &s_lamp[s_nlamp++ % 32u];
    l->epoch = s_epoch;
    for (int k = 0; k < 3; k++) l->v[k] = (float)(int32_t)cpu->gte_data[25 + k];
}
static void mr_torch_try(const float* v, const float* sph, float* best, float* bp) {
    const float dx = v[0] - sph[0], dy = v[1] - sph[1], dz = v[2] - sph[2];
    const float dist = sqrtf(dx * dx + dy * dy + dz * dz), w = 1.0f - dist / s_torch[1];
    if (dist > 0.6f * sph[3] && w > *best) { *best = w; bp[0] = v[0]; bp[1] = v[1]; bp[2] = v[2]; }
}
static void mr_pick_torch(uint32_t epoch, SlHsDraw* d) {
    if (!s_torch_on) return;
    float best = 0.0f, bp[3] = {0.0f, 0.0f, 0.0f};
    s_tdbg_n = 0; s_tdbg_c[0] = 0;
#if defined(SHADOW_LEGACY_GAME_tenchu1)
    const MrCam* k = &s_cam[epoch & 3u];
    if (k->epoch == epoch) {
        for (uint32_t i = 0; i < 256u; i++) {
            const uint32_t e = 0x800BE5B0u + 36u * i, fn = psx_mod_read_word(e);
            if (!fn) break;
            if (fn != 0x8004B6DCu) continue;
            int32_t dv[3];
            int distant = 0;
            for (uint32_t c = 0; c < 3u; c++) {
                dv[c] = (int32_t)psx_mod_read_word(e + 4u + 4u * c) - k->c[c];
                if (dv[c] > 60000 || dv[c] < -60000) distant = 1;
            }
            if (distant) continue;
            dv[1] -= (int32_t)s_torch[3];                 /* PS1 y points down: the flame is above */
            float v[3];
            for (int r = 0; r < 3; r++)
                v[r] = ((float)k->R[3 * r] * (float)dv[0] + (float)k->R[3 * r + 1] * (float)dv[1] +
                        (float)k->R[3 * r + 2] * (float)dv[2]) / 4096.0f;
            if (s_lp_on > 0 && s_tdbg_n < 900) s_tdbg_n += snprintf(s_tdbg_c + s_tdbg_n, sizeof s_tdbg_c - (size_t)s_tdbg_n, "[%.0f,%.0f,%.0f]", v[0], v[1], v[2]);
            mr_torch_try(v, d->sphere, &best, bp);
        }
    }
#endif
    for (uint32_t i = 0; i < 32u && i < s_nlamp; i++) {
        const MrLamp* l = &s_lamp[(s_nlamp - 1u - i) % 32u];
        if (l->epoch == epoch) mr_torch_try(l->v, d->sphere, &best, bp);
    }
    if (s_lp_on > 0) {                            /* developer view (shadow.sprites) */
        s_tdbg[0] = d->sphere[0]; s_tdbg[1] = d->sphere[1]; s_tdbg[2] = d->sphere[2]; s_tdbg[3] = d->sphere[3];
        s_tdbg[4] = bp[0]; s_tdbg[5] = bp[1]; s_tdbg[6] = bp[2]; s_tdbg[7] = best; s_tdbg[8] = (float)s_nlamp;
    }
    if (best <= 0.0f) return;
    d->torch[0] = bp[0]; d->torch[1] = bp[1]; d->torch[2] = bp[2]; d->torch[3] = best;
    d->torchp[0] = s_torch[1]; d->torchp[1] = s_torch[0]; d->torchp[2] = s_torch[2];
    psx_mod_counter_add("shadow.host.torch_lit", 1);
}

/* Tenchu 1 (SLM2): one list of every part's triangles, each vertex tagged with its part, so a
 * character is one host draw with a matrix per part (built on first use; the PS1 path keeps
 * using the per-part lists). */
static int mr_join_parts(MrModel* md) {
    if (md->version != 2u || md->all.n) return md->all.n > 0;
    uint32_t n = 0;
    for (uint32_t k = 0; k < md->nparts; k++) n += md->part[k].n;
    if (!n) return 0;
    MrTri* t = (MrTri*)calloc(n, sizeof *t);
    if (!t) return 0;
    uint32_t o = 0;
    for (uint32_t k = 0; k < md->nparts; k++)
        for (uint32_t i = 0; i < md->part[k].n; i++, o++) {
            t[o] = md->part[k].t[i];
            t[o].part[0] = t[o].part[1] = t[o].part[2] = (uint8_t)k;
        }
    md->all.t = t; md->all.n = n;
    return 1;
}

/* Smooth normals for packs without an NRM3 chunk (Tenchu 1): face normals summed over the
 * vertices that share a position within a part (part space; the shader rotates them). A face
 * whose winding disagrees with what its corners gathered so far is flipped first (the shading
 * is double-sided, so only consistency matters). */
static void mr_smooth_normals(SlHsVertex* v, uint32_t nv) {
    uint32_t* key = (uint32_t*)malloc((size_t)nv * sizeof *key);
    uint32_t* head = (uint32_t*)malloc(4096u * sizeof *head);
    uint32_t* next = (uint32_t*)malloc((size_t)nv * sizeof *next);
    float (*acc)[3] = (float (*)[3])calloc(nv ? nv : 1, sizeof *acc);
    if (!key || !head || !next || !acc) { free(key); free(head); free(next); free(acc); return; }
    for (uint32_t i = 0; i < 4096u; i++) head[i] = 0xFFFFFFFFu;
    for (uint32_t i = 0; i < nv; i++) {             /* position buckets: same part, same point */
        uint32_t h = 2166136261u;
        const int32_t q[4] = {(int32_t)lrintf(v[i].pos[0]), (int32_t)lrintf(v[i].pos[1]),
                              (int32_t)lrintf(v[i].pos[2]), (int32_t)v[i].info[0]};
        for (int c = 0; c < 4; c++) { h ^= (uint32_t)q[c]; h *= 16777619u; }
        key[i] = h; next[i] = head[h & 4095u]; head[h & 4095u] = i;
    }
    for (uint32_t t = 0; t + 2 < nv; t += 3) {
        const float* a = v[t].pos; const float* b = v[t + 1].pos; const float* c = v[t + 2].pos;
        const float e1[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, e2[3] = {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
        float f[3] = {e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]};
        float dot = 0.0f;
        for (int k = 0; k < 3; k++) { const float* g = acc[t + (uint32_t)k]; dot += g[0] * f[0] + g[1] * f[1] + g[2] * f[2]; }
        if (dot < 0.0f) { f[0] = -f[0]; f[1] = -f[1]; f[2] = -f[2]; }
        for (int k = 0; k < 3; k++) {
            const uint32_t i = t + (uint32_t)k;
            for (uint32_t j = head[key[i] & 4095u]; j != 0xFFFFFFFFu; j = next[j])
                if (key[j] == key[i] && v[j].info[0] == v[i].info[0] && fabsf(v[j].pos[0] - v[i].pos[0]) < 0.5f &&
                    fabsf(v[j].pos[1] - v[i].pos[1]) < 0.5f && fabsf(v[j].pos[2] - v[i].pos[2]) < 0.5f) {
                    acc[j][0] += f[0]; acc[j][1] += f[1]; acc[j][2] += f[2];
                }
        }
    }
    for (uint32_t i = 0; i < nv; i++) {
        const float m = sqrtf(acc[i][0] * acc[i][0] + acc[i][1] * acc[i][1] + acc[i][2] * acc[i][2]);
        if (m > 1e-6f) { v[i].nrm[0] = acc[i][0] / m; v[i].nrm[1] = acc[i][1] / m; v[i].nrm[2] = acc[i][2] / m; }
    }
    free(key); free(head); free(next); free(acc);
}

/* stb_image (linked into the runtime, memory decoding only) */
extern unsigned char* stbi_load_from_memory(const unsigned char* buf, int len, int* x, int* y, int* comp, int req);
extern void stbi_image_free(void* p);
static float s_host_mat[4] = {1.0f, 1.0f, 1.0f, 1.0f};    /* on, normal, roughness, metalness scales */

/* R6e: the generated map of one mesh range (its material's page / palette as stored in the
 * pack), decoded from the model's .slmat. */
static void mr_range_map(const MrModel* md, SlHsRange* rg, int tsb, int cba) {
    if (!md->slmat || tsb < 0) return;
    const uint8_t* b = md->slmat;
    uint32_t n = 0, ver = 0, off = 12;
    memcpy(&ver, b + 4, 4); memcpy(&n, b + 8, 4);
    if (ver != 1u) return;
    for (uint32_t i = 0; i < n && off + 32 <= md->slmat_n; i++) {
        uint16_t h[6]; float par[4]; uint32_t len = 0;
        memcpy(h, b + off, 12); memcpy(par, b + off + 12, 16); memcpy(&len, b + off + 28, 4);
        const uint32_t data = off + 32;
        if (len > md->slmat_n - data) return;
        off = data + len;
        if (h[0] != (uint16_t)tsb || h[1] != (uint16_t)cba || !h[4] || !h[5]) continue;
        int w = 0, hh = 0, c = 0;
        unsigned char* px = stbi_load_from_memory(b + data, (int)len, &w, &hh, &c, 4);
        if (!px) { psx_mod_counter_add("shadow.host.material_bad", 1); return; }
        rg->map = px; rg->map_w = (uint32_t)w; rg->map_h = (uint32_t)hh;
        for (int k = 0; k < 4; k++) { rg->map_rect[k] = (float)h[2 + k]; rg->map_par[k] = par[k]; }
        psx_mod_counter_add("shadow.host.material_maps", 1);
        return;
    }
}

/* R6g: the host mesh of an SLM4 model: vertices in bind space with up to 4 joint weights, each
 * material range with its own images (decoded here, uploaded by the renderer). */
static SlHsMesh* mr_host_mesh_v4(MrModel* md) {
    const uint8_t* b = md->slm4;
    const uint32_t n = md->slm4_n;
    uint32_t off = 8u + 2u * md->nparts + ((md->nparts & 1u) ? 2u : 0u) + 48u * md->nparts;
    uint32_t nmat = 0, nr = 0, total = 0;
#define RD32(dst) do { if (off + 4u > n) return NULL; memcpy(&(dst), b + off, 4); off += 4u; } while (0)
    RD32(nmat);
    if (nmat > 256u) return NULL;
    typedef struct { uint32_t flags; float col[4], rough, metal; uint32_t at[2], len[2]; } Mat4;
    Mat4* mats = (Mat4*)calloc(nmat ? nmat : 1, sizeof *mats);
    if (!mats) return NULL;
    for (uint32_t i = 0; i < nmat; i++) {
        if (off + 28u > n) { free(mats); return NULL; }
        memcpy(&mats[i].flags, b + off, 4); memcpy(mats[i].col, b + off + 4, 16);
        memcpy(&mats[i].rough, b + off + 20, 4); memcpy(&mats[i].metal, b + off + 24, 4);
        off += 28u;
        for (int k = 0; k < 2; k++) {
            uint32_t len = 0;
            if (off + 4u > n) { free(mats); return NULL; }
            memcpy(&len, b + off, 4); off += 4u;
            if (len > n - off) { free(mats); return NULL; }
            mats[i].at[k] = off; mats[i].len[k] = len; off += len;
        }
    }
    if (off + 4u > n) { free(mats); return NULL; }
    memcpy(&nr, b + off, 4); off += 4u;
    const uint32_t rstart = off;
    for (uint32_t r = 0; r < nr; r++) {           /* count vertices first */
        uint32_t mi = 0, nv = 0;
        if (off + 8u > n) { free(mats); return NULL; }
        memcpy(&mi, b + off, 4); memcpy(&nv, b + off + 4, 4); off += 8u;
        if ((uint64_t)nv * 40u > n - off) { free(mats); return NULL; }
        off += nv * 40u; total += nv;
    }
#undef RD32
    if (!total || nr > SL_HS_MAXMAT + 1u) { free(mats); return NULL; }
    SlHsVertex* v = (SlHsVertex*)calloc(total, sizeof *v);
    SlHsMesh* m = (SlHsMesh*)calloc(1, sizeof *m);
    if (!v || !m) { free(v); free(m); free(mats); return NULL; }
    off = rstart;
    uint32_t o = 0;
    for (uint32_t r = 0; r < nr; r++) {
        uint32_t mi = 0, nv = 0;
        memcpy(&mi, b + off, 4); memcpy(&nv, b + off + 4, 4); off += 8u;
        SlHsRange* rg = &m->range[m->nrange++];
        rg->mat = -1; rg->first = o; rg->count = nv;
        if (mi < nmat) {
            const Mat4* mt = &mats[mi];
            memcpy(rg->base, mt->col, sizeof rg->base);
            if (rg->base[3] <= 0.0f) rg->base[3] = 1.0f;
            rg->pbr[0] = mt->rough; rg->pbr[1] = mt->metal;
            rg->pbr[2] = (mt->flags & 2u) ? 0.5f : (mt->flags & 8u) ? 0.3f : 0.0f;
            int w = 0, h = 0, c = 0;
            if ((mt->flags & 1u) && mt->len[0]) {
                unsigned char* px = stbi_load_from_memory(b + mt->at[0], (int)mt->len[0], &w, &h, &c, 4);
                if (px) { rg->tex = px; rg->tex_w = (uint32_t)w; rg->tex_h = (uint32_t)h; }
            }
            if ((mt->flags & 4u) && mt->len[1]) {
                unsigned char* px = stbi_load_from_memory(b + mt->at[1], (int)mt->len[1], &w, &h, &c, 4);
                if (px) { rg->nrm = px; rg->nrm_w = (uint32_t)w; rg->nrm_h = (uint32_t)h; }
            }
        } else {
            rg->base[0] = rg->base[1] = rg->base[2] = 0.6f; rg->base[3] = 1.0f; rg->pbr[0] = 0.7f;
        }
        for (uint32_t i = 0; i < nv; i++, o++, off += 40u) {
            float f[8]; uint8_t jw[8];
            memcpy(f, b + off, 32); memcpy(jw, b + off + 32, 8);
            SlHsVertex* q = &v[o];
            q->pos[0] = f[0]; q->pos[1] = f[1]; q->pos[2] = f[2];
            q->nrm[0] = f[3]; q->nrm[1] = f[4]; q->nrm[2] = f[5];
            q->uv[0] = f[6]; q->uv[1] = f[7];
            int dom = 0;
            for (int k = 0; k < 4; k++) {
                q->jnt[k] = (float)(jw[k] < md->nparts ? jw[k] : 0);
                q->wgt[k] = (float)jw[4 + k] / 255.0f;
                if (jw[4 + k] > jw[4 + dom]) dom = k;
            }
            q->info[0] = q->jnt[dom]; q->info[1] = -1.0f;
            q->info[2] = q->jnt[dom];                /* Tenchu 1: the game's light of its main part */
            q->tint[0] = q->tint[1] = q->tint[2] = 128.0f;
        }
    }
    free(mats);
    m->v = v; m->nv = total; m->skinned = 1;
    md->hs = m; md->hs_failed = 0;
    psx_mod_counter_add("shadow.host.skinned_meshes", 1);
    return m;
}

static SlHsMesh* mr_host_mesh(MrModel* md) {
    if (md->hs || md->hs_failed) return md->hs;
    md->hs_failed = 1;
    if (md->version == 4u) return mr_host_mesh_v4(md);
    if (md->version == 2u && !mr_join_parts(md)) return NULL;
    const MrList* p = &md->all;
    uint32_t nt = 0;
    for (uint32_t i = 0; i < p->n; i++) nt += !(p->t[i].flags & 2u);
    if (!nt) return NULL;
    SlHsVertex* v = (SlHsVertex*)calloc((size_t)nt * 3u, sizeof *v);
    SlHsMesh* m = (SlHsMesh*)calloc(1, sizeof *m);
    if (!v || !m) { free(v); free(m); return NULL; }
    md->hs_nmat = md->nmat;                       /* live (loaded) materials keep their index */
    int* tmat = (int*)malloc((size_t)p->n * sizeof *tmat);
    if (!tmat) { free(v); free(m); return NULL; }
    for (uint32_t i = 0; i < p->n; i++) {
        const MrTri* t = &p->t[i];
        tmat[i] = -2;
        if (t->flags & 2u) continue;
        int mat = -1;
        if (t->flags & 1u) {
            if (t->mat < md->nmat) mat = t->mat;
            else {
                for (uint32_t k = md->nmat; k < md->hs_nmat; k++)
                    if (md->hs_tsb[k] == t->tsb && md->hs_cba[k] == t->cba) { mat = (int)k; break; }
                if (mat < 0 && md->hs_nmat < SL_HS_MAXMAT) {
                    mat = (int)md->hs_nmat++;
                    md->hs_tsb[mat] = t->tsb; md->hs_cba[mat] = t->cba;
                }
            }
        }
        tmat[i] = mat;
    }
    /* Vertices grouped by material (untextured first), one range each: the renderer draws a
     * range at a time with that material's HD replacement, when the pack has one. */
    uint32_t o = 0;
    for (int mat = -1; mat < (int)md->hs_nmat; mat++) {
      SlHsRange* rg = &m->range[m->nrange];
      memset(rg, 0, sizeof *rg);
      rg->mat = mat; rg->first = o;
      int key_tsb = -1, key_cba = -1;             /* the pack's own page / palette (map lookup) */
      rg->lim[0] = 255; rg->lim[1] = 255; rg->lim[2] = 0; rg->lim[3] = 0;
      for (uint32_t i = 0; i < p->n; i++) {
        if (tmat[i] != mat) continue;
        const MrTri* t = &p->t[i];
        if (key_tsb < 0) { key_tsb = t->tsb; key_cba = t->cba; }
        for (int k = 0; k < 3; k++) {
            if (t->uv[k][0] < rg->lim[0]) rg->lim[0] = t->uv[k][0];
            if (t->uv[k][1] < rg->lim[1]) rg->lim[1] = t->uv[k][1];
            if (t->uv[k][0] > rg->lim[2]) rg->lim[2] = t->uv[k][0];
            if (t->uv[k][1] > rg->lim[3]) rg->lim[3] = t->uv[k][1];
        }
        for (int k = 0; k < 3; k++, o++) {
            SlHsVertex* q = &v[o];
            q->pos[0] = t->v[k][0]; q->pos[1] = t->v[k][1]; q->pos[2] = t->v[k][2];
            if (p->nrm) {
                q->nrm[0] = p->nrm[i][k][0] / 127.0f; q->nrm[1] = p->nrm[i][k][1] / 127.0f; q->nrm[2] = p->nrm[i][k][2] / 127.0f;
            }
            q->uv[0] = t->uv[k][0] + 0.5f; q->uv[1] = t->uv[k][1] + 0.5f;
            q->info[0] = t->part[k]; q->info[1] = (float)mat;
            q->info[2] = (t->vflags >> k & 1u) ? (float)t->shade[k]
                       : md->version == 2u ? (float)t->part[k] : -1.0f;   /* Tenchu 1: its part's light */
            q->tint[0] = t->rgb[k][0]; q->tint[1] = t->rgb[k][1]; q->tint[2] = t->rgb[k][2];
        }
      }
      rg->count = o - rg->first;
      if (rg->count && mat >= 0) mr_range_map(md, rg, key_tsb, key_cba);
      if (rg->count) m->nrange++;
    }
    free(tmat);
    if (!p->nrm) mr_smooth_normals(v, o);
    m->v = v; m->nv = o;
    md->hs = m; md->hs_failed = 0;
    return m;
}

static int mr_host_draw(MrRange* r, float ofx, float ofy);

/* Tenchu 1 draws a character part by part (one range each). When the GPU reaches the first
 * of them, every part of that character in the same game frame has been recorded (the game
 * builds the whole frame before it draws it): their matrices make one host draw, and the other
 * parts' triangles are then dropped without drawing. A part the game did not draw this frame
 * is collapsed behind the camera. Returns 1 when the host layer drew (or had drawn) it. */
static int mr_host_draw_parts(MrRange* r, float ofx, float ofy) {
    if (r->hosted) return r->hosted > 0;
    const MrModel* md = &s_models[r->model];
    static MrRange g;
    g = *r;
    g.part = -1; g.nmat = md->nparts; g.shade_tab = 0;
    uint32_t have = 0;
    MrRange* mine[MR_MAXP] = {0};
    for (uint32_t k = 0; k < MR_RANGES && k < s_rng_next; k++) {
        MrRange* q = &s_rng[(s_rng_next - 1u - k) % MR_RANGES];
        if (q->obj != r->obj || q->epoch != r->epoch || q->model != r->model || q->part < 0 ||
            (uint32_t)q->part >= md->nparts || (have >> q->part & 1u)) continue;
        if (q->checked == 0) q->checked = mr_hash(q->lo, q->hi) == q->hash ? 1 : -1;
        if (q->checked < 0) continue;
        g.mat[q->part] = q->mat[0];
        g.plight[q->part] = q->light;
        mine[q->part] = q;
        have |= 1u << q->part;
    }
    for (uint32_t k = 0; k < md->nparts; k++)
        if (!(have >> k & 1u)) { memset(&g.mat[k], 0, sizeof g.mat[k]); g.mat[k].tr[2] = -4096; g.plight[k] = 0; }
    const int ok = mr_host_draw(&g, ofx, ofy);
    for (uint32_t k = 0; k < md->nparts; k++)
        if (mine[k]) mine[k]->hosted = ok ? 1 : -1;
    r->hosted = ok ? 1 : -1;
    if (ok && have != (md->nparts >= 32 ? 0xFFFFFFFFu : (1u << md->nparts) - 1u))
        psx_mod_counter_add("shadow.host.parts_missing", 1);
    return ok;
}

/* One host draw for a whole mesh (Tenchu 2: as the game draws it; Tenchu 1: a character's
 * parts gathered by mr_host_draw_parts). Returns 1 when handled (the caller then emits only
 * the semi-transparent triangles through the PS1 path). */
static int mr_host_draw(MrRange* r, float ofx, float ofy) {
    MrModel* md = &s_models[r->model];
    SlHsMesh* m = mr_host_mesh(md);
    if (!m) return 0;
    static SlHsDraw d;
    memset(&d, 0, sizeof d);
    d.magic = SL_HS_MAGIC;
    d.mesh = m;
    d.nparts = r->nmat < SL_HS_MAXP ? r->nmat : SL_HS_MAXP;
    d.nmat = md->hs_nmat;
    d.h = (float)r->h; d.ofx = ofx; d.ofy = ofy;
    for (uint32_t i = 0; i < d.nparts; i++)
        for (int row = 0; row < 3; row++) {
            for (int c = 0; c < 3; c++) d.part[i][4 * row + c] = (float)r->mat[i].rt[3 * row + c] / 4096.0f;
            d.part[i][4 * row + 3] = (float)r->mat[i].tr[row];
        }
    if (md->version == 4u)                        /* R6g: skin matrices = part x inverse bind */
        for (uint32_t i = 0; i < d.nparts; i++) {
            const float* P = d.part[i]; const float* I = md->inv[i];
            float o[12];
            for (int row = 0; row < 3; row++) {
                for (int c = 0; c < 3; c++)
                    o[4 * row + c] = P[4 * row] * I[c] + P[4 * row + 1] * I[4 + c] + P[4 * row + 2] * I[8 + c];
                o[4 * row + 3] = P[4 * row] * I[3] + P[4 * row + 1] * I[7] + P[4 * row + 2] * I[11] + P[4 * row + 3];
            }
            memcpy(d.part[i], o, sizeof o);
        }
    for (uint32_t k = 0; k < md->hs_nmat; k++) {
        const int live = k < md->nmat;
        d.mat[k][0] = live ? r->live_tsb[k] : md->hs_tsb[k];
        d.mat[k][1] = live ? r->live_cba[k] : md->hs_cba[k];
    }
    if (r->shade_tab) {
        for (int k = 0; k < 256; k++) d.lut[k] = psx_mod_read_word(r->shade_tab + 4u * (uint32_t)k) | 0xFF000000u;
        d.flags |= 1u;
    } else if ((md->version == 2u || md->version == 4u) && s_t1_light) {
        /* Tenchu 1: each part's light as the lighting table (the mesh's vertices index it by
         * part); parts without one stay as the texture is (0x80). */
        for (int k = 0; k < 256; k++) d.lut[k] = 0xFF808080u;
        for (uint32_t k = 0; k < md->nparts && k < 256u; k++)
            if (r->plight[k]) d.lut[k] = r->plight[k] | 0xFF000000u;
        d.flags |= 1u;
    }
    if (sl_moon_view[3] > 0.0f) {
        d.light[0] = sl_moon_view[0]; d.light[1] = sl_moon_view[1]; d.light[2] = sl_moon_view[2];
    } else {
        d.light[0] = 0.36f; d.light[1] = 0.82f; d.light[2] = 0.44f;
    }
    d.light[3] = s_host_strength;
    memcpy(d.pbr, s_host_pbr, sizeof d.pbr);
    memcpy(d.matcfg, s_host_mat, sizeof d.matcfg);
    /* screen bounds of the mesh (for the renderer's dirty tracking), and its view-space bounds
     * (the shadow tile is fitted to them) */
    float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f;
    float lo[3] = {1e9f, 1e9f, 1e9f}, hi[3] = {-1e9f, -1e9f, -1e9f};
    /* "Down" for the ground plane under it: the root part's model y axis (PS1 y points down) in
     * view space, and the lowest point along it (the feet). */
    float dn[3] = { d.part[0][1], d.part[0][5], d.part[0][9] }, feet = -1e9f;
    {
        const float m = sqrtf(dn[0] * dn[0] + dn[1] * dn[1] + dn[2] * dn[2]);
        if (m > 1e-6f) { dn[0] /= m; dn[1] /= m; dn[2] /= m; } else { dn[0] = 0.0f; dn[1] = 1.0f; dn[2] = 0.0f; }
    }
    const float h = (float)r->h;
    for (uint32_t i = 0; i < m->nv; i++) {
        const SlHsVertex* q = &m->v[i];
        const int pi = (uint32_t)q->info[0] < d.nparts ? (int)q->info[0] : 0;
        const float* P = d.part[pi];
        if (P[0] == 0.0f && P[4] == 0.0f && P[8] == 0.0f && P[1] == 0.0f && P[5] == 0.0f && P[9] == 0.0f)
            continue;                             /* a part not drawn this frame (Tenchu 1) */
        const float z = P[8] * q->pos[0] + P[9] * q->pos[1] + P[10] * q->pos[2] + P[11];
        const float x = P[0] * q->pos[0] + P[1] * q->pos[1] + P[2] * q->pos[2] + P[3];
        const float y = P[4] * q->pos[0] + P[5] * q->pos[1] + P[6] * q->pos[2] + P[7];
        const float w[3] = {x, y, z};
        for (int c = 0; c < 3; c++) { if (w[c] < lo[c]) lo[c] = w[c]; if (w[c] > hi[c]) hi[c] = w[c]; }
        const float along = w[0] * dn[0] + w[1] * dn[1] + w[2] * dn[2];
        if (along > feet) feet = along;
        if (z < 32.0f) continue;
        const float sx = ofx + h * x / z, sy = ofy + h * y / z;
        if (sx < x0) x0 = sx;
        if (sx > x1) x1 = sx;
        if (sy < y0) y0 = sy;
        if (sy > y1) y1 = sy;
    }
    if (x1 < x0) return 1;                        /* all behind the camera: nothing to draw */
    d.bbox[0] = (int32_t)floorf(x0 < -2000.0f ? -2000.0f : x0);
    d.bbox[1] = (int32_t)floorf(y0 < -2000.0f ? -2000.0f : y0);
    d.bbox[2] = (int32_t)ceilf(x1 > 3000.0f ? 3000.0f : x1);
    d.bbox[3] = (int32_t)ceilf(y1 > 3000.0f ? 3000.0f : y1);
    float rad = 0.0f;
    for (int c = 0; c < 3; c++) {
        d.sphere[c] = 0.5f * (lo[c] + hi[c]);
        rad += 0.25f * (hi[c] - lo[c]) * (hi[c] - lo[c]);
    }
    d.sphere[3] = sqrtf(rad) * 1.05f;
    if (s_epoch != s_hs_epoch) { s_hs_epoch = s_epoch; s_hs_tile = 0; }
    d.epoch = s_epoch;
    d.tile = s_hs_tile++;
    memcpy(d.shadow, s_host_shadow, sizeof d.shadow);
    d.ground[0] = dn[0]; d.ground[1] = dn[1]; d.ground[2] = dn[2]; d.ground[3] = feet;
    mr_pick_torch(r->epoch, &d);
    sl_host_scene_submit(&d);
    psx_mod_counter_add("shadow.host.draws", 1);
    return 1;
}
#else
static int mr_host_draw(MrRange* r, float ofx, float ofy) { (void)r; (void)ofx; (void)ofy; return 0; }
static int mr_host_draw_parts(MrRange* r, float ofx, float ofy) { (void)r; (void)ofx; (void)ofy; return 0; }
#endif
static uint32_t s_out_cap = 0;
/* Draw order. With the PGXP depth buffer (the launcher always arms it with packs) opaque
 * triangles are depth-tested, so they are grouped by material: the renderer starts a new batch
 * whenever the texture page / palette (or its HD replacement) changes, and strict back-to-front
 * order switched material on nearly every triangle (one draw call each; Enhanced Tenchu 2
 * characters halved the frame rate). Semi-transparent triangles follow, back to front. Without
 * the depth buffer everything stays back to front. */
static int s_depth_on = 0;

static int mr_cmp(const void* a, const void* b) {
    const MrOut *x = (const MrOut*)a, *y = (const MrOut*)b;
    if (x->key != y->key) return x->key < y->key ? -1 : 1;
    return x->depth < y->depth ? 1 : x->depth > y->depth ? -1 : 0;   /* far first */
}

static uint16_t bgr15(uint32_t c) {
    return (uint16_t)(((c & 0xFFu) >> 3) | (((c >> 8 & 0xFFu) >> 3) << 5) | (((c >> 16 & 0xFFu) >> 3) << 10));
}

/* Vertex colour as the PS1 modulation word (0x80 = texture as is): the SLM tint, times the
 * game's lighting table entry when the vertex takes the game's lighting (Tenchu 2). */
static uint32_t mr_colour(const MrRange* r, const MrTri* t, int k, uint32_t* lut, uint32_t* have) {
    uint32_t c = t->rgb[k][0] | ((uint32_t)t->rgb[k][1] << 8) | ((uint32_t)t->rgb[k][2] << 16);
    if (r->shade_tab && (t->vflags >> k & 1u)) {
        const uint8_t s = t->shade[k];
        if (!(have[s >> 5] >> (s & 31) & 1u)) { lut[s] = psx_mod_read_word(r->shade_tab + 4u * s); have[s >> 5] |= 1u << (s & 31); }
        uint32_t out = 0;
        for (int ch = 0; ch < 3; ch++) {
            const uint32_t e = lut[s] >> (8 * ch) & 0xFFu, tint = t->rgb[k][ch];
            uint32_t v = e * tint / 128u;
            out |= (v > 255u ? 255u : v) << (8 * ch);
        }
        c = out;
    }
    if (r->light) {                    /* Tenchu 1: the game's lighting of this part */
        uint32_t out = 0;
        for (int ch = 0; ch < 3; ch++) {
            const uint32_t v = (c >> (8 * ch) & 0xFFu) * (r->light >> (8 * ch) & 0xFFu) / 128u;
            out |= (v > 255u ? 255u : v) << (8 * ch);
        }
        c = out;
    }
    return c;
}

static void mr_emit(MrRange* r, int offx, int offy) {
    const MrModel* md = &s_models[r->model];
    const MrList* p = r->part >= 0 ? &md->part[r->part] : &md->all;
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
    const int hosted = s_hs_on && (r->part < 0 ? mr_host_draw(r, ofx, ofy) : mr_host_draw_parts(r, ofx, ofy));
    for (uint32_t i = 0; i < p->n; i++) {
        const MrTri* t = &p->t[i];
        if (hosted && !(t->flags & 2u)) continue;   /* drawn by the host scene layer */
        MrOut* o = &s_out[n];
        int ok = 1;
        for (int k = 0; k < 3 && ok; k++) {
            const MrMat* m = &r->mat[r->part >= 0 ? 0 : (t->part[k] < r->nmat ? t->part[k] : 0)];
            const float vx = t->v[k][0], vy = t->v[k][1], vz = t->v[k][2];
            const float x = (m->rt[0] * vx + m->rt[1] * vy + m->rt[2] * vz) / 4096.0f + (float)m->tr[0];
            const float y = (m->rt[3] * vx + m->rt[4] * vy + m->rt[5] * vz) / 4096.0f + (float)m->tr[1];
            const float z = (m->rt[6] * vx + m->rt[7] * vy + m->rt[8] * vz) / 4096.0f + (float)m->tr[2];
            if (z < 32.0f) { ok = 0; break; }
            o->cx[k] = x; o->cy[k] = y;
            o->sx[k] = ofx + h * x / z;
            o->sy[k] = ofy + h * y / z;
            o->z[k] = z > 65535.0f ? 65535.0f : z;
            ok = fabsf(o->sx[k]) < 2000.0f && fabsf(o->sy[k]) < 2000.0f;
        }
        if (!ok) continue;
        o->depth = o->z[0] + o->z[1] + o->z[2];
        o->t = t;
        /* Far to near (semi-transparent last). Grouping by texture first relied on the depth
         * test to hide what lies behind, which does not always hold (Smooth motion's redraws):
         * the inside of Echigoya's head was then painted over his face (user report 2026-12-03). */
        o->key = (s_depth_on && (t->flags & 2u)) ? 0x80000000u : 0u;
        if (s_sort_tex && s_depth_on && !(t->flags & 2u) && (t->flags & 1u)) {   /* A/B: the old order */
            const int live = r->part < 0 && t->mat < md->nmat;
            const uint32_t tsb = live ? r->live_tsb[t->mat] : t->tsb, cba = live ? r->live_cba[t->mat] : t->cba;
            o->key = 1u + (((tsb & 0x1FFu) << 16 | cba) & 0x7FFFFFFEu);
        }
        n++;
    }
    qsort(s_out, n, sizeof(MrOut), mr_cmp);
    const int fg_on = s_fg_ids && gl_renderer_frame_generation();
    uint32_t lut[256], have[8] = {0};
    int semi = -2;                                         /* forces the first triangle's state */
    __real_gr_set_texture_window(0);
    for (uint32_t i = 0; i < n; i++) {
        const MrOut* o = &s_out[i];
        const MrTri* t = o->t;
        const int live = r->part < 0 && t->mat < md->nmat;
        const uint16_t tsb = live ? r->live_tsb[t->mat] : t->tsb, cba = live ? r->live_cba[t->mat] : t->cba;
        const int want = (t->flags & 2u) ? (int)((tsb >> 5) & 3u) : -1;
        if (want != semi) { __real_gr_set_semi_transparency(want >= 0, want >= 0 ? want : s_semi_m); semi = want; }
        int ix[3], iy[3];
        int32_t fx[3], fy[3];
        float q[3], qmax = 0.0f;
        uint32_t col[3];
        for (int k = 0; k < 3; k++) {
            ix[k] = (int)lrintf(o->sx[k]); iy[k] = (int)lrintf(o->sy[k]);
            fx[k] = (int32_t)lrintf(o->sx[k] * 65536.0f); fy[k] = (int32_t)lrintf(o->sy[k] * 65536.0f);
            q[k] = 1.0f / o->z[k];
            if (q[k] > qmax) qmax = q[k];
            col[k] = mr_colour(r, t, k, lut, have);
        }
        if (fg_on) {                           /* this vertex's identity for Smooth motion */
            uint32_t id[3]; int32_t pc[9], hh[3];
            const uint32_t ti = (uint32_t)(t - p->t);
            for (int k = 0; k < 3; k++) {
                uint32_t hsh = 2166136261u;
                const uint32_t w[4] = {r->obj ^ 0x5A17E000u, (uint32_t)r->model << 8 | (uint32_t)(r->part + 1), ti, (uint32_t)k};
                for (int q = 0; q < 4; q++) { hsh ^= w[q]; hsh *= 16777619u; }
                id[k] = (hsh & 0x00FFFFFFu) | 0xA5000000u;   /* marker: an object to Smooth motion (fg_objects_patch.cmake) */
                if (s_fg_ids == 2) id[k] = 0;              /* test: records without identities */
                if (s_fg_ids == 1 && k > 0) id[k] = 0;     /* one corner per triangle: the others follow it (neighbour rule) */
                pc[3 * k] = (int32_t)lrintf(o->cx[k]); pc[3 * k + 1] = (int32_t)lrintf(o->cy[k]);
                pc[3 * k + 2] = (int32_t)lrintf(o->z[k]); hh[k] = (int32_t)h;
            }
            gl_renderer_fg_source(id, pc, hh, ix, iy);
        }
        gr_set_depth_triangle(1, o->z[0], o->z[1], o->z[2]);
        __real_gr_set_precise_triangle(1, fx[0], fy[0], fx[1], fy[1], fx[2], fy[2]);
        if (t->flags & 1u) {
            gr_set_perspective_triangle(1, q[0] / qmax, q[1] / qmax, q[2] / qmax);
            __real_gr_draw_shaded_textured_triangle(ix[0], iy[0], t->uv[0][0], t->uv[0][1], col[0],
                                                    ix[1], iy[1], t->uv[1][0], t->uv[1][1], col[1],
                                                    ix[2], iy[2], t->uv[2][0], t->uv[2][1], col[2],
                                                    (uint16_t)((cba & 0x3Fu) * 16u), (uint16_t)(cba >> 6),
                                                    tsb, 0);
        } else {
            gr_set_perspective_triangle(0, 0.0f, 0.0f, 0.0f);
            __real_gr_draw_gouraud_triangle(ix[0], iy[0], bgr15(col[0]), ix[1], iy[1], bgr15(col[1]),
                                            ix[2], iy[2], bgr15(col[2]));
        }
    }
    gr_set_perspective_triangle(0, 0.0f, 0.0f, 0.0f);
    __real_gr_set_semi_transparency(s_semi_e, s_semi_m);
    __real_gr_set_texture_window(s_texwin);
    psx_mod_counter_add("shadow.models.tris_drawn", n);
}

/* Drop a marked original triangle; the first one of its range draws the replacement. x0/y0:
 * the original's first vertex as drawn, so drawn minus packet coordinates = drawing offset. */
static int mr_take(int x0, int y0) {
    MrRange* r = s_skip;
    s_skip = NULL;
    if (!r) return 0;
    if (s_debug && ((s_skip_first & 0x1FFFFFFFu) < (r->lo & 0x1FFFFFFFu) || (s_skip_first & 0x1FFFFFFFu) >= (r->hi & 0x1FFFFFFFu))) {
        MrDrop* d = &s_drops[s_ndrops++ % 64u];      /* a triangle whose first vertex is outside its range */
        d->addr = s_skip_first; d->lo = s_skip_addr; d->hi = r->hi; d->epoch = r->epoch; d->now = s_epoch;
    }
    if (!r->emitted) { r->emitted = 1; if (s_debug != 2) mr_emit(r, x0 - s_skip_raw_x, y0 - s_skip_raw_y); }
    /* The renderer keeps a triangle's sub-pixel position, depth and perspective until the next
     * draw consumes them; the dropped original's must not reach the next draw (a HUD sprite
     * after the character's nearest triangle lost its place and depth that way). */
    __real_gr_set_precise_triangle(0, 0, 0, 0, 0, 0, 0);
    gr_set_perspective_triangle(0, 0.0f, 0.0f, 0.0f);
    gr_set_depth_triangle(0, 0.0f, 0.0f, 0.0f);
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
    { const int X[3] = {x0, x1, x2}, Y[3] = {y0, y1, y2}, U[3] = {u0, u1, u2}, V[3] = {v0, v1, v2};
      lp_note(0, X, Y, U, V, 3, clut_x, clut_y, texpage); }
    __real_gr_draw_textured_triangle(x0, y0, u0, v0, x1, y1, u1, v1, x2, y2, u2, v2, clut_x, clut_y, texpage);
}
void __wrap_gr_draw_shaded_textured_triangle(int x0, int y0, int u0, int v0, uint32_t c0,
                                             int x1, int y1, int u1, int v1, uint32_t c1,
                                             int x2, int y2, int u2, int v2, uint32_t c2,
                                             uint16_t clut_x, uint16_t clut_y, uint16_t texpage, int raw) {
    if (mr_take(x0, y0)) return;
    { const int X[3] = {x0, x1, x2}, Y[3] = {y0, y1, y2}, U[3] = {u0, u1, u2}, V[3] = {v0, v1, v2};
      lp_note(0, X, Y, U, V, 3, clut_x, clut_y, texpage); }
    __real_gr_draw_shaded_textured_triangle(x0, y0, u0, v0, c0, x1, y1, u1, v1, c1, x2, y2, u2, v2, c2,
                                            clut_x, clut_y, texpage, raw);
}

/* Character lighting with shadows on and SHADOW_HOST_TORCH not "0". */
static int mr_torch_wanted(void) {
#if defined(SHADOW_LEGACY_HOST_SCENE)
    return s_torch_on;
#else
    return 0;
#endif
}

/* The game's sprite sort: the developer probe and the lantern lights (both read-only). */
static int mr_sprite_sort(struct CPUState* cpu) {
    lp_sprite_sort(cpu);
#if defined(SHADOW_LEGACY_HOST_SCENE)
    mr_lamp_note(cpu);
#endif
    return 0;                                                          /* original runs */
}

static void mr_hook(const char* name, uint32_t addr, int (*fn)(struct CPUState*), const uint32_t guard[4]) {
    if (func_override_add_guarded(name, addr, fn, guard, 4, FO_CREDIT_SELF) < 0)
        psx_mod_counter_add("shadow.models.register_failed", 1);
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_model_replace) {
    const char* dir = getenv("SHADOW_MODEL_PACK");
    if (!dir || !dir[0]) return;
    mr_load_pack(dir);
    if (!s_nmodels) return;
    s_on = 1;
    const char* dbg = getenv("SHADOW_MODEL_DEBUG");
    s_debug = dbg ? atoi(dbg) : 0;   /* its command is registered on the first draw (registry not up yet) */
    { const char* gl = getenv("SHADOW_T1_GAME_LIGHT");          /* 0: replacements ignore the game's lighting (A/B) */
      if (gl && gl[0] == '0') s_t1_light = 0; }
    { const char* so = getenv("SHADOW_MODEL_SORT");
      if (so && !strcmp(so, "tex")) s_sort_tex = 1; }
    { const char* fi = getenv("SHADOW_MODEL_FG_IDS");
      if (fi && fi[0] == '0') s_fg_ids = 0;
      if (fi && fi[0] == '2') s_fg_ids = 2;
      if (fi && fi[0] == '3') s_fg_ids = 3; }                 /* every corner (A/B) */
    const char* dep = getenv("PSX_PGXP_DEPTH");
    s_depth_on = dep && dep[0] == '1';
    const char* hs = getenv("SHADOW_HOST_SCENE");
#if defined(SHADOW_LEGACY_HOST_SCENE)
    s_hs_on = hs && hs[0] == '1' && s_depth_on && sl_host_scene_available();
    s_host_ready = s_hs_on;
    if (s_hs_on) {
        const char* e;
        if ((e = getenv("SHADOW_HOST_STRENGTH")) && *e) s_host_strength = (float)atof(e);
        if ((e = getenv("SHADOW_HOST_PBR")) && *e)
            sscanf(e, "%f,%f,%f,%f", &s_host_pbr[0], &s_host_pbr[1], &s_host_pbr[2], &s_host_pbr[3]);
        if ((e = getenv("SHADOW_HOST_SHADOWS")) && *e)    /* 0 off, or "strength,bias,softness" */
            if (e[0] == '0' && !e[1]) s_host_shadow[0] = 0.0f;
            else sscanf(e, "%f,%f,%f", &s_host_shadow[1], &s_host_shadow[2], &s_host_shadow[3]);
        /* Material maps (R6e): on when the pack has them; SHADOW_HOST_MATERIALS = 0 off, or
         * "normal,roughness,metalness" scales (tests). */
        if ((e = getenv("SHADOW_HOST_MATERIALS")) && *e) {
            if (e[0] == '0' && !e[1]) s_host_mat[0] = 0.0f;
            else sscanf(e, "%f,%f,%f", &s_host_mat[1], &s_host_mat[2], &s_host_mat[3]);
        }
        if ((e = getenv("SHADOW_HOST_MATDEBUG")) && *e && s_host_mat[0] > 0.0f)   /* 1 normal, 2 roughness, 3 metalness */
            s_host_mat[0] = 1.0f + (float)atoi(e);
        /* Torch and lantern light: on with the shadows; SHADOW_HOST_TORCH = 0 off, or
         * "shadow strength,range,light strength,flame height" (tests). */
        s_torch_on = s_host_shadow[0] > 0.0f;
        if ((e = getenv("SHADOW_HOST_TORCH")) && *e) {
            if (e[0] == '0' && !e[1]) s_torch_on = 0;
            else sscanf(e, "%f,%f,%f,%f", &s_torch[0], &s_torch[1], &s_torch[2], &s_torch[3]);
        }
        psx_mod_counter_add("shadow.host.enabled", 1);
    }
#else
    (void)hs;
#endif
#if defined(SHADOW_LEGACY_GAME_tenchu1)
    static const uint32_t g_part[4] = {0x27BDFFF0u, 0xAFBF0008u, 0xAFB0000Cu, 0x8C840008u};
    mr_hook("shadow.models:part_draw", 0x8005B3A0u, mr_part_draw, g_part);
    { const char* e = getenv("SHADOW_LIGHT_PROBE");
      if (e && e[0] == '1') s_lp_on = 1;
      if (s_lp_on > 0 || mr_torch_wanted()) {
          static const uint32_t g_ss[4] = {0x27BDFF50u, 0xAFB00098u, 0x00808021u, 0xAFB300A4u};
          mr_hook("shadow.lights:sprite_sort", 0x80062508u, mr_sprite_sort, g_ss);
      } }
#else
    static const uint32_t g_xform[4] = {0x27BDFFF0u, 0xAFB20004u, 0x8C82000Cu, 0x8C990008u};   /* both transforms */
    static const uint32_t g_mesh[4] = {0x27BDFFD0u, 0xAFB00004u, 0xAFB10008u, 0xAFB2000Cu};
    mr_hook("shadow.models:xform", 0x800185CCu, mr_t2_xform, g_xform);
    mr_hook("shadow.models:xform_b", 0x80018A78u, mr_t2_xform, g_xform);
    mr_hook("shadow.models:mesh_draw", 0x80018DB0u, mr_t2_draw, g_mesh);
    { const char* e = getenv("SHADOW_LIGHT_PROBE");
      if (e && e[0] == '1') s_lp_on = 1;
      if (s_lp_on > 0 || mr_torch_wanted()) {
          static const uint32_t g_ss[4] = {0x27BDFF50u, 0xAFB00098u, 0x00808021u, 0xAFB300A4u};
          mr_hook("shadow.lights:sprite_sort", 0x800703B0u, mr_sprite_sort, g_ss);
      } }
#endif
    psx_mod_counter_add("shadow.models.enabled", (uint32_t)s_nmodels);
}

#endif
