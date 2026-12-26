// The time, in the heavy black figures of the shared atlas, set tight as part of the page.

// Atlas texels: how wide the ink of each figure is, the gap after it, and the colon's room.
const float WIDE[10] = float[](89.0, 45.0, 84.0, 87.0, 96.0, 85.0, 89.0, 76.0, 89.0, 89.0);
const float GAP = 7.0, COLON = 34.0;

// How much ink is at `p` (widths), its edge `soft` widths wide.
float ink_at(vec2 p, float soft) {
    if (f.clock.z <= 0.0) return 0.0;
    vec4 box = f.clock * vec4(1.0, HIGH, 1.0, HIGH);
    // As big as the box allows, from its left.
    float texel = min(box.z / 388.0, box.w / 112.0);
    vec2 q = (p - vec2(box.x, box.y + 0.5 * box.w)) / texel;
    q.y += 0.5 * CELL.y;
    if (q.y < 0.0 || q.y > CELL.y || q.x < -12.0 || q.x > 440.0) return 0.0;
    float sd = -SPREAD, x = 0.0;
    int now = int(f.digits.x);
    for (int k = 0; k < 4; k++) {
        if (k == 2) {
            vec2 c = vec2(q.x - x - 0.5 * COLON + 0.5 * GAP, q.y);
            sd = max(sd, 14.0 - min(length(c - vec2(0.0, 64.0)), length(c - vec2(0.0, 128.0))));
            x += COLON;
        }
        int d = (now >> (12 - 4 * k)) & 15;
        float wide = d > 9 ? 0.0 : WIDE[d];
        float left = x + 0.5 * wide - 0.5 * CELL.x;
        x += d > 9 ? 0.0 : wide + GAP;
        if (q.x >= left && q.x <= left + CELL.x) sd = max(sd, time_distance(k, (q - vec2(left, 0.0)) / CELL));
    }
    return smoothstep(-soft, soft, sd * texel);
}
