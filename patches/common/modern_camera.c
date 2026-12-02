/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: optional orbit camera on the right stick (docs/phase5/MODERN_CAMERA.md).
 *
 * Off unless SHADOW_MODERN_CAMERA=1 (tools/shadow.py: launcher Settings -> Right stick
 * "Orbit camera", Enhanced only). Off, nothing is registered.
 *
 * Both games build their view with one look-at routine (same code in both, found 2026-12-01):
 * a0 points to a camera record {eye x,y,z; target x,y,z; roll} (s32, PS1 Y points down), and
 * the routine writes the GTE view matrix. Tenchu 1: MAIN.EXE 0x80064058, called once per frame
 * for the camera at 0x800B5CD8. Tenchu 2: GAME.EXE 0x800725D0 (camera 0x80092A48, called
 * twice per frame, plus once with a temporary record at the origin that carries only a view
 * direction, apparently for the sky), TRIAL.EXE 0x8006C198 (same code).
 *
 * The wrap leaves the game's camera logic alone. For the duration of the call only, it turns
 * the record by the player's yaw/pitch offset, then restores it. A normal record orbits its
 * eye around the target (the player); an origin record (direction only) has its direction
 * turned the same way. The offset follows the right stick (host time based, so it does not
 * depend on how often the routine runs); R3 resets it. Everything the game computes from the
 * matrix (drawing, its own on-screen tests) sees the orbited view, as the player does.
 * Movement is the game's own (tank controls: forward is the character's facing).
 *
 * The same wrap also serves Left stick "Direction" (SHADOW_ANALOG_MOVE) and Remastered
 * Lighting (SHADOW_LIGHTING: sends the moon direction in the current view to the post pass);
 * with all three off nothing is registered.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

#include <SDL3/SDL.h>

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

/* host_overlay.h: a live value for a post-preset uniform (main or emulation thread). */
extern void psx_host_set_post_uniform(const char* name, float x, float y, float z, float w);

#if !defined(SHADOW_LEGACY_GAME_tenchu1) && !defined(SHADOW_LEGACY_GAME_tenchu2)
int shadow_analog_transform(const PSXModPadFrame* f, PSXModPadOutput* out) { (void)f; (void)out; return 0; }
int shadow_analog_enabled(void) { return 0; }
#endif

#if defined(SHADOW_LEGACY_GAME_tenchu1) || defined(SHADOW_LEGACY_GAME_tenchu2)

#define SL_YAW_SPEED   2.6f    /* rad/s at full deflection */
#define SL_PITCH_SPEED 1.2f
#define SL_PITCH_MIN  -0.15f   /* elevation of the eye above the target, rad */
#define SL_PITCH_MAX   1.30f
#define SL_DZ          0.22f   /* right-stick dead zone (fraction of full travel) */

static float s_yaw = 0.0f, s_pitch = 0.0f;
static int s_orbit = 0;   /* SHADOW_MODERN_CAMERA=1 */
static Uint64 s_last_ms = 0;
static int s_r3_was = 0;

/* First connected gamepad: the runtime's own handle when it has one open, else our own
 * (SDL reference-counts opens; ours is kept while that pad stays connected). */
static SDL_Gamepad* s_own = NULL;
static SDL_Gamepad* sl_pad(void) {
    if (s_own && SDL_GamepadConnected(s_own)) return s_own;
    if (s_own) { SDL_CloseGamepad(s_own); s_own = NULL; }
    int n = 0;
    SDL_JoystickID* ids = SDL_GetGamepads(&n);
    SDL_Gamepad* g = NULL;
    if (ids) {
        if (n > 0) {
            g = SDL_GetGamepadFromID(ids[0]);
            if (!g) g = s_own = SDL_OpenGamepad(ids[0]);
        }
        SDL_free(ids);
    }
    return g;
}

static float sl_axis(SDL_Gamepad* g, SDL_GamepadAxis a) {
    float v = (float)SDL_GetGamepadAxis(g, a) / 32767.0f;
    if (v > 1.0f) v = 1.0f;
    if (v < -1.0f) v = -1.0f;
    return v;
}

