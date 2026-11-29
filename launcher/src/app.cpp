// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "app.h"

#include <windows.h>
#include <commdlg.h>
#include <shellapi.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <ctime>
#include <filesystem>

#include "imgui.h"
#include "imgui_internal.h"  // ImTextCharFromUtf8

namespace fs = std::filesystem;

static std::string u8(const fs::path& p) {
    auto s = p.u8string();
    return std::string(s.begin(), s.end());
}
using namespace theme;

static const char* kVersion = "0.3.0-dev";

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

App::App(const Env& env, Fonts fonts) : env_(env), f_(fonts) { refresh(); }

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
    start_task("Playing " + game(g)["title"].s(), "launch " + g + " --wait");
}

bool App::run_action(const std::string& action) {
    size_t c = action.find(':');
    if (c == std::string::npos) return false;
    std::string verb = action.substr(0, c), id = action.substr(c + 1);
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

bool App::primary_button(const char* label, ImVec2 size, bool enabled) {
    ImGui::BeginDisabled(!enabled);
    ImGui::PushStyleColor(ImGuiCol_Button, ImGui::ColorConvertU32ToFloat4(kCrimson));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImGui::ColorConvertU32ToFloat4(kCrimsonHi));
    ImGui::PushStyleColor(ImGuiCol_ButtonActive, ImGui::ColorConvertU32ToFloat4(IM_COL32(120, 20, 28, 255)));
    ImGui::PushStyleColor(ImGuiCol_Border, ImGui::ColorConvertU32ToFloat4(kGold));
    ImGui::PushFont(f_.serif_b, 20.0f);
    bool r = ImGui::Button(label, size);
    ImGui::PopFont();
    ImGui::PopStyleColor(4);
    ImGui::EndDisabled();
    return r;
}

// ---------------------------------------------------------------- frame
void App::frame(float t) {
    ImGuiViewport* vp = ImGui::GetMainViewport();
    ImVec2 o = vp->Pos, s = vp->Size;
    ImDrawList* bg = ImGui::GetBackgroundDrawList();
    draw_background(bg, o, s, t);

    // task completion -> message + refresh
    if (task_.finished()) {
        task_.acknowledge();
        task_done_ = true;
        last_result_ = task_.result_json();
        JVal r;
        if (json_parse(task_.result_json(), r) && r.type == JVal::Obj) {
            message_error_ = !r["ok"].truthy();
            if (message_error_) {
                message_ = task_.title() + " failed: ";
                for (size_t i = 0; i < r["errors"].size(); ++i) message_ += r["errors"][i].s() + " ";
                if (r.has("crash_report")) message_ += "Crash report: " + r["crash_report"].s();
                if (r.has("exit_code") && !r.has("errors"))
                    message_ += "the game exited with code " + std::to_string((long long)r["exit_code"].num) + ".";
            } else {
                message_ = task_.title() + " — done.";
            }
        } else {
            message_error_ = task_.exit_code() != 0;
            message_ = task_.title() + (message_error_ ? " ended unexpectedly." : " — done.");
        }
        refresh();
    }

    ImGui::SetNextWindowPos(o);
    ImGui::SetNextWindowSize(s);
    ImGui::Begin("##root", nullptr,
                 ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                     ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoBackground);
    const float nav_w = 230.0f, head_h = 118.0f;
    header(o.x, o.y, s.x);
    nav(o.x, o.y + head_h, s.y - head_h);
    float cx = o.x + nav_w + 24, cy = o.y + head_h + 8, cw = s.x - nav_w - 48;
    float panel_h = (task_.running() || !task_.lines(1).empty()) ? 190.0f : 0.0f;
    float ch = s.y - head_h - 32 - panel_h - (message_.empty() ? 0 : 40);
    if (!env_.ok) {
        ImGui::SetCursorScreenPos(ImVec2(cx, cy));
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(kCrimsonHi), "Setup problem: %s", env_.error.c_str());
    } else {
        switch (page_) {
            case Page::Games: page_games(cx, cy, cw, ch); break;
            case Page::Game: page_game(cx, cy, cw, ch); break;
            case Page::Settings: page_settings(cx, cy, cw, ch); break;
            case Page::Saves: page_saves(cx, cy, cw, ch); break;
            case Page::Diagnostics: page_diagnostics(cx, cy, cw, ch); break;
            case Page::About: page_about(cx, cy, cw, ch); break;
        }
    }
    if (!message_.empty()) {
        ImGui::SetCursorScreenPos(ImVec2(cx, cy + ch + 4));
        ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(message_error_ ? kCrimsonHi : kOk));
        ImGui::PushTextWrapPos(cx + cw);
        ImGui::TextUnformatted(message_.c_str());
        ImGui::PopTextWrapPos();
        ImGui::PopStyleColor();
    }
    if (panel_h > 0) task_panel(cx, o.y + s.y - panel_h - 12, cw, panel_h);
    ImGui::End();
}

