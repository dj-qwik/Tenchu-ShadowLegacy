// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#pragma once
#include <string>

#include "json.h"
#include "runner.h"
#include "theme.h"

enum class Page { Games, Game, Settings, Saves, Diagnostics, About };

class App {
public:
    explicit App(const Env& env, theme::Fonts fonts);
    void frame(float t);                         // draw one UI frame
    void set_page(Page p, const std::string& game = "");
    void refresh();                              // reload status from shadow.py
    bool wants_low_power() const { return !task_.running(); }
    // Test hook: "play:<id>" | "build:<id>" | "repair:<id>". Returns false if unknown.
    bool run_action(const std::string& action);
    bool task_running() const { return task_.running(); }
    bool task_done() const { return task_done_; }
    std::string last_result() const { return last_result_; }

private:
    void nav(float x, float y, float h);
    void header(float x, float y, float w);
    void page_games(float x, float y, float w, float h);
    void page_game(float x, float y, float w, float h);
    void page_settings(float x, float y, float w, float h);
    void page_saves(float x, float y, float w, float h);
    void page_diagnostics(float x, float y, float w, float h);
    void page_about(float x, float y, float w, float h);
    void task_panel(float x, float y, float w, float h);
    void game_card(const JVal& g, float x, float y, float w, float h);
    bool primary_button(const char* label, ImVec2 size, bool enabled = true);
    void start_task(const std::string& title, const std::string& args);
    void action_import_disc(const std::string& game);
    void action_import_bios();
    void action_play(const std::string& game);
    void open_path(const std::string& path);
    const JVal& game(const std::string& id) const;
    bool has_saves(const JVal& g) const;

    Env env_;
    theme::Fonts f_;
    JVal status_, diag_;
    Task task_;
    Page page_ = Page::Games;
    std::string game_id_;
    std::string message_;
    bool message_error_ = false;
    char new_profile_[32] = {};
    bool diag_loaded_ = false;
    bool task_done_ = false;
    std::string last_result_;
};
