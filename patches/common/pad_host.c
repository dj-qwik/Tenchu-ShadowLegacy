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
        psx_mod_counter_add("shadow.test.vpad_attached", 1);
    }
}

bool __wrap_SDL_Init(SDL_InitFlags flags) {
    const bool ok = __real_SDL_Init(flags);
    if (ok && (flags & (SDL_INIT_GAMEPAD | SDL_INIT_JOYSTICK))) sl_attach_test_pad();
    return ok;
}
