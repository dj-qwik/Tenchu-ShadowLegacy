// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
//
// TENCHU: SHADOW LEGACY launcher.
//   ShadowLegacy.exe                         interactive launcher
//   ShadowLegacy.exe --screenshot out.png [--page games|game:<id>|settings[:video|remastered|audio|controls|profiles]|saves|diagnostics|about]
//                    [--frames N] [--size WxH]  render N frames, save a PNG, exit (automated tests)
#include <SDL.h>
#include <SDL_opengl.h>
#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "app.h"
#include "audio.h"
#include "imgui.h"
#include "imgui_impl_opengl3.h"
#include "imgui_impl_sdl2.h"
#include "theme.h"

// Minimal PNG writer (stored/uncompressed deflate) for automated screenshots.
static unsigned crc_table[256];
static void crc_init() {
    for (unsigned n = 0; n < 256; n++) {
        unsigned c = n;
        for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        crc_table[n] = c;
    }
}
static unsigned crc(const unsigned char* b, size_t n, unsigned c = 0xFFFFFFFFu) {
    for (size_t i = 0; i < n; i++) c = crc_table[(c ^ b[i]) & 0xFF] ^ (c >> 8);
    return c;
}
static void be32(std::vector<unsigned char>& v, unsigned x) {
    v.push_back(x >> 24); v.push_back(x >> 16); v.push_back(x >> 8); v.push_back(x);
}
static void chunk(FILE* f, const char* type, const std::vector<unsigned char>& data) {
    std::vector<unsigned char> buf;
    be32(buf, (unsigned)data.size());
    buf.insert(buf.end(), type, type + 4);
    buf.insert(buf.end(), data.begin(), data.end());
    unsigned c = crc(buf.data() + 4, buf.size() - 4) ^ 0xFFFFFFFFu;
    be32(buf, c);
    fwrite(buf.data(), 1, buf.size(), f);
}
static bool write_png(const char* path, int w, int h, const std::vector<unsigned char>& rgba_bottom_up) {
    crc_init();
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    const unsigned char sig[8] = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    fwrite(sig, 1, 8, f);
    std::vector<unsigned char> ihdr;
    be32(ihdr, (unsigned)w); be32(ihdr, (unsigned)h);
    ihdr.insert(ihdr.end(), {8, 2, 0, 0, 0});  // 8-bit RGB
    chunk(f, "IHDR", ihdr);
    std::vector<unsigned char> raw;
    raw.reserve((size_t)h * (w * 3 + 1));
    for (int y = h - 1; y >= 0; --y) {
        raw.push_back(0);
        const unsigned char* row = &rgba_bottom_up[(size_t)y * w * 4];
        for (int x = 0; x < w; ++x) { raw.push_back(row[x * 4]); raw.push_back(row[x * 4 + 1]); raw.push_back(row[x * 4 + 2]); }
    }
    std::vector<unsigned char> z = {0x78, 0x01};
    unsigned a = 1, b = 0;
    for (unsigned char c : raw) { a = (a + c) % 65521; b = (b + a) % 65521; }
    for (size_t i = 0; i < raw.size(); i += 65535) {
        size_t n = std::min<size_t>(65535, raw.size() - i);
        z.push_back(i + n >= raw.size() ? 1 : 0);
        z.push_back(n & 0xFF); z.push_back(n >> 8);
        z.push_back(~n & 0xFF); z.push_back((~n >> 8) & 0xFF);
        z.insert(z.end(), raw.begin() + (long)i, raw.begin() + (long)(i + n));
    }
    be32(z, (b << 16) | a);
    chunk(f, "IDAT", z);
    chunk(f, "IEND", {});
    fclose(f);
    return true;
}

