// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: contrast-adaptive sharpening, written from the published idea of
// AMD's CAS (cross-shaped neighbourhood, sharpening weight from local contrast so edges do not
// ring). Own implementation; no AMD code. Whole image (see tonemap.glsl on the mask).
// Input: u_src. Uniform: u_sharp (0..1).
uniform float u_sharp;
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    vec3 n = texture(u_src, v_uv + vec2(0.0,  u_rcp.y)).rgb;
    vec3 s = texture(u_src, v_uv + vec2(0.0, -u_rcp.y)).rgb;
    vec3 e = texture(u_src, v_uv + vec2( u_rcp.x, 0.0)).rgb;
    vec3 w = texture(u_src, v_uv + vec2(-u_rcp.x, 0.0)).rgb;
    vec3 mn = min(min(min(n, s), min(e, w)), c);
    vec3 mx = max(max(max(n, s), max(e, w)), c);
    vec3 amp = sqrt(clamp(min(mn, 1.0 - mx) / max(mx, vec3(1e-4)), 0.0, 1.0));
    vec3 wt = -amp * mix(0.125, 0.2, u_sharp);
    o = vec4(clamp((c + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 1.0), 1.0);
}
