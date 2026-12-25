// Shared by the shaders of Signal. `SignalBlock` mirrors `SignalFrame` in signal.blood.
struct Ring { vec2 at; float radius, heave, width, light, spare_a, spare_b; };
struct Pulse { vec2 from, way; float head, sway, turn, phase, trail, power, len, head_power; };
layout(set = 0, binding = 0, std140) uniform SignalBlock {
    mat4 clip;
    vec3 eye;    float pixels;
    vec3 night;  float spread;
    vec3 close;  float spare_a;
    vec3 middle; float spare_b;
    vec3 far;    float spare_c;
    vec3 accent; float spare_d;
    vec4 swells[5]; // direction times tightness, phase, height
    Ring rings[4];
    Pulse pulses[8];
    uint pulse_count, spare_e, spare_f, spare_g;
} f;

float swell_height(vec2 p) {
    float y = 0.0;
    for (int i = 0; i < 5; i++) y += f.swells[i].w * sin(dot(f.swells[i].xy, p) + f.swells[i].z);
    return y;
}

// Mirrors `lifted` in signal.blood, plus the rings. Where a point resting at `p` is now. Points crowd towards the crests, as on real waves. `lit` is the light of the rings.
vec3 lifted(vec2 p, out float lit) {
    vec3 at = vec3(p.x, 0.0, p.y);
    for (int i = 0; i < 5; i++) {
        vec4 w = f.swells[i];
        float turn = dot(w.xy, p) + w.z;
        at.y += w.w * sin(turn);
        at.xz += normalize(w.xy) * w.w * 1.25 * cos(turn);
    }
    lit = 0.0;
    for (int i = 0; i < 4; i++) {
        if (f.rings[i].light <= 0.0) continue;
        float off = (distance(p, f.rings[i].at) - f.rings[i].radius) / f.rings[i].width;
        float near = exp(-off * off);
        at.y += f.rings[i].heave * near * cos(off * 2.2);
        lit += f.rings[i].light * near;
    }
    return at;
}

// How far to the side a pulse's path runs, `s` along it.
float sway(Pulse p, float s) {
    float t = p.turn * s + p.phase;
    return p.sway * (sin(t) + 0.4 * sin(2.3 * t + 1.7));
}

// Light left on the trail, `behind` the head.
float trail_light(Pulse p, float behind) {
    float t = clamp(1.0 - behind / p.trail, 0.0, 1.0);
    return t * sqrt(t);
}

// 1 where the camera sees the spot, 0 behind a wave.
float seen(vec3 at) {
    vec3 ray = f.eye - at;
    ray /= length(ray.xz);
    float clear = 1.0;
    for (int i = 0; i < 5; i++) {
        float t = 0.8 * pow(1.85, float(i));
        vec3 q = at + ray * t;
        clear = min(clear, smoothstep(-0.02 * t - 0.10, 0.02 * t, q.y - swell_height(q.xz)));
    }
    return 0.30 + 0.70 * clear; // never a hole
}

// Radius in pixels of the blur a point gets at distance `d`: sharp from the middle on, soft close by.
float blur(float d) { return f.pixels * 0.12 * max(1.0 / d - 1.0 / 21.0, 0.0); }

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