static void sl_update(void) {
    const Uint64 now = SDL_GetTicks();
    float dt = s_last_ms ? (float)(now - s_last_ms) / 1000.0f : 0.0f;
    s_last_ms = now;
    if (dt <= 0.0f) return;
    if (dt > 0.1f) dt = 0.1f;
    SDL_Gamepad* g = sl_pad();
    if (!g) { psx_mod_counter_add("shadow.camera.no_pad", 1); return; }
    const int r3 = SDL_GetGamepadButton(g, SDL_GAMEPAD_BUTTON_RIGHT_STICK) ? 1 : 0;
    if (r3 && !s_r3_was) { s_yaw = 0.0f; s_pitch = 0.0f; psx_mod_counter_add("shadow.camera.reset", 1); }
    s_r3_was = r3;
    float x = sl_axis(g, SDL_GAMEPAD_AXIS_RIGHTX), y = sl_axis(g, SDL_GAMEPAD_AXIS_RIGHTY);
    const float m = sqrtf(x * x + y * y);
    if (m <= SL_DZ) return;
    const float k = (m > 1.0f ? 1.0f : (m - SL_DZ) / (1.0f - SL_DZ)) / m;   /* rescale outside the dead zone */
    x *= k; y *= k;
    s_yaw += x * SL_YAW_SPEED * dt;
    if (s_yaw > 3.14159265f) s_yaw -= 6.28318531f;
    if (s_yaw < -3.14159265f) s_yaw += 6.28318531f;
    s_pitch -= y * SL_PITCH_SPEED * dt;   /* inverted (maintainer, 2026-12-01): stick up (y < 0) raises the camera, looking down */
}

/* Turn vector (x,y,z) (Y down) by the yaw offset about the vertical axis and by the pitch
 * offset in elevation (clamped as an absolute elevation), keeping its length. */
static void sl_turn(double* x, double* y, double* z) {
    const double r = sqrt(*x * *x + *z * *z), len = sqrt(r * r + *y * *y);
    if (len < 1.0) return;
    double el = atan2(-*y, r) + (double)s_pitch;
    if (el < SL_PITCH_MIN) el = SL_PITCH_MIN;
    if (el > SL_PITCH_MAX) el = SL_PITCH_MAX;
    double hx = r > 0.0 ? *x / r : 1.0, hz = r > 0.0 ? *z / r : 0.0;
    const double c = cos((double)s_yaw), s = sin((double)s_yaw);
    const double nx = hx * c - hz * s, nz = hx * s + hz * c;
    const double nr = len * cos(el);
    *x = nx * nr; *z = nz * nr; *y = -len * sin(el);
}

static uint32_t sl_rd(uint32_t a) { return psx_mod_read_word(a); }

/* ---- Analog movement (SHADOW_ANALOG_MOVE=1; docs/phase5/ANALOG_MOVEMENT.md) ----------------
 * The games use tank controls (forward = facing, left/right turn). With this on, the left
 * stick gives a direction relative to the view and the character runs that way:
 *  - the look-at wrap records the camera's forward direction (the orbited view when the orbit
 *    camera is on);
 *  - the pad transform (sl_analog_transform, registered by right_stick_look.c) turns the stick
 *    into a wanted facing and presents the game with directions only;
 *  - Tenchu 1: the game is sent "forward" and the player's facing (rotation record pointed to
 *    by gp+0x818 of MAIN.EXE, gp = 0x80095340, +2, 4096 per turn) is turned toward the wanted
 *    one here, before the next player update, only in its stand (0x501), run (0x600) and
 *    turn-in-place (0x505) states (gp+0x824);
 *  - Tenchu 2: nothing is written. Its pad is already read relative to the live camera, which
 *    swings behind the character as it turns (so a held direction circles); the transform
 *    gives it the latched world direction re-expressed in the live camera's frame.
 * Facing convention (both games, measured): 0 runs toward -Z; facing = atan2(dx, dz) + 2048. */
static int s_analog = 0;
static float s_cam_fx = 0.0f, s_cam_fz = 1.0f;
static int s_cam_valid = 0;
static volatile int s_want = -1;          /* wanted facing 0..4095, -1 = none */
static volatile Uint64 s_want_ms = 0;

