#version 450
// The bedside's two triangles over the whole picture: 0 under the pet, 1 over him.
layout(location = 0) flat out int layer;
void main() {
    int i = gl_VertexIndex % 3;
    layer = gl_VertexIndex / 3;
    gl_Position = vec4(vec2((i << 1) & 2, i & 2) * 2.0 - 1.0, 0.0, 1.0);
}
