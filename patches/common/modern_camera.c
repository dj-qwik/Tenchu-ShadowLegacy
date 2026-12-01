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
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

#include <SDL3/SDL.h>

#include "cpu_state.h"
#include "func_override.h"
#include "mod_plugins.h"

#if defined(SHADOW_LEGACY_GAME_tenchu1) || defined(SHADOW_LEGACY_GAME_tenchu2)

#define SL_YAW_SPEED   2.6f    /* rad/s at full deflection */
#define SL_PITCH_SPEED 1.2f
#define SL_PITCH_MIN  -0.15f   /* elevation of the eye above the target, rad */
#define SL_PITCH_MAX   1.30f
#define SL_DZ          0.22f   /* right-stick dead zone (fraction of full travel) */

static float s_yaw = 0.0f, s_pitch = 0.0f;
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

static int sl_lookat(struct CPUState* cpu) {
    const uint32_t rec = cpu->gpr[4];
    psx_mod_counter_add("shadow.camera.calls", 1);
    sl_update();
    if ((s_yaw == 0.0f && s_pitch == 0.0f) || (rec & 3u) || rec < 0x80000000u || rec >= 0x80800000u) {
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
    func_override_call_original(cpu);
    /* Restore the game's record (unless the routine itself stored something new there). */
    for (int i = 0; i < 3; i++)
        if (sl_rd(rec + 4u * (uint32_t)(slot + i)) == n[i])
            psx_mod_write_word(rec + 4u * (uint32_t)(slot + i), w[slot + i]);
    psx_mod_counter_add("shadow.camera.orbited", 1);
    return 1;
}

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_modern_camera) {
    const char* e = getenv("SHADOW_MODERN_CAMERA");
    if (!(e && e[0] == '1')) return;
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
