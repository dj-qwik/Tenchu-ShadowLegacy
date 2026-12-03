// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "app.h"

#include <windows.h>
#include <commdlg.h>
#include <shellapi.h>

#include <algorithm>
#include <initializer_list>
#include <utility>
#include <chrono>
#include <cmath>
#include <ctime>
#include <filesystem>

#include <SDL.h>

#include "audio.h"
#include "imgui.h"
#include "imgui_internal.h"  // ImTextCharFromUtf8

namespace fs = std::filesystem;
using namespace theme;

static const char* kVersion = "0.3.3-dev";
static const float kRefW = 1672.0f, kRefH = 941.0f;  // design canvas (the approved mockup)

static std::string u8(const fs::path& p) {
    auto s = p.u8string();
    return std::string(s.begin(), s.end());
}
static std::wstring W(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    std::wstring w(n ? n - 1 : 0, L'\0');
    if (n) MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, w.data(), n);
    return w;
}
static std::string U(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    std::string s(n ? n - 1 : 0, '\0');
    if (n) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, s.data(), n, nullptr, nullptr);
    return s;
}
static std::string quote(const std::string& s) { return "\"" + s + "\""; }
static ImVec4 C4(ImU32 c) { return ImGui::ColorConvertU32ToFloat4(c); }

static bool open_file_dialog(const wchar_t* title, const wchar_t* filter, std::string& out) {
    wchar_t file[MAX_PATH * 4] = {};
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.lpstrFilter = filter;
    ofn.lpstrFile = file;
    ofn.nMaxFile = (DWORD)(sizeof(file) / sizeof(file[0]));
    ofn.lpstrTitle = title;
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    if (!GetOpenFileNameW(&ofn)) return false;
    out = U(file);
    return true;
}

// Text with a soft dark drop shadow (readable over artwork).
static void shadow_text(ImDrawList* dl, ImFont* f, float size, ImVec2 p, ImU32 col, const char* t,
                        float wrap = 0.0f) {
    for (int i = 0; i < 4; ++i) {
        float dx = (i % 2 ? 1.5f : -1.0f) * size * 0.04f, dy = (i < 2 ? 1.8f : 0.8f) * size * 0.04f;
        dl->AddText(f, size, ImVec2(p.x + dx, p.y + dy), IM_COL32(0, 0, 0, 120), t, nullptr, wrap);
    }
    dl->AddText(f, size, p, col, t, nullptr, wrap);
}
static float text_w(ImFont* f, float size, const char* t) { return f->CalcTextSizeA(size, 1e9f, 0, t).x; }

App::App(const Env& env, Fonts fonts, Art art) : env_(env), f_(fonts), art_(std::move(art)) { refresh(); }

void App::refresh() {
    std::string out;
    int code = 0;
    if (run_capture(env_, "status", out, code) && code == 0) json_parse(out, status_);
}

void App::set_page(Page p, const std::string& game) {
    page_ = p;
    if (!game.empty()) game_id_ = game;
    if (p == Page::Diagnostics) diag_loaded_ = false;
}

const JVal& App::game(const std::string& id) const {
    const JVal& gs = status_["games"];
    for (size_t i = 0; i < gs.size(); ++i)
        if (gs[i]["id"].s() == id) return gs[i];
    return gs[(size_t)999];
}

bool App::has_saves(const JVal& g) const {
    std::error_code ec;
    fs::path d = fs::u8path(g["saves"].s());
    if (!fs::is_directory(d, ec)) return false;
    for (auto& e : fs::directory_iterator(d, ec)) {
        auto ext = e.path().extension().string();
        if (e.is_regular_file() && (ext == ".mcd" || ext == ".mcr" || ext == ".srm" || ext == ".gme")) return true;
    }
    return false;
}

void App::start_task(const std::string& title, const std::string& args) {
    message_.clear();
    play_task_ = false;
    if (!task_.start(env_, title, args)) {
        message_ = "Could not start the task.";
        message_error_ = true;
    }
}

void App::action_import_disc(const std::string& g) {
    std::string path;
    if (open_file_dialog(L"Select your Tenchu disc image (.cue)", L"Disc image (*.cue)\0*.cue\0All files\0*.*\0\0", path))
        start_task("Verifying disc", "import-disc " + g + " " + quote(path));
}

void App::action_import_bios() {
    std::string path;
    if (open_file_dialog(L"Select your PlayStation BIOS (SCPH-1001)", L"BIOS image (*.bin)\0*.bin\0All files\0*.*\0\0", path))
        start_task("Verifying BIOS", "import-bios " + quote(path));
}

void App::action_play(const std::string& g) {
    audio::stop_music(800);   // the menu music plays until a game is started
    start_task("Playing " + game(g)["title"].s(), "launch " + g + " --wait");
    play_task_ = true;   // its log stays hidden; shown only if the launch or the game fails
}

bool App::run_action(const std::string& action) {
    size_t c = action.find(':');
    if (c == std::string::npos) return false;
    std::string verb = action.substr(0, c), id = action.substr(c + 1);
    if (verb == "bind") {   // "bind:keys:cross" -> that binding waits for a press (screenshots)
        size_t d = id.find(':');
        if (d == std::string::npos) return false;
        cap_dev_ = id.substr(0, d);
        cap_btn_ = id.substr(d + 1);
        page_ = Page::Settings;
        scroll_controls_ = true; settings_tab_req_ = 3;
        return cap_dev_ == "pad" || cap_dev_ == "keys";
    }
    if (verb == "show" && id == "controls") { page_ = Page::Settings; scroll_controls_ = true; settings_tab_req_ = 3; return true; }
    if (game(id).type != JVal::Obj) return false;
    if (verb == "play") { action_play(id); return true; }
    if (verb == "build") { start_task("Building " + game(id)["title"].s(), "build " + id); return true; }
    if (verb == "repair") { start_task("Repairing " + game(id)["title"].s(), "build " + id + " --repair"); return true; }
    return false;
}

void App::open_path(const std::string& path) {
    std::error_code ec;
    fs::create_directories(fs::u8path(path), ec);
    ShellExecuteW(nullptr, L"open", W(path).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
}

bool App::primary_button(const char* label, ImVec2 size, bool enabled, bool play_glyph) {
    ImGui::BeginDisabled(!enabled);
    ImVec2 p = ImGui::GetCursorScreenPos();
    bool r = ImGui::InvisibleButton(label, size);
    bool hov = ImGui::IsItemHovered(), act = ImGui::IsItemActive();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImU32 top = act ? IM_COL32(150, 20, 26, 255) : hov ? IM_COL32(214, 38, 44, 255) : IM_COL32(196, 28, 34, 255);
    ImU32 bot = act ? IM_COL32(110, 12, 18, 255) : IM_COL32(132, 14, 20, 255);
    if (!enabled) { top = IM_COL32(90, 40, 40, 200); bot = IM_COL32(60, 26, 28, 200); }
    ImVec2 q(p.x + size.x, p.y + size.y);
    dl->AddRectFilledMultiColor(p, q, top, top, bot, bot);
    dl->AddRect(p, q, IM_COL32(230, 80, 80, 120), 0, 0, 1.0f);
    float fs = size.y * 0.46f;
    float tw = text_w(f_.serif_b, fs, label) + (play_glyph ? fs * 0.9f : 0);
    float x = p.x + (size.x - tw) * 0.5f, y = p.y + (size.y - fs) * 0.5f - fs * 0.04f;
    if (play_glyph) {
        float h = fs * 0.62f;
        dl->AddTriangleFilled(ImVec2(x, y + fs * 0.2f), ImVec2(x, y + fs * 0.2f + h), ImVec2(x + h * 0.85f, y + fs * 0.2f + h * 0.5f),
                              IM_COL32(255, 244, 236, 255));
        x += fs * 0.9f;
    }
    dl->AddText(f_.serif_b, fs, ImVec2(x, y), IM_COL32(255, 244, 236, 255), label);
    ImGui::EndDisabled();
    return r && enabled;
}

bool App::outline_button(const char* label, ImVec2 size, bool enabled) {
    ImGui::BeginDisabled(!enabled);
    ImVec2 p = ImGui::GetCursorScreenPos();
    bool r = ImGui::InvisibleButton(label, size);
    bool hov = ImGui::IsItemHovered();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImVec2 q(p.x + size.x, p.y + size.y);
    dl->AddRectFilled(p, q, hov ? IM_COL32(40, 30, 26, 200) : IM_COL32(8, 7, 9, 170));
    dl->AddRect(p, q, hov ? IM_COL32(220, 190, 140, 255) : IM_COL32(200, 190, 170, 200), 0, 0, 1.2f);
    float fs = size.y * 0.42f;
    float tw = text_w(f_.ui, fs, label);
    dl->AddText(f_.ui, fs, ImVec2(p.x + (size.x - tw) * 0.5f, p.y + (size.y - fs) * 0.5f - fs * 0.06f),
                IM_COL32(240, 232, 220, 255), label);
    ImGui::EndDisabled();
    return r && enabled;
}

// ---------------------------------------------------------------- frame
static const char* page_key(Page p) {
    switch (p) {
        case Page::Games: return "games";
        case Page::Game: return "game";
        case Page::Settings: return "settings";
        case Page::Saves: return "saves";
        case Page::Diagnostics: return "diagnostics";
        case Page::About: return "about";
    }
    return "games";
}

void App::background(ImDrawList* dl, ImVec2 vo, ImVec2 vs, float t) {
    std::string key = page_key(page_);
    if (page_ == Page::Game && !game_id_.empty() && art_.pages.count("game:" + game_id_)) key = "game:" + game_id_;
    const Texture& bg = art_.background(key);
    if (bg) {
        auto fx = art_.focus_x.find(key);
        draw_cover(dl, bg, vo, ImVec2(vo.x + vs.x, vo.y + vs.y), IM_COL32_WHITE,
                   fx != art_.focus_x.end() ? fx->second : 0.5f, 0.5f);
        // Legibility: darken toward the bottom (cards, badges) and the edges.
        dl->AddRectFilledMultiColor(ImVec2(vo.x, vo.y + vs.y * 0.40f), ImVec2(vo.x + vs.x, vo.y + vs.y),
                                    IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 190),
                                    IM_COL32(0, 0, 0, 190));
        dl->AddRectFilledMultiColor(vo, ImVec2(vo.x + vs.x, vo.y + vs.y * 0.18f), IM_COL32(0, 0, 0, 90),
                                    IM_COL32(0, 0, 0, 90), IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 0));
        float v = vs.x * 0.22f;
        dl->AddRectFilledMultiColor(vo, ImVec2(vo.x + v, vo.y + vs.y), IM_COL32(0, 0, 0, 120), IM_COL32(0, 0, 0, 0),
                                    IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 120));
    } else {
        draw_background(dl, vo, vs, t);  // procedural fallback (no art installed)
    }
}

