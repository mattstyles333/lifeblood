// The bedside stills (../bedside.blood). Colours are display colours, premultiplied by their alpha, on true black.
layout(location = 0) flat in int layer;
layout(location = 0) out vec4 colour;

// Where the pet stands, pixels: the middle of his feet, and his height.
#define ANCHOR (f.boxes[0].xy * f.screen.xy)
#define TALL max(f.boxes[0].w * f.screen.y, 1.0)

#ifndef HAS_SQ
float sq(float x) { return x * x; }
#endif
float bump(float x, float wide) { return exp(-sq(x / wide)); }

// `over` laid on what is there.
void lay(inout vec4 c, vec3 over, float a) {
    a = clamp(a, 0.0, 1.0);
    c = vec4(over * a, a) + c * (1.0 - a);
}

// The pet barely lit: warm black laid over him, `left` and `right` how much of him it takes on each side, and more over
// the letters of his sleep, which are white by day.
void pet_dim(vec2 px, float left, float right, inout vec4 c) {
    if (f.pet.w <= 0.0) return;
    vec2 p = (px - ANCHOR) / TALL;
    float r = length((p - vec2(0.0, -0.52)) / vec2(0.82, 0.80));
    float body = mix(left, right, smoothstep(-0.45, 0.45, p.x)) * (1.0 - smoothstep(0.9, 1.3, r));
    float z = length((p - vec2(0.58, -1.22)) / vec2(0.40, 0.46));
    lay(c, vec3(0.050, 0.016, 0.0), body);
    lay(c, vec3(0.0), 0.82 * (1.0 - smoothstep(0.75, 1.2, z)));
}