#if defined(SHADOW_LEGACY_GAME_tenchu1)
#define SL_T1_GP 0x80095340u
static void sl_t1_steer(void) {
    if (s_want < 0 || SDL_GetTicks() - s_want_ms > 150) return;
    const uint32_t st = psx_mod_read_word(SL_T1_GP + 0x824u) & 0xFFFFu;
    if (st != 0x501u && st != 0x600u && st != 0x505u) return;
    const uint32_t rp = psx_mod_read_word(SL_T1_GP + 0x818u);
    if ((rp & 3u) || rp < 0x80010000u || rp >= 0x80200000u) return;
    const uint32_t w = psx_mod_read_word(rp);
    const int cur = (int)((w >> 16) & 0xFFFu);
    int d = (s_want - cur) & 0xFFF;
    if (d > 2048) d -= 4096;
    /* Smooth but quick: the look-at runs at the game's 30 Hz, so 250 per call is ~1.8 turns/s. */
    const int lim = 250;
    if (d > lim) d = lim;
    if (d < -lim) d = -lim;
    const uint32_t ny = (uint32_t)((cur + d) & 0xFFF);
    psx_mod_write_word(rp, (w & 0x0000FFFFu) | (ny << 16));
    psx_mod_counter_add("shadow.analog.t1_steer", 1);
}
#endif

/* Remastered moonlight (SHADOW_LIGHTING=1, patches/common/postfx/light.glsl): a fixed world
 * direction towards the moon (PS1 world, Y down: high, from one side) turned into the view of
 * the camera record about to be used, sent as the post pass's live uniform u_light (view space
 * as the pass rebuilds it: x right, y up, z forward). Reads guest RAM only. */
static int s_light = 0, s_host_light = 0;
/* The same direction in the GTE's view space (y down) for the host scene layer (host_scene.h);
 * w = 1 once set. Written here on the emulation thread, copied into each host draw. */
float sl_moon_view[4] = {0.0f, 0.0f, 1.0f, 0.0f};
static void sl_light_from_record(uint32_t rec) {
    const double ex = (int32_t)sl_rd(rec), ey = (int32_t)sl_rd(rec + 4u), ez = (int32_t)sl_rd(rec + 8u);
    const double tx = (int32_t)sl_rd(rec + 12u), ty = (int32_t)sl_rd(rec + 16u), tz = (int32_t)sl_rd(rec + 20u);
    if (ex == 0.0 && ey == 0.0 && ez == 0.0) return;          /* direction-only (sky) record */
    double fx = tx - ex, fy = ty - ey, fz = tz - ez;
    const double fm = sqrt(fx * fx + fy * fy + fz * fz);
    if (fm < 1.0) return;
    fx /= fm; fy /= fm; fz /= fm;
    /* right = forward x world-up (0,-1,0); screen up = right x forward */
    double rx = fz, ry = 0.0, rz = -fx;
    const double rm = sqrt(rx * rx + rz * rz);
    if (rm < 1e-6) return;
    rx /= rm; rz /= rm;
    const double ux = ry * fz - rz * fy, uy = rz * fx - rx * fz, uz = rx * fy - ry * fx;
    static const double L[3] = {0.36, -0.82, 0.44};             /* towards the moon (|L| ~ 1) */
    const float vx = (float)(L[0] * rx + L[1] * ry + L[2] * rz);
    const float vy = (float)(L[0] * ux + L[1] * uy + L[2] * uz);
    const float vz = (float)(L[0] * fx + L[1] * fy + L[2] * fz);
    sl_moon_view[0] = vx; sl_moon_view[1] = -vy; sl_moon_view[2] = vz; sl_moon_view[3] = 1.0f;
    if (!s_light) return;
    psx_host_set_post_uniform("u_light", vx, vy, vz, 0.0f);
    psx_mod_counter_add("shadow.light.updates", 1);
}