void App::title_block(ImDrawList* dl, bool compact) {
    const float cx = 836.0f;
    if (compact) {  // content pages: smaller lockup so the panel gets the room
        for (int i = 0; i < 8; ++i) {
            float k = 1.0f - i / 8.0f;
            dl->AddEllipseFilled(P(cx, 120), ImVec2(S(260 * k + 30), S(115 * k + 15)), IM_COL32(0, 0, 0, 14), 0, 48);
        }
        if (art_.logo) {
            draw_contain(dl, art_.logo, P(cx - 98, 15), P(cx + 102, 117), IM_COL32(0, 0, 0, 150));
            draw_contain(dl, art_.logo, P(cx - 100, 12), P(cx + 100, 114));
        }
        float fs = S(62), sp = S(4);
        float w = text_spaced_width(f_.serif_b, fs, "TENCHU", sp);
        ImVec2 p(P(cx, 0).x - w * 0.5f, P(0, 112).y);
        text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + S(2), p.y + S(3)), IM_COL32(0, 0, 0, 170), "TENCHU", sp);
        text_spaced(dl, f_.serif_b, fs, p, IM_COL32(232, 228, 222, 255), "TENCHU", sp);
        fs = S(32); sp = S(2);
        w = text_spaced_width(f_.serif_b, fs, "SHADOW LEGACY", sp);
        p = ImVec2(P(cx, 0).x - w * 0.5f, P(0, 174).y);
        for (int k = 0; k < 8; ++k) {
            float ang = k * 0.785f;
            text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + std::cos(ang) * S(1.6f), p.y + std::sin(ang) * S(1.6f)),
                        IM_COL32(8, 4, 6, 230), "SHADOW LEGACY", sp);
        }
        text_spaced(dl, f_.serif_b, fs, p, IM_COL32(214, 30, 38, 255), "SHADOW LEGACY", sp);
        fs = S(14); sp = S(3.5f);
        w = text_spaced_width(f_.serif_b, fs, "THE RECOMPILED COLLECTION", sp);
        p = ImVec2(P(cx, 0).x - w * 0.5f, P(0, 214).y);
        text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + 1, p.y + 2), IM_COL32(0, 0, 0, 200), "THE RECOMPILED COLLECTION", sp);
        text_spaced(dl, f_.serif_b, fs, p, IM_COL32(236, 230, 220, 255), "THE RECOMPILED COLLECTION", sp);
        return;
    }
    // soft dark halo behind the title block for legibility over busy art
    for (int i = 0; i < 10; ++i) {
        float k = 1.0f - i / 10.0f;
        dl->AddEllipseFilled(P(cx, 200), ImVec2(S(380 * k + 40), S(190 * k + 20)), IM_COL32(0, 0, 0, 14), 0, 48);
    }
    if (art_.logo) {
        draw_contain(dl, art_.logo, P(cx - 171, 27), P(cx + 179, 217), IM_COL32(0, 0, 0, 150));  // shadow
        draw_contain(dl, art_.logo, P(cx - 175, 22), P(cx + 175, 212));
    } else {
        dl->AddCircleFilled(P(cx, 118), S(84), IM_COL32(150, 18, 24, 200), 64);
        float fs = S(118);
        const char* k = "天誅";
        shadow_text(dl, f_.serif_b, fs, ImVec2(P(cx, 0).x - text_w(f_.serif_b, fs, k) * 0.5f, P(0, 52).y),
                    IM_COL32(245, 240, 232, 255), k);
    }
    // TENCHU: large silver capitals
    float fs = S(96), sp = S(6);
    float w = text_spaced_width(f_.serif_b, fs, "TENCHU", sp);
    ImVec2 p(P(cx, 0).x - w * 0.5f, P(0, 196).y);
    text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + S(3), p.y + S(4)), IM_COL32(0, 0, 0, 170), "TENCHU", sp);
    text_spaced(dl, f_.serif_b, fs, p, IM_COL32(232, 228, 222, 255), "TENCHU", sp);
    // SHADOW LEGACY: crimson
    fs = S(52); sp = S(3);
    w = text_spaced_width(f_.serif_b, fs, "SHADOW LEGACY", sp);
    p = ImVec2(P(cx, 0).x - w * 0.5f, P(0, 290).y);
    for (int k = 0; k < 8; ++k) {  // dark outline so crimson reads over red foliage
        float ang = k * 0.785f;
        text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + std::cos(ang) * S(2.2f), p.y + std::sin(ang) * S(2.2f)),
                    IM_COL32(8, 4, 6, 230), "SHADOW LEGACY", sp);
    }
    text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + S(2), p.y + S(4)), IM_COL32(0, 0, 0, 160), "SHADOW LEGACY", sp);
    text_spaced(dl, f_.serif_b, fs, p, IM_COL32(214, 30, 38, 255), "SHADOW LEGACY", sp);
    // rule with diamond
    float ry = P(0, 347).y;
    dl->AddLine(ImVec2(P(cx - 290, 0).x, ry), ImVec2(P(cx - 10, 0).x, ry), IM_COL32(176, 40, 40, 220), S(1.6f));
    dl->AddLine(ImVec2(P(cx + 10, 0).x, ry), ImVec2(P(cx + 290, 0).x, ry), IM_COL32(176, 40, 40, 220), S(1.6f));
    ImVec2 d(P(cx, 0).x, ry);
    dl->AddQuadFilled(ImVec2(d.x, d.y - S(5)), ImVec2(d.x + S(5), d.y), ImVec2(d.x, d.y + S(5)), ImVec2(d.x - S(5), d.y),
                      IM_COL32(200, 160, 100, 255));
    fs = S(21); sp = S(4.5f);
    w = text_spaced_width(f_.serif_b, fs, "THE RECOMPILED COLLECTION", sp);
    p = ImVec2(P(cx, 0).x - w * 0.5f, P(0, 355).y);
    text_spaced(dl, f_.serif_b, fs, ImVec2(p.x + 1, p.y + 2), IM_COL32(0, 0, 0, 200), "THE RECOMPILED COLLECTION", sp);
    text_spaced(dl, f_.serif_b, fs, p, IM_COL32(236, 230, 220, 255), "THE RECOMPILED COLLECTION", sp);
}

