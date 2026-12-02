/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Quit without a render-thread race (KNOWN_ISSUES KI-032). Every way out of a game (window
 * close, the in-game menu's Quit, the debug server's quit, replay ends) ends in exit() on the
 * emulation thread, which is the process's main thread. exit() runs the atexit handlers and
 * the C++ static destructors, but the render thread (Smooth motion / render thread on) is still
 * presenting: it drew the in-game menu overlay with a mutex that had already been destroyed
 * (rui_psx::lock()'s static), threw, and the process ended with 0xC0000374 instead of 0. The
 * atexit handlers registered at startup (memory-card flush, options save) run after that
 * destructor, so the race could also cut them short.
 *
 * This wraps exit() at link time (-Wl,--wrap=exit): on the main thread, it first stops the
 * render thread through the framework's own stop (gl_renderer_render_thread_stop: drain the
 * queued commands, join the thread, take the GL context back; the same call the session
 * teardown makes when the in-game menu returns to the launcher), then exits as before.
 * Host-side only: the game has already finished at this point.
 */
#include <stdio.h>
#include <stdlib.h>

#ifdef _WIN32
#include <windows.h>
#endif

#include "mod_plugins.h"

extern void __real_exit(int status) __attribute__((noreturn));
extern int gl_renderer_render_thread_active(void);
extern void gl_renderer_render_thread_stop(void);
extern int rt_on_render_thread(void);

#ifdef _WIN32
static DWORD s_main_tid = 0;
static DWORD s_test_hold_ms = 0;

/* Test hook (SHADOW_EXIT_TEST_HOLD_MS, developers): an exit handler registered at startup, so
 * it runs after the destructors of statics made later (the overlay's mutex), holding the exit
 * there the way slow exit work does (the interpreter report after a long run): the window in
 * which the old exit let the render thread present into destroyed objects. */
static void clean_exit_test_hold(void) { Sleep(s_test_hold_ms); }

PSX_MOD_CONSTRUCTOR(shadow_legacy_register_clean_exit) {
    s_main_tid = GetCurrentThreadId();   /* static constructors run on the main thread */
    const char* h = getenv("SHADOW_EXIT_TEST_HOLD_MS");
    if (h && atoi(h) > 0) { s_test_hold_ms = (DWORD)atoi(h); atexit(clean_exit_test_hold); }
}
#endif

void __wrap_exit(int status) {
#ifdef _WIN32
    static volatile LONG s_once = 0;
    const char* off = getenv("SHADOW_CLEAN_EXIT");                 /* "0": old behaviour (tests) */
    if (!(off && off[0] == '0') && GetCurrentThreadId() == s_main_tid && !rt_on_render_thread() &&
        InterlockedExchange(&s_once, 1) == 0 && gl_renderer_render_thread_active()) {
        gl_renderer_render_thread_stop();
        fprintf(stderr, "shadow-legacy: exit(%d): render thread stopped first\n", status);
        fflush(stderr);
    }
#endif
    __real_exit(status);
}
