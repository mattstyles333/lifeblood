#version 450
layout(location = 0) in vec3 normal;
layout(location = 0) out vec4 colour;

void main() {
    float lit = max(dot(normalize(normal), normalize(vec3(-0.3, 0.8, 0.5))), 0.0);
    colour = vec4(vec3(0.83, 0.80, 0.76) * (0.45 + 0.55 * lit), 1.0);
}