void App::nav(ImDrawList* dl) {
    struct Item { const char* label; Icon icon; int page; };
    const Item items[] = {{"Games", IconShuriken, (int)Page::Games},      {"Settings", IconGear, (int)Page::Settings},
                          {"Saves", IconFolder, (int)Page::Saves},        {"Diagnostics", IconPulse, (int)Page::Diagnostics},
                          {"Credits & Legal", IconScroll, (int)Page::About}, {"Exit", IconPower, -1}};
    // stone panel
    ImVec2 a = P(18, 356), b = P(300, 812);
    dl->AddRectFilled(a, b, IM_COL32(10, 9, 11, 215), S(4));
    dl->AddRectFilledMultiColor(a, ImVec2(b.x, a.y + S(60)), IM_COL32(40, 38, 40, 90), IM_COL32(40, 38, 40, 90),
                                IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 0));
    dl->AddRect(a, b, IM_COL32(70, 64, 60, 160), S(4), 0, 1.0f);
    for (int i = 0; i < 6; ++i) {
        const Item& it = items[i];
        float y = 383 + i * 68.0f;
        bool active = it.page >= 0 && ((int)page_ == it.page || (it.page == (int)Page::Games && page_ == Page::Game));
        ImGui::SetCursorScreenPos(P(30, y));
        ImGui::PushID(i);
        bool clicked = ImGui::InvisibleButton("nav", ImVec2(S(250), S(50)));
        bool hov = ImGui::IsItemHovered();
        ImGui::PopID();
        if (clicked) {
            if (it.page < 0) quit_ = true;
            else { audio::click(); set_page((Page)it.page); }   // main-menu clicks only
        }
        if (active) brush_stroke(dl, P(18, y - 2), P(308, y + 52), 3.0f + i);
        ImU32 col = active ? IM_COL32(255, 248, 240, 255) : hov ? IM_COL32(255, 248, 240, 255) : IM_COL32(226, 220, 210, 235);
        ImU32 icol = active ? IM_COL32(255, 248, 240, 255) : IM_COL32(200, 194, 184, 220);
        icon(dl, it.icon, P(72, y + 25), S(16), icol, active ? IM_COL32(170, 24, 30, 255) : IM_COL32(12, 10, 12, 255));
        shadow_text(dl, f_.serif, S(23), P(112, y + 12), col, it.label);
    }
}

void App::footer(ImDrawList* dl) {
    char buf[96];
    snprintf(buf, sizeof(buf), "Build v%s", kVersion);
    shadow_text(dl, f_.ui, S(15), P(35, 872), IM_COL32(226, 220, 210, 230), buf);
    snprintf(buf, sizeof(buf), "Profile: %s", status_["config"]["profile"].s("default").c_str());
    shadow_text(dl, f_.ui, S(15), P(35, 894), IM_COL32(226, 220, 210, 230), buf);
    if (art_.studio) {
        draw_contain(dl, art_.studio, P(1380, 818), P(1660, 938));
    } else {
        const float right = P(1640, 0).x;
        float w1 = text_w(f_.serif_b, S(24), "MONKEY BUSINESS");
        shadow_text(dl, f_.serif_b, S(24), ImVec2(right - w1, P(0, 860).y), IM_COL32(236, 230, 220, 255), "MONKEY BUSINESS");
        float w2 = text_spaced_width(f_.ui, S(13), "SOFTWARE", S(8));
        text_spaced(dl, f_.ui, S(13), ImVec2(right - (w1 + w2) * 0.5f, P(0, 892).y), IM_COL32(200, 190, 175, 230),
                    "SOFTWARE", S(8));
    }
}

void App::badges(ImDrawList* dl) {
    struct Badge { Icon icon; const char* label; const char* tip; bool lit; };
    const std::string mode = status_["config"]["graphics_mode"].s("enhanced");
    const Badge bs[] = {
        {IconGamepad, "Native Build", "Each game is recompiled to native Windows x64 code on this PC from your own disc.", true},
        {IconMonitor, "4K / HD", "Internal resolution up to 4K in Enhanced mode. 2x is recommended on laptop GPUs.", true},
        {IconAtom, "Enhanced", "Enhanced presentation (higher internal resolution). Classic keeps the original look.",
         mode == "enhanced" || mode == "remastered"},
        {IconSparkle, "Remastered", "Enhanced plus modern post effects (Phase 6, growing). Choose it in Settings.",
         mode == "remastered"}};
    const float xs[4] = {555, 742, 899, 1062}, ws[4] = {178, 148, 154, 176};
    for (int i = 0; i < 4; ++i) {
        ImVec2 a = P(xs[i], 852), b = P(xs[i] + ws[i], 908);
        dl->AddRectFilled(a, b, IM_COL32(12, 11, 13, 190), S(3));
        dl->AddRect(a, b, IM_COL32(80, 74, 70, 120), S(3), 0, 1.0f);
        ImU32 c = bs[i].lit ? IM_COL32(236, 228, 214, 255) : IM_COL32(150, 144, 136, 170);
        icon(dl, bs[i].icon, P(xs[i] + 40, 880), S(13), bs[i].lit ? IM_COL32(220, 190, 140, 255) : IM_COL32(130, 120, 110, 170));
        dl->AddText(f_.ui, S(18.5f), P(xs[i] + 66, 868), c, bs[i].label);
        ImGui::SetCursorScreenPos(a);
        ImGui::PushID(100 + i);
        if (ImGui::InvisibleButton("badge", ImVec2(b.x - a.x, b.y - a.y))) set_page(Page::Settings);
        if (ImGui::IsItemHovered()) ImGui::SetTooltip("%s", bs[i].tip);
        ImGui::PopID();
    }
}

void App::frame(float t) {
    ImGuiViewport* vp = ImGui::GetMainViewport();
    ImVec2 vo = vp->Pos, vs = vp->Size;
    s_ = std::min(vs.x / kRefW, vs.y / kRefH);
    audio::set_volume(std::atoi(status_["config"]["volume"].s("100").c_str()));   // Master volume
    o_ = ImVec2(vo.x + (vs.x - kRefW * s_) * 0.5f, vo.y + (vs.y - kRefH * s_) * 0.5f);
    ImGui::GetStyle().FontScaleMain = std::max(0.75f, s_);

    if (task_.finished()) {
        task_.acknowledge();
        task_done_ = true;
        last_result_ = task_.result_json();
        JVal r;
        if (json_parse(last_result_, r) && r.type == JVal::Obj) {
            message_error_ = !r["ok"].truthy();
            if (message_error_) {
                message_ = task_.title() + " failed: ";
                for (size_t i = 0; i < r["errors"].size(); ++i) message_ += r["errors"][i].s() + " ";
                if (r.has("crash_report")) message_ += "Crash report: " + r["crash_report"].s();
                if (r.has("exit_code") && !r.has("errors"))
                    message_ += "the game exited with code " + std::to_string((long long)r["exit_code"].num) + ".";
            } else {
                message_ = task_.title() + " \xE2\x80\x94 done.";
            }
        } else {
            message_error_ = task_.exit_code() != 0;
            message_ = task_.title() + (message_error_ ? " ended unexpectedly." : " \xE2\x80\x94 done.");
        }
        // A game that started and exited cleanly leaves nothing to read: drop its log so the
        // panel does not cover the game buttons. Failures keep the log on screen.
        if (play_task_ && !message_error_) task_.clear();
        play_task_ = false;
        refresh();
    }

    ImDrawList* bgdl = ImGui::GetBackgroundDrawList();
    background(bgdl, vo, vs, t);

    ImGui::SetNextWindowPos(vo);
    ImGui::SetNextWindowSize(vs);
    ImGui::Begin("##root", nullptr,
                 ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                     ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoBackground);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const bool home = page_ == Page::Games;
    title_block(dl, !home);
    nav(dl);
    footer(dl);
    // A running game's log is not shown (the game is on screen; its buttons stay reachable).
    const bool show_task = (task_.running() && !play_task_) || (!task_.running() && !task_.lines(1).empty());
    const ImVec2 ca = P(350, home ? 404 : 252), cb = P(1640, show_task ? 724 : 832);
    if (!env_.ok) {
        ImGui::SetCursorScreenPos(ca);
        ImGui::TextColored(C4(kCrimsonHi), "Setup problem: %s", env_.error.c_str());
    } else {
        switch (page_) {
            case Page::Games: page_games(); break;
            case Page::Game: page_game(ca, cb); break;
            case Page::Settings: page_settings(ca, cb); break;
            case Page::Saves: page_saves(ca, cb); break;
            case Page::Diagnostics: page_diagnostics(ca, cb); break;
            case Page::About: page_about(ca, cb); break;
        }
    }
    if (show_task) {
        task_panel(P(350, 734), P(1640, 936));
    } else {
        if (page_ == Page::Games) badges(dl);
        if (!message_.empty()) {
            ImVec2 mp = page_ == Page::Games ? P(350, 818) : P(350, 846);
            shadow_text(dl, f_.ui, S(16), mp, message_error_ ? IM_COL32(236, 90, 90, 255) : IM_COL32(150, 200, 140, 255),
                        message_.c_str(), S(1290));
        }
    }
    ImGui::End();
    // Controller navigation pauses while a binding waits for a press, and for a few frames after,
    // so the press that was just bound does not also click the focused item.
    if (page_ != Page::Settings) cap_dev_.clear();
    if (nav_block_ > 0) --nav_block_;
    ImGuiIO& io = ImGui::GetIO();
    if (!cap_dev_.empty() || nav_block_ > 0) io.ConfigFlags &= ~ImGuiConfigFlags_NavEnableGamepad;
    else io.ConfigFlags |= ImGuiConfigFlags_NavEnableGamepad;
}

