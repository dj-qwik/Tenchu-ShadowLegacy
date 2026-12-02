// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: screen-space moonlight (Phase 6 R6, from the R5d spike).
// Per-pixel surface normals are rebuilt from the PGXP view depth (u_proj maps uv + depth to view
// space: x right, y up, z forward), taking the neighbour on the side without a depth jump. A
// directional light u_light (view space, towards the light) shades them on top of the game's
// baked vertex lighting: faces turned to the moon brighten and take its colour, faces turned away
// darken a little, and silhouettes get a faint rim. u_light is replaced every frame by
// patches/common/modern_camera.c with a fixed world direction turned into the camera's view, so
// the moon stays put as the camera moves. 3D pixels only (mask); HUD and sky untouched.
// Inputs: u_src, u_depth, u_mask. Uniforms: u_strength (0..1), u_light, u_debug (1 = normals).
uniform float u_strength;
uniform vec3 u_light;
uniform float u_debug;
vec3 vpos(vec2 uv) {
    float z = texture(u_depth, uv).r;
    return vec3((uv.x - u_proj.y) * u_proj.w * u_proj.x * z, (uv.y - u_proj.z) * u_proj.x * z, z);
}
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float z = texture(u_depth, v_uv).r;
    if (texture(u_mask, v_uv).r < 0.5 || z <= 0.0) { o = vec4(u_debug > 0.5 ? vec3(0.0) : c, 1.0); return; }
    vec3 p = vpos(v_uv);
    vec3 r = vpos(v_uv + vec2(u_rcp.x, 0.0)) - p, l = p - vpos(v_uv - vec2(u_rcp.x, 0.0));
    vec3 u = vpos(v_uv + vec2(0.0, u_rcp.y)) - p, d = p - vpos(v_uv - vec2(0.0, u_rcp.y));
    vec3 dx = abs(r.z) < abs(l.z) ? r : l;
    vec3 dy = abs(u.z) < abs(d.z) ? u : d;
    vec3 n = normalize(cross(dx, dy));
    if (n.z > 0.0) n = -n;                                   // face the camera
    if (u_debug > 0.5) { o = vec4(n * 0.5 + 0.5, 1.0); return; }
    vec3 L = normalize(u_light);
    float k = dot(n, L);                                     // -1 away .. 1 facing the moon
    vec3 moon = vec3(0.62, 0.72, 1.0);
    float lit = max(k, 0.0), away = max(-k, 0.0);
    vec3 shade = 1.0 + u_strength * (moon * lit * 0.85 - 0.30 * away - 0.08);
    float rim = pow(1.0 - clamp(-n.z, 0.0, 1.0), 4.0) * lit;
    o = vec4(c * shade + moon * rim * 0.06 * u_strength, 1.0);
}
