// Shared by every shader. `Frame` mirrors the struct of that name in world.blood.
layout(set = 0, binding = 0, std140) uniform FrameBlock {
    mat4 clip;
    vec3 eye;     float ripple;
    vec3 right;   float loop_length;
    vec3 up;      float spare_a;
    vec3 ahead;   float spare_b;
    vec3 toward;  float stars;
    vec3 glow;    float sun;
    vec3 zenith;  float mist;
    vec3 horizon; float spare_c;
    vec3 low;     float spare_d;
    vec3 high;    float spare_e;
} f;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

// The sky without its sun, moon and stars: also what the mist fades to, so far ridges melt into it.
vec3 sky(vec3 ray) {
    float h = max(ray.y, 0.0);
    vec3 c = mix(f.horizon, f.zenith, 1.0 - exp(-h * 5.5));
    float near_light = max(dot(ray, f.toward), 0.0);
    float low_light = exp(-h * 5.0);
    c += f.glow * (0.10 * pow(near_light, 6.0) + 0.16 * pow(near_light, 48.0)) * low_light;
    return c;
}

vec3 mist(vec3 colour, vec3 at) {
    vec3 path = at - f.eye;
    float far = length(path);
    vec3 ray = path / far;
    // Thickest on the water, thinning with height along the way there.
    float middle = max(0.5 * (at.y + f.eye.y), 0.0);
    float amount = far * f.mist * (0.40 + 1.5 * exp(-middle * 0.16));
    amount += 3.0 * smoothstep(150.0, 246.0, far);
    return mix(sky(vec3(ray.x, max(ray.y, 0.0) * 0.6, ray.z)), colour, exp(-amount));
}

// Filmic curve, sRGB, and just enough noise to hide the steps of 8-bit colour.
vec4 finish(vec3 c, vec2 pixel) {
    c *= 0.62;
    c = clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
    c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    return vec4(c + (hash(pixel) - 0.5) / 255.0, 1.0);
}