// ---------------------------------------------------------------- games
void App::game_card(const JVal& g, ImVec2 a, ImVec2 b) {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const std::string id = g["id"].s(), st = g["state"].s();
    ImVec2 ia(a.x + S(8), a.y + S(8)), ib(b.x - S(8), b.y - S(8));
    const Texture& art = art_.card(id);
    if (art) {
        draw_cover(dl, art, ia, ib);
    } else {
        dl->AddRectFilledMultiColor(ia, ib, IM_COL32(30, 26, 34, 255), IM_COL32(18, 16, 22, 255), IM_COL32(8, 7, 9, 255),
                                    IM_COL32(10, 9, 12, 255));
        float fs = S(150);
        const std::string k = g["kanji"].s();
        dl->AddText(f_.serif_b, fs, ImVec2(ib.x - text_w(f_.serif_b, fs, k.c_str()) - S(30), ia.y + S(20)),
                    IM_COL32(150, 24, 30, 70), k.c_str());
    }
    // legibility gradient: dark at the bottom-left where the text sits
    dl->AddRectFilledMultiColor(ImVec2(ia.x, ia.y + (ib.y - ia.y) * 0.35f), ib, IM_COL32(0, 0, 0, 0),
                                IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 150), IM_COL32(0, 0, 0, 215));
    dl->AddRectFilledMultiColor(ia, ImVec2(ia.x + (ib.x - ia.x) * 0.6f, ib.y), IM_COL32(0, 0, 0, 110),
                                IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 110));
    ornate_frame(dl, a, b, s_);

    // title (wrap after the colon like the mockup), meta, buttons
    std::string title = g["title"].s();
    size_t colon = title.find(": ");
    if (colon != std::string::npos) title = title.substr(0, colon + 1) + "\n" + title.substr(colon + 2);
    const float fs = S(36), tx = a.x + S(46), wrap = S(300);
    ImVec2 ts = f_.serif_b->CalcTextSizeA(fs, 1e9f, wrap, title.c_str());
    float meta_y = b.y - S(122);
    shadow_text(dl, f_.serif_b, fs, ImVec2(tx, meta_y - ts.y - S(4)), IM_COL32(246, 240, 230, 255), title.c_str(), wrap);
    char meta[96];
    snprintf(meta, sizeof(meta), "%d  \xC2\xB7  %s  \xC2\xB7  PlayStation", (int)g["year"].num, g["serial"].s().c_str());
    shadow_text(dl, f_.ui, S(19), ImVec2(tx, meta_y + S(2)), IM_COL32(246, 240, 232, 255), meta);
    if (st != "ready") {  // status chip only when action is needed
        const char* lab = st == "needs_build" ? "NEEDS BUILD" : st == "needs_disc" ? "IMPORT YOUR DISC" : "UNAVAILABLE";
        float w = text_w(f_.ui, S(14), lab) + S(20);
        ImVec2 pa(ia.x + S(28), ia.y + S(22));
        dl->AddRectFilled(pa, ImVec2(pa.x + w, pa.y + S(26)), IM_COL32(10, 8, 10, 200), S(13));
        dl->AddRect(pa, ImVec2(pa.x + w, pa.y + S(26)), IM_COL32(220, 170, 90, 255), S(13));
        dl->AddText(f_.ui, S(14), ImVec2(pa.x + S(10), pa.y + S(5)), IM_COL32(230, 190, 120, 255), lab);
    }
    ImGui::PushID(id.c_str());
    ImGui::SetCursorScreenPos(ImVec2(tx, b.y - S(73)));
    const bool busy = task_.running();
    const ImVec2 pb(S(200), S(46));
    if (st == "ready") {
        bool cont = has_saves(g);
        if (primary_button(cont ? "Continue" : "Play", pb, !busy, true)) action_play(id);
        if (cont && ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled))
            ImGui::SetTooltip("Starts the game with your %s profile's memory card.\nChoose your save from the game's own Load menu.",
                              status_["config"]["profile"].s().c_str());
    } else if (st == "needs_build") {
        if (primary_button("Build", pb, !busy)) start_task("Building " + g["title"].s(), "build " + id);
    } else if (st == "needs_disc") {
        if (primary_button("Import Disc", pb, !busy)) action_import_disc(id);
    }
    ImGui::SameLine(0, S(16));
    if (outline_button("Details", ImVec2(S(132), S(46)))) set_page(Page::Game, id);
    ImGui::PopID();
}

void App::page_games() {
    const JVal& gs = status_["games"];
    if (gs.size() < 2) {
        ImGui::SetCursorScreenPos(P(350, 420));
        ImGui::Text("No status available. Check Diagnostics.");
        return;
    }
    game_card(gs[(size_t)0], P(350, 412), P(966, 808));
    game_card(gs[(size_t)1], P(1015, 412), P(1640, 808));
    if (!status_["bios_ok"].truthy()) {
        ImGui::SetCursorScreenPos(P(1260, 818));
        if (outline_button("Import BIOS", ImVec2(S(150), S(28)))) action_import_bios();
    }
}

// ---------------------------------------------------------------- content pages (panel over the art)
static void panel_begin(const char* id, ImVec2 a, ImVec2 b, float s) {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    dl->AddRectFilled(a, b, IM_COL32(8, 7, 9, 222));
    ornate_frame(dl, a, b, s);
    ImGui::SetCursorScreenPos(ImVec2(a.x + 30 * s, a.y + 24 * s));
    ImGui::BeginChild(id, ImVec2(b.x - a.x - 60 * s, b.y - a.y - 44 * s), ImGuiChildFlags_None,
                      ImGuiWindowFlags_NoBackground);
}

