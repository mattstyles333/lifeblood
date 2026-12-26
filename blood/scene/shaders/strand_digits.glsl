// The time, in the big black figures of the shared atlas, set tight as part of the page.

// Atlas texels of one figure's advance and of the colon's.
const float ADVANCE = 98.0, COLON = 46.0;

// How much ink is at `p` (widths), its edge `soft` widths wide.
float ink_at(vec2 p, float soft) {
    if (f.clock.z <= 0.0) return 0.0;
    vec4 box = f.clock * vec4(1.0, HIGH, 1.0, HIGH);
    // As big as the box allows, from its left.
    float texel = min(box.z / (4.0 * ADVANCE + COLON), box.w / 132.0);
    vec2 q = (p - vec2(box.x, box.y + 0.5 * box.w)) / texel;
    q.y += 0.5 * CELL.y;
    if (q.y < 0.0 || q.y > CELL.y || q.x < -16.0 || q.x > 4.0 * ADVANCE + COLON + 16.0) return 0.0;
    float sd = -SPREAD, x = 0.0;
    for (int k = 0; k < 4; k++) {
        if (k == 2) {
            vec2 c = vec2(q.x - x - 0.5 * COLON, q.y);
            sd = max(sd, 12.0 - min(length(c - vec2(0.0, 66.0)), length(c - vec2(0.0, 118.0))));
            x += COLON;
        }
        float left = x + 0.5 * ADVANCE - 0.5 * CELL.x;
        x += ADVANCE;
        if (q.x >= left && q.x <= left + CELL.x) sd = max(sd, time_distance(k, (q - vec2(left, 0.0)) / CELL));
    }
    // The shared figures are bold; the page wants them black, so they are grown a little.
    return smoothstep(-soft, soft, (sd + 6.0) * texel);
}