void App::header(float x, float y, float w) {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    float tx = x + 36, ty = y + 22;
    text_spaced(dl, f_.serif_b, 46.0f, ImVec2(tx, ty), kPaper, "TENCHU", 9.0f);
    float tw = text_spaced_width(f_.serif_b, 46.0f, "TENCHU", 9.0f);
    text_spaced(dl, f_.serif, 22.0f, ImVec2(tx + tw + 22, ty + 8), kGold, "SHADOW LEGACY", 6.0f);
    text_spaced(dl, f_.serif, 14.0f, ImVec2(tx + tw + 24, ty + 38), kPaperDim, "THE RECOMPILED COLLECTION", 3.0f);
    hanko(dl, f_.serif_b, ImVec2(x + w - 70, y + 58), 64.0f, "影");
    dl->AddText(f_.serif_b, 20.0f, ImVec2(x + w - 186, y + 34), IM_COL32(176, 141, 87, 200), "影ノ遺産");
    dl->AddLine(ImVec2(x + 36, y + 104), ImVec2(x + w - 36, y + 104), IM_COL32(176, 141, 87, 90), 1.0f);
    dl->AddLine(ImVec2(x + 36, y + 106), ImVec2(x + 180, y + 106), kCrimson, 2.0f);
}

void App::nav(float x, float y, float h) {
    struct Item { const char* label; const char* jp; Page page; };
    const Item items[] = {{"Games", "遊戯", Page::Games},       {"Settings", "設定", Page::Settings},
                          {"Saves", "記録", Page::Saves},       {"Diagnostics", "診断", Page::Diagnostics},
                          {"Credits & Legal", "謝辞", Page::About}};
    ImDrawList* dl = ImGui::GetWindowDrawList();
    float iy = y + 16;
    for (const Item& it : items) {
        bool active = page_ == it.page || (it.page == Page::Games && page_ == Page::Game);
        ImGui::SetCursorScreenPos(ImVec2(x + 24, iy));
        ImGui::PushID(it.label);
        bool clicked = ImGui::InvisibleButton("nav", ImVec2(190, 40));
        bool hov = ImGui::IsItemHovered();
        ImGui::PopID();
        if (clicked) set_page(it.page);
        if (active) dl->AddRectFilled(ImVec2(x + 24, iy + 6), ImVec2(x + 27, iy + 34), kCrimson);
        ImU32 col = active ? kGold : (hov ? kPaper : kPaperDim);
        dl->AddText(f_.serif_b, 13.0f, ImVec2(x + 38, iy + 12), IM_COL32(176, 141, 87, active ? 220 : 110), it.jp);
        dl->AddText(f_.serif, 20.0f, ImVec2(x + 74, iy + 9), col, it.label);
        iy += 48;
    }
    // profile + version footer
    const char* prof = status_["config"]["profile"].type == JVal::Str ? status_["config"]["profile"].str.c_str() : "-";
    char buf[128];
    snprintf(buf, sizeof(buf), "Profile: %s", prof);
    dl->AddText(f_.ui, 15.0f, ImVec2(x + 38, y + h - 70), kPaperDim, buf);
    snprintf(buf, sizeof(buf), "v%s  ·  unofficial fan project", kVersion);
    dl->AddText(f_.ui, 13.0f, ImVec2(x + 38, y + h - 46), IM_COL32(170, 160, 142, 140), buf);
}