void App::page_game(ImVec2 a, ImVec2 b) {
    const JVal& g = game(game_id_);
    if (g.type != JVal::Obj) { set_page(Page::Games); return; }
    panel_begin("game", a, b, s_);
    float w = ImGui::GetContentRegionAvail().x;
    ImGui::PushFont(f_.serif_b, 30.0f);
    ImGui::Text("%s  %s", g["kanji"].s().c_str(), g["title"].s().c_str());
    ImGui::PopFont();
    ImGui::TextDisabled("%d  \xC2\xB7  %s", (int)g["year"].num, g["serial"].s().c_str());
    ImGui::Separator();
    bool busy = task_.running();
    auto row = [&](const char* name, bool ok, const char* detail) {
        ImGui::PushStyleColor(ImGuiCol_Text, C4(ok ? kOk : kWarn));
        ImGui::Text("%s", ok ? "  \xE2\x97\x86" : "  \xE2\x97\x87");
        ImGui::PopStyleColor();
        ImGui::SameLine(60);
        ImGui::PushFont(f_.serif_b, 20.0f);
        ImGui::Text("%s", name);
        ImGui::PopFont();
        ImGui::SameLine(240);
        ImGui::TextDisabled("%s", detail);
    };
    bool bios = status_["bios_ok"].truthy();
    row("BIOS", bios, bios ? status_["config"]["bios"].s().c_str() : "SCPH-1001 required");
    ImGui::SameLine(w - 170);
    if (ImGui::Button(bios ? "Replace BIOS..." : "Import BIOS...", ImVec2(165, 0)) && !busy) action_import_bios();
    bool disc = g["disc_verified"].truthy() || g["staged"].truthy();
    row("Disc", disc, disc ? (g["disc_cue"].s().empty() ? "staged copy present" : g["disc_cue"].s().c_str())
                           : "import your own BIN/CUE dump");
    ImGui::SameLine(w - 170);
    if (ImGui::Button(disc ? "Re-import Disc..." : "Import Disc...", ImVec2(165, 0)) && !busy) action_import_disc(game_id_);
    bool built = g["built"].truthy();
    row("Native build", built, built ? "compiled on this PC" : "generate + compile from your disc (~7 min)");
    ImGui::SameLine(w - 170);
    if (ImGui::Button(built ? "Repair Build" : "Build", ImVec2(165, 0)) && !busy)
        start_task((built ? "Repairing " : "Building ") + g["title"].s(), "build " + game_id_ + (built ? " --repair" : ""));
    if (built && ImGui::IsItemHovered())
        ImGui::SetTooltip("Re-generates native code from your disc and rebuilds from scratch (~7 min).");
    row("Saves", true, g["saves"].s().c_str());
    ImGui::SameLine(w - 170);
    if (ImGui::Button("Open Folder", ImVec2(165, 0))) open_path(g["saves"].s());
    {   // 3D assets (Remastered R6b): extract characters/weapons from the disc, build model packs
        const JVal& as = g["assets"];
        char buf[220];
        if (!as["supported"].truthy()) {
            row("3D assets", false, "not available for this game yet");
        } else {
            const int ch = (int)as["characters"].num, wp = (int)as["weapons"].num;
            const int enh = (int)as["packs"]["enhanced-auto"].num;
            if (!ch) snprintf(buf, sizeof(buf), "not generated yet (from your disc, about 5 minutes)");
            else if (wp) snprintf(buf, sizeof(buf), "%d characters, %d weapons extracted; enhanced models: %d", ch, wp, enh);
            else snprintf(buf, sizeof(buf), "%d characters extracted; enhanced models: %d", ch, enh);
            row("3D assets", ch > 0, buf);
            ImGui::SameLine(w - 345);
            if (ImGui::Button("Open Folder##assets", ImVec2(165, 0))) open_path(as["folder"].s());
            ImGui::SameLine(w - 170);
            if (ImGui::Button(ch ? "Regenerate" : "Generate", ImVec2(165, 0)) && !busy)
                start_task("Generating " + g["title"].s() + " 3D assets", "assets generate " + game_id_);
            if (ImGui::IsItemHovered())
                ImGui::SetTooltip("Extracts characters and weapons (Tenchu 1: also animations; Tenchu 2: also items) from your disc\n"
                                  "to glTF, and builds\n"
                                  "the Remastered character model packs (Settings -> Character models).\n"
                                  "Everything stays on this PC.");
        }
    }
    {   // HD textures (Remastered R4): collected originals -> local AI upscale -> pack
        const JVal& tx = g["textures"];
        const int dumps = (int)tx["dumps"].num, repl = (int)tx["replacements"].num, fresh = (int)tx["new"].num;
        char buf[200];
        snprintf(buf, sizeof(buf), "%d collected, %d in your HD pack%s", dumps, repl,
                 dumps == 0 ? " \xE2\x80\x94 turn on Collect textures in Settings, then play" : "");
        row("HD textures", repl > 0, buf);
        ImGui::SameLine(w - 345);
        if (ImGui::Button("Open Pack", ImVec2(165, 0))) open_path(tx["pack"].s());
        ImGui::SameLine(w - 170);
        std::string label = fresh > 0 ? "Upscale " + std::to_string(fresh) + " new" : "Upscale";
        if (ImGui::Button(label.c_str(), ImVec2(165, 0)) && !busy && fresh > 0 && tx["upscaler"].truthy())
            start_task("Upscaling " + g["title"].s() + " textures", "textures upscale " + game_id_);
        if (ImGui::IsItemHovered())
            ImGui::SetTooltip(tx["upscaler"].truthy()
                ? "AI-upscales (Real-ESRGAN, 4x, on your GPU) the textures collected while playing into your\n"
                  "local HD pack. Shown in Remastered with HD textures on. Packs stay on this PC."
                : "The Real-ESRGAN upscaler is not installed (see docs/phase6/HD_TEXTURES.md).");
    }
    const JVal& lr = g["last_run"];
    if (lr.type == JVal::Obj) {
        char buf[200];
        snprintf(buf, sizeof(buf), "%s (profile %s)%s", lr["started"].s().c_str(), lr["profile"].s().c_str(),
                 lr.has("exit_code") ? (lr["exit_code"].num == 0 ? " \xE2\x80\x94 exited normally" : " \xE2\x80\x94 exited with an error")
                                     : "");
        row("Last session", !lr.has("exit_code") || lr["exit_code"].num == 0, buf);
    }
    ImGui::Dummy(ImVec2(0, 12));
    if (primary_button("Play", ImVec2(190, 48), g["ready"].truthy() && !busy, true)) action_play(game_id_);
    ImGui::SameLine(0, 16);
    if (outline_button("Back", ImVec2(120, 48))) set_page(Page::Games);
    ImGui::SameLine(0, 20);
    const std::string gm = status_["config"]["graphics_mode"].s("enhanced");
    const char* mode = gm == "classic" ? "Classic (original resolution)" : gm == "remastered" ? "Remastered" : "Enhanced";
    ImGui::TextDisabled("Graphics: %s  \xC2\xB7  change in Settings", mode);
    ImGui::EndChild();
}

