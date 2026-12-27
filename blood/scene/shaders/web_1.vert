#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// One piece of silk.

layout(location = 0) out vec2 across;                 // art px from the thread's line, along it
layout(location = 1) flat out vec4 look;              // half width, brightness, out of focus, length
layout(location = 2) flat out vec2 run;               // group, distance from the hub at its start

void main() {
    vec4 a, b;
    record(THREADS_AT, gl_InstanceIndex, a, b);
    float width = b.x, light = b.y / 256.0, s = b.z, group = b.w;
    float run_group = group;
    float fade = 1.0;
    if (group >= 353.5) { // the colon's thread
        fade = (int(f.own[2].x) & 15) == 15 ? 0.0 : 1.0;
        group = 16.0;
    } else if (group >= 99.5) {
        int tag = int(group + 0.5) - 100, place = tag / 16, digit = tag % 16;
        int shift = 12 - 4 * place;
        int now = (int(f.own[2].x) >> shift) & 15, was = (int(f.own[2].y) >> shift) & 15;
        float t = TURNED;
        fade = digit == now ? (now == was ? 1.0 : smoothstep(0.35, 0.8, t)) : (digit == was && now != was ? 1.0 - smoothstep(0.3, 0.6, t) : 0.0);
        group = 16.0;
    }
    if (fade <= 0.0) {
        gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
        return;
    }
    if (LOW && (distance(a.xy, ASK) < 1.0 || distance(a.zw, ASK) < 1.0)) a += (ASK_LOW - ASK).xyxy;
    vec2 p0 = a.xy + sway(a.xy), p1 = a.zw + sway(a.zw);
    vec2 along = p1 - p0;
    float len = max(length(along), 0.001);
    along /= len;
    vec2 side = vec2(-along.y, along.x);
    // silk shows where it lies across the sun's way, in patches
    vec2 sun = normalize(vec2(0.62, -0.45) + LEAN * 0.5);
    float glint = pow(abs(along.x * sun.y - along.y * sun.x), 3.0);
    float patchy = 0.5 + 0.5 * sin(s * 0.017 + a.x * 0.013) * sin(a.y * 0.017 + 1.7);
    vec2 middle = 0.5 * (p0 + p1);
    // seen only where the sun catches it
    float bright = light * (0.16 + 1.1 * glint * smoothstep(0.3, 0.95, patchy) + 0.16 * patchy) * (0.45 + 1.0 * sunlit(middle));
    bool figure = run_group >= 99.5;
    float behind = figure ? 1.0 : 1.0 - 0.75 * (1.0 - smoothstep(0.0, 90.0, max(abs(middle.y - 610.0) - 170.0, abs(middle.x - 540.0) - 470.0)));
    bright *= behind * quiet(middle.y);
    if (figure) bright = light * (1.25 + 0.4 * patchy) * fall(middle.x) * quiet(middle.y);
    float soft = smoothstep(0.8, 1.35, max(abs(middle.x - 560.0) / 520.0, abs(middle.y - 560.0) / 620.0));
    float hub = length(a.xy - HUB);
    const vec2 CORNERS[6] = vec2[](vec2(0, -1), vec2(1, -1), vec2(0, 1), vec2(0, 1), vec2(1, -1), vec2(1, 1));
    vec2 k = CORNERS[gl_VertexIndex];
    float half_wide = 0.5 * width;
    float reach = half_wide + 1.5 * EACH + 6.0 * soft;
    if (group < 15.5 && AGENTS > 0.0) reach += 24.0;
    vec2 at = p0 + along * k.x * len + side * k.y * reach;
    across = vec2(k.y * reach, k.x * len);
    look = vec4(half_wide, bright * fade, soft, len);
    run = vec2(group, hub - s * 0.0);
    gl_Position = lands(at);
}
