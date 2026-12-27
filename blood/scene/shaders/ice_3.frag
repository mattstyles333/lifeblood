#version 450
#extension GL_GOOGLE_include_directive : require
#include "ice.glsl"

// Fracture planes standing in the ice, over the bubbles: they catch the light along the edge, the sun glints travel
// along them as the phone tilts, and one of them creeps a little further now and then.
layout(location = 0) out vec4 colour;

void main() {
    vec2 px = gl_FragCoord.xy;
    vec2 p = vec2((px.x - 0.5 * f.screen.x) * f.own[0].y + 540.0, px.y * f.own[0].y - f.own[0].x);
    vec2 lean = f.own[0].zw;
    vec2 q = p + lean * vec2(16.0, 10.0);
    if (p.y < HORIZON) discard;
    // the ask's light comes up through the whole sheet, bubbles and all, so it is added here, over them
    float seen = words_fade(p) * f.own[2].w;
    if (seen <= 0.0) discard; // under the words: everything below is times this
    vec3 red = ask_glow(px, p, 1.0) * 0.30 * seen;
    bool crack = q.x >= 0.5 && q.x <= 1079.5 && q.y <= 1749.5;
    vec4 t = crack ? textureLod(baked, (q + vec2(1080.0, 0.0)) / ATLAS, 0.0) : vec4(0.0);
    if (t.a <= 0.004) {
        if (red.r <= 0.0) discard; // nothing to add: nothing to blend
        colour = vec4(red + (hash2(px) - 0.5) / 255.0 * step(0.002, red.r), 0.0);
        return;
    }
    float along = t.b, grown = 1.0;
    if (along > 0.001) {
        // a hand's width at a time, a minute and a half apart, held where it stops
        float step_at = mod(floor(f.own[1].x / 97.0), 6.0);
        float grow = 0.45 + 0.09 * (step_at + smoothstep(0.0, 0.02, fract(f.own[1].x / 97.0)));
        grown = 1.0 - smoothstep(grow - 0.05, grow, along);
    }
    // what the cracks mirror up: the open sky, and here and there a bright patch that wanders as the phone tilts
    float warm = max(exp(-max(p.x - SUN_X, 0.0) / 520.0), 0.55 * exp(-abs(p.x - 420.0 - lean.x * 260.0) / 130.0));
    vec3 cold = pick(vec3(176, 196, 214), vec3(116, 142, 190), vec3(214, 232, 242));
    vec3 sun = pick(vec3(255, 188, 116), vec3(180, 200, 240), vec3(255, 246, 228));
    float run = 0.5 + 0.5 * sin(q.x * 0.011 + q.y * 0.007 - lean.x * 7.0 - lean.y * 3.0);
    vec3 c = t.r * mix(cold, sun, warm * 0.6) * 1.25 + t.g * sun * (0.5 + 1.2 * warm) * (0.5 + 1.0 * run * run);
    // over a figure's own strip they thin, so that the time stays whole
    float over = smoothstep(770.0, 830.0, p.y) * (1.0 - smoothstep(1090.0, 1160.0, p.y));
    float fade = words_fade(p) * f.own[2].w * smoothstep(HORIZON, HORIZON + 30.0, p.y) * (1.0 - 0.6 * over) * grown;
    // added light: what lies behind shows through, the less the brighter
    // a crack close to the red lamp carries its light further
    vec3 lit = ask_glow(px, p, 1.6) * min(t.r + t.g, 1.0) * 1.1 * seen * grown;
    colour = vec4(c, min(t.a, 1.0) * 0.35) * fade + vec4(red + lit, 0.0);
}
