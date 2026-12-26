#version 450
layout(location = 0) in vec3 normal;
layout(location = 0) out vec4 colour;

void main() {
    vec3 n = normalize(normal);
    float lit = max(dot(n, normalize(vec3(-0.6, 0.5, 0.5))), 0.0);
    colour = vec4(vec3(0.882, 0.071, 0.169) * (0.12 + 0.85 * lit) + pow(lit, 40.0) * 0.4, 1.0);
}
