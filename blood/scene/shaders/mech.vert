#version 450
#extension GL_GOOGLE_include_directive : require
#include "mech.glsl"
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 facing;
layout(location = 2) in uint what; // material, and the bone above it
layout(location = 3) in float worn;

layout(location = 0) out vec3 normal;
layout(location = 1) out vec3 object;  // as modelled: scratches, seams and the hole stay on the metal
layout(location = 2) out vec3 posed;
layout(location = 3) out float edge;
layout(location = 4) flat out int mat;

void main() {
    int bone = int(what >> 8) * 3;
    vec4 p = vec4(position, 1.0);
    vec3 q = vec3(dot(f.bones[bone], p), dot(f.bones[bone + 1], p), dot(f.bones[bone + 2], p));
    vec3 n = vec3(dot(f.bones[bone].xyz, facing), dot(f.bones[bone + 1].xyz, facing), dot(f.bones[bone + 2].xyz, facing));
    mat = int(what & 255u);
    float c = f.pose.x, s = f.pose.y;
    q.xz = vec2(c * q.x + s * q.z, c * q.z - s * q.x);
    n.xz = vec2(c * n.x + s * n.z, c * n.z - s * n.x);
    normal = n;
    object = position;
    posed = q;
    edge = worn;
    // A longer lens than the pet's, looking a little down: host/mech.c places the pet in the porthole by the same.
    const float FAR_OFF = 30.0, DOWN_C = 0.9928, DOWN_S = 0.1197;
    float up = q.y * DOWN_C - q.z * DOWN_S, near = q.y * DOWN_S + q.z * DOWN_C;
    float scale = FAR_OFF / (FAR_OFF - near);
    float depth = mat == SHADOW ? 0.9999 : clamp(0.5 - near * 0.08, 0.0, 0.999);
    gl_Position = vec4(f.view.x + f.view.z * q.x * scale, f.view.y + f.view.w * up * scale, depth, 1.0);
}
