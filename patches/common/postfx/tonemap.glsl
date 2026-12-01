// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: filmic tone mapping (ACES fit by K. Narkowicz, the published curve).
// The image is 8-bit sRGB, so this is a look rather than HDR: linearise, expose, apply the curve
// normalised so white stays white (and black stays black), return to sRGB, a little saturation.
// Whole image: the 3D mask only marks polygons PGXP could prove, which left visible patches on
// Tenchu 2's floors when this pass was masked (2026-12-01); a gentle curve keeps the HUD close.
// Input: u_src. Uniforms: u_exposure, u_saturation.
uniform float u_exposure;
uniform float u_saturation;
vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    vec3 lin = pow(c, vec3(2.2)) * u_exposure;
    vec3 t = aces(lin) / aces(vec3(u_exposure));
    vec3 s = pow(clamp(t, 0.0, 1.0), vec3(1.0 / 2.2));
    float l = dot(s, vec3(0.2126, 0.7152, 0.0722));
    o = vec4(clamp(mix(vec3(l), s, u_saturation), 0.0, 1.0), 1.0);
}
