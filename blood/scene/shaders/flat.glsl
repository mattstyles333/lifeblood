// Shared by the shaders that work on finished pictures: the hand-over and the panels. Mirrors `FlatFrame` in host/gpu.h.
struct Panel { vec4 box, look; }; // left, top, width, height in pixels; corner radius in pixels, strength
layout(set = 0, binding = 0, std140) uniform FlatBlock {
    vec2 pixels;  // size of the whole picture
    vec2 from;    // where the hand-over starts, 0..1 from the top left
    float progress;
    float paper;  // how light the picture is, 0 to 1
    float spare_b, spare_c;
    vec4 ground;  // with `paper`: the colour a light picture stands on
    Panel panels[8];
} f;
layout(set = 1, binding = 0) uniform sampler2D first;
layout(set = 1, binding = 1) uniform sampler2D second;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
