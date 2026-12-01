// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// R5d spike (prototype, not shipped): per-pixel surface normals rebuilt from the PGXP view
// depth (u_proj maps uv + depth to view space), then a directional "moonlight" (view space
// here; world-fixed would need the camera rotation as a live uniform). u_debug 1 = normals.
// Inputs: u_src, u_depth, u_mask. Uniforms: u_strength, u_debug.
uniform float u_strength;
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
    vec3 dx = abs(r.z) < abs(l.z) ? r : l;                 // the side without a depth jump
    vec3 dy = abs(u.z) < abs(d.z) ? u : d;
    vec3 n = normalize(cross(dx, dy));
    if (n.z > 0.0) n = -n;                                  // face the camera
    if (u_debug > 0.5) { o = vec4(n * 0.5 + 0.5, 1.0); return; }
    vec3 L = normalize(vec3(-0.4, 0.8, -0.45));             // from above-left, towards the camera
    float k = clamp(dot(n, L), 0.0, 1.0);
    float rim = pow(1.0 - clamp(-n.z, 0.0, 1.0), 3.0);
    vec3 moon = vec3(0.55, 0.65, 0.9);
    o = vec4(c * (1.0 - 0.35 * u_strength) + c * moon * k * 0.9 * u_strength + moon * rim * 0.04 * u_strength, 1.0);
}
