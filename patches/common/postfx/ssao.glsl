// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: screen-space ambient occlusion from the framework's view depth
// (GTE sz from the PGXP depth buffer; 0 where nothing 3D drew). Crease form: for each direction
// the two opposite neighbours are compared with this pixel, and only when BOTH are nearer (a
// concave corner, a contact) does it darken. A plain slope has one neighbour nearer and one
// farther, so it cancels: the first version, which counted every nearer neighbour, striped
// sloped floors (Tenchu 2, 2026-12-01). 3D pixels only (mask), HUD untouched.
// Inputs: u_src, u_depth, u_mask. Uniforms: u_strength, u_radius (fraction of the screen height
// at depth 4000, scaled with 1/depth; the games' cameras sit ~4,000-9,000 units from the player,
// where a fixed pixel radius was too small to reach across a corner). u_debug 1 shows the AO.
uniform float u_strength;
uniform float u_radius;
uniform float u_debug;
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float z = texture(u_depth, v_uv).r;
    if (texture(u_mask, v_uv).r < 0.5 || z <= 0.0) { o = vec4(c, 1.0); return; }
    float range = max(z * 0.06, 60.0);
    float occ = 0.0, used = 0.0;
    for (int ring = 1; ring <= 2; ring++) {
        float r = clamp(u_radius * u_size.y * 4000.0 / max(z, 200.0), 3.0, u_size.y * 0.12) * (ring == 1 ? 0.5 : 1.0);
        for (int i = 0; i < 6; i++) {
            float a = 3.14159265 * (float(i) + (ring == 1 ? 0.25 : 0.75)) / 6.0;
            vec2 off = vec2(cos(a), sin(a)) * r * u_rcp;
            float z1 = texture(u_depth, v_uv + off).r, z2 = texture(u_depth, v_uv - off).r;
            if (z1 <= 0.0 || z2 <= 0.0) continue;
            float crease = min(z - z1, z - z2);          // > 0 only if both sides are nearer
            occ += smoothstep(range * 0.05, range * 0.4, crease) * (1.0 - smoothstep(range * 1.5, range * 3.0, crease));
            used += 1.0;
        }
    }
    float ao = used > 0.0 ? 1.0 - u_strength * occ / used : 1.0;
    o = vec4(u_debug > 0.5 ? vec3(ao) : c * ao, 1.0);
}
