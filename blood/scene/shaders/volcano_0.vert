#version 450
// The one triangle, drawn twice: under the pet, and over him.
layout(location = 0) flat out int over;
void main() {
    int v = gl_VertexIndex % 3;
    over = gl_VertexIndex / 3;
    gl_Position = vec4(vec2((v << 1) & 2, v & 2) * 2.0 - 1.0, 0.0, 1.0);
}
