/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: host-side controller options (docs/phase5/DEADZONE_RUMBLE.md).
 *
 * Vibration strength. The runtime forwards the game's DualShock motor commands to the host pad
 * (SDL_GameControllerRumble, which the runtime's default SDL3 backend maps to SDL_RumbleGamepad)
 * and has no strength or off setting. This file is linked with -Wl,--wrap=SDL_RumbleGamepad
 * (patches/common/inject.cmake), so every such call passes through here: both motor speeds are
 * scaled by SHADOW_RUMBLE (percent, 0 = off, default 100 = unchanged). Host output only: the
 * guest's pad protocol, timing and RAM are untouched.
 *
 * Master volume (SHADOW_VOLUME) and stick sensitivity (SHADOW_STICK_SENS): see below
 * (docs/phase5/VOLUME_STICK.md).
 *
 * Test pad (verification only, inert unless SHADOW_TEST_VPAD is set; the launcher never sets
 * it): SDL_Init is wrapped too, and after it succeeds an SDL virtual gamepad is attached with
 * its left stick X held at SHADOW_TEST_VPAD (raw, -32768..32767). The runtime opens it like a
 * real pad, so a test can check the stick dead zone and see the rumble that reaches the pad
 * (counters shadow.test.vpad_rumble_calls / _low_sum / _high_sum, TCP "mod_counters").
 */
#include <stdlib.h>

#include <SDL3/SDL.h>

#include "mod_plugins.h"

bool __real_SDL_RumbleGamepad(SDL_Gamepad* gamepad, Uint16 low, Uint16 high, Uint32 ms);
bool __real_SDL_Init(SDL_InitFlags flags);
Sint16 __real_SDL_GetGamepadAxis(SDL_Gamepad* gamepad, SDL_GamepadAxis axis);
void host_volume_set(int percent);   /* runtime host_osd.c: host master volume, output only */

static int sl_env_pct(const char* name, int def, int lo, int hi) {
    const char* e = getenv(name);
    int v = e && *e ? atoi(e) : def;
    return v < lo ? lo : v > hi ? hi : v;
}

/* ---- stick sensitivity (SHADOW_STICK_SENS percent, 100 = unchanged) ----
 * The runtime reads each stick axis with SDL_GameControllerGetAxis (SDL3: SDL_GetGamepadAxis)
 * and applies its radial dead zone, rescaling the travel outside it to full range. This wrap
 * scales the stick's radial travel *outside* the dead zone (SHADOW_STICK_DZ, the same raw value
 * the launcher writes to settings.toml), so the dead zone keeps its size. Above 100 full output
 * is reached at 100/sens of the remaining travel; below 100 a curve softens the centre while
 * full tilt still gives full output. Direction is preserved. Triggers are untouched. Host input only, the same as tilting the stick more or
 * less: the game's pad protocol and timing are unchanged. */
static int sl_sens(void) {
    static int s = -1;
    if (s < 0) s = sl_env_pct("SHADOW_STICK_SENS", 100, 25, 400);
    return s;
}

static int sl_dz(void) {
    static int dz = -1;
    if (dz < 0) dz = sl_env_pct("SHADOW_STICK_DZ", 3277, 0, 32000);
    return dz;
}

/* Test pad schedule (verification only): SHADOW_TEST_VPAD_SCRIPT = "ms:lx:ly;ms:lx:ly;..."
 * sets the virtual pad's left stick at those times after it is attached. */
static SDL_Joystick* s_vpad = NULL;
static Uint64 s_vpad_t0 = 0;
static void sl_vpad_schedule(void) {
    static const char* sc = NULL;
    static int init = 0, last = -1;
    if (!s_vpad) return;
    if (!init) { init = 1; sc = getenv("SHADOW_TEST_VPAD_SCRIPT"); }
    if (!sc || !*sc) return;
    const Uint64 el = SDL_GetTicks() - s_vpad_t0;
    int idx = 0, pick = -1, lx = 0, ly = 0;
    for (const char* p = sc; *p; ++idx) {
        long ms = strtol(p, (char**)&p, 10);
        long x = *p == ':' ? strtol(p + 1, (char**)&p, 10) : 0;
        long y = *p == ':' ? strtol(p + 1, (char**)&p, 10) : 0;
        if ((Uint64)ms <= el) { pick = idx; lx = (int)x; ly = (int)y; }
        while (*p && *p != ';') ++p;
        if (*p == ';') ++p;
    }
    if (pick >= 0 && pick != last) {
        last = pick;
        SDL_SetJoystickVirtualAxis(s_vpad, SDL_GAMEPAD_AXIS_LEFTX, (Sint16)SDL_clamp(lx, -32768, 32767));
        SDL_SetJoystickVirtualAxis(s_vpad, SDL_GAMEPAD_AXIS_LEFTY, (Sint16)SDL_clamp(ly, -32768, 32767));
        psx_mod_counter_add("shadow.test.vpad_step", 1);
    }
}

Sint16 __wrap_SDL_GetGamepadAxis(SDL_Gamepad* gamepad, SDL_GamepadAxis axis) {
    sl_vpad_schedule();
    const Sint16 raw = __real_SDL_GetGamepadAxis(gamepad, axis);
    const int sens = sl_sens();
    if (sens == 100) return raw;
    SDL_GamepadAxis ox;
    switch (axis) {
    case SDL_GAMEPAD_AXIS_LEFTX: ox = SDL_GAMEPAD_AXIS_LEFTY; break;
    case SDL_GAMEPAD_AXIS_LEFTY: ox = SDL_GAMEPAD_AXIS_LEFTX; break;
    case SDL_GAMEPAD_AXIS_RIGHTX: ox = SDL_GAMEPAD_AXIS_RIGHTY; break;
    case SDL_GAMEPAD_AXIS_RIGHTY: ox = SDL_GAMEPAD_AXIS_RIGHTX; break;
    default: return raw;   /* triggers */
    }
    const float a = (float)raw, b = (float)__real_SDL_GetGamepadAxis(gamepad, ox);
    const float m = SDL_sqrtf(a * a + b * b);
    const float dz = (float)sl_dz();
    if (m <= dz || m <= 0.0f) return raw;   /* inside the dead zone: the runtime centres it */
    float t = (m - dz) / (32767.0f - dz);   /* travel outside the dead zone, 0..1 (corners > 1) */
    if (t > 1.0f) t = 1.0f;
    /* Above 100: linear gain, full output reached at 100/sens of the travel. Below 100: a
     * curve t^(100/sens), gentler near the centre but full tilt still gives full output. */
    t = sens > 100 ? t * (float)sens / 100.0f : SDL_powf(t, 100.0f / (float)sens);
    if (t > 1.0f) t = 1.0f;
    float out = dz + t * (32767.0f - dz);
    if (m > 32767.0f && t >= 1.0f) out = m;   /* keep diagonal corners as the pad reports them */
    float v = a * out / m;
    v = v > 32767.0f ? 32767.0f : v < -32768.0f ? -32768.0f : v;
    return (Sint16)(v < 0 ? v - 0.5f : v + 0.5f);
}

static int sl_rumble_pct(void) {
    static int pct = -1;
    if (pct < 0) {
        const char* e = getenv("SHADOW_RUMBLE");
        int v = e && *e ? atoi(e) : 100;
        pct = v < 0 ? 0 : v > 100 ? 100 : v;
    }
    return pct;
}

static Uint16 sl_scale(Uint16 v, int pct) { return (Uint16)(((Uint32)v * (Uint32)pct + 50u) / 100u); }

bool __wrap_SDL_RumbleGamepad(SDL_Gamepad* gamepad, Uint16 low, Uint16 high, Uint32 ms) {
    const int pct = sl_rumble_pct();
    if (low || high)
        psx_mod_counter_add(pct == 100 ? "shadow.rumble.full" : pct ? "shadow.rumble.scaled"
                                                                     : "shadow.rumble.muted", 1);
    if (pct != 100) {
        low = sl_scale(low, pct);
        high = sl_scale(high, pct);
    }
    return __real_SDL_RumbleGamepad(gamepad, low, high, ms);
}

/* ---- test pad ---- */
static bool SDLCALL sl_vpad_rumble(void* userdata, Uint16 low, Uint16 high) {
    (void)userdata;
    if (low || high) {
        psx_mod_counter_add("shadow.test.vpad_rumble_calls", 1);
        psx_mod_counter_add("shadow.test.vpad_rumble_low_sum", low);
        psx_mod_counter_add("shadow.test.vpad_rumble_high_sum", high);
    }
    return true;
}

static void sl_attach_test_pad(void) {
    const char* e = getenv("SHADOW_TEST_VPAD");
    if (!e || !*e) return;
    static int done = 0;
    if (done) return;
    done = 1;
    SDL_VirtualJoystickDesc d;
    SDL_INIT_INTERFACE(&d);
    d.type = SDL_JOYSTICK_TYPE_GAMEPAD;
    d.naxes = SDL_GAMEPAD_AXIS_COUNT;
    d.nbuttons = SDL_GAMEPAD_BUTTON_COUNT;
    d.axis_mask = (1u << SDL_GAMEPAD_AXIS_COUNT) - 1u;
    d.button_mask = (1u << SDL_GAMEPAD_BUTTON_COUNT) - 1u;
    d.name = "Shadow Legacy test pad";
    d.Rumble = sl_vpad_rumble;
    const SDL_JoystickID id = SDL_AttachVirtualJoystick(&d);
    SDL_Joystick* j = id ? SDL_OpenJoystick(id) : NULL;
    if (j) {
        int v = atoi(e);
        v = v < -32768 ? -32768 : v > 32767 ? 32767 : v;
        SDL_SetJoystickVirtualAxis(j, SDL_GAMEPAD_AXIS_LEFTX, (Sint16)v);
        /* Optional right stick X/Y (orbit-camera test, modern_camera.c). */
        const char* rx = getenv("SHADOW_TEST_VPAD_RX");
        const char* ry = getenv("SHADOW_TEST_VPAD_RY");
        if (rx && *rx) SDL_SetJoystickVirtualAxis(j, SDL_GAMEPAD_AXIS_RIGHTX, (Sint16)SDL_clamp(atoi(rx), -32768, 32767));
        if (ry && *ry) SDL_SetJoystickVirtualAxis(j, SDL_GAMEPAD_AXIS_RIGHTY, (Sint16)SDL_clamp(atoi(ry), -32768, 32767));
        psx_mod_counter_add("shadow.test.vpad_attached", 1);
        s_vpad = j;
        s_vpad_t0 = SDL_GetTicks();
    }
}

bool __wrap_SDL_Init(SDL_InitFlags flags) {
    const bool ok = __real_SDL_Init(flags);
    /* Master volume (SHADOW_VOLUME percent): the runtime's host gain, applied to its mixed
     * output after the SPU (main.cpp audio callback); set once at the first SDL_Init, before
     * any audio is queued. The framework launcher sets it the same way; --no-launcher runs
     * otherwise start at 100. Numpad +/- still adjusts it in-game. Guest SPU state untouched. */
    static int vol_done = 0;
    if (ok && !vol_done) {
        vol_done = 1;
        const int vol = sl_env_pct("SHADOW_VOLUME", 100, 0, 100);
        if (vol != 100) host_volume_set(vol);
        psx_mod_counter_add("shadow.volume.pct", vol);
    }
    if (ok && (flags & (SDL_INIT_GAMEPAD | SDL_INIT_JOYSTICK))) sl_attach_test_pad();
    return ok;
}
