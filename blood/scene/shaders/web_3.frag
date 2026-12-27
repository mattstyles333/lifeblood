#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// The dry grass in the web's plane, over the web. A low window has no room for it, so there one wheat ear is drawn
// again under Bloody, wherever he stands.

// The place on the ear, art px, that his feet rest on.
const vec2 PERCH = vec2(907.0, 1106.0);

layout(location = 0) out vec4 colour;

vec4 ear() {
    if (!LOW || f.pet.w < 0.5) return vec4(0.0);
    vec2 q = PERCH + (gl_FragCoord.xy - vec2(f.counts.w, f.pet.x) * f.screen.xy) * EACH * 1.2;
    if (q.x < 260.0 || q.x > 1080.0 || q.y < 1040.0 || q.y > 1290.0) return vec4(0.0);
    float kept = smoothstep(260.0, 450.0, q.x) * (1.0 - smoothstep(1030.0, 1080.0, q.x))
        * smoothstep(1040.0, 1075.0, q.y) * (1.0 - smoothstep(1220.0, 1290.0, q.y));
    return texture(baked, vec2(clamp(q.x, 0.5, 1079.5), float(FRONT_AT) + q.y) / vec2(1080.0, TEX_TALL)) * kept;
}

void main() {
    vec4 perch = ear();
    if (perch.a >= 0.004) {
        vec3 lit = perch.rgb * (1.0 + 0.35 * DAY) + vec3(0.02, 0.028, 0.024) * DAY * perch.a;
        colour = vec4(min(lit, vec3(1.0)) * SHOWN, perch.a * SHOWN);
        return;
    }
    vec2 p = here();
    vec2 q = p - vec2(bend(p.y), 0.0);
    if (q.y < 0.0 || q.y >= LAYER_TALL - 1.0 || q.x < 0.0 || q.x > 1080.0) discard;
    vec4 near = texture(baked, vec2(clamp(q.x, 0.5, 1079.5), float(FRONT_AT) + q.y) / vec2(1080.0, TEX_TALL));
    if (near.a < 0.004) discard;
    vec3 col = near.rgb * (1.0 + 0.35 * DAY) + vec3(0.02, 0.028, 0.024) * DAY * near.a;
    float kept = quiet(p.y) * sides(q.x);
    colour = vec4(min(col, vec3(1.0)) * SHOWN * kept, near.a * kept);
}
