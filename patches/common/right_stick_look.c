/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Shadow Legacy: right stick = look around, for titles that present an analog pad.
 *
 * Both Tenchu games look around while L1 is held (direction from the D-pad / left stick). The
 * launcher's input.ini mapping (tools/shadow.py apply_input_map) gives Tenchu 1 "right stick =
 * hold L1 + direction", but that only works for a digital pad: the runtime does not turn stick
 * axes into button bits while it presents an analog DualShock, which Tenchu 2 does.
 *
 * Here a title pad transform (psx_mod_set_pad_transform, registered from this package's
 * activation callback) rewrites Tenchu 2's resolved pad: while the right stick is pushed past
 * a deadzone, L1 is held, the matching D-pad bits are pressed and the left stick carries the
 * right stick's position; otherwise the pad passes through unchanged. Enabled by
 * SHADOW_RIGHT_STICK_LOOK=1 (tools/shadow.py, launcher Settings -> Right stick). The runtime
 * never applies a transform under replay, headless, netplay or a debug input override.
 */
#include <stdint.h>
#include <stdlib.h>

#include "mod_plugins.h"

/* Analog movement (modern_camera.c): its pad step runs inside this file's transform. */
int shadow_analog_transform(const PSXModPadFrame* f, PSXModPadOutput* out);
int shadow_analog_enabled(void);

#if defined(SHADOW_LEGACY_GAME_tenchu2)

#define SL_DZ 0x30u            /* deadzone around 0x80 (about 38% of full deflection) */
#define SL_BTN_UP    (1u << 4)
#define SL_BTN_RIGHT (1u << 5)
#define SL_BTN_DOWN  (1u << 6)
#define SL_BTN_LEFT  (1u << 7)
#define SL_BTN_L1    (1u << 10)

static int sl_look_transform(const PSXModPadFrame* f, PSXModPadOutput* out) {
    if (f->type != PSX_MOD_PAD_DUALSHOCK) return 0;   /* digital: the input.ini map covers it */
    const int dx = (int)f->rx - 0x80, dy = (int)f->ry - 0x80;
    const int dz = (int)SL_DZ;
    if (dx > -dz && dx < dz && dy > -dz && dy < dz) return 0;   /* right stick at rest */
    uint32_t b = out->buttons & 0xFFFFu;                       /* active-low */
    b &= ~SL_BTN_L1;
    if (dy <= -dz) b &= ~SL_BTN_UP;
    if (dy >= dz)  b &= ~SL_BTN_DOWN;
    if (dx <= -dz) b &= ~SL_BTN_LEFT;
    if (dx >= dz)  b &= ~SL_BTN_RIGHT;
    out->buttons = b;
    out->lx = f->rx;
    out->ly = f->ry;
    out->rx = 0x80u;
    out->ry = 0x80u;
    return 1;
}

static int s_look = 0;
static int sl_pad_transform(const PSXModPadFrame* f, PSXModPadOutput* out) {
    if (s_look && sl_look_transform(f, out)) return 1;   /* right stick pushed: look wins */
    return shadow_analog_transform(f, out);              /* left stick: analog movement (modern_camera.c) */
}

static void sl_rsl_activate(void) {
    const char* e = getenv("SHADOW_RIGHT_STICK_LOOK");
    s_look = e && e[0] == '1';
    if (!s_look && !shadow_analog_enabled()) return;
    static const PSXModPadTransform t = {
        sizeof(PSXModPadTransform),
        PSX_MOD_PAD_TYPE_BIT(PSX_MOD_PAD_DIGITAL) | PSX_MOD_PAD_TYPE_BIT(PSX_MOD_PAD_DUALSHOCK),
        PSX_MOD_PAD_DUALSHOCK,   /* Tenchu 2 presents a DualShock (game.toml default_mode analog) */
        sl_pad_transform};
    if (psx_mod_set_pad_transform(0u, &t))
        psx_mod_counter_add("shadow.right_stick_look.registered", 1);
    else
        psx_mod_counter_add("shadow.right_stick_look.refused", 1);
}

#elif defined(SHADOW_LEGACY_GAME_tenchu1)
/* Tenchu 1 presents a digital pad; its right-stick look is the input.ini map. A transform is
 * registered only for analog movement. */
static void sl_rsl_activate(void) {
    if (!shadow_analog_enabled()) return;
    static const PSXModPadTransform t = {
        sizeof(PSXModPadTransform), PSX_MOD_PAD_TYPE_BIT(PSX_MOD_PAD_DIGITAL), PSX_MOD_PAD_DIGITAL,
        shadow_analog_transform};
    if (psx_mod_set_pad_transform(0u, &t))
        psx_mod_counter_add("shadow.analog.registered", 1);
    else
        psx_mod_counter_add("shadow.analog.refused", 1);
}
#else
static void sl_rsl_activate(void) {}
#endif

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_right_stick_look) {
    /* Registered for every title so the bundled package always resolves. */
    (void)psx_mod_register_activation_plugin("shadow.right_stick_look", sl_rsl_activate);
}
