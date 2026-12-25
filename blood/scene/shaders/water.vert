#version 450
// The river is part of the ground (ground.frag): its banks are smooth there, and no pixel is drawn twice. The host still
// has a pipeline for water, so this gives it nothing to draw.
void main() { gl_Position = vec4(0.0, 0.0, 2.0, 1.0); }
