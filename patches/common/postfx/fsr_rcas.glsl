// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: the sharpening half of FSR 1, our own implementation of the
// published "RCAS" algorithm (robust contrast-adaptive sharpening; AMD FidelityFX Super
// Resolution 1; no AMD source code). A 5-tap cross whose negative lobe is the largest that
// keeps the result inside the neighbourhood's range, so it cannot clip or ring.
// Runs at window size after fsr_easu. Input: u_src. Uniform: u_stops (0 = strongest; each
// +1 halves the sharpening, AMD's convention).
uniform float u_stops;
void main() {
    vec3 e = texture(u_src, v_uv).rgb;
    vec3 b = texture(u_src, v_uv + vec2(0.0,  u_rcp.y)).rgb;
    vec3 h = texture(u_src, v_uv + vec2(0.0, -u_rcp.y)).rgb;
    vec3 d = texture(u_src, v_uv + vec2(-u_rcp.x, 0.0)).rgb;
    vec3 f = texture(u_src, v_uv + vec2( u_rcp.x, 0.0)).rgb;
    vec3 mn4 = min(min(b, d), min(f, h)), mx4 = max(max(b, d), max(f, h));
    vec3 hitMin = min(mn4, e) / max(4.0 * mx4, vec3(1e-5));
    vec3 hitMax = (1.0 - max(mx4, e)) / min(4.0 * min(mn4, e) - 4.0, vec3(-1e-5));
    vec3 lobeRGB = max(-hitMin, hitMax);
    float lobe = max(-(0.25 - 1.0 / 16.0), min(max(lobeRGB.r, max(lobeRGB.g, lobeRGB.b)), 0.0));
    lobe *= exp2(-u_stops);
    o = vec4(clamp((lobe * (b + d + f + h) + e) / (4.0 * lobe + 1.0), 0.0, 1.0), 1.0);
}
