// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: edge-adaptive spatial upscaling, our own implementation of the
// published FSR 1 "EASU" algorithm (AMD FidelityFX Super Resolution 1; no AMD source code).
// 12 source taps around the output position; local gradients pick an edge direction and
// strength; the taps are weighted by a Lanczos-2-like kernel stretched along that edge, and the
// result is clamped to the 2x2 neighbourhood so it cannot ring.
//
// The framework runs post passes on the window-sized image, after the game's lower-resolution
// picture was already scaled up to it. u_grid is that picture's real size in pixels (set live
// per present by patches/common/fsr_grid.c). The scale-up maps the window edges to the centres
// of the first and last source pixels, so source pixel i sits at uv i / (grid - 1); sampling the
// window copy there recovers it (exactly with a nearest scale-up, nearly with a bilinear one).
// u_grid.y <= 0 (movies, unknown) or a grid not smaller than the window: plain copy.
// Input: u_src (window copy). Uniform: u_grid (source width, height).
uniform vec2 u_grid;

vec3 tap(vec2 ip, vec2 last) {                        // source pixel ip (integer coords)
    return texture(u_src, clamp(ip, vec2(0.0), last) / last).rgb;
}
float luma(vec3 c) { return c.g + 0.5 * (c.r + c.b); }

// One of the four bilinear corners: gradient direction and edge strength around centre c with
// left/right (l, r) and up/down (u, d) neighbours, weighted w.
void corner(inout vec2 dir, inout float len, float w, float l, float c, float r, float u, float d) {
    float dx = r - l, dy = d - u;
    float lx = clamp(abs(dx) / max(max(abs(r - c), abs(c - l)), 1e-5), 0.0, 1.0);
    float ly = clamp(abs(dy) / max(max(abs(d - c), abs(c - u)), 1e-5), 0.0, 1.0);
    dir += vec2(dx, dy) * w;
    len += (lx * lx + ly * ly) * w;
}

void accum(inout vec3 ac, inout float aw, vec2 off, vec2 dir, vec2 len2, float lob, float clp, vec3 c) {
    vec2 v = vec2(off.x * dir.x + off.y * dir.y, -off.x * dir.y + off.y * dir.x) * len2;
    float d2 = min(dot(v, v), clp);
    float wb = 0.4 * d2 - 1.0;                         // (2/5 x^2 - 1)^2 ...
    float wa = lob * d2 - 1.0;
    wb *= wb; wa *= wa;
    wb = 1.5625 * wb - 0.5625;                         // ... (25/16 x - 9/16), windowed by wa
    float w = wb * wa;
    ac += c * w; aw += w;
}

void main() {
    vec2 g = u_grid;
    if (g.y <= 0.0 || g.x <= 0.0 || g.y >= u_size.y * 0.95) { o = vec4(texture(u_src, v_uv).rgb, 1.0); return; }
    if (g.x <= 1.0 || g.y <= 1.0) { o = vec4(texture(u_src, v_uv).rgb, 1.0); return; }
    vec2 last = g - 1.0;
    vec2 pp = v_uv * last;                             // source pixel space, integers = centres
    vec2 fp = floor(pp);
    vec2 f = pp - fp;
    //    b c
    //  e f g h
    //  i j k l
    //    n o
    vec3 b = tap(fp + vec2( 0.0, -1.0), last), c = tap(fp + vec2( 1.0, -1.0), last);
    vec3 e = tap(fp + vec2(-1.0,  0.0), last), F = tap(fp,                     last);
    vec3 G = tap(fp + vec2( 1.0,  0.0), last), h = tap(fp + vec2( 2.0,  0.0), last);
    vec3 i = tap(fp + vec2(-1.0,  1.0), last), J = tap(fp + vec2( 0.0,  1.0), last);
    vec3 K = tap(fp + vec2( 1.0,  1.0), last), l = tap(fp + vec2( 2.0,  1.0), last);
    vec3 n = tap(fp + vec2( 0.0,  2.0), last), O = tap(fp + vec2( 1.0,  2.0), last);
    float bL = luma(b), cL = luma(c), eL = luma(e), fL = luma(F), gL = luma(G), hL = luma(h);
    float iL = luma(i), jL = luma(J), kL = luma(K), lL = luma(l), nL = luma(n), oL = luma(O);

    vec2 dir = vec2(0.0); float len = 0.0;
    corner(dir, len, (1.0 - f.x) * (1.0 - f.y), eL, fL, gL, bL, jL);
    corner(dir, len, f.x * (1.0 - f.y),         fL, gL, hL, cL, kL);
    corner(dir, len, (1.0 - f.x) * f.y,         iL, jL, kL, fL, nL);
    corner(dir, len, f.x * f.y,                 jL, kL, lL, gL, oL);

    float d2 = dot(dir, dir);
    if (d2 < 1.0 / 32768.0) dir = vec2(1.0, 0.0); else dir *= inversesqrt(d2);
    len *= 0.5; len *= len;                            // 0 flat .. 1 strong edge
    float stretch = dot(dir, dir) / max(abs(dir.x), abs(dir.y));
    vec2 len2 = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
    float lob = 0.5 + (0.25 - 0.04 - 0.5) * len;      // kernel shape: wide when flat, sharp on edges
    float clp = 1.0 / lob;

    vec3 ac = vec3(0.0); float aw = 0.0;
    accum(ac, aw, vec2( 0.0, -1.0) - f, dir, len2, lob, clp, b);
    accum(ac, aw, vec2( 1.0, -1.0) - f, dir, len2, lob, clp, c);
    accum(ac, aw, vec2(-1.0,  1.0) - f, dir, len2, lob, clp, i);
    accum(ac, aw, vec2( 0.0,  1.0) - f, dir, len2, lob, clp, J);
    accum(ac, aw, vec2( 0.0,  0.0) - f, dir, len2, lob, clp, F);
    accum(ac, aw, vec2(-1.0,  0.0) - f, dir, len2, lob, clp, e);
    accum(ac, aw, vec2( 1.0,  1.0) - f, dir, len2, lob, clp, K);
    accum(ac, aw, vec2( 2.0,  1.0) - f, dir, len2, lob, clp, l);
    accum(ac, aw, vec2( 2.0,  0.0) - f, dir, len2, lob, clp, h);
    accum(ac, aw, vec2( 1.0,  0.0) - f, dir, len2, lob, clp, G);
    accum(ac, aw, vec2( 1.0,  2.0) - f, dir, len2, lob, clp, O);
    accum(ac, aw, vec2( 0.0,  2.0) - f, dir, len2, lob, clp, n);

    vec3 mn = min(min(F, G), min(J, K)), mx = max(max(F, G), max(J, K));
    vec3 col = aw > 1e-6 ? ac / aw : F;
    o = vec4(clamp(col, mn, mx), 1.0);
}