// ---------------------------------------------------------------- games
static const char* state_label(const std::string& st, ImU32& col) {
    if (st == "ready") { col = kOk; return "READY"; }
    if (st == "needs_build") { col = kWarn; return "NEEDS BUILD"; }
    if (st == "needs_disc") { col = kPaperDim; return "IMPORT YOUR DISC"; }
    col = kCrimsonHi;
    return "UNAVAILABLE";
}

void App::game_card(const JVal& g, float x, float y, float w, float h) {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImVec2 a(x, y), b(x + w, y + h);
    dl->AddRectFilled(a, b, IM_COL32(12, 10, 14, 205), 4.0f);
    gold_frame(dl, a, b, 9.0f);
    // vertical kanji column
    const std::string kanji = g["kanji"].s();
    float ky = y + 34;
    for (const char* p = kanji.c_str(); *p;) {
        unsigned int cp;
        int len = ImTextCharFromUtf8(&cp, p, nullptr);
        std::string ch(p, (size_t)len);
        dl->AddText(f_.serif_b, 72.0f, ImVec2(x + 30, ky), IM_COL32(226, 216, 196, 235), ch.c_str());
        ky += 80;
        p += len;
    }
    dl->AddLine(ImVec2(x + 122, y + 30), ImVec2(x + 122, y + h - 30), IM_COL32(176, 141, 87, 90), 1.0f);
    float tx = x + 146;
    ImGui::PushTextWrapPos(x + w - 24);
    ImGui::SetCursorScreenPos(ImVec2(tx, y + 30));
    ImGui::PushFont(f_.serif_b, 28.0f);
    ImGui::TextWrapped("%s", g["title"].s().c_str());
    ImGui::PopFont();
    ImGui::SetCursorScreenPos(ImVec2(tx, ImGui::GetCursorScreenPos().y + 2));
    ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(kPaperDim));
    ImGui::Text("%d  ·  %s  ·  PlayStation", (int)g["year"].num, g["serial"].s().c_str());
    ImGui::PopStyleColor();
    ImGui::PopTextWrapPos();
    ImU32 col;
    const char* lab = state_label(g["state"].s(), col);
    ImVec2 pp(tx, ImGui::GetCursorScreenPos().y + 10);
    ImVec2 ts = f_.ui->CalcTextSizeA(14.0f, 1e9f, 0, lab);
    dl->AddRect(pp, ImVec2(pp.x + ts.x + 20, pp.y + 26), col, 13.0f, 0, 1.2f);
    dl->AddText(f_.ui, 14.0f, ImVec2(pp.x + 10, pp.y + 5), col, lab);
    // tagline (original text) + setup checklist
    ImGui::SetCursorScreenPos(ImVec2(tx, pp.y + 44));
    ImGui::PushTextWrapPos(x + w - 28);
    ImGui::PushFont(f_.serif, 18.0f);
    ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(IM_COL32(226, 216, 196, 200)));
    ImGui::TextWrapped("%s", g["tagline"].s().c_str());
    ImGui::PopStyleColor();
    ImGui::PopFont();
    ImGui::PopTextWrapPos();
    struct Step { const char* name; bool ok; };
    const Step steps[] = {{"BIOS", status_["bios_ok"].truthy()},
                          {"Disc", g["disc_verified"].truthy() || g["staged"].truthy()},
                          {"Native build", g["built"].truthy()}};
    float sx = tx, sy = ImGui::GetCursorScreenPos().y + 12;
    for (const Step& st : steps) {
        dl->AddText(f_.ui, 15.0f, ImVec2(sx, sy), st.ok ? kOk : kPaperDim, st.ok ? "◆" : "◇");
        dl->AddText(f_.ui, 15.0f, ImVec2(sx + 18, sy), st.ok ? kPaper : kPaperDim, st.name);
        sx += 26 + f_.ui->CalcTextSizeA(15.0f, 1e9f, 0, st.name).x + 18;
    }

    const std::string id = g["id"].s(), st = g["state"].s();
    ImGui::PushID(id.c_str());
    float by = y + h - 70;
    ImGui::SetCursorScreenPos(ImVec2(tx, by));
    bool busy = task_.running();
    if (st == "ready") {
        if (primary_button(has_saves(g) ? "Continue" : "Play", ImVec2(150, 44), !busy)) action_play(id);
        if (has_saves(g) && ImGui::IsItemHovered(ImGuiHoveredFlags_AllowWhenDisabled))
            ImGui::SetTooltip("Starts the game with your %s profile's memory card.\nChoose your save from the game's own Load menu.",
                              status_["config"]["profile"].s().c_str());
    } else if (st == "needs_build") {
        if (primary_button("Build", ImVec2(150, 44), !busy)) start_task("Building " + g["title"].s(), "build " + id);
    } else if (st == "needs_disc") {
        if (primary_button("Import Disc…", ImVec2(150, 44), !busy)) action_import_disc(id);
    }
    ImGui::SameLine();
    if (ImGui::Button("Details", ImVec2(110, 44))) set_page(Page::Game, id);
    ImGui::PopID();
}

