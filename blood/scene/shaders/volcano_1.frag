#version 450
#extension GL_GOOGLE_include_directive : require
// Half size: the melt's light on each place of the crust. Every figure holds six lamps (the colon two, the crack two);
// written out: the way the light mostly comes, and how much of it arrives past the ropes in between.
#include "volcano.glsl"

layout(location = 0) out vec4 colour;

vec3 toward = vec3(0.0);
float sum = 0.0;

void lamp(vec3 P, vec2 p, vec2 at, float power) {
    // Too far across the picture to be seen.
    vec2 away = at - p;
    if (dot(away, away) > 520.0 * 520.0) return;
    vec3 L = world_at(at, 0.0) + vec3(0.0, 0.0, 0.055) - P;
    float d2 = dot(L, L);
    float e = power / (d2 + 0.0016);
    // Far off, the crust's own swells swallow it.
    e *= exp(-d2 * 16.0) + 0.05 * exp(-d2 * 2.5);
    toward += e * normalize(L);
    sum += e;
}

void main() {
    vec2 p = gl_FragCoord.xy * 2.0 * art_scale();
    if (p.y > ART_H || f.clock.z <= 0.0 || gl_FragCoord.y * 2.0 > 0.63 * f.screen.y || gl_FragCoord.y * 2.0 < 0.06 * f.screen.y) { colour = vec4(0.5, 0.5, 1.0, 0.0); return; }
    vec4 here = under(p);
    vec3 P = world_at(p, here.r * 0.35 - 0.10);
    Line l = time_box();
    int now = int(f.own[0].x), before = int(f.own[0].y);
    float turn = f.own[0].z;
    for (int i = 0; i < 4; i++) {
        int a = (now >> (12 - 4 * i)) & 15, b = (before >> (12 - 4 * i)) & 15;
        // A figure that changes hands its light from the old lamps to the new.
        float in_new = a == b ? 1.0 : smoothstep(0.15, 0.95, turn);
        for (int k = 0; k < 6; k++) {
            vec2 corner = vec2(cell_left(l, i), l.top), size = vec2(l.wide, l.tall);
            if (a <= 9 && in_new > 0.0) lamp(P, p, corner + LAMP_AT[a * 6 + k] * size, in_new);
            if (b <= 9 && in_new < 1.0) lamp(P, p, corner + LAMP_AT[b * 6 + k] * size, 1.0 - in_new);
        }
    }
    float x = l.left + l.wide * DOTS;
    lamp(P, p, vec2(x, l.top + 0.385 * l.tall), 0.7);
    lamp(P, p, vec2(x, l.top + 0.635 * l.tall), 0.7);
    if (sum <= 1e-4) { colour = vec4(0.5, 0.5, 1.0, 0.0); return; }
    vec3 dir = toward / sum;
    if (sum < 0.15) { colour = vec4(dir.xy * 0.5 + 0.5, clamp(dir.z, 0.0, 1.0), sqrt(sum / 400.0)); return; }
    // Ropes between here and the light cast their shadows: walk toward it and look at the crust underneath.
    vec3 step_to = normalize(dir + vec3(0.0, 0.0, 1e-3));
    float seen = 1.0, s = 0.007;
    for (int k = 0; k < 8; k++) {
        vec3 Q = P + step_to * s + vec3(0.0, 0.0, 0.003);
        vec2 q = art_of(Q);
        if (q.y > ART_H || q.y < 0.0) break;
        float over = height_at(q) - Q.z;
        seen = min(seen, 1.0 - smoothstep(0.0, 0.004 + s * 0.09, over));
        s *= 1.5;
    }
    float light = sum * mix(1.0, seen, 0.93);
    colour = vec4(dir.xy * 0.5 + 0.5, clamp(dir.z, 0.0, 1.0), sqrt(clamp(light / 400.0, 0.0, 1.0)));
}
