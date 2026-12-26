#version 450
layout(location = 0) in vec3 normal;
layout(location = 0) out vec4 colour;

void main() {
    vec3 n = normalize(normal);
    float lit = max(dot(n, normalize(vec3(-0.5, 0.6, 0.6))), 0.0);
    colour = vec4(vec3(0.824, 0.059, 0.149) * (0.45 + 0.6 * lit) + pow(lit, 24.0) * 0.35, 1.0);
}
