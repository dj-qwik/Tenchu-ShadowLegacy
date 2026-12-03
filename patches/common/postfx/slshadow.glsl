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
// Torch and lantern shadows: a character near a flame also has a tile seen from that
// flame (a perspective view, u_sltl); a pixel behind the character as seen from the flame darkens
// by the shadow strength times the flame's falloff (1 - distance / range), on surfaces that face
// the flame (normal from neighbouring depth texels: the depth can be coarser than the screen, so
// screen derivatives would be zero in some pixel columns). Pixels without depth (Tenchu 2's
// nearest floor) use the ground plane under the tile's character, as the moon shadows do.
// Inputs: u_src, u_depth, u_mask (debug view only).
uniform sampler2D u_slshadow;
uniform vec4 u_slsh_n;            // tiles, strength, bias (x radius), softness (texels)
uniform vec4 u_slsh[80];          // per tile: centre + radius, light x, y, z axes, ground plane
uniform vec4 u_sltl_n;            // torch tiles, shadow strength
uniform vec4 u_sltl[40];          // per torch tile: light + tan(half angle), x axis + atlas tile,
                                  // y axis + range (0 = unused), z axis + character radius, ground
uniform float u_debug;            // 1: red = no tiles, green = inside a tile's footprint, blue = shadowed,
                                  // red (with tiles) = torch-shadowed; 3: torch tiles only: red = inside
                                  // a torch tile's footprint (within range), blue = torch-shadowed
float s_tin = 0.0;                // debug: inside a torch footprint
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
// View position at uv (GTE view space, y down), and a surface normal from the neighbouring depth
// texels (the smaller step on each axis, so depth edges do not tilt it), facing the camera.
vec3 tview(vec2 uv) {
    return vec3((uv.x - u_proj.y) * u_proj.w * u_proj.x, -(uv.y - u_proj.z) * u_proj.x, 1.0) * texture(u_depth, uv).r;
}
vec3 tnormal(vec2 uv, vec3 p) {
    vec2 ts = 1.0 / vec2(textureSize(u_depth, 0));
    vec3 r = tview(uv + vec2(ts.x, 0.0)) - p, l = p - tview(uv - vec2(ts.x, 0.0));
    vec3 u = tview(uv + vec2(0.0, ts.y)) - p, d = p - tview(uv - vec2(0.0, ts.y));
    vec3 n = cross(abs(r.z) < abs(l.z) ? r : l, abs(u.z) < abs(d.z) ? u : d);
    if (dot(n, n) < 1e-12) return vec3(0.0);
    n = normalize(n);
    return dot(n, p) > 0.0 ? -n : n;
}
// 1 = lit by the flame of torch tile k at vp, down to 0 in the character's shadow (with falloff).
float torch_lit(int k, vec3 vp, vec3 n) {
    vec4 L = u_sltl[5 * k];
    float range = u_sltl[5 * k + 2].w;
    if (range <= 0.0) return 1.0;
    vec3 p = vp - L.xyz;
    float dist = length(p);
    float fall = clamp(1.0 - dist / range, 0.0, 1.0);
    if (fall <= 0.0) return 1.0;
    float dz = dot(p, u_sltl[5 * k + 3].xyz);
    if (dz <= 1.0) return 1.0;
    vec2 l = vec2(dot(p, u_sltl[5 * k + 1].xyz), dot(p, u_sltl[5 * k + 2].xyz)) / (dz * L.w);
    if (abs(l.x) >= 1.0 || abs(l.y) >= 1.0) return 1.0;
    s_tin = 1.0;
    float facing = dot(n, n) > 0.5 ? clamp(dot(n, -p / dist) * 4.0, 0.0, 1.0) : 1.0;   // turned away: no light to lose
    if (facing <= 0.0) return 1.0;
    float rad = u_sltl[5 * k + 3].w, bias = u_slsh_n.z * rad;
    int at = int(u_sltl[5 * k + 1].w + 0.5);
    vec2 t = vec2(float(at % 4), float(at / 4)) * 512.0 + (l * 0.5 + 0.5) * 512.0;
    float lit = 0.0;
    for (int j = -1; j <= 1; j++)
        for (int i = -1; i <= 1; i++) {
            float dd = dz - texelFetch(u_slshadow, ivec2(t + vec2(i, j) * u_slsh_n.w), 0).r;
            lit += (dd > bias && dd < range) ? 0.0 : 1.0;
        }
    return 1.0 - (1.0 - lit / 9.0) * fall * facing;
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
    float tlit = 1.0;
    int tn = int(u_sltl_n.x + 0.5);
    if (tn > 0) {
        vec3 vp = ray * z;
        vec3 nn = z > 0.0 ? tnormal(v_uv, vp) : vec3(0.0);
        for (int k = 0; k < 8; k++) {
            if (k >= tn) break;
            vec3 tp = vp, tnn = nn;
            if (z <= 0.0) {                                    // depthless floor (Tenchu 2): the
                vec4 g = u_sltl[5 * k + 4];                    // ground plane under that character
                float dd = dot(ray, g.xyz);
                if (dd <= 1e-4 || g.w <= 0.0) continue;
                tp = ray * (g.w / dd);
                tnn = -g.xyz;                                  // up
            }
            tlit = min(tlit, torch_lit(k, tp, tnn));
        }
    }
    if (u_debug > 2.5) { o = vec4(c * 0.5 + vec3(0.5 * s_tin, 0.0, 0.5 * (1.0 - tlit)), 1.0); return; }
    if (u_debug > 0.5) {
        float inside = 0.0;
        vec3 vp = ray * max(z, 0.0);
        for (int k = 0; k < 16; k++) {
            if (k >= n) break;
            vec3 p = vp - u_slsh[5 * k].xyz;
            vec2 l = vec2(dot(p, u_slsh[5 * k + 1].xyz), dot(p, u_slsh[5 * k + 2].xyz)) / u_slsh[5 * k].w;
            if (abs(l.x) < 1.0 && abs(l.y) < 1.0) inside = 1.0;
        }
        o = vec4(c * 0.5 + vec3(0.5 * (1.0 - tlit), 0.5 * inside, 0.5 * (1.0 - lit)), 1.0);
        return;
    }
    o = vec4(c * mix(1.0 - u_slsh_n.y, 1.0, lit) * mix(1.0 - u_sltl_n.y, 1.0, tlit), 1.0);
}
