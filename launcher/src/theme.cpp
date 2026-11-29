// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "theme.h"

#include "imgui_internal.h"  // ImTextCharFromUtf8

#include <cmath>
#include <cstring>
#include <filesystem>
#include <vector>

namespace theme {

static ImFont* add_font(const char* path, float size, ImFont* merge_into = nullptr) {
    if (!std::filesystem::exists(path)) return nullptr;
    ImFontConfig cfg;
    cfg.OversampleH = 2;
    if (merge_into) {
        cfg.MergeMode = true;
        cfg.DstFont = merge_into;
    }
    return ImGui::GetIO().Fonts->AddFontFromFileTTF(path, size, &cfg);
}

Fonts load_fonts() {
    Fonts f;
    const char* fonts = "C:\\Windows\\Fonts\\";
    auto P = [&](const char* name) { static std::string s; s = std::string(fonts) + name; return s.c_str(); };
    f.ui = add_font(P("segoeui.ttf"), 18.0f);
    if (f.ui) add_font(P("YuGothM.ttc"), 18.0f, f.ui);
    f.serif = add_font(P("constan.ttf"), 20.0f);
    if (f.serif) add_font(P("YuGothB.ttc"), 20.0f, f.serif);
    f.serif_b = add_font(P("constanb.ttf"), 20.0f);
    if (f.serif_b) add_font(P("YuGothB.ttc"), 20.0f, f.serif_b);
    f.system_fonts = f.ui && f.serif && f.serif_b;
    ImFont* def = nullptr;
    if (!f.ui || !f.serif || !f.serif_b) def = ImGui::GetIO().Fonts->AddFontDefault();
    if (!f.ui) f.ui = def;
    if (!f.serif) f.serif = f.ui;
    if (!f.serif_b) f.serif_b = f.serif;
    ImGui::GetIO().FontDefault = f.ui;
    return f;
}

void apply_style() {
    ImGuiStyle& s = ImGui::GetStyle();
    s.WindowRounding = 0;
    s.FrameRounding = 3;
    s.GrabRounding = 3;
    s.ChildRounding = 6;
    s.PopupRounding = 4;
    s.WindowBorderSize = 0;
    s.FrameBorderSize = 1;
    s.FramePadding = ImVec2(12, 7);
    s.ItemSpacing = ImVec2(10, 9);
    s.ScrollbarSize = 10;
    ImVec4* c = s.Colors;
    auto V = [](ImU32 u, float a = -1) {
        ImVec4 v = ImGui::ColorConvertU32ToFloat4(u);
        if (a >= 0) v.w = a;
        return v;
    };
    c[ImGuiCol_Text] = V(kPaper);
    c[ImGuiCol_TextDisabled] = V(kPaperDim, 0.55f);
    c[ImGuiCol_WindowBg] = V(kInk, 0.0f);
    c[ImGuiCol_ChildBg] = V(kInk2, 0.72f);
    c[ImGuiCol_PopupBg] = V(kInk2, 0.97f);
    c[ImGuiCol_Border] = V(kGoldDim, 0.55f);
    c[ImGuiCol_FrameBg] = V(kInk, 0.85f);
    c[ImGuiCol_FrameBgHovered] = V(kGoldDim, 0.25f);
    c[ImGuiCol_FrameBgActive] = V(kGoldDim, 0.40f);
    c[ImGuiCol_Button] = V(kInk, 0.75f);
    c[ImGuiCol_ButtonHovered] = V(kGoldDim, 0.45f);
    c[ImGuiCol_ButtonActive] = V(kGold, 0.55f);
    c[ImGuiCol_Header] = V(kCrimson, 0.45f);
    c[ImGuiCol_HeaderHovered] = V(kCrimson, 0.60f);
    c[ImGuiCol_HeaderActive] = V(kCrimsonHi, 0.75f);
    c[ImGuiCol_CheckMark] = V(kGold);
    c[ImGuiCol_SliderGrab] = V(kGold);
    c[ImGuiCol_SliderGrabActive] = V(kCrimsonHi);
    c[ImGuiCol_PlotHistogram] = V(kCrimson);
    c[ImGuiCol_Separator] = V(kGoldDim, 0.6f);
    c[ImGuiCol_ScrollbarBg] = V(kInk, 0.3f);
    c[ImGuiCol_ScrollbarGrab] = V(kGoldDim, 0.6f);
    c[ImGuiCol_TextSelectedBg] = V(kCrimson, 0.5f);
}

// --- scenery ---------------------------------------------------------------
static float hash1(float n) { return std::fmod(std::sin(n) * 43758.5453f, 1.0f); }

static void soft_disc(ImDrawList* dl, ImVec2 c, float r, ImU32 rgb, float alpha, int rings) {
    for (int i = rings; i >= 1; --i) {
        float k = (float)i / rings;
        ImU32 col = (rgb & 0x00FFFFFF) | ((ImU32)(alpha * (1.0f - k) * 255.0f / rings * 2.2f) << 24);
        dl->AddCircleFilled(c, r * k, col, 48);
    }
}

static void mountains(ImDrawList* dl, ImVec2 o, ImVec2 s, float base, float amp, float seed, ImU32 col) {
    std::vector<ImVec2> pts;
    const int n = 48;
    pts.push_back(ImVec2(o.x, o.y + s.y));
    for (int i = 0; i <= n; ++i) {
        float x = (float)i / n;
        float h = 0.55f * std::sin(x * 6.0f + seed) + 0.30f * std::sin(x * 13.0f + seed * 2.1f) +
                  0.15f * std::sin(x * 29.0f + seed * 0.7f);
        pts.push_back(ImVec2(o.x + x * s.x, o.y + s.y * base - h * amp * s.y));
    }
    pts.push_back(ImVec2(o.x + s.x, o.y + s.y));
    dl->AddConcavePolyFilled(pts.data(), (int)pts.size(), col);
}

// Tiered castle keep silhouette (stone base + three roofs with upturned eaves).
static void castle(ImDrawList* dl, ImVec2 foot, float h, ImU32 col) {
    float w = h * 0.95f;
    // stone base (trapezoid)
    ImVec2 base[4] = {{foot.x - w * 0.55f, foot.y}, {foot.x + w * 0.55f, foot.y},
                      {foot.x + w * 0.42f, foot.y - h * 0.22f}, {foot.x - w * 0.42f, foot.y - h * 0.22f}};
    dl->AddConvexPolyFilled(base, 4, col);
    float y = foot.y - h * 0.22f;
    float tw = w * 0.80f;
    for (int tier = 0; tier < 3; ++tier) {
        float wall_h = h * (0.12f - tier * 0.015f);
        dl->AddRectFilled(ImVec2(foot.x - tw * 0.40f, y - wall_h), ImVec2(foot.x + tw * 0.40f, y), col);
        y -= wall_h;
        float roof_h = h * 0.07f;
        float rw = tw * 0.62f;
        ImVec2 roof[4] = {{foot.x - rw, y}, {foot.x + rw, y}, {foot.x + rw * 0.55f, y - roof_h},
                          {foot.x - rw * 0.55f, y - roof_h}};
        dl->AddConvexPolyFilled(roof, 4, col);
        // upturned eave tips
        dl->AddTriangleFilled(ImVec2(foot.x - rw, y), ImVec2(foot.x - rw - h * 0.035f, y - h * 0.035f),
                              ImVec2(foot.x - rw * 0.85f, y - h * 0.012f), col);
        dl->AddTriangleFilled(ImVec2(foot.x + rw, y), ImVec2(foot.x + rw + h * 0.035f, y - h * 0.035f),
                              ImVec2(foot.x + rw * 0.85f, y - h * 0.012f), col);
        y -= roof_h;
        tw *= 0.72f;
    }
    // ridge ornaments (shachihoko suggestion)
    dl->AddRectFilled(ImVec2(foot.x - tw * 0.55f, y - h * 0.02f), ImVec2(foot.x + tw * 0.55f, y), col);
    dl->AddTriangleFilled(ImVec2(foot.x - tw * 0.55f, y), ImVec2(foot.x - tw * 0.62f, y - h * 0.05f),
                          ImVec2(foot.x - tw * 0.45f, y - h * 0.02f), col);
    dl->AddTriangleFilled(ImVec2(foot.x + tw * 0.55f, y), ImVec2(foot.x + tw * 0.62f, y - h * 0.05f),
                          ImVec2(foot.x + tw * 0.45f, y - h * 0.02f), col);
}

static void torii(ImDrawList* dl, ImVec2 foot, float h, ImU32 col) {
    float w = h * 0.95f, pw = h * 0.055f;
    dl->AddQuadFilled(ImVec2(foot.x - w * 0.36f - pw, foot.y), ImVec2(foot.x - w * 0.36f + pw * 0.4f, foot.y),
                      ImVec2(foot.x - w * 0.33f + pw * 0.4f, foot.y - h), ImVec2(foot.x - w * 0.33f - pw, foot.y - h), col);
    dl->AddQuadFilled(ImVec2(foot.x + w * 0.36f - pw * 0.4f, foot.y), ImVec2(foot.x + w * 0.36f + pw, foot.y),
                      ImVec2(foot.x + w * 0.33f + pw, foot.y - h), ImVec2(foot.x + w * 0.33f - pw * 0.4f, foot.y - h), col);
    // nuki (lower beam)
    dl->AddRectFilled(ImVec2(foot.x - w * 0.46f, foot.y - h * 0.74f), ImVec2(foot.x + w * 0.46f, foot.y - h * 0.68f), col);
    // kasagi (curved top beam)
    std::vector<ImVec2> top;
    for (int i = 0; i <= 20; ++i) {
        float x = -0.62f + 1.24f * i / 20.0f;
        top.push_back(ImVec2(foot.x + x * w, foot.y - h * (0.97f + 0.09f * x * x)));
    }
    for (int i = 20; i >= 0; --i) {
        float x = -0.62f + 1.24f * i / 20.0f;
        top.push_back(ImVec2(foot.x + x * w, foot.y - h * (0.88f + 0.06f * x * x)));
    }
    dl->AddConcavePolyFilled(top.data(), (int)top.size(), col);
    dl->AddRectFilled(ImVec2(foot.x - w * 0.04f, foot.y - h * 0.90f), ImVec2(foot.x + w * 0.04f, foot.y - h * 0.72f), col);
}

void draw_background(ImDrawList* dl, ImVec2 o, ImVec2 s, float t) {
    // sky: ink gradient with a faint warm horizon
    dl->AddRectFilledMultiColor(o, ImVec2(o.x + s.x, o.y + s.y * 0.62f), IM_COL32(8, 8, 12, 255),
                                IM_COL32(8, 8, 12, 255), IM_COL32(34, 22, 24, 255), IM_COL32(26, 20, 24, 255));
    dl->AddRectFilledMultiColor(ImVec2(o.x, o.y + s.y * 0.62f), ImVec2(o.x + s.x, o.y + s.y), IM_COL32(34, 22, 24, 255),
                                IM_COL32(26, 20, 24, 255), IM_COL32(6, 6, 8, 255), IM_COL32(6, 6, 8, 255));
    // a large moon rising behind the ranges, with a restrained crimson halo
    ImVec2 moon(o.x + s.x * 0.58f, o.y + s.y * 0.80f);
    float mr = s.y * 0.17f;
    soft_disc(dl, moon, mr * 3.0f, IM_COL32(150, 36, 42, 0), 0.16f, 20);
    soft_disc(dl, moon, mr * 1.6f, IM_COL32(230, 205, 175, 0), 0.10f, 14);
    dl->AddCircleFilled(moon, mr, IM_COL32(184, 164, 136, 205), 96);
    dl->AddCircleFilled(ImVec2(moon.x - mr * 0.22f, moon.y - mr * 0.12f), mr * 0.80f, IM_COL32(214, 196, 168, 45), 96);
    // thin ink mist streaks drifting across the moon
    for (int i = 0; i < 6; ++i) {
        float x = std::fmod(0.19f * i + t * 0.0025f * (1 + i % 3), 1.5f) - 0.25f;
        float y = 0.68f + 0.025f * i;
        float len = s.x * (0.16f + 0.05f * (i % 3)), th = s.y * (0.006f + 0.003f * (i % 2));
        ImVec2 a(o.x + s.x * x, o.y + s.y * y);
        for (int k = 3; k >= 0; --k) {  // widest/faintest first: a soft feathered streak
            float g = (float)k * th * 0.9f;
            dl->AddRectFilled(ImVec2(a.x - g * 5, a.y - g), ImVec2(a.x + len + g * 5, a.y + th + g),
                              IM_COL32(14, 11, 16, 10 + (3 - k) * 7), th + g);
        }
    }
    // layered mountains in front of the moon
    mountains(dl, o, s, 0.82f, 0.08f, 1.3f, IM_COL32(28, 22, 28, 255));
    mountains(dl, o, s, 0.88f, 0.05f, 4.1f, IM_COL32(17, 14, 19, 255));
    // architecture silhouettes framing the composition
    castle(dl, ImVec2(o.x + s.x * 0.085f, o.y + s.y * 0.95f), s.y * 0.40f, IM_COL32(8, 7, 10, 255));
    torii(dl, ImVec2(o.x + s.x * 0.93f, o.y + s.y * 0.97f), s.y * 0.24f, IM_COL32(8, 7, 10, 255));
    dl->AddRectFilledMultiColor(ImVec2(o.x, o.y + s.y * 0.93f), ImVec2(o.x + s.x, o.y + s.y), IM_COL32(9, 8, 11, 255),
                                IM_COL32(9, 8, 11, 255), IM_COL32(4, 4, 6, 255), IM_COL32(4, 4, 6, 255));
    // drifting fog bands
    for (int i = 0; i < 14; ++i) {
        float sp = 0.006f + 0.004f * (i % 4);
        float x = std::fmod(hash1(i * 7.3f) + 1.0f + t * sp, 1.3f) - 0.15f;
        float y = 0.78f + 0.16f * std::fabs(hash1(i * 3.1f));
        ImVec2 c(o.x + s.x * x, o.y + s.y * y);
        float r = s.y * (0.10f + 0.06f * std::fabs(hash1(i * 1.7f)));
        soft_disc(dl, c, r, IM_COL32(150, 140, 150, 0), 0.05f, 8);
    }
    // vignette
    float v = s.y * 0.35f;
    dl->AddRectFilledMultiColor(o, ImVec2(o.x + v, o.y + s.y), IM_COL32(0, 0, 0, 170), IM_COL32(0, 0, 0, 0),
                                IM_COL32(0, 0, 0, 0), IM_COL32(0, 0, 0, 170));
    dl->AddRectFilledMultiColor(ImVec2(o.x + s.x - v, o.y), ImVec2(o.x + s.x, o.y + s.y), IM_COL32(0, 0, 0, 0),
                                IM_COL32(0, 0, 0, 170), IM_COL32(0, 0, 0, 170), IM_COL32(0, 0, 0, 0));
}

void gold_frame(ImDrawList* dl, ImVec2 a, ImVec2 b, float corner) {
    dl->AddRect(a, b, kGoldDim, 2.0f, 0, 1.0f);
    dl->AddRect(ImVec2(a.x + 4, a.y + 4), ImVec2(b.x - 4, b.y - 4), IM_COL32(176, 141, 87, 70), 2.0f, 0, 1.0f);
    // corner brackets
    float k = corner;
    ImVec2 c[4] = {a, ImVec2(b.x, a.y), b, ImVec2(a.x, b.y)};
    float sx[4] = {1, -1, -1, 1}, sy[4] = {1, 1, -1, -1};
    for (int i = 0; i < 4; ++i) {
        dl->AddLine(c[i], ImVec2(c[i].x + sx[i] * k * 2, c[i].y), kGold, 2.0f);
        dl->AddLine(c[i], ImVec2(c[i].x, c[i].y + sy[i] * k * 2), kGold, 2.0f);
    }
}

void hanko(ImDrawList* dl, ImFont* f, ImVec2 c, float size, const char* glyphs) {
    ImVec2 a(c.x - size * 0.5f, c.y - size * 0.5f), b(c.x + size * 0.5f, c.y + size * 0.5f);
    dl->AddRectFilled(a, b, IM_COL32(146, 28, 36, 215), size * 0.12f);
    dl->AddRect(ImVec2(a.x + 3, a.y + 3), ImVec2(b.x - 3, b.y - 3), IM_COL32(236, 210, 190, 120), size * 0.10f, 0, 1.2f);
    float fs = size * 0.52f;
    ImVec2 ts = f->CalcTextSizeA(fs, 1e9f, 0, glyphs);
    dl->AddText(f, fs, ImVec2(c.x - ts.x * 0.5f, c.y - ts.y * 0.5f), IM_COL32(244, 230, 214, 235), glyphs);
}

float text_spaced_width(ImFont* f, float size, const char* text, float spacing) {
    float w = 0;
    int n = 0;
    for (const char* p = text; *p; ++n) {
        unsigned int cp = 0;
        int len = ImTextCharFromUtf8(&cp, p, nullptr);
        char tmp[8] = {};
        std::memcpy(tmp, p, (size_t)len);
        w += f->CalcTextSizeA(size, 1e9f, 0, tmp).x;
        p += len;
    }
    return w + spacing * (n > 0 ? n - 1 : 0);
}

void text_spaced(ImDrawList* dl, ImFont* f, float size, ImVec2 pos, ImU32 col, const char* text, float spacing) {
    for (const char* p = text; *p;) {
        unsigned int cp = 0;
        int len = ImTextCharFromUtf8(&cp, p, nullptr);
        char tmp[8] = {};
        std::memcpy(tmp, p, (size_t)len);
        dl->AddText(f, size, pos, col, tmp);
        pos.x += f->CalcTextSizeA(size, 1e9f, 0, tmp).x + spacing;
        p += len;
    }
}

}  // namespace theme