void App::page_games(float x, float y, float w, float h) {
    const JVal& gs = status_["games"];
    if (gs.size() == 0) {
        ImGui::SetCursorScreenPos(ImVec2(x, y));
        ImGui::Text("No status available. Check Diagnostics.");
        return;
    }
    float gap = 28, cw = (w - gap) / 2, chh = std::min(h - 20, 380.0f);
    for (size_t i = 0; i < gs.size() && i < 2; ++i) game_card(gs[i], x + i * (cw + gap), y + 10, cw, chh);
    if (!status_["bios_ok"].truthy()) {
        ImGui::SetCursorScreenPos(ImVec2(x, y + chh + 26));
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(kWarn), "A legally dumped SCPH-1001 PlayStation BIOS is required.");
        ImGui::SameLine();
        if (ImGui::Button("Import BIOS…")) action_import_bios();
    }
}

void App::page_game(float x, float y, float w, float h) {
    const JVal& g = game(game_id_);
    if (g.type != JVal::Obj) { set_page(Page::Games); return; }
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("game", ImVec2(w, h), ImGuiChildFlags_Borders);
    ImGui::PushFont(f_.serif_b, 30.0f);
    ImGui::Text("%s  %s", g["kanji"].s().c_str(), g["title"].s().c_str());
    ImGui::PopFont();
    ImGui::TextDisabled("%d  ·  %s", (int)g["year"].num, g["serial"].s().c_str());
    ImGui::Separator();
    bool busy = task_.running();
    auto row = [&](const char* name, bool ok, const char* detail) {
        ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ok ? kOk : kWarn));
        ImGui::Text("%s", ok ? "  ◆" : "  ◇");
        ImGui::PopStyleColor();
        ImGui::SameLine(60);
        ImGui::PushFont(f_.serif_b, 20.0f);
        ImGui::Text("%s", name);
        ImGui::PopFont();
        ImGui::SameLine(260);
        ImGui::TextDisabled("%s", detail);
    };
    ImGui::Dummy(ImVec2(0, 6));
    bool bios = status_["bios_ok"].truthy();
    row("BIOS", bios, bios ? status_["config"]["bios"].s().c_str() : "SCPH-1001 required");
    ImGui::SameLine(w - 190);
    if (ImGui::Button(bios ? "Replace BIOS…" : "Import BIOS…", ImVec2(160, 0)) && !busy) action_import_bios();
    bool disc = g["disc_verified"].truthy() || g["staged"].truthy();
    row("Disc", disc, disc ? (g["disc_cue"].s().empty() ? "staged copy present" : g["disc_cue"].s().c_str())
                           : "import your own BIN/CUE dump");
    ImGui::SameLine(w - 190);
    if (ImGui::Button(disc ? "Re-import Disc…" : "Import Disc…", ImVec2(160, 0)) && !busy) action_import_disc(game_id_);
    bool built = g["built"].truthy();
    row("Native build", built, built ? "compiled on this PC" : "generate + compile from your disc (~7 min)");
    ImGui::SameLine(w - 190);
    if (ImGui::Button(built ? "Repair Build" : "Build", ImVec2(160, 0)) && !busy)
        start_task((built ? "Repairing " : "Building ") + g["title"].s(), "build " + game_id_ + (built ? " --repair" : ""));
    if (built && ImGui::IsItemHovered())
        ImGui::SetTooltip("Re-generates native code from your disc and rebuilds from scratch (~7 min).");
    row("Saves", true, g["saves"].s().c_str());
    ImGui::SameLine(w - 190);
    if (ImGui::Button("Open Folder", ImVec2(160, 0))) open_path(g["saves"].s());
    const JVal& lr = g["last_run"];
    if (lr.type == JVal::Obj) {
        char buf[200];
        snprintf(buf, sizeof(buf), "%s (profile %s)%s", lr["started"].s().c_str(), lr["profile"].s().c_str(),
                 lr.has("exit_code") ? (lr["exit_code"].num == 0 ? " — exited normally" : " — exited with an error")
                                     : "");
        row("Last session", !lr.has("exit_code") || lr["exit_code"].num == 0, buf);
    }
    ImGui::Dummy(ImVec2(0, 14));
    ImGui::SetCursorPosX(18);
    if (primary_button("Play", ImVec2(180, 50), g["ready"].truthy() && !busy)) action_play(game_id_);
    ImGui::SameLine();
    const char* mode = status_["config"]["graphics_mode"].s() == "classic" ? "Classic (original resolution)"
                                                                            : "Enhanced";
    ImGui::TextDisabled("  Graphics: %s  ·  change in Settings", mode);
    ImGui::Dummy(ImVec2(0, 8));
    ImGui::TextDisabled("Controls, display and per-game options are also available in-game from the runtime menu.");
    ImGui::EndChild();
}

