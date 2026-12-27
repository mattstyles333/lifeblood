#version 450
#extension GL_GOOGLE_include_directive : require
#include "candles.glsl"

// A flame: a blue foot, the dark about the wick, a soft bright body that thins to orange; its glow; the thread of smoke
// when it has just gone out. Premultiplied, so that the body covers the wick and the glow only adds.
layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 flame;
layout(location = 2) flat in vec2 tip;
layout(location = 3) flat in float girth;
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
        vec2 q = vec2((place.x + 9.0 * (wander(place.y * 0.16 + seed) - 0.5)) / 5.0, place.y / 20.0);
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
        // half the flame's width at this height: round at the foot, fullest a third up, drawn out to a fine tip
        float yy = clamp((y + 0.07) / 1.10, 0.0, 1.0);
        float wide = girth * 8.0 * pow(sin(3.14159 * pow(yy, 0.60 + 0.18 * fract(seed * 0.37))), 0.9) * (1.0 - 0.34 * yy) + 0.01;
        float across = abs(x) / wide;
        float body = (1.0 - smoothstep(0.40, 1.30, across)) * smoothstep(-0.09, 0.03, y) * (1.0 - smoothstep(0.78, 1.05, y));
        // the foot is thin blue gas, the dark above it is where the wax vapour has not yet caught
        float foot = 1.0 - smoothstep(0.07, 0.26, y);
        float dark = (1.0 - smoothstep(0.15, 0.75, across)) * smoothstep(-0.02, 0.10, y) * (1.0 - smoothstep(0.22, 0.52, y));
        float core = exp(-pow(x / (wide * 0.6), 2.0) - pow((y - 0.55) / 0.22, 2.0));
        vec3 hot = mix(vec3(1.0, 0.36, 0.035), vec3(1.0, 0.72, 0.28), smoothstep(0.22, 0.55, y));
        hot = mix(hot, vec3(1.0, 0.27, 0.02), smoothstep(0.68, 1.0, y));
        vec3 gas = hot * (0.80 + 1.3 * core) * (1.0 - 0.86 * dark) * (1.0 - foot);
        vec3 blue = vec3(0.002, 0.11, 0.34) * foot * (0.2 + 0.8 * smoothstep(0.25, 0.85, across));
        light = (gas + blue) * body * min(level, 1.15) * 1.1;
        // it hides the orange wax behind it, or the blue reads violet
        cover = body * (0.90 - 0.45 * dark) * min(level, 1.0);
        // the glow in the air about it: little, so that the dark between the strokes stays dark
        vec2 g = vec2(place.x - bent * 0.4, place.y - 0.46 * high) / vec2(12.0, 22.0);
        float r2 = dot(g, g);
        float rim = (1.0 - smoothstep(16.0, 27.0, abs(place.x))) * (1.0 - smoothstep(56.0, 82.0, place.y))
            * smoothstep(-21.0, -8.0, place.y);
        light += vec3(1.0, 0.36, 0.06) * 0.045 * exp(-r2 * 1.2) * rim * min(level, 1.2);
        // the wick, black against the flame's foot, its tip an ember
        float at = place.x - 1.8 * sin(place.y * 0.11 + seed);
        float wick = exp(-pow(at / 1.0, 2.0)) * smoothstep(-6.0, -2.0, place.y) * (1.0 - smoothstep(0.20 * high, 0.30 * high, place.y));
        light *= 1.0 - 0.85 * wick;
        cover = max(cover, 0.85 * wick * min(level, 1.0));
        light += vec3(0.7, 0.13, 0.01) * exp(-pow((place.y - 0.28 * high) / 1.6, 2.0) - pow(at / 1.3, 2.0))
            * min(level, 1.0);
        if (red) light = vec3(dot(light, vec3(0.5, 0.45, 0.3)), 0.0, 0.0) + vec3(0.6, 0.02, 0.005) * body * core;
    }
    if (smoke >= 0.0) {
        // a thin wisp: straight up from the wick, then it begins to curl, spreads and is gone
        float rise = place.y - 3.0;
        float own = fract(seed * 0.618);
        float head = 40.0 + (90.0 + 80.0 * own) * smoke;
        // straight for a short way or a long one, each its own, then over into slow curls
        float curl = smoothstep(14.0 + 46.0 * own, 90.0 + 70.0 * own, rise);
        float phase = rise * (0.040 + 0.030 * fract(seed * 0.377)) - t * 2.2 + seed;
        float bend = curl * (10.0 * sin(phase) + 5.0 * sin(phase * 2.3 + 1.7)) * (0.5 + 0.5 * smoothstep(0.1, 1.2, smoke))
            + (own - 0.5) * rise * 0.16 + f.own[1].x * rise * 0.15;
        float thick = 0.8 + rise * 0.020 + 3.5 * curl * curl + smoke * 1.4;
        float d = (place.x - bend) / thick;
        float thread = exp(-d * d) * smoothstep(0.0, 14.0, rise) * (1.0 - smoothstep(head - 55.0, head, rise))
            * (1.0 - smoothstep(60.0, 190.0, rise)) * (1.0 - smoothstep(0.6, 1.6, smoke)) / (1.0 + 1.6 * curl + 0.6 * smoke);
        // thicker and thinner along it, as it breaks up
        thread *= 0.55 + 0.9 * wander(rise * 0.06 - t * 2.6 + seed * 3.0);
        light += vec3(0.20, 0.19, 0.19) * thread * 0.40;
        // the wick still red
        light += vec3(0.8, 0.10, 0.0) * exp(-dot(place, place) / 4.0) * (1.0 - smoothstep(0.1, 0.7, smoke));
    }
    colour = vec4(encode(light * shows), cover * shows);
}
