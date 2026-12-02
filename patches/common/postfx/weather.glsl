// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Shadow Legacy Remastered: rain or snow (Phase 6 R6, from the R5c spike). Procedural streaks or
// flakes in four layers at fixed view depths; a layer shows on a pixel only where the scene is
// farther than the layer, so it falls in front of distant walls and behind near ones. Sizes are
// in 240-line units (independent of resolution). 3D pixels only (mask): the HUD stays clean.
// Inputs: u_src, u_depth (view depth), u_mask. Uniforms: u_kind (0 rain, 1 snow), u_amount.
uniform float u_kind;
uniform float u_amount;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float sz = texture(u_depth, v_uv).r;
    if (texture(u_mask, v_uv).r < 0.5 || sz <= 0.0) { o = vec4(c, 1.0); return; }
    vec2 px = v_uv * u_size / u_size.y * 240.0;                 // 240-line units
    float add = 0.0;
    for (int k = 0; k < 4; k++) {
        float layer = 1200.0 * pow(2.2, float(k));
        if (sz < layer) continue;
        float sc = 1.0 / (1.0 + 0.8 * float(k));                // farther layers: finer, slower
        float fk = float(k);
        if (u_kind < 0.5) {
            vec2 q = vec2(px.x + px.y * 0.16, px.y) / sc;
            float col = floor(q.x / 2.5);
            float y = fract(q.y / 38.0 + u_time * (2.2 + 0.8 * hash(vec2(col, fk))) + hash(vec2(col, 7.0 + fk)));
            float onx = 1.0 - smoothstep(0.08, 0.22, abs(fract(q.x / 2.5) - 0.5));
            float streak = smoothstep(0.0, 0.04, y) * (1.0 - smoothstep(0.08, 0.30, y));
            add += onx * streak * step(hash(vec2(col, 3.0 + fk)), 0.28) * (0.42 - 0.08 * fk);
        } else {
            vec2 q = px / sc / 7.0;
            q.y += u_time * (0.55 + 0.15 * fk);
            q.x += sin(u_time * 0.6 + q.y * 0.9 + fk * 1.7) * 0.3;
            vec2 cell = floor(q), f = fract(q) - 0.5;
            vec2 off = vec2(hash(cell + fk), hash(cell + 17.0 + fk)) - 0.5;
            float d = length(f - off * 0.6);
            // soft flakes about the size of the game's own (mission 10): ~1.5 lines radius near
            add += step(hash(cell + fk * 3.1), 0.12) * (1.0 - smoothstep(0.07, 0.21, d)) * (0.80 - 0.12 * fk);
        }
    }
    vec3 tint = u_kind < 0.5 ? vec3(0.55, 0.6, 0.7) : vec3(0.86, 0.89, 0.96);
    o = vec4(c + tint * add * u_amount, 1.0);
}
