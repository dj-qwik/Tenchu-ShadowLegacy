// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#pragma once
#include <string>

#include "art.h"
#include "json.h"
#include "runner.h"
#include "theme.h"

enum class Page { Games, Game, Settings, Saves, Diagnostics, About };
union SDL_Event;

class App {
public:
    App(const Env& env, theme::Fonts fonts, Art art);
    void frame(float t);                         // draw one UI frame
    void set_page(Page p, const std::string& game = "");
    // Settings sub-menu to open next (0 Video, 1 Remastered, 2 Audio, 3 Controls, 4 Profiles).
    void set_settings_tab(int tab) { settings_tab_req_ = tab; }
    void refresh();                              // reload status from shadow.py
    bool wants_low_power() const { return !task_.running(); }
    bool quit_requested() const { return quit_; }
    // Test hook: "play:<id>" | "build:<id>" | "repair:<id>". Returns false if unknown.
    bool run_action(const std::string& action);
    bool task_running() const { return task_.running(); }
    bool task_done() const { return task_done_; }
    std::string last_result() const { return last_result_; }
    // Button remapping: while a binding waits for a press, the next key or controller button is
    // taken here. Returns true when the event was consumed (do not pass it to ImGui).
    bool handle_event(const SDL_Event& ev);

private:
    // Layout: positions are authored on a 1672x941 reference canvas and scaled to the window.
    ImVec2 P(float x, float y) const { return ImVec2(o_.x + x * s_, o_.y + y * s_); }
    float S(float v) const { return v * s_; }

    void background(ImDrawList* dl, ImVec2 vo, ImVec2 vs, float t);
    void title_block(ImDrawList* dl, bool compact);
    void nav(ImDrawList* dl);
    void footer(ImDrawList* dl);
    void badges(ImDrawList* dl);
    void page_games();
    void page_game(ImVec2 a, ImVec2 b);
    void page_settings(ImVec2 a, ImVec2 b);
    void controls_section();
    void controls_apply(const std::string& args);
    void page_saves(ImVec2 a, ImVec2 b);
    void page_diagnostics(ImVec2 a, ImVec2 b);
    void page_about(ImVec2 a, ImVec2 b);
    void task_panel(ImVec2 a, ImVec2 b);
    void game_card(const JVal& g, ImVec2 a, ImVec2 b);
    bool primary_button(const char* label, ImVec2 size, bool enabled = true, bool play_glyph = false);
    bool outline_button(const char* label, ImVec2 size, bool enabled = true);
    void start_task(const std::string& title, const std::string& args);
    void action_import_disc(const std::string& game);
    void action_import_bios();
    void action_play(const std::string& game);
    void open_path(const std::string& path);
    const JVal& game(const std::string& id) const;
    bool has_saves(const JVal& g) const;

    Env env_;
    theme::Fonts f_;
    Art art_;
    JVal status_, diag_;
    Task task_;
    Page page_ = Page::Games;
    std::string game_id_;
    std::string message_;
    bool message_error_ = false;
    char new_profile_[32] = {};
    int settings_tab_req_ = -1;
    bool diag_loaded_ = false;
    bool task_done_ = false;
    bool play_task_ = false;   // the running/last task is a game launch (log hidden unless it fails)
    bool quit_ = false;
    std::string last_result_;
    JVal controls_;
    bool controls_loaded_ = false;
    bool scroll_controls_ = false;    // test hook: scroll the Settings panel to Controls
    std::string cap_dev_, cap_btn_;   // binding waiting for a press ("pad"/"keys", PSX button)
    int nav_block_ = 0;               // frames to keep controller navigation off after a capture
    ImVec2 o_{0, 0};
    float s_ = 1.0f;
};