void App::page_settings(ImVec2 a, ImVec2 b) {
    panel_begin("settings", a, b, s_);
    const JVal& cfg = status_["config"];
    std::string out;
    int code;
    auto set = [&](const std::string& k, const std::string& v) {
        run_capture(env_, "config set " + k + " " + quote(v), out, code);
        refresh();
    };
    auto choice = [&](const char* label, const char* key, const char* def, std::initializer_list<std::pair<const char*, const char*>> opts) {
        std::string cur_v = cfg[key].s(def);
        const char* shown = cur_v.c_str();
        for (auto& o : opts) if (cur_v == o.first) shown = o.second;
        ImGui::SetNextItemWidth(250);
        if (ImGui::BeginCombo(label, shown)) {
            for (auto& o : opts)
                if (ImGui::Selectable(o.second, cur_v == o.first)) set(key, o.first);
            ImGui::EndCombo();
        }
    };
    auto heading = [&](const char* text) {
        ImGui::Dummy(ImVec2(0, 4));
        ImGui::PushFont(f_.serif_b, 22.0f);
        ImGui::Text("%s", text);
        ImGui::PopFont();
    };
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Settings");
    ImGui::PopFont();
    const std::string mode = cfg["graphics_mode"].s("enhanced");
    // Sub-menus (2026-12-01: one long page had grown hard to scan). ImGui keeps the open tab;
    // settings_tab_req_ selects one (--page settings:<name> for screenshots).
    auto tab = [&](const char* name, int idx) {
        const ImGuiTabItemFlags fl = settings_tab_req_ == idx ? ImGuiTabItemFlags_SetSelected : 0;
        return ImGui::BeginTabItem(name, nullptr, fl);
    };
    if (ImGui::BeginTabBar("settings_tabs")) {
        if (tab("Video", 0)) {
            heading("Graphics mode");
            if (ImGui::RadioButton("Classic", mode == "classic")) set("graphics_mode", "classic");
            ImGui::SameLine(200);
            ImGui::TextDisabled("Original resolution and presentation \xE2\x80\x94 the fidelity baseline.");
            if (ImGui::RadioButton("Enhanced", mode == "enhanced")) set("graphics_mode", "enhanced");
            ImGui::SameLine(200);
            ImGui::TextDisabled("Higher internal resolution, anti-aliasing and smooth textures.");
            if (ImGui::RadioButton("Remastered", mode == "remastered")) set("graphics_mode", "remastered");
            ImGui::SameLine(200);
            ImGui::TextDisabled("Enhanced plus modern effects and models (see the Remastered tab).");
            heading("Display");
            choice("Display", "fullscreen", "on", {{"on", "Full screen"}, {"off", "Window"}});
            choice("Display sync", "display_sync", "fixed", {{"fixed", "Match display refresh"}, {"vrr", "Variable refresh (G-Sync/FreeSync only)"}});
            ImGui::BeginDisabled(mode == "classic");
            choice("Aspect ratio", "aspect_ratio", "4:3", {{"4:3", "4:3 (original)"}, {"16:9", "16:9 widescreen (experimental)"}, {"21:9", "21:9 ultrawide (experimental)"}});
            heading("Image quality");
            const char* res[] = {"2x", "3x", "4x", "720p", "1080p", "1440p", "4k", "5k", "8k"};
            std::string cur = cfg["internal_resolution"].s("2x");
            ImGui::SetNextItemWidth(250);
            if (ImGui::BeginCombo("Internal resolution", cur.c_str())) {
                for (const char* r : res)
                    if (ImGui::Selectable(r, cur == r)) set("internal_resolution", r);
                ImGui::EndCombo();
            }
            choice("Anti-aliasing", "antialiasing", "fxaa", {{"off", "Off"}, {"fxaa", "FXAA"}, {"fxaa_hq", "FXAA (high quality)"}});
            choice("Texture filtering", "texture_filtering", "bilinear", {{"nearest", "Nearest (original)"}, {"bilinear", "Bilinear (smooth)"}});
            choice("Dithering", "dithering", "off", {{"off", "Off (smooth)"}, {"fine", "Fine"}, {"original", "Original (PS1 grid)"}});
            choice("Distant textures", "texture_lod", "off", {{"off", "Original"}, {"mipmap", "Mipmaps"}, {"4x", "Mipmaps + 4x anisotropic"}, {"8x", "Mipmaps + 8x anisotropic"}, {"16x", "Mipmaps + 16x anisotropic"}});
            heading("Motion and geometry");
            choice("Anti-wobble (PGXP)", "pgxp", "off", {{"off", "Off (original)"}, {"on", "On (experimental)"}});
            choice("Smooth motion (60+ FPS)", "smooth_motion", "off", {{"off", "Off (original 30 FPS)"}, {"on", "On (experimental)"}});
            choice("Draw distance", "draw_distance", "off", {{"off", "Original"}, {"on", "Far (experimental)"}});
            ImGui::EndDisabled();
            ImGui::Dummy(ImVec2(0, 6));
            ImGui::TextDisabled("Widescreen widens the 3D view during missions; menus and movies stay 4:3.");
            ImGui::TextDisabled("2x is recommended on laptop GPUs: above it, menus can drop below full speed and audio may crackle.");
            ImGui::TextDisabled("Distant textures: mipmaps stop far floors and walls shimmering; anisotropic keeps them sharp at an angle.");
            ImGui::TextDisabled("Dithering: the PS1's dot pattern on shaded surfaces; enlarged, it shows as lines. Classic keeps it.");
            ImGui::TextDisabled("Anti-wobble stops 3D polygons jittering and textures warping; it needs 2x or higher.");
            ImGui::TextDisabled("Smooth motion draws in-between frames up to your screen's refresh rate; game speed is unchanged.");
            ImGui::TextDisabled("Variable refresh is only for G-Sync/FreeSync displays; on others it can tear.");
            ImGui::EndTabItem();
        }
        if (tab("Remastered", 1)) {
            if (mode != "remastered") {
                ImGui::TextColored(ImVec4(0.95f, 0.75f, 0.35f, 1.0f), "These apply in Remastered mode.");
                ImGui::SameLine();
                if (ImGui::SmallButton("Switch to Remastered")) set("graphics_mode", "remastered");
            }
            ImGui::BeginDisabled(mode != "remastered");
            heading("Image");
            choice("Upscaling", "upscaling", "off", {{"off", "Off"}, {"quality", "FSR Quality"}, {"performance", "FSR Performance"}});
            choice("Sharpening", "sharpening", "low", {{"off", "Off"}, {"low", "Low"}, {"high", "High"}});
            choice("Tone mapping", "tone_mapping", "on", {{"off", "Off"}, {"on", "Filmic"}});
            choice("Bloom", "bloom", "medium", {{"off", "Off"}, {"low", "Low"}, {"medium", "Medium"}, {"high", "High"}});
            heading("Atmosphere");
            choice("Lighting", "lighting", "off", {{"off", "Off (original)"}, {"moonlight", "Moonlight"}});
            choice("Weather", "weather", "off", {{"off", "Off (original)"}, {"rain", "Rain"}, {"snow", "Snow"}});
            choice("Ambient occlusion", "ambient_occlusion", "on", {{"off", "Off"}, {"on", "On"}});
            choice("Depth fog", "depth_fog", "off", {{"off", "Off"}, {"on", "Night mist"}});
            heading("Assets");
            choice("Character models", "model_pack", "off",
                   {{"off", "Original (game)"}, {"enhanced-auto", "Enhanced (generated)"}, {"mannequin-test", "Mannequin (test)"}, {"modern", "Modern (experimental)"}});
            choice("Character lighting", "character_lighting", "off",
                   {{"off", "Off (game's own)"}, {"on", "Moonlit (experimental)"}});
            choice("Character materials", "character_materials", "on",
                   {{"on", "Generated (surface detail)"}, {"off", "Plain"}});
            choice("HD textures", "hd_textures", "off", {{"off", "Off"}, {"on", "On (your local pack)"}});
            choice("Collect textures", "texture_dump", "off", {{"off", "Off"}, {"on", "On (while playing)"}});
            ImGui::EndDisabled();
            ImGui::Dummy(ImVec2(0, 6));
            ImGui::TextDisabled("FSR draws below your screen resolution (Quality 1/1.5, Performance 1/2) and upscales:");
            ImGui::TextDisabled("less GPU load. It replaces the Internal resolution setting.");
            ImGui::TextDisabled("Ambient occlusion, depth fog, lighting, weather and character models turn on anti-wobble");
            ImGui::TextDisabled("(PGXP) and its depth buffer.");
            ImGui::TextDisabled("Character models and HD textures are made per game on its page (3D assets / HD textures).");
            ImGui::TextDisabled("Character lighting draws the character models with per-pixel moonlight and moon shadows, plus light and shadows from nearby fires (needs a model pack).");
            ImGui::TextDisabled("Character materials adds surface detail, smoothness and shine made from the models' textures (with Character lighting).");
            ImGui::TextDisabled("Modern characters are new, realistic models built on your PC (Tenchu 1 Rikimaru so far); they need Character lighting.");
            ImGui::EndTabItem();
        }
        if (tab("Audio", 2)) {
            heading("Volume");
            static int vol = -1;   // 0..100 in steps of 10; written when the slider is released
            if (!ImGui::IsAnyItemActive() || vol < 0) vol = std::atoi(cfg["volume"].s("100").c_str());
            ImGui::SetNextItemWidth(250);
            if (ImGui::SliderInt("Master volume", &vol, 0, 100, "%d%%")) vol = (vol + 5) / 10 * 10;
            if (ImGui::IsItemDeactivatedAfterEdit()) set("volume", std::to_string(vol));
            ImGui::Dummy(ImVec2(0, 6));
            ImGui::TextDisabled("Applies to both games. Music and effect levels are set in each game's own options.");
            ImGui::TextDisabled("Crackle means the game is running below full speed: lower the internal resolution");
            ImGui::TextDisabled("(Video tab) or turn off Collect textures (Remastered tab).");
            ImGui::EndTabItem();
        }
        if (tab("Controls", 3)) {
            heading("Camera");
            choice("Right stick", "right_stick_look", "on", {{"on", "Look around (no L1 needed)"}, {"orbit", "Orbit camera (Enhanced, experimental)"}, {"off", "Original (hold L1 to look)"}});
            ImGui::Separator();
            controls_section();
            ImGui::EndTabItem();
        }
        if (tab("Profiles", 4)) {
            heading("Profiles");
            ImGui::TextDisabled("Each profile keeps its own memory cards for each game.");
            const JVal& profs = cfg["profiles"];
            std::string active = cfg["profile"].s();
            for (size_t i = 0; i < profs.size(); ++i) {
                std::string p = profs[i].s();
                if (ImGui::RadioButton(p.c_str(), p == active)) {
                    run_capture(env_, "profile use " + quote(p), out, code);
                    refresh();
                }
                if (i + 1 < profs.size()) ImGui::SameLine();
            }
            ImGui::SetNextItemWidth(220);
            ImGui::InputTextWithHint("##newprof", "New profile name", new_profile_, sizeof(new_profile_));
            ImGui::SameLine();
            if (ImGui::Button("Add Profile") && new_profile_[0]) {
                run_capture(env_, "profile add " + quote(new_profile_), out, code);
                JVal r;
                size_t at = out.find("@@result ");
                if (at != std::string::npos && json_parse(out.substr(at + 9), r) && !r["ok"].truthy()) {
                    message_ = r["errors"][(size_t)0].s();
                    message_error_ = true;
                }
                new_profile_[0] = 0;
                refresh();
            }
            ImGui::EndTabItem();
        }
        settings_tab_req_ = -1;
        ImGui::EndTabBar();
    }
    ImGui::EndChild();
}

// ---------------------------------------------------------------- button remapping
// One shared map for both games; tools/shadow.py stores it and writes it into the runtime's
// input.ini / keybinds.ini at launch (docs/phase5/BUTTON_REMAPPING.md).
namespace {
struct PsxButton { const char* id; const char* label; bool pad; };
const PsxButton kButtons[] = {
    {"up", "Up", false},          {"down", "Down", false},     {"left", "Left", false},
    {"right", "Right", false},    {"cross", "Cross", true},    {"circle", "Circle", true},
    {"square", "Square", true},   {"triangle", "Triangle", true}, {"l1", "L1", true},
    {"r1", "R1", true},           {"l2", "L2", true},          {"r2", "R2", true},
    {"l3", "L3 (left stick press)", true}, {"r3", "R3 (right stick press)", true},
    {"start", "Start", true},     {"select", "Select", true},
};
// SDL controller names -> what is printed on a PlayStation pad / an Xbox pad.
std::string pad_label(const std::string& s) {
    static const std::pair<const char*, const char*> k[] = {
        {"a", "Cross / A"}, {"b", "Circle / B"}, {"x", "Square / X"}, {"y", "Triangle / Y"},
        {"leftshoulder", "L1 / LB"}, {"rightshoulder", "R1 / RB"}, {"lefttrigger", "L2 / LT"},
        {"righttrigger", "R2 / RT"}, {"leftstick", "L3 / LS"}, {"rightstick", "R3 / RS"},
        {"start", "Options / Menu"}, {"back", "Create / View"}, {"touchpad", "Touchpad"},
        {"misc1", "Mute / Share"}, {"paddle1", "Paddle 1"}, {"paddle2", "Paddle 2"},
        {"paddle3", "Paddle 3"}, {"paddle4", "Paddle 4"}};
    for (auto& e : k) if (s == e.first) return e.second;
    return s;
}
}  // namespace

