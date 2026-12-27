#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// A flame: a blue foot, the dark about the wick, a soft bright body that thins to orange; its glow; the thread of smoke
// when it has just gone out. Premultiplied, so that the body covers the wick and the glow only adds.
layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 flame;
layout(location = 2) flat in vec2 tip;
layout(location = 0) out vec4 colour;

void main() {
    float level = flame.x, seed = flame.y, smoke = flame.z, kind = flame.w;
    float shows = f.own[4].w;
    bool mirror = kind > 9.5;
    if (mirror) kind -= 10.0;
    bool red = kind > 2.5;
    float t = seconds();
    if (mirror) {
        // broken by the roughness of the iron
        float rough = wander(place.y * 0.23 + seed) * wander(place.x * 0.31 + seed * 3.0);
        vec2 q = vec2((place.x + 11.0 * (wander(place.y * 0.16 + seed) - 0.5)) / 5.5, place.y / 22.0);
        float a = exp(-dot(q, q) * 1.6) * min(level, 1.2) * (0.3 + 1.4 * rough);
        vec3 c = (red ? vec3(0.5, 0.004, 0.0) : vec3(0.55, 0.23, 0.05)) * a * 0.32 * shows;
        colour = vec4(encode(c), 0.0);
        return;
    }
    vec3 light = vec3(0.0);
    float cover = 0.0;
    float high = tip.y;
    if (level > 0.0 && high > 1.0) {
        float y = place.y / high;
        float bent = tip.x * high * max(y, 0.0) * max(y, 0.0);
        float ripple = (wander(place.y * 0.09 - t * 7.0 + seed) - 0.5) * 2.4 * smoothstep(0.45, 1.0, y);
        float x = place.x - bent - ripple;
        // half the flame's width at this height: full a third of the way up, drawn out to the tip
        float yy = clamp((y + 0.08) / 1.12, 0.0, 1.0);
        float wide = 7.4 * pow(sin(3.14159 * pow(yy, 0.72)), 0.85) * (1.0 - 0.25 * yy) + 0.01;
        float across = abs(x) / wide;
        float body = (1.0 - smoothstep(0.45, 1.25, across)) * smoothstep(-0.10, 0.04, y) * (1.0 - smoothstep(0.82, 1.06, y));
        // the foot is thin blue gas, the dark inside it is where the wax has not yet caught
        float foot = 1.0 - smoothstep(0.02, 0.34, y);
        float dark = (1.0 - smoothstep(0.25, 0.85, across)) * (1.0 - smoothstep(0.12, 0.46, y));
        float core = exp(-pow(x / (wide * 0.55), 2.0) - pow((y - 0.46) / 0.24, 2.0));
        vec3 hot = mix(vec3(1.0, 0.50, 0.10), vec3(1.0, 0.82, 0.42), smoothstep(0.2, 0.55, y));
        hot = mix(hot, vec3(1.0, 0.30, 0.03), smoothstep(0.66, 1.0, y));
        vec3 gas = hot * (0.95 + 0.9 * core) * (1.0 - 0.82 * dark) * (1.0 - 0.75 * foot);
        vec3 blue = vec3(0.02, 0.09, 0.62) * foot * smoothstep(0.2, 0.8, across) * 1.7;
        light = (gas + blue) * body * min(level, 1.15) * 1.15;
        cover = body * (0.86 - 0.4 * dark - 0.3 * foot) * min(level, 1.0);
        // the glow in the air about it
        vec2 g = vec2(place.x - bent * 0.4, place.y - 0.42 * high) / vec2(15.0, 24.0);
        float r2 = dot(g, g);
        float rim = (1.0 - smoothstep(20.0, 39.0, abs(place.x))) * (1.0 - smoothstep(48.0, 84.0, place.y))
            * smoothstep(-25.0, -8.0, place.y);
        light += vec3(1.0, 0.38, 0.07) * (0.07 * exp(-r2 * 1.3) + 0.018 * exp(-r2 * 0.3)) * rim * min(level, 1.2);
        // the wick's ember through it
        float wick = exp(-pow((place.x - 1.5 * y) / 1.1, 2.0)) * smoothstep(-0.14, -0.04, y) * (1.0 - smoothstep(0.16, 0.30, y));
        light *= 1.0 - 0.7 * wick;
        cover = max(cover, 0.8 * wick * min(level, 1.0));
        light += vec3(0.5, 0.09, 0.01) * exp(-pow((place.y - 0.26 * high) / 1.8, 2.0) - pow((place.x - 0.5) / 1.4, 2.0))
            * min(level, 1.0);
        if (red) light = vec3(dot(light, vec3(0.5, 0.45, 0.3)), 0.0, 0.0) * vec3(1.0, 0.0, 0.0)
            + vec3(0.6, 0.02, 0.005) * body * core;
    }
    if (smoke >= 0.0) {
        float rise = place.y - 4.0;
        float head = 210.0 * smoke;
        float bend = (wander(rise * 0.028 - t * 1.3 + seed) - 0.5) * (6.0 + rise * 0.34) + f.own[1].x * rise * 0.2;
        float thick = 1.3 + rise * 0.045 + smoke * 1.6;
        float d = (place.x - bend) / thick;
        float thread = exp(-d * d) * smoothstep(0.0, 8.0, rise) * (1.0 - smoothstep(head - 30.0, head, rise))
            * (1.0 - smoothstep(100.0, 178.0, rise)) * (1.0 - smoothstep(0.5, 1.15, smoke));
        light += vec3(0.30, 0.27, 0.26) * thread * 0.55;
        // the wick still red
        light += vec3(0.8, 0.10, 0.0) * exp(-dot(place, place) / 5.0) * (1.0 - smoothstep(0.1, 0.7, smoke));
    }
    colour = vec4(encode(light * shows), cover * shows);
}
