// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy visual theme: palette, fonts and procedurally drawn scenery.
// All art is generated in code; fonts are read from the user's Windows installation
// at runtime (nothing is redistributed).
#pragma once
#include "imgui.h"

namespace theme {

// Palette: ink black, antique gold, restrained crimson.
constexpr ImU32 kInk      = IM_COL32(10, 9, 12, 255);
constexpr ImU32 kInk2     = IM_COL32(20, 18, 22, 255);
constexpr ImU32 kPaper    = IM_COL32(226, 216, 196, 255);
constexpr ImU32 kPaperDim = IM_COL32(170, 160, 142, 255);
constexpr ImU32 kGold     = IM_COL32(176, 141, 87, 255);
constexpr ImU32 kGoldDim  = IM_COL32(120, 96, 60, 255);
constexpr ImU32 kCrimson  = IM_COL32(146, 28, 36, 255);
constexpr ImU32 kCrimsonHi= IM_COL32(178, 40, 48, 255);
constexpr ImU32 kOk       = IM_COL32(120, 160, 110, 255);
constexpr ImU32 kWarn     = IM_COL32(196, 150, 70, 255);

struct Fonts {
    ImFont* ui = nullptr;      // body text (Segoe UI)
    ImFont* serif = nullptr;   // headings (Constantia), CJK merged from Yu Gothic
    ImFont* serif_b = nullptr; // bold headings
    bool system_fonts = false;
};

Fonts load_fonts();
void apply_style();

// Full-window scenery. t = seconds since start (drives fog drift and ember flicker).
void draw_background(ImDrawList* dl, ImVec2 origin, ImVec2 size, float t);

// Vector icons (drawn in code, no icon font).
enum Icon { IconShuriken, IconGear, IconFolder, IconPulse, IconScroll, IconPower,
            IconGamepad, IconMonitor, IconAtom, IconSparkle };
void icon(ImDrawList* dl, Icon kind, ImVec2 c, float r, ImU32 col, ImU32 bg = IM_COL32(12, 10, 12, 255));

// Ornate double gold frame with corner flourishes (card frames).
void ornate_frame(ImDrawList* dl, ImVec2 a, ImVec2 b, float s);
// Red ink brush-stroke highlight behind the active navigation item.
void brush_stroke(ImDrawList* dl, ImVec2 a, ImVec2 b, float seed);

// Decorative helpers.
void gold_frame(ImDrawList* dl, ImVec2 a, ImVec2 b, float corner = 10.0f);
void hanko(ImDrawList* dl, ImFont* f, ImVec2 center, float size, const char* glyphs);
void text_spaced(ImDrawList* dl, ImFont* f, float size, ImVec2 pos, ImU32 col, const char* text, float spacing);
float text_spaced_width(ImFont* f, float size, const char* text, float spacing);

}  // namespace theme