void App::controls_apply(const std::string& args) {
    std::string out;
    int code = 0;
    run_capture(env_, "controls " + args, out, code);
    size_t at = out.find("@@result ");
    JVal r;
    if (at != std::string::npos && json_parse(out.substr(at + 9), r) && !r["ok"].truthy()) {
        message_ = r["errors"][(size_t)0].s();
        message_error_ = true;
    }
    controls_loaded_ = false;
}

bool App::handle_event(const SDL_Event& ev) {
    if (cap_dev_.empty()) return false;
    auto finish = [&](const std::string& source) {
        std::string dev = cap_dev_, btn = cap_btn_;
        cap_dev_.clear();
        cap_btn_.clear();
        nav_block_ = 3;   // the press that bound a button must not also click the focused item
        ImGui::GetIO().ConfigFlags &= ~ImGuiConfigFlags_NavEnableGamepad;
        if (!source.empty()) controls_apply("set " + dev + " " + btn + " " + quote(source));
    };
    if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
        if (ev.key.keysym.scancode == SDL_SCANCODE_ESCAPE) { finish(""); return true; }
        if (cap_dev_ != "keys") return true;
        switch (ev.key.keysym.scancode) {   // Alt (Alt+Tab, Alt+Enter full screen) and Windows keys
            case SDL_SCANCODE_LALT: case SDL_SCANCODE_RALT: case SDL_SCANCODE_LGUI: case SDL_SCANCODE_RGUI:
                return true;
            default: break;
        }
        const char* name = SDL_GetScancodeName(ev.key.keysym.scancode);
        finish(name ? name : "");
        return true;
    }
    if (ev.type == SDL_MOUSEBUTTONDOWN) { finish(""); return true; }   // click elsewhere cancels
    if (ev.type == SDL_WINDOWEVENT && ev.window.event == SDL_WINDOWEVENT_FOCUS_LOST) { finish(""); return false; }
    if (cap_dev_ != "pad") return ev.type == SDL_KEYUP || ev.type == SDL_TEXTINPUT;
    if (ev.type == SDL_CONTROLLERBUTTONDOWN) {
        auto b = (SDL_GameControllerButton)ev.cbutton.button;
        if (b == SDL_CONTROLLER_BUTTON_GUIDE || (b >= SDL_CONTROLLER_BUTTON_DPAD_UP && b <= SDL_CONTROLLER_BUTTON_DPAD_RIGHT))
            return true;   // the D-pad keeps its place; the PS / Xbox button belongs to the system
        const char* name = SDL_GameControllerGetStringForButton(b);
        finish(name ? name : "");
        return true;
    }
    if (ev.type == SDL_CONTROLLERAXISMOTION && ev.caxis.value > 24000 &&
        (ev.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || ev.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT)) {
        finish(ev.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? "lefttrigger" : "righttrigger");
        return true;
    }
    return false;
}

void App::controls_section() {
    if (!controls_loaded_) {
        std::string out;
        int code = 0;
        if (run_capture(env_, "controls get", out, code) && code == 0) json_parse(out, controls_);
        controls_loaded_ = true;
    }
    if (scroll_controls_) {
        ImGui::SetScrollHereY(0.0f);
        scroll_controls_ = false;
    }
    ImGui::PushFont(f_.serif_b, 22.0f);
    ImGui::Text("Buttons and sticks");
    ImGui::PopFont();
    // Stick dead zone and vibration strength (shadow.py: settings.toml / SHADOW_RUMBLE at launch).
    const JVal& cfg = status_["config"];
    auto combo = [&](const char* label, const char* key, const char* def,
                     std::initializer_list<std::pair<const char*, const char*>> opts) {
        std::string cur = cfg[key].s(def);
        const char* shown = cur.c_str();
        for (auto& o : opts) if (cur == o.first) shown = o.second;
        ImGui::SetNextItemWidth(210);
        if (ImGui::BeginCombo(label, shown)) {
            for (auto& o : opts)
                if (ImGui::Selectable(o.second, cur == o.first)) {
                    std::string out;
                    int code = 0;
                    run_capture(env_, std::string("config set ") + key + " " + o.first, out, code);
                    refresh();
                }
            ImGui::EndCombo();
        }
    };
    combo("Stick dead zone", "deadzone", "10",
          {{"0", "0% (none)"}, {"5", "5%"}, {"10", "10% (default)"}, {"15", "15%"}, {"20", "20%"},
           {"25", "25%"}, {"30", "30%"}});
    ImGui::SameLine(0, 40);
    combo("Vibration", "rumble", "100",
          {{"0", "Off"}, {"25", "25%"}, {"50", "50%"}, {"75", "75%"}, {"100", "Full (as the game sends)"}});
    combo("Stick sensitivity", "stick_sensitivity", "100",
          {{"50", "50%"}, {"75", "75%"}, {"100", "100% (original)"}, {"125", "125%"}, {"150", "150%"},
           {"200", "200%"}});
    ImGui::SameLine(0, S(40));
    combo("Left stick", "analog_move", "off",
          {{"off", "Tank (original)"}, {"on", "Direction (experimental)"}});
    ImGui::TextDisabled("Left stick Direction: your character runs the way you point the stick, relative to the camera.");
    ImGui::TextDisabled("Raise the dead zone if your character creeps with the stick untouched. Vibration is "
                        "Tenchu 2 only (Tenchu 1's digital pad has no motors).");
    ImGui::TextDisabled("Higher stick sensitivity reaches full speed with less tilt; lower gives finer control near "
                        "the centre (full tilt is still full speed).");
    ImGui::TextDisabled("In Tenchu 1 the stick works as a D-pad, so sensitivity only changes how far you tilt "
                        "before it registers.");
    ImGui::Spacing();
    ImGui::TextDisabled("Click a binding, then press the new controller button or key (Esc cancels). Both games "
                        "share this map;");
    ImGui::TextDisabled("a button already in use swaps places. On the controller the D-pad and sticks stay where "
                        "they are.");
    const float row_h = ImGui::GetFrameHeight();
    if (ImGui::BeginTable("controls", 3, ImGuiTableFlags_SizingFixedFit | ImGuiTableFlags_RowBg)) {
        ImGui::TableSetupColumn("PlayStation button", ImGuiTableColumnFlags_WidthFixed, 230);
        ImGui::TableSetupColumn("Controller", ImGuiTableColumnFlags_WidthFixed, 230);
        ImGui::TableSetupColumn("Keyboard", ImGuiTableColumnFlags_WidthFixed, 230);
        ImGui::TableHeadersRow();
        for (const PsxButton& b : kButtons) {
            ImGui::PushID(b.id);
            ImGui::TableNextRow();
            ImGui::TableNextColumn();
            ImGui::AlignTextToFramePadding();
            ImGui::Text("%s", b.label);
            auto cell = [&](const char* dev, const std::string& shown) {
                bool waiting = cap_dev_ == dev && cap_btn_ == b.id;
                if (waiting) ImGui::PushStyleColor(ImGuiCol_Button, C4(IM_COL32(150, 32, 28, 255)));
                std::string label = (waiting ? std::string(dev[0] == 'p' ? "Press a button..." : "Press a key...")
                                             : shown) + "##" + dev;
                if (ImGui::Button(label.c_str(), ImVec2(210, row_h))) {
                    cap_dev_ = dev;
                    cap_btn_ = b.id;
                    message_.clear();
                }
                if (waiting) ImGui::PopStyleColor();
            };
            ImGui::TableNextColumn();
            if (b.pad) cell("pad", pad_label(controls_["pad"][b.id].s()));
            else {
                ImGui::AlignTextToFramePadding();
                ImGui::TextDisabled("D-pad");
            }
            ImGui::TableNextColumn();
            cell("keys", controls_["keys"][b.id].s());
            ImGui::PopID();
        }
        ImGui::EndTable();
    }
    if (ImGui::Button("Reset controller")) controls_apply("reset pad");
    ImGui::SameLine();
    if (ImGui::Button("Reset keyboard")) controls_apply("reset keys");
    ImGui::SameLine();
    ImGui::TextDisabled("F1-F12, Tab, Esc, Alt and the Windows key stay with the game window and Windows.");
    ImGui::TextDisabled("Applies the next time a game starts. Rebinding inside a game's own menu is replaced by "
                        "this map at the next launch.");
}