// ---------------------------------------------------------------- settings
void App::page_settings(float x, float y, float w, float h) {
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("settings", ImVec2(w, h), ImGuiChildFlags_Borders);
    const JVal& cfg = status_["config"];
    std::string out;
    int code;
    auto set = [&](const std::string& k, const std::string& v) {
        run_capture(env_, "config set " + k + " " + quote(v), out, code);
        refresh();
    };
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Presentation");
    ImGui::PopFont();
    std::string mode = cfg["graphics_mode"].s("enhanced");
    if (ImGui::RadioButton("Classic", mode == "classic")) set("graphics_mode", "classic");
    ImGui::SameLine(200);
    ImGui::TextDisabled("Original resolution and presentation — the fidelity baseline.");
    if (ImGui::RadioButton("Enhanced", mode == "enhanced")) set("graphics_mode", "enhanced");
    ImGui::SameLine(200);
    ImGui::TextDisabled("Higher internal resolution.");
    ImGui::BeginDisabled(true);
    bool rm = false;
    ImGui::RadioButton("Remastered", rm);
    ImGui::EndDisabled();
    ImGui::SameLine(200);
    ImGui::TextDisabled("HD assets and modern lighting — planned (Phase 6).");
    ImGui::Dummy(ImVec2(0, 4));
    ImGui::BeginDisabled(mode != "enhanced");
    const char* res[] = {"2x", "3x", "4x", "720p", "1080p"};
    std::string cur = cfg["internal_resolution"].s("2x");
    ImGui::SetNextItemWidth(160);
    if (ImGui::BeginCombo("Internal resolution", cur.c_str())) {
        for (const char* r : res)
            if (ImGui::Selectable(r, cur == r)) set("internal_resolution", r);
        ImGui::EndCombo();
    }
    ImGui::EndDisabled();
    ImGui::TextDisabled("2x is recommended on laptop GPUs: above it, menus can drop below full speed and audio may crackle.");
    ImGui::Dummy(ImVec2(0, 10));
    ImGui::Separator();
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Profiles");
    ImGui::PopFont();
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
    ImGui::Dummy(ImVec2(0, 10));
    ImGui::Separator();
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Audio & Controls");
    ImGui::PopFont();
    ImGui::TextWrapped("Volume, controller assignment, keyboard bindings and fullscreen are set in-game from each "
                       "title's runtime menu for now. Shared controller remapping, dead zones and vibration settings "
                       "arrive with the input work in Phase 5.");
    ImGui::EndChild();
}

