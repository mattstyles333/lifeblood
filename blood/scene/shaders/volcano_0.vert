#version 450
// The one triangle over the picture, then a small one over the pet's place (feet 0.502, x 0.855 of the window, with room
// to spare) to draw over him without running over the whole screen again.
layout(location = 0) flat out int over;
void main() {
    over = gl_VertexIndex / 3;
    int v = gl_VertexIndex % 3;
    vec2 at = vec2((v << 1) & 2, v & 2);
    if (over == 1) at = vec2(0.70, 0.40) + at * vec2(0.30, 0.14);
    gl_Position = vec4(at * 2.0 - 1.0, 0.0, 1.0);
}
