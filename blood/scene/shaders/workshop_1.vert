#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
layout(location = 0) in vec4 place; // a box from -0.5 to 0.5
layout(location = 1) in vec4 face;
layout(location = 0) out vec3 normal;

// Instance 0 is the floor under the pet; the rest are slabs under the floor marks.
void main() {
    float aspect = f.screen.x / f.screen.y;
    float top = f.pet.x;
    if (gl_InstanceIndex > 0) {
        int i = gl_InstanceIndex - 1;
        if (f.kinds[i].x != 6.0 || f.kinds[i].y < 0.5) {
            gl_Position = vec4(0.0);
            return;
        }
        top = f.boxes[i].y + f.boxes[i].w;
    }
    vec3 at = place.xyz * vec3(aspect * 0.92, 0.012, 0.12) + vec3(f.views.y * -0.1, 0.5 - top - 0.006, -0.02);
    normal = face.xyz;
    gl_Position = f.clip * vec4(at, 1.0);
}
