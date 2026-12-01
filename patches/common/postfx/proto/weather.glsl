// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// R5c spike (prototype, not shipped): procedural rain / snow drawn in layers at fixed view
// depths; a layer shows on a pixel only when the scene there is farther than the layer (so it
// falls in front of distant walls and behind near ones). 3D pixels only (mask), HUD untouched.
// Inputs: u_src, u_depth (view sz), u_mask. Uniforms: u_kind (0 rain, 1 snow), u_amount.
uniform float u_kind;
uniform float u_amount;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float sz = texture(u_depth, v_uv).r;
    float m = texture(u_mask, v_uv).r;
    if (m < 0.5 || sz <= 0.0) { o = vec4(c, 1.0); return; }
    float add = 0.0;
    vec2 px = v_uv * u_size;
    for (int k = 0; k < 4; k++) {
        float layer = 1200.0 * pow(2.2, float(k));          // view depth of this layer
        if (sz < layer) continue;                             // scene is in front of the layer
        float sc = 1.0 / (1.0 + float(k));                    // farther = smaller
        if (u_kind < 0.5) {
            // rain: thin slanted streaks falling fast
            vec2 q = vec2(px.x + px.y * 0.18, px.y) * sc / u_size.y * 240.0;
            float col = floor(q.x / 3.0);
            float speed = 9.0 + 4.0 * hash(vec2(col, float(k)));
            float y = fract((q.y / 40.0) + u_time * speed / 6.0 + hash(vec2(col, 7.0 + float(k))));
            float onx = smoothstep(0.9, 0.0, abs(fract(q.x / 3.0) - 0.5) * 6.0);
            float streak = smoothstep(0.0, 0.05, y) * smoothstep(0.35, 0.05, y);
            add += onx * streak * (hash(vec2(col, 3.0 + float(k))) < 0.35 ? 1.0 : 0.0) * (0.55 - 0.1 * float(k));
        } else {
            // snow: soft flakes drifting down and sideways
            vec2 q = px * sc / u_size.y * 240.0 / 9.0;
            q.y += u_time * (0.9 + 0.3 * float(k));
            q.x += sin(u_time * 0.7 + q.y * 0.8 + float(k)) * 0.35;
            vec2 cell = floor(q), f = fract(q) - 0.5;
            vec2 off = vec2(hash(cell), hash(cell + 17.0)) - 0.5;
            float d = length(f - off * 0.6);
            add += (hash(cell + float(k) * 3.1) < 0.45 ? 1.0 : 0.0) * smoothstep(0.12, 0.04, d) * (0.8 - 0.15 * float(k));
        }
    }
    vec3 tint = u_kind < 0.5 ? vec3(0.55, 0.6, 0.7) : vec3(0.85, 0.88, 0.95);
    o = vec4(c + tint * add * u_amount, 1.0);
}
