// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "art.h"

#include <SDL_opengl.h>

#include <ctime>
#include <filesystem>
#include <fstream>
#include <sstream>

#include "json.h"

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#include "stb_image.h"

#ifndef GL_CLAMP_TO_EDGE
#define GL_CLAMP_TO_EDGE 0x812F
#endif

namespace fs = std::filesystem;

static Texture load_texture(const fs::path& p, std::string& err) {
    Texture t;
    int n = 0;
    std::ifstream f(p, std::ios::binary);
    if (!f) { err += "missing " + p.filename().string() + "; "; return t; }
    std::string bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    unsigned char* px = stbi_load_from_memory((const unsigned char*)bytes.data(), (int)bytes.size(), &t.w, &t.h, &n, 4);
    if (!px) { err += "unreadable " + p.filename().string() + "; "; return Texture(); }
    GLuint id = 0;
    glGenTextures(1, &id);
    glBindTexture(GL_TEXTURE_2D, id);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, t.w, t.h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
    stbi_image_free(px);
    t.id = id;
    return t;
}

Art load_art(const std::string& root) {
    Art art;
    fs::path dir = fs::u8path(root) / "launcher" / "art";
    if (const char* e = std::getenv("SHADOW_LEGACY_ART"); e && *e) dir = fs::u8path(e);
    art.dir = dir.string();
    std::ifstream mf(dir / "manifest.json");
    if (!mf) { art.error = "no art manifest (procedural fallback)"; return art; }
    std::stringstream ss;
    ss << mf.rdbuf();
    JVal m;
    if (!json_parse(ss.str(), m)) { art.error = "art manifest is not valid JSON"; return art; }
    auto file = [&](const JVal& v) { return dir / fs::u8path(v.s()); };
    for (size_t i = 0; i < m["backgrounds"].size(); ++i) {
        Texture t = load_texture(file(m["backgrounds"][i]), art.error);
        if (t) art.backgrounds.push_back(t);
    }
    const JVal& pages = m["pages"];
    for (auto& kv : pages.obj) {
        Texture t = load_texture(file(kv.second), art.error);
        if (t) art.pages[kv.first] = t;
    }
    for (auto& kv : m["focus_x"].obj) art.focus_x[kv.first] = (float)kv.second.num;
    if (m.has("logo")) art.logo = load_texture(file(m["logo"]), art.error);
    if (m.has("studio")) art.studio = load_texture(file(m["studio"]), art.error);
    if (m["cards"].has("tenchu1")) art.card_tenchu1 = load_texture(file(m["cards"]["tenchu1"]), art.error);
    if (m["cards"].has("tenchu2")) art.card_tenchu2 = load_texture(file(m["cards"]["tenchu2"]), art.error);
    // Background rotation: first entry is the default; "rotate": true picks one per launch.
    if (m["rotate"].truthy() && !art.backgrounds.empty())
        art.bg_index = (int)(std::time(nullptr) % (long long)art.backgrounds.size());
    if (const char* e = std::getenv("SHADOW_LEGACY_BG"); e && *e && !art.backgrounds.empty())
        art.bg_index = std::atoi(e) % (int)art.backgrounds.size();
    return art;
}

static const Texture kNone;
const Texture& Art::background() const { return backgrounds.empty() ? kNone : backgrounds[(size_t)bg_index]; }
const Texture& Art::background(const std::string& page) const {
    auto it = pages.find(page);
    return it != pages.end() ? it->second : background();
}
const Texture& Art::card(const std::string& id) const {
    return id == "tenchu1" ? card_tenchu1 : id == "tenchu2" ? card_tenchu2 : kNone;
}

void draw_cover(ImDrawList* dl, const Texture& t, ImVec2 a, ImVec2 b, ImU32 tint, float fx, float fy) {
    if (!t) return;
    float bw = b.x - a.x, bh = b.y - a.y;
    float ta = (float)t.w / t.h, ba = bw / bh;
    ImVec2 uv0(0, 0), uv1(1, 1);
    if (ta > ba) {  // texture wider: crop left/right
        float u = ba / ta;
        uv0.x = (1 - u) * fx;
        uv1.x = uv0.x + u;
    } else {        // texture taller: crop top/bottom
        float v = ta / ba;
        uv0.y = (1 - v) * fy;
        uv1.y = uv0.y + v;
    }
    dl->AddImage(t.tex(), a, b, uv0, uv1, tint);
}

void draw_contain(ImDrawList* dl, const Texture& t, ImVec2 a, ImVec2 b, ImU32 tint) {
    if (!t) return;
    float bw = b.x - a.x, bh = b.y - a.y;
    float sc = std::min(bw / t.w, bh / t.h);
    float w = t.w * sc, h = t.h * sc;
    ImVec2 p(a.x + (bw - w) * 0.5f, a.y + (bh - h) * 0.5f);
    dl->AddImage(t.tex(), p, ImVec2(p.x + w, p.y + h), ImVec2(0, 0), ImVec2(1, 1), tint);
}