int main(int argc, char** argv) {
    std::string shot, page = "games", auto_action;
    bool exit_after_task = false;
    int frames = 90, win_w = 1672, win_h = 941;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--screenshot") && i + 1 < argc) shot = argv[++i];
        else if (!strcmp(argv[i], "--auto") && i + 1 < argc) auto_action = argv[++i];
        else if (!strcmp(argv[i], "--exit-after-task")) exit_after_task = true;
        else if (!strcmp(argv[i], "--page") && i + 1 < argc) page = argv[++i];
        else if (!strcmp(argv[i], "--frames") && i + 1 < argc) frames = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--size") && i + 1 < argc) sscanf(argv[++i], "%dx%d", &win_w, &win_h);
    }
    for (int i = 1; i + 1 < argc; ++i)
        if (!strcmp(argv[i], "--audio-info")) {   // test hook: decode one file, print its levels, exit
            SDL_Init(0);
            std::string r = audio::describe(argv[i + 1], i + 2 < argc && !strcmp(argv[i + 2], "music"));
            fprintf(stdout, "%s: %s\n", argv[i + 1], r.c_str());
            SDL_Quit();
            return 0;
        }
    SetProcessDPIAware();
    // Game controllers: navigation and the Controls page's press-to-bind (opened by the ImGui backend).
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_TIMER | SDL_INIT_GAMECONTROLLER) != 0) {
        MessageBoxA(nullptr, SDL_GetError(), "Shadow Legacy", MB_ICONERROR);
        return 1;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    Uint32 flags = SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI;
    if (!shot.empty()) flags |= SDL_WINDOW_HIDDEN;
    SDL_Window* win = SDL_CreateWindow("TENCHU: SHADOW LEGACY", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                                       win_w, win_h, flags);
    if (!win) { MessageBoxA(nullptr, SDL_GetError(), "Shadow Legacy", MB_ICONERROR); return 1; }
    SDL_SetWindowMinimumSize(win, 1280, 720);
    if (shot.empty()) {  // fit the design size to the usable desktop area
        SDL_Rect usable;
        if (SDL_GetDisplayUsableBounds(0, &usable) == 0 && (usable.w < win_w + 40 || usable.h < win_h + 60)) {
            float k = std::min((usable.w - 40) / (float)win_w, (usable.h - 60) / (float)win_h);
            SDL_SetWindowSize(win, (int)(win_w * k), (int)(win_h * k));
            SDL_SetWindowPosition(win, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
        }
    }
    SDL_GLContext gl = SDL_GL_CreateContext(win);
    SDL_GL_MakeCurrent(win, gl);
    SDL_GL_SetSwapInterval(1);

    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad;
    theme::Fonts fonts = theme::load_fonts();
    theme::apply_style();
    ImGui_ImplSDL2_InitForOpenGL(win, gl);
    ImGui_ImplOpenGL3_Init("#version 330");

    Env env = locate_env(argv[0]);
    App app(env, fonts, load_art(env.root));
    if (shot.empty() && !exit_after_task) audio::init(env.root, 100);   // menu music + clicks (silent in tests)
    if (page.rfind("game:", 0) == 0) app.set_page(Page::Game, page.substr(5));
    else if (page.rfind("settings", 0) == 0) {          // settings or settings:<sub-menu>
        app.set_page(Page::Settings);
        static const char* tabs[] = {"video", "remastered", "audio", "controls", "profiles"};
        for (int i = 0; i < 5; ++i)
            if (page == std::string("settings:") + tabs[i]) app.set_settings_tab(i);
    }
    else if (page == "saves") app.set_page(Page::Saves);
    else if (page == "diagnostics") app.set_page(Page::Diagnostics);
    else if (page == "about") app.set_page(Page::About);
    if (!auto_action.empty() && !app.run_action(auto_action)) {
        fprintf(stdout, "unknown --auto action: %s\n", auto_action.c_str());
        return 2;
    }

    Uint64 t0 = SDL_GetPerformanceCounter();
    bool quit = false;
    int frame = 0;
    while (!quit) {
        SDL_Event ev;
        // Idle politely: the scenery animates slowly, so ~30 fps is plenty when nothing is busy.
        bool got = shot.empty() ? SDL_WaitEventTimeout(&ev, app.wants_low_power() ? 33 : 16) : SDL_PollEvent(&ev);
        while (got) {
            if (!app.handle_event(ev)) ImGui_ImplSDL2_ProcessEvent(&ev);
            if (ev.type == SDL_QUIT) quit = true;
            if (ev.type == SDL_WINDOWEVENT && ev.window.event == SDL_WINDOWEVENT_CLOSE &&
                ev.window.windowID == SDL_GetWindowID(win))
                quit = true;
            got = SDL_PollEvent(&ev);
        }
        float t = (float)((SDL_GetPerformanceCounter() - t0) / (double)SDL_GetPerformanceFrequency());
        if (!shot.empty()) t = 40.0f + frame / 60.0f;  // deterministic scenery for screenshots
        ImGui_ImplOpenGL3_NewFrame();
        ImGui_ImplSDL2_NewFrame();
        ImGui::NewFrame();
        app.frame(t);
        ImGui::Render();
        int dw, dh;
        SDL_GL_GetDrawableSize(win, &dw, &dh);
        glViewport(0, 0, dw, dh);
        glClearColor(0.04f, 0.035f, 0.05f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
        if (app.quit_requested()) quit = true;
        if (exit_after_task && app.task_done()) {
            fprintf(stdout, "task result: %s\n", app.last_result().c_str());
            fflush(stdout);
            quit = true;
        }
        if (!shot.empty() && ++frame >= frames) {
            std::vector<unsigned char> px((size_t)dw * dh * 4);
            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glReadPixels(0, 0, dw, dh, GL_RGBA, GL_UNSIGNED_BYTE, px.data());
            bool ok = write_png(shot.c_str(), dw, dh, px);
            fprintf(stdout, "%s %s %dx%d\n", ok ? "wrote" : "FAILED", shot.c_str(), dw, dh);
            quit = true;
        }
        SDL_GL_SwapWindow(win);
    }
    audio::shutdown();
    ImGui_ImplOpenGL3_Shutdown();
    ImGui_ImplSDL2_Shutdown();
    ImGui::DestroyContext();
    SDL_GL_DeleteContext(gl);
    SDL_DestroyWindow(win);
    SDL_Quit();
    return 0;
}
