#version 450
layout(location = 0) out vec4 colour;
void main() { colour = vec4(vec3(5.0, 6.0, 7.0) / 255.0, 1.0); }