void App::page_saves(ImVec2 a, ImVec2 b) {
    panel_begin("saves", a, b, s_);
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Memory cards \xE2\x80\x94 profile %s", status_["config"]["profile"].s().c_str());
    ImGui::PopFont();
    const JVal& gs = status_["games"];
    for (size_t i = 0; i < gs.size(); ++i) {
        const JVal& g = gs[i];
        ImGui::PushID((int)i);
        ImGui::PushFont(f_.serif_b, 20.0f);
        ImGui::Text("%s", g["title"].s().c_str());
        ImGui::PopFont();
        ImGui::TextDisabled("%s", g["saves"].s().c_str());
        std::error_code ec;
        fs::path d = fs::u8path(g["saves"].s());
        int n = 0;
        if (fs::is_directory(d, ec)) {
            for (auto& e : fs::directory_iterator(d, ec)) {
                if (!e.is_regular_file()) continue;
                auto ext = e.path().extension().string();
                if (ext != ".mcd" && ext != ".mcr" && ext != ".srm" && ext != ".gme") continue;
                auto ft = fs::last_write_time(e.path(), ec);
                auto sys = std::chrono::time_point_cast<std::chrono::system_clock::duration>(
                    ft - fs::file_time_type::clock::now() + std::chrono::system_clock::now());
                std::time_t tt = std::chrono::system_clock::to_time_t(sys);
                char when[64];
                std::strftime(when, sizeof(when), "%Y-%m-%d %H:%M", std::localtime(&tt));
                ImGui::BulletText("%s   %lld KB   %s", u8(e.path().filename()).c_str(),
                                  (long long)(e.file_size() / 1024), when);
                ++n;
            }
        }
        if (n == 0) ImGui::TextDisabled("No memory cards yet.");
        if (ImGui::Button("Open Folder")) open_path(g["saves"].s());
        ImGui::SameLine();
        if (ImGui::Button("Back Up Now") && n > 0) {
            char stamp[32];
            std::time_t now = std::time(nullptr);
            std::strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", std::localtime(&now));
            fs::path dst = fs::u8path(status_["root"].s()) / "local" / "saves" / "backups" /
                           status_["config"]["profile"].s() / g["id"].s() / stamp;
            fs::create_directories(dst, ec);
            fs::copy(d, dst, fs::copy_options::recursive, ec);
            message_ = ec ? "Backup failed: " + ec.message() : "Backed up to " + u8(dst);
            message_error_ = (bool)ec;
        }
        ImGui::Separator();
        ImGui::PopID();
    }
    ImGui::EndChild();
}

void App::page_diagnostics(ImVec2 a, ImVec2 b) {
    if (!diag_loaded_) {
        std::string out;
        int code;
        if (run_capture(env_, "diagnostics", out, code)) json_parse(out, diag_);
        diag_loaded_ = true;
    }
    panel_begin("diag", a, b, s_);
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Diagnostics");
    ImGui::PopFont();
    auto kv = [&](const char* k, const std::string& v) {
        ImGui::TextDisabled("%s", k);
        ImGui::SameLine(180);
        ImGui::TextUnformatted(v.c_str());
    };
    kv("Launcher", kVersion);
    kv("Install root", env_.root);
    kv("Python", env_.python + "  (" + diag_["python"].s() + ")");
    kv("Compiler", diag_["gcc"].s());
    kv("CMake", diag_["cmake"].s());
    kv("Git", diag_["git"].s());
    char buf[64];
    snprintf(buf, sizeof(buf), "%.1f GB", diag_["disk_free_gb"].num);
    kv("Free disk", buf);
    kv("UI fonts", f_.system_fonts ? "Windows system fonts" : "fallback font (system fonts not found)");
    kv("Artwork", art_.error.empty() ? art_.dir : art_.dir + "  (" + art_.error + ")");
    {   // Presentation mode and the Remastered passes the next launch will use.
        const JVal& pr = diag_["presentation"];
        std::string m = pr["mode"].s("enhanced"), passes;
        for (auto& kvp : pr["remastered_passes"].obj) passes += (passes.empty() ? "" : ", ") + kvp.first + " " + kvp.second.s();
        if (m == "remastered") m += passes.empty() ? "  (no passes on)" : "  (" + passes + ")";
        kv("Presentation", m);
    }
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("Recent crashes");
    ImGui::PopFont();
    const JVal& cr = diag_["crashes"];
    if (cr.size() == 0) ImGui::TextDisabled("None recorded.");
    for (size_t i = 0; i < cr.size(); ++i)
        ImGui::BulletText("%s   %s   exit %s", cr[i]["file"].s().c_str(), cr[i]["game"].s().c_str(),
                          cr[i]["exit_hex"].s().c_str());
    if (ImGui::Button("Open Logs")) open_path(diag_["logs"].s());
    ImGui::SameLine();
    if (ImGui::Button("Open Crash Reports")) open_path(env_.root + "\\local\\launcher\\crashes");
    ImGui::SameLine();
    if (ImGui::Button("Refresh")) diag_loaded_ = false;
    ImGui::EndChild();
}

void App::page_about(ImVec2 a, ImVec2 b) {
    panel_begin("about", a, b, s_);
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Credits & Legal");
    ImGui::PopFont();
    ImGui::TextWrapped(
        "TENCHU: SHADOW LEGACY is an unofficial, noncommercial fan project by Monkey Business Software. "
        "It is not affiliated with, endorsed or licensed by the owners of the Tenchu games. Tenchu and "
        "related names and characters are trademarks of their respective owners.");
    ImGui::TextWrapped(
        "No game data, disc images or BIOS files are included or downloaded. You supply your own dumps of "
        "games you own; native code is generated locally on this PC. Launcher artwork is fan art supplied by "
        "Monkey Business Software.");
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("Built on");
    ImGui::PopFont();
    ImGui::BulletText("PSXRecomp \xE2\x80\x94 Matthew Stan and contributors (PolyForm Noncommercial 1.0.0)");
    ImGui::BulletText("Tenchu 1 & 2 recompilation projects \xE2\x80\x94 alexbeavs-ps1-ports (PolyForm Noncommercial 1.0.0)");
    ImGui::BulletText("recomp-ui (MIT) \xC2\xB7 retcomm-rbengine (MIT) \xC2\xB7 Dear ImGui (MIT) \xC2\xB7 stb_image (MIT/PD) \xC2\xB7 SDL (zlib)");
    ImGui::TextWrapped(
        "Launcher and project tools: MIT. Because PSXRecomp and the title projects are noncommercial-only, "
        "the collection as a whole may only be used for noncommercial purposes. Full notices: "
        "THIRD_PARTY_NOTICES.md and LICENSE in the install folder.");
    ImGui::EndChild();
}

void App::task_panel(ImVec2 a, ImVec2 b) {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    dl->AddRectFilled(a, b, IM_COL32(8, 7, 9, 230));
    dl->AddRect(a, b, IM_COL32(186, 150, 92, 200), 0, 0, 1.4f);
    ImGui::SetCursorScreenPos(ImVec2(a.x + S(16), a.y + S(10)));
    ImGui::BeginChild("task", ImVec2(b.x - a.x - S(32), b.y - a.y - S(20)), ImGuiChildFlags_None, ImGuiWindowFlags_NoBackground);
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("%s", task_.title().c_str());
    ImGui::PopFont();
    ImGui::SameLine();
    float w = ImGui::GetContentRegionAvail().x + ImGui::GetCursorPosX();
    if (task_.running()) {
        ImGui::TextDisabled("  %s  %d%%", task_.stage().c_str(), task_.percent());
        ImGui::SameLine(w - 110);
        if (ImGui::Button("Cancel", ImVec2(100, 0))) task_.cancel();
        ImGui::ProgressBar(task_.percent() / 100.0f, ImVec2(-1, 6), "");
    } else {
        ImGui::SameLine(w - 110);
        if (ImGui::Button("Hide Log", ImVec2(100, 0))) task_.clear();
    }
    ImGui::BeginChild("log", ImVec2(0, 0), ImGuiChildFlags_None);
    ImGui::PushFont(f_.ui, 14.0f);
    for (auto& l : task_.lines(200)) ImGui::TextUnformatted(l.c_str());
    ImGui::PopFont();
    if (task_.running()) ImGui::SetScrollHereY(1.0f);
    ImGui::EndChild();
    ImGui::EndChild();
}
