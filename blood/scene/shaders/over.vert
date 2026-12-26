#version 450
// One triangle over the viewport, which is set to the box of the picture it lays down.
// The picture may fill only `part` of its image, from the top left.
layout(push_constant) uniform Over { vec2 part; vec2 last; float alpha; } over;
layout(location = 0) out vec2 uv;

void main() {
    uv = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    uv *= over.part;
}
