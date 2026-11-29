// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Launcher artwork: textures listed in launcher/art/manifest.json, loaded with stb_image.
// Every slot is optional; the UI falls back to procedural drawing when an image is missing.
#pragma once
#include <map>
#include <string>
#include <vector>

#include "imgui.h"

struct Texture {
    unsigned id = 0;
    int w = 0, h = 0;
    explicit operator bool() const { return id != 0; }
    ImTextureID tex() const { return (ImTextureID)(intptr_t)id; }
};

struct Art {
    std::vector<Texture> backgrounds;  // home background(s); rotated per launch when "rotate" is set
    std::map<std::string, Texture> pages;  // optional per-page backgrounds: settings, saves, ...
    std::map<std::string, float> focus_x;  // optional horizontal crop focus per page (0..1)
    Texture logo;                      // brush-calligraphy title (transparent PNG)
    Texture studio;                    // studio logo (transparent PNG)
    Texture card_tenchu1, card_tenchu2;
    std::string dir, error;
    int bg_index = 0;
    const Texture& background() const;
    const Texture& background(const std::string& page) const;  // page art, else home background
    const Texture& card(const std::string& game_id) const;
};

Art load_art(const std::string& root);

// Draw a texture filling [a,b] like CSS background-size:cover (centre crop, optional focus x/y 0..1).
void draw_cover(ImDrawList* dl, const Texture& t, ImVec2 a, ImVec2 b, ImU32 tint = IM_COL32_WHITE,
                float focus_x = 0.5f, float focus_y = 0.5f);
// Draw a texture fitted inside [a,b] preserving aspect (contain), centred.
void draw_contain(ImDrawList* dl, const Texture& t, ImVec2 a, ImVec2 b, ImU32 tint = IM_COL32_WHITE);
