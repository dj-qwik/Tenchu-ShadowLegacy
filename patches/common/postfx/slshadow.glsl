// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: the lit characters' moon shadows on the game's world (Phase 6 R6d,
// docs/phase6/R6D_HOST_SCENE.md). The host scene layer renders every lit character into a tile
// of a light-space depth atlas (an orthographic view from the moon fitted to its bounding
// sphere); the patched post executor binds that atlas as u_slshadow with the tiles' frames
// (u_slsh, view space with y down) and their count (u_slsh_n.x, 0 when stale). Each 3D pixel's
// view position is rebuilt from the PGXP depth (as light.glsl does) and darkened where a
// character stands between it and the moon. Receivers: every pixel with a depth, not only the
// mask's PGXP-proven 3D pixels: Tenchu 2 draws the floor nearest the camera without PGXP proof
// (so unmarked) but with depth, and the lit characters clear their own marks (they receive their
// shadows here too). The sky and 2D screens have no depth; the HUD over a shadow can darken
// (rare: shadows fall near the characters, the HUD sits in the corners).
// Inputs: u_src, u_depth, u_mask (debug view only).
uniform sampler2D u_slshadow;
uniform vec4 u_slsh_n;            // tiles, strength, bias (x radius), softness (texels)
uniform vec4 u_slsh[80];          // per tile: centre + radius, light x, y, z axes, ground plane
uniform float u_debug;            // 1: red = no tiles, green = inside a tile's footprint, blue = shadowed
vec3 vpos(vec2 uv) {
    float z = texture(u_depth, uv).r;
    return vec3((uv.x - u_proj.y) * u_proj.w * u_proj.x * z, (uv.y - u_proj.z) * u_proj.x * z, z);
}
float tile_lit(int k, vec3 vp) {
    vec4 c = u_slsh[5 * k];
    vec3 p = vp - c.xyz;
    vec2 l = vec2(dot(p, u_slsh[5 * k + 1].xyz), dot(p, u_slsh[5 * k + 2].xyz)) / c.w;
    if (abs(l.x) >= 1.0 || abs(l.y) >= 1.0) return 1.0;
    float d = dot(p, u_slsh[5 * k + 3].xyz), bias = u_slsh_n.z * c.w;
    int at = int(u_slsh[5 * k + 1].w + 0.5);                 // atlas tile (in-between frames: 8..15)
    vec2 t = vec2(float(at % 4), float(at / 4)) * 512.0 + (l * 0.5 + 0.5) * 512.0;
    float lit = 0.0;
    for (int j = -1; j <= 1; j++)
        for (int i = -1; i <= 1; i++) {
            float dd = d - texelFetch(u_slshadow, ivec2(t + vec2(i, j) * u_slsh_n.w), 0).r;
            lit += (dd > bias && dd < 8.0 * c.w) ? 0.0 : 1.0;   // behind the character, not too far
        }
    return lit / 9.0;
}
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float z = texture(u_depth, v_uv).r;
    int n = int(u_slsh_n.x + 0.5);
    if (u_debug > 0.5 && n <= 0) { o = vec4(c * 0.5 + vec3(0.5, 0.0, 0.0), 1.0); return; }
    if (n <= 0) { o = vec4(c, 1.0); return; }
    // The view ray through this pixel (z = 1), in the GTE's view space (y down).
    vec3 ray = vec3((v_uv.x - u_proj.y) * u_proj.w * u_proj.x, -(v_uv.y - u_proj.z) * u_proj.x, 1.0);
    float lit = 1.0;
    for (int k = 0; k < 16; k++) {
        if (k >= n) break;
        vec3 vp;
        if (z > 0.0) vp = ray * z;                            // the game's depth
        else {
            // No depth (Tenchu 2 draws the floor nearest the camera without PGXP): the ground
            // plane under this character (dot(p, down) = feet), where the ray meets it.
            vec4 g = u_slsh[5 * k + 4];
            float dd = dot(ray, g.xyz);
            if (dd <= 1e-4 || g.w <= 0.0) continue;
            vp = ray * (g.w / dd);
        }
        lit = min(lit, tile_lit(k, vp));
    }
    if (u_debug > 0.5) {
        float inside = 0.0;
        vec3 vp = ray * max(z, 0.0);
        for (int k = 0; k < 16; k++) {
            if (k >= n) break;
            vec3 p = vp - u_slsh[5 * k].xyz;
            vec2 l = vec2(dot(p, u_slsh[5 * k + 1].xyz), dot(p, u_slsh[5 * k + 2].xyz)) / u_slsh[5 * k].w;
            if (abs(l.x) < 1.0 && abs(l.y) < 1.0) inside = 1.0;
        }
        o = vec4(c * 0.5 + vec3(0.0, 0.5 * inside, 0.5 * (1.0 - lit)), 1.0);
        return;
    }
    o = vec4(c * mix(1.0 - u_slsh_n.y, 1.0, lit), 1.0);
}
