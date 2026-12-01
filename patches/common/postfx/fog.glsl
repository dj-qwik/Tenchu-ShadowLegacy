// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: depth fog tint. The games already fade distance to black (GTE depth
// cueing); this adds a coloured night mist over the 3D scene by view depth, under the HUD.
// Inputs: u_src, u_depth, u_mask. Uniforms: u_near, u_far (GTE depth), u_amount, u_color.
uniform float u_near;
uniform float u_far;
uniform float u_amount;
uniform vec3 u_color;
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float z = texture(u_depth, v_uv).r;
    if (texture(u_mask, v_uv).r < 0.5 || z <= 0.0) { o = vec4(c, 1.0); return; }
    float f = smoothstep(u_near, u_far, z) * u_amount;
    o = vec4(mix(c, u_color, f), 1.0);
}
