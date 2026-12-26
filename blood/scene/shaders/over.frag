#version 450
// A premultiplied picture drawn apart (Bloody, or his ground), laid over the scene. `alpha` is his fade in.
layout(set = 0, binding = 0) uniform sampler2D picture;
layout(push_constant) uniform Over { float alpha; } over;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec4 colour;

void main() {
    colour = texture(picture, uv) * over.alpha;
}