static int sl_lookat(struct CPUState* cpu) {
    const uint32_t rec = cpu->gpr[4];
    psx_mod_counter_add("shadow.camera.calls", 1);
    if (s_orbit) sl_update();
    /* Camera forward for analog movement: target - eye of a normal record, orbit applied. */
    if (s_analog && !(rec & 3u) && rec >= 0x80000000u && rec < 0x80800000u) {
        const int32_t ex = (int32_t)sl_rd(rec), ez = (int32_t)sl_rd(rec + 8u);
        const int32_t tx = (int32_t)sl_rd(rec + 12u), tz = (int32_t)sl_rd(rec + 20u);
        if (ex || ez) {   /* the game's own view direction (the orbit is applied in the transform) */
            const double fx = (double)tx - ex, fz = (double)tz - ez;
            const double m = sqrt(fx * fx + fz * fz);
            if (m > 1.0) { s_cam_fx = (float)(fx / m); s_cam_fz = (float)(fz / m); s_cam_valid = 1; }
        }
#if defined(SHADOW_LEGACY_GAME_tenchu1)
        sl_t1_steer();
#endif
    }
    const int rec_ok = !(rec & 3u) && rec >= 0x80000000u && rec < 0x80800000u;
    if (!s_orbit || (s_yaw == 0.0f && s_pitch == 0.0f) || !rec_ok) {
        if ((s_light || s_host_light) && rec_ok) sl_light_from_record(rec);
        func_override_call_original(cpu);
        return 1;
    }
    uint32_t w[6];
    for (int i = 0; i < 6; i++) w[i] = sl_rd(rec + 4u * (uint32_t)i);
    const double ex = (int32_t)w[0], ey = (int32_t)w[1], ez = (int32_t)w[2];
    const double tx = (int32_t)w[3], ty = (int32_t)w[4], tz = (int32_t)w[5];
    int slot;   /* first word index we rewrite (eye 0, or target 3) */
    double vx, vy, vz;
    if (w[0] == 0u && w[1] == 0u && w[2] == 0u) {
        /* Direction-only record: the view direction turns as the orbited eye's does. */
        vx = -tx; vy = -ty; vz = -tz;
        sl_turn(&vx, &vy, &vz);
        vx = -vx; vy = -vy; vz = -vz;
        slot = 3;
    } else {
        vx = ex - tx; vy = ey - ty; vz = ez - tz;
        sl_turn(&vx, &vy, &vz);
        vx += tx; vy += ty; vz += tz;
        slot = 0;
    }
    const uint32_t n[3] = {(uint32_t)(int32_t)lround(vx), (uint32_t)(int32_t)lround(vy),
                           (uint32_t)(int32_t)lround(vz)};
    for (int i = 0; i < 3; i++) psx_mod_write_word(rec + 4u * (uint32_t)(slot + i), n[i]);
    if (s_light || s_host_light) sl_light_from_record(rec);   /* the orbited view */
    func_override_call_original(cpu);
    /* Restore the game's record (unless the routine itself stored something new there). */
    for (int i = 0; i < 3; i++)
        if (sl_rd(rec + 4u * (uint32_t)(slot + i)) == n[i])
            psx_mod_write_word(rec + 4u * (uint32_t)(slot + i), w[slot + i]);
    psx_mod_counter_add("shadow.camera.orbited", 1);
    return 1;
}

/* Pad transform part of analog movement (called by right_stick_look.c's transform; main
 * thread, offline play only, never under replay). Returns 1 when it rewrote the pad. */
#define SL_B_UP    (1u << 4)
#define SL_B_RIGHT (1u << 5)
#define SL_B_DOWN  (1u << 6)
#define SL_B_LEFT  (1u << 7)
#define SL_B_L1    (1u << 10)
#define SL_B_DIRS  (SL_B_UP | SL_B_RIGHT | SL_B_DOWN | SL_B_LEFT)

