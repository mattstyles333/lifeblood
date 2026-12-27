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

// His dark side. His skin lets red through wherever the lamp doesn't reach, so the form is laid over him here: warm
// black within his outline, `all` of it everywhere and `side` more away from `lamp`.
void pet_shade(vec2 px, vec2 lamp, float all, float side, inout vec4 c) {
    if (f.pet.w <= 0.0) return;
    vec2 p = (px - ANCHOR) / TALL - vec2(0.0, -0.50);
    float body = 1.0 - smoothstep(0.92, 1.22, length(p / vec2(0.56, 0.52)));
    float away = 1.0 - smoothstep(-0.55, 0.35, dot(p, normalize(lamp)));
    lay(c, vec3(0.012, 0.002, 0.001), body * (all + side * away));
}
