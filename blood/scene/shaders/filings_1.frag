#version 450
#extension GL_GOOGLE_include_directive : require
#include "filings.glsl"

// A figure of standing filings. On a new minute its bristles go limp and slump to the paper, and the new figure's
// stand up from the foot (the slivers that slide between are filings_2).
layout(location = 0) in vec2 at_cell;
layout(location = 1) flat in int which;
layout(location = 0) out vec4 colour;

// The row of the cell the bristles stand on.
const float FOOT_ROW = 904.0 - CELL_TOP;
// The lamp is at the left: the first figure has most of it.
const float SHARE[5] = float[](2.5, 1.9, 1.55, 1.45, 1.7);

void main() {
    float day = day_share();
    float time = f.own[1].z;
    // no time, no colon (the lock screen's picture)
    int digit = which == 4 ? (f.own[2][3] > 9.0 ? 15 : 10) : int(f.own[2][which]);
    float through = which == 4 ? 1.0 : f.own[4][which];
    float limp = 0.0, stand = 1.0;
    if (through < 1.0) {
        if (through < 0.42) {
            digit = int(f.own[3][which]);
            limp = smoothstep(0.0, 0.42, through);
        } else {
            stand = smoothstep(0.38, 1.0, through);
            limp = 1.0 - stand;
        }
    }
    if (digit > 10) discard;

    // how high this pixel stands over the foot, 0..1
    vec2 p = at_cell;
    float high = clamp((FOOT_ROW - p.y) / 400.0, 0.0, 1.0);
    // tilt leans them, music makes them shiver, tips most
    float lean = f.own[1].x * 9.0;
    // music: the pace the interface already gives, a tremble that claims no beat
    float shiver = f.own[1].w * f.air.z * (0.6 + 0.4 * sin(f.air.w)) * 2.2 * (noise2(vec2(p.y / 14.0, time * 9.0 + float(which) * 7.0)) - 0.5) * 2.0;
    p.x -= (lean + shiver) * high * high;
    // limp: they sag, sideways as much as down
    if (limp > 0.0) {
        float keep = 1.0 - 0.80 * limp * limp;
        if (p.y < FOOT_ROW) p.y = FOOT_ROW - (FOOT_ROW - p.y) / keep;
        p.x -= limp * (noise2(at_cell / vec2(17.0, 40.0) + float(which)) - 0.5) * 46.0 * (0.3 + high);
    }
    if (any(lessThan(p, vec2(0.5))) || any(greaterThan(p, CELL_ART - 0.5))) discard;

    vec2 origin = vec2(float(digit % 8), float(digit / 8)) * CELL_ART;
    vec4 t = textureLod(baked, (origin + p) / ART_SIZE, 0.0);
    float a = t.a;
    if (a <= 0.004) discard;
    if (through < 1.0) {
        // grains come and go a few at a time: by their order, roughed up so that no line crosses the figure
        float order = t.b + 0.30 * (noise2(p / 7.0) - 0.5);
        float there = through < 0.42 ? 1.0 - 1.15 * smoothstep(0.08, 0.42, through) : 1.20 * stand - 0.04;
        a *= 1.0 - smoothstep(there - 0.06, there + 0.06, order);
    }
    // the lamp is low at the left: a figure's own left edge and top have more of it
    float l = lamp(t.rg) * SHARE[which] * (1.6 - 1.1 * clamp((p.x - 60.0) / 180.0, 0.0, 1.0));
    vec3 c = iron(l) * warmth(PLACES[which] + (at_cell.x - 0.5 * CELL_ART.x) * SQUEEZE);
    if (day > 0.0) c = mix(c, iron_day(l * 0.6), day);
    // t is premultiplied by its bake: the light is already scaled by coverage
    float cover = t.a > 0.0 ? a / t.a : 0.0;
    vec3 lit = sRGB(c / max(t.a, 0.05) * f.own[5].w, 1.0, gl_FragCoord.xy).rgb;
    colour = vec4(lit * a, a) * step(0.0, cover);
}
