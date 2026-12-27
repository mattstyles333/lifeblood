#version 450
layout(location = 0) in vec3 at;
layout(location = 0) out vec4 colour; // premultiplied

void main() {
    float r = length(at.xy);
    float inside = 1.0 - smoothstep(0.9, 1.05, r);
    float off = length(at.xy - vec2(0.25, 0.35)) - 1.0; // below 0 inside: squared by hand, not by pow
    float shade = 0.34 * exp(-off * off * 14.0) * (1.0 - inside);
    float rim = inside * smoothstep(0.45, 1.0, r) * (1.0 - smoothstep(-0.8, 0.6, at.x + at.y)) * 0.52 + inside * 0.07;
    float spark = (1.0 - smoothstep(0.12, 0.34, length(at.xy - vec2(-0.35, -0.38)))) * inside;
    float caustic = inside * smoothstep(0.2, 1.0, at.x + at.y) * 0.55;
    float light = spark + caustic * (1.0 - spark);
    float dark = shade + rim;
    colour = vec4(vec3(1.0) * light + vec3(0.22, 0.19, 0.17) * dark * (1.0 - light), light + dark * (1.0 - light)) * at.z;
}
