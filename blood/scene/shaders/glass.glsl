// Shared by the shaders of Glass. `GlassBlock` mirrors `GlassFrame` in glass.blood.
struct Lamp { vec3 toward; float half_width; vec3 across; float half_height; vec3 colour; float soft; vec3 rise; float fringe; };
struct Sheet { vec2 at; float slope, bend, reach, len, hue, power; };
layout(set = 0, binding = 0, std140) uniform GlassBlock {
    uint vertices, instances, carried_count; float tall;
    vec3 eye;    float pixel;
    vec3 right;  float reach;
    vec3 up;     float spare_a;
    vec3 ahead;  float spare_b;
    vec4 sides[3]; // way out, distance
    vec4 faces[2];
    vec4 bounds;
    Lamp lamps[6];
    vec3 amber;  float spare_c;
    vec3 teal;   float spare_d;
    vec3 violet; float spare_e;
    Sheet sheets[5];
    vec4 sweeps[2]; // angle, how far each way, strength, width
    vec4 carried[8]; // place, power
} f;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

// Bright light rolls off to white, dark stays true black, and noise hides the steps of 8-bit colour in between.
vec3 shown(vec3 c, vec2 pixel) {
    float most = max(c.r, max(c.g, c.b));
    vec3 kept = c * (1.0 - exp(-most)) / max(most, 1e-5); // keeps its hue
    c = mix(1.0 - exp(-c), kept, 0.7 * exp(-0.25 * most));
    c = mix(12.92 * c, 1.055 * pow(max(c, 1e-6), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    float any = max(c.r, max(c.g, c.b));
    return max(c + (hash(pixel) - 0.5) / 255.0 * smoothstep(0.0, 0.02, any), 0.0);
}
