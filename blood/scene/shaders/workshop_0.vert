#version 450

// The one triangle over the whole picture, at the far plane: drawn after what is built, so that the wall is only
// worked out where nothing stands.
void main() {
    gl_Position = vec4(vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2) * 2.0 - 1.0, 0.99999, 1.0);
}