// ---------------------------------------------------------------- saves
void App::page_saves(float x, float y, float w, float h) {
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("saves", ImVec2(w, h), ImGuiChildFlags_Borders);
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Memory cards — profile %s", status_["config"]["profile"].s().c_str());
    ImGui::PopFont();
    const JVal& gs = status_["games"];
    for (size_t i = 0; i < gs.size(); ++i) {
        const JVal& g = gs[i];
        ImGui::PushID((int)i);
        ImGui::Dummy(ImVec2(0, 6));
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

// ---------------------------------------------------------------- diagnostics
void App::page_diagnostics(float x, float y, float w, float h) {
    if (!diag_loaded_) {
        std::string out;
        int code;
        if (run_capture(env_, "diagnostics", out, code)) json_parse(out, diag_);
        diag_loaded_ = true;
    }
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("diag", ImVec2(w, h), ImGuiChildFlags_Borders);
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
    ImGui::Dummy(ImVec2(0, 6));
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("Recent crashes");
    ImGui::PopFont();
    const JVal& cr = diag_["crashes"];
    if (cr.size() == 0) ImGui::TextDisabled("None recorded.");
    for (size_t i = 0; i < cr.size(); ++i)
        ImGui::BulletText("%s   %s   exit %s", cr[i]["file"].s().c_str(), cr[i]["game"].s().c_str(),
                          cr[i]["exit_hex"].s().c_str());
    ImGui::Dummy(ImVec2(0, 6));
    if (ImGui::Button("Open Logs")) open_path(diag_["logs"].s());
    ImGui::SameLine();
    if (ImGui::Button("Open Crash Reports")) open_path(env_.root + "\\local\\launcher\\crashes");
    ImGui::SameLine();
    if (ImGui::Button("Refresh")) diag_loaded_ = false;
    ImGui::EndChild();
}

void App::page_about(float x, float y, float w, float h) {
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("about", ImVec2(w, h), ImGuiChildFlags_Borders);
    ImGui::PushFont(f_.serif_b, 26.0f);
    ImGui::Text("Credits & Legal");
    ImGui::PopFont();
    ImGui::TextWrapped(
        "TENCHU: SHADOW LEGACY is an unofficial, noncommercial fan project by Monkey Business Software. "
        "It is not affiliated with, endorsed or licensed by the owners of the Tenchu games. Tenchu and "
        "related names are trademarks of their respective owners.");
    ImGui::Dummy(ImVec2(0, 4));
    ImGui::TextWrapped(
        "No game data, disc images or BIOS files are included or downloaded. You supply your own dumps of "
        "games you own; native code is generated locally on this PC.");
    ImGui::Dummy(ImVec2(0, 8));
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("Built on");
    ImGui::PopFont();
    ImGui::BulletText("PSXRecomp — Matthew Stan and contributors (PolyForm Noncommercial 1.0.0)");
    ImGui::BulletText("Tenchu 1 & 2 recompilation projects — alexbeavs-ps1-ports (PolyForm Noncommercial 1.0.0)");
    ImGui::BulletText("recomp-ui (MIT) · retcomm-rbengine (MIT) · Dear ImGui by Omar Cornut (MIT) · SDL (zlib)");
    ImGui::Dummy(ImVec2(0, 8));
    ImGui::TextWrapped(
        "Launcher and project tools: MIT. Because PSXRecomp and the title projects are noncommercial-only, "
        "the collection as a whole may only be used for noncommercial purposes. Full notices: "
        "THIRD_PARTY_NOTICES.md and LICENSE in the install folder.");
    ImGui::EndChild();
}

// ---------------------------------------------------------------- task panel
void App::task_panel(float x, float y, float w, float h) {
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::BeginChild("task", ImVec2(w, h), ImGuiChildFlags_Borders);
    ImGui::PushFont(f_.serif_b, 20.0f);
    ImGui::Text("%s", task_.title().c_str());
    ImGui::PopFont();
    ImGui::SameLine();
    if (task_.running()) {
        ImGui::TextDisabled("  %s", task_.stage().c_str());
        ImGui::SameLine(w - 120);
        if (ImGui::Button("Cancel", ImVec2(100, 0))) task_.cancel();
        ImGui::ProgressBar(task_.percent() / 100.0f, ImVec2(-1, 6), "");
    } else {
        ImGui::SameLine(w - 120);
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