int shadow_analog_transform(const PSXModPadFrame* f, PSXModPadOutput* out) {
    if (!s_analog || !s_cam_valid) return 0;
    const float dx = (float)((int)f->lx - 0x80), dy = (float)((int)f->ly - 0x80);
    const float m = sqrtf(dx * dx + dy * dy);
    uint32_t b = f->buttons & 0xFFFFu;                       /* active-low, without the stick fold */
    static int engaged = 0;
    static float lfx = 0.0f, lfz = 1.0f;
    if (m < 40.0f || !(b & SL_B_L1)) { s_want = -1; engaged = 0; return 0; }   /* at rest, or L1 look */
    /* The games' cameras swing behind the character as it turns; following that live would
     * keep moving the goal (the character spins). So the view direction is latched when the
     * stick leaves the dead zone and kept until it returns; orbit-camera turns still apply. */
    if (!engaged) { engaged = 1; lfx = s_cam_fx; lfz = s_cam_fz; }
    const float oc = cosf(s_yaw), os = sinf(s_yaw);
    /* Stick up = away from the camera, right = screen right. PS1 world: Y down, so with the
     * view forward f = (fx, fz) screen right is (fz, -fx). */
    const float fx = lfx * oc - lfz * os, fz = lfx * os + lfz * oc;
    const float wx = fx * (-dy) + fz * dx, wz = fz * (-dy) - fx * dx;
    const int want = ((int)lroundf(atan2f(wx, wz) * (4096.0f / 6.2831853f)) + 2048) & 0xFFF;
    s_want = want;
    s_want_ms = SDL_GetTicks();
    b |= SL_B_DIRS;                                           /* release the D-pad directions */
#if defined(SHADOW_LEGACY_GAME_tenchu1)
    b &= ~SL_B_UP;                                            /* forward; the facing is turned in sl_t1_steer */
#else
    /* Tenchu 2 already reads its pad relative to the live camera, which swings behind the
     * character as it turns, so a held direction chases the camera round in circles. Give it
     * the latched world direction expressed in the live camera's frame instead. */
    const float wm = sqrtf(wx * wx + wz * wz);
    if (wm < 1e-3f) return 0;
    const float ux = wx / wm, uz = wz / wm;
    const float sy = ux * s_cam_fx + uz * s_cam_fz;           /* along the live view */
    const float sx = ux * s_cam_fz - uz * s_cam_fx;           /* along the live screen right */
    const float mag = m > 127.0f ? 127.0f : m;
    int ox = 128 + (int)lroundf(sx * mag), oy = 128 - (int)lroundf(sy * mag);
    out->lx = (uint32_t)(ox < 0 ? 0 : ox > 255 ? 255 : ox);
    out->ly = (uint32_t)(oy < 0 ? 0 : oy > 255 ? 255 : oy);
    out->rx = f->rx;
    out->ry = f->ry;
#endif
    out->buttons = b;
    psx_mod_counter_add("shadow.analog.transform", 1);
    return 1;
}

int shadow_analog_enabled(void) { return s_analog; }

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_modern_camera) {
    const char* e = getenv("SHADOW_MODERN_CAMERA");
    const char* a = getenv("SHADOW_ANALOG_MOVE");
    const char* l = getenv("SHADOW_LIGHTING");
    s_orbit = e && e[0] == '1';
    s_analog = a && a[0] == '1';
    s_light = l && l[0] == '1';
    const char* hs = getenv("SHADOW_HOST_SCENE");
    s_host_light = hs && hs[0] == '1';
    if (!s_orbit && !s_analog && !s_light && !s_host_light) return;
    static const struct { const char* id; uint32_t fn; uint32_t g[4]; } k[] = {
#if defined(SHADOW_LEGACY_GAME_tenchu1)
        {"shadow.camera:t1_lookat", 0x80064058u,
         {0x27BDFF40u, 0xAFB400B0u, 0x0080A021u, 0xAFB500B4u}},
#else
        {"shadow.camera:t2_lookat", 0x800725D0u,
         {0x27BDFF40u, 0xAFB400B0u, 0x0080A021u, 0xAFB500B4u}},
        {"shadow.camera:t2_trial_lookat", 0x8006C198u,
         {0x27BDFF40u, 0xAFB400B0u, 0x0080A021u, 0xAFB500B4u}},
#endif
    };
    for (unsigned i = 0; i < sizeof k / sizeof k[0]; i++)
        if (func_override_add_guarded(k[i].id, k[i].fn, sl_lookat, k[i].g, 4, FO_CREDIT_SELF) < 0)
            psx_mod_counter_add("shadow.camera.register_failed", 1);
    psx_mod_counter_add("shadow.camera.enabled", 1);
}

#endif
