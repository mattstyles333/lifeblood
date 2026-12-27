#version 450
// Unused: the melt's light is baked (proto/volcano). Kept so the pipeline the host builds still exists.
layout(location = 0) out vec4 colour;
void main() { colour = vec4(0.0); }
