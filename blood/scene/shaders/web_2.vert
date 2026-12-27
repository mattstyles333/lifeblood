#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// One drop: where it hangs, how big it is now, and for a figure's whether it is gathering or falling.

layout(location = 0) out vec2 place;                  // art px from its middle, in its own frame (x along the thread)
layout(location = 1) flat out vec4 look;              // radius, kind, how much it shows, out of focus
layout(location = 2) flat out vec4 lay;               // the thread's direction, a number of its own, extra light
layout(location = 3) flat out vec2 world;             // its middle

void main() {
    vec4 a, b;
    record(DROPS_AT, gl_InstanceIndex, a, b);
    vec2 p = a.xy;
    float r = a.z, angle = a.w, rank = b.z / 256.0, blur = b.w;
    int kind = int(b.x + 0.5), tag = int(b.y + 0.5);
    float own = chance(float(gl_InstanceIndex));
    float show = 1.0, extra = 0.0, drift = 0.0;

    if (kind == 1 || kind == 2) {
        if (tag == 254) { // the colon, only between figures
            if ((int(f.own[2].x) & 15) == 15) show = 0.0;
        } else {
            int place_ = tag / 16, digit = tag % 16, shift = 12 - 4 * place_;
            int now = (int(f.own[2].x) >> shift) & 15, was = (int(f.own[2].y) >> shift) & 15;
            float t = TURNED * 1.5;
            if (digit == now) {
                if (now != was) {
                    float from = 0.45 + 0.55 * own;
                    float grown = smoothstep(from, from + 0.45, t);
                    r *= grown * (1.0 + 0.12 * sin(3.14159 * grown));
                }
            } else if (digit == was && now != was) {
                float wait = 0.26 + 0.2 * own;
                // they tremble, run together and fall
                p.x += sin(t * 70.0 + own * 40.0) * 2.2 * smoothstep(0.0, 0.25, t);
                float fall = max(t - wait, 0.0);
                float mid = CELLS[place_] + 0.5 * CELL_W;
                p.x = mix(p.x, mid + (p.x - mid) * 0.55, min(fall * 1.6, 1.0));
                p.y += fall * fall * (900.0 + 500.0 * own);
                show = 1.0 - smoothstep(0.35, 0.75, fall);
                drift = fall;
            } else {
                show = 0.0;
            }
        }
    } else if (kind == 0 || kind == 4) {
        // a low battery leaves the outer spiral dry
        float full = BATTERY > 0.0 ? BATTERY : 1.0;
        show = 1.0 - smoothstep(0.30 + 0.72 * full, 0.36 + 0.72 * full, rank);
        r *= 1.0 + 0.25 * RAIN;
        // now and then one grows, slides down its thread and falls
        float slot = floor(SECONDS / 9.0 + own * 40.0), life = fract(SECONDS / 9.0 + own * 40.0);
        if (kind == 0 && CALM < 0.5 && chance(slot + float(gl_InstanceIndex) * 1.7) > 0.992) {
            float grow = smoothstep(0.0, 0.5, life);
            r = mix(r, 7.5, grow);
            float go = max(life - 0.55, 0.0) / 0.45;
            vec2 down = vec2(cos(angle), sin(angle));
            if (down.y < 0.0) down = -down;
            p += down * min(go, 0.3) * 90.0;
            p.y += max(go - 0.3, 0.0) * max(go - 0.3, 0.0) * 1400.0;
            show *= 1.0 - smoothstep(0.75, 1.0, life);
        }
    } else if (kind == 6) {
        show = RAIN * step(own, RAIN);
    } else if (kind == 5) {
        extra = ASKED;
        r *= 1.0 + 0.12 * ASKED;
    }
    if (show <= 0.001 || r <= 0.2) {
        gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
        return;
    }
    if (LOW) {
        if (kind == 5) p += ASK_LOW - ASK;
        // only the figures may come near the words
        else if (kind != 1 && kind != 2 && (p.y + SHIFT) / EACH / f.screen.y > WORDS - 0.02) {
            gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
            return;
        }
    }
    p += kind == 3 ? vec2(bend(p.y), 0.0) : kind == 4 ? LEAN * vec2(22.0, -8.0) : sway(p);
    const vec2 CORNERS[6] = vec2[](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(-1, 1), vec2(1, -1), vec2(1, 1));
    vec2 k = CORNERS[gl_VertexIndex];
    // a heavy drop hangs; a falling one draws out
    vec2 axis = vec2(cos(angle), sin(angle));
    float reach = r * (kind == 1 || kind == 5 ? 1.32 : 1.3) + 1.5 * EACH + blur;
    if (drift > 0.0) reach *= 1.0 + drift;
    vec2 off = k * reach;
    place = off;
    look = vec4(r, float(kind), show, blur);
    lay = vec4(axis, own, extra);
    world = p;
    gl_Position = lands(p + off);
}
