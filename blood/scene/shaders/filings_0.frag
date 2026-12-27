#version 450
#extension GL_GOOGLE_include_directive : require
#include "filings.glsl"

// The sheet of black paper with its field lines, the disc magnet and the three tufts. Path traced offline
// (tools/filings_scene.py); here an agent runs a light along a line of its own, an ask heats the tufts, the battery sets
// how far the lines reach, and by day the sheet is grey steel.
layout(location = 0) out vec4 colour;

const float DISC_X = 988.0;

// The disc magnet's outline: its top, its foot and the wall between.
float magnet_at(vec2 p) {
    float x = (p.x - DISC_X) / 72.0;
    float top = length(vec2(x, (p.y - 882.0) / 22.0)), foot = length(vec2(x, (p.y - 918.0) / 24.0));
    float wall = p.y > 882.0 && p.y < 918.0 ? abs(x) : 2.0;
    return 1.0 - smoothstep(0.96, 1.03, min(min(top, foot), wall));
}

vec2 ground_at(vec2 p) { return vec2(p.x, p.y - GROUND_TOP + GROUND_ROW) / ART_SIZE; }

void main() {
    vec2 p = (gl_FragCoord.xy - f.own[0].xy) * f.own[0].z;
    float day = day_share();
    float time = f.own[1].z;
    float calm = f.own[0].w;
    bool inside = p.y > GROUND_TOP + 0.5 && p.y < GROUND_TOP + GROUND_HIGH - 0.5 && p.x > 0.5 && p.x < 1079.5;
    // Under the words nothing of the sheet is left, only the ground; by night there is nothing outside the art either.
    bool gone_ = p.y >= f.own[6].x - 10.0;
    if (gone_ || (day <= 0.0 && !inside)) {
        colour = sRGB(mix(vec3(0.0), vec3(0.006, 0.0065, 0.0072), day) * f.own[5].w, 1.0, gl_FragCoord.xy);
        return;
    }
    float l = 0.0, cover = 0.0;
    int line = 0;
    float along = 0.0;
    if (inside) {
        // near grains lean a little further than far ones
        vec2 q = p - f.own[1].xy * vec2(5.0, 2.0) * clamp((p.y - 900.0) / 500.0, 0.0, 1.0);
        q.x = clamp(q.x, 0.5, 1079.5);
        vec4 t = textureLod(baked, ground_at(q), 0.0);
        l = lamp(t.rg);
        cover = textureLod(baked, ground_at(q) + vec2(1080.0 / ART_SIZE.x, 0.0), 0.0).r;
        ivec2 texel = ivec2(int(q.x), int(q.y - GROUND_TOP + GROUND_ROW));
        vec4 id = texelFetch(baked, texel, 0);
        line = int(id.a * 255.0 + 0.5);
        along = id.b;
    }

    // (the rows under the paper's grains hold the slivers' places)
    if (p.y > 1600.0) cover = 0.0;
    float magnet = magnet_at(p);

    // ---- battery: the lines die away where their length ends
    float reach = f.own[5].z;
    bool in_line = line >= 1 && line <= 9;
    float gone = in_line ? smoothstep(reach - 0.10, reach + 0.04, along) : 0.0;
    l *= 1.0 - 0.82 * gone * min(cover * 2.0, 1.0);
    cover *= 1.0 - gone;

    // bare paper keeps little of the lamp: the light is seen on the iron, and dies to black
    l *= 1.0 - 0.62 * smoothstep(930.0, 1180.0, p.y) * (1.0 - min(cover * 2.0, 1.0)) * (1.0 - magnet);
    // the magnet's worn face takes the lamp
    l *= 1.0 + 1.6 * magnet * (1.0 - min(cover, 1.0));
    vec3 c = iron(l) * warmth(p.x);
    if (day > 0.0) {
        // a grey sheet under a window high on the left: deep, grained, dimmer to the right and towards the foot
        vec2 at = p / 1080.0;
        vec2 from = (at - vec2(0.05, 0.75)) * vec2(0.75, 0.85);
        float sheet = 0.075 * exp(-dot(from, from)) + 0.050;
        sheet *= 0.90 + 0.20 * noise2(p / 3.0) + 0.06 * (noise2(p * vec2(0.012, 0.6)) - 0.5);
        // the sheet rises behind the figures, so that dark iron stands against grey; it is deepest at head and foot
        sheet *= smoothstep(150.0, 640.0, p.y) * 0.88 + 0.12;
        vec3 sheet_day = mix(vec3(sheet * 0.97, sheet, sheet * 1.05) + l * 0.12, iron_day(l * 0.8), min(cover * 1.5, 1.0));
        vec3 by_day = mix(sheet_day, vec3(0.02) + l * vec3(0.8, 0.82, 0.86), magnet);
        c = mix(c, by_day, day);
    }

    // ---- an agent each: a slow light that runs out along one line, again and again
    int agents = int(f.own[5].x + 0.5);
    // the baked glow reaches a few px round an agent's line, and `id` carries its number and length out as far
    if (line >= 1 && line <= agents) {
        float glow = textureLod(baked, ground_at(p) + vec2(1080.0 / ART_SIZE.x, 0.0), 0.0).g;
        // head of the pulse, as a share of the line that the battery leaves
        float head = calm > 0.5 ? 0.45 : fract(time * 0.28 + 0.37 * float(line)) * 1.30 - 0.10;
        head *= min(reach, 1.0);
        float kept = 1.0 - smoothstep(reach - 0.10, reach + 0.04, along);
        float d = along - head;
        float q = d / (d > 0.0 ? 0.045 : 0.24);
        float pulse = exp(-q * q);
        float grain = min(cover * 3.0, 1.0) * smoothstep(0.20, 0.75, glow);
        // the whole line stands out a little, so that it is seen between pulses
        c += vec3(1.0, 0.58, 0.19) * kept * (grain * (0.14 + 1.7 * pulse) + glow * (0.02 + 0.42 * pulse));
    }
    // ---- the ask: the tufts heat through, the only red
    float ask = f.own[5].y;
    if (ask > 0.0 && inside) {
        float near = 0.0;
        const vec3 TUFT[3] = vec3[](vec3(720.0, 1092.0, 46.0), vec3(843.0, 1064.0, 56.0), vec3(946.0, 1134.0, 40.0));
        for (int i = 0; i < 3; i++) {
            vec2 d = (p - TUFT[i].xy) / vec2(1.5, 0.8) / TUFT[i].z;
            near += exp(-dot(d, d) * 1.6);
        }
        if (line == 255) c = mix(c, vec3(0.95, 0.012, 0.004) * (0.08 + 4.0 * l), ask * min(cover * 1.5, 1.0));
        c += vec3(0.09, 0.001, 0.0004) * near * ask;
    }

    // ---- where Bloody stands: the soft dark under the feet, on the magnet's face
    if (f.pet.w > 0.5) {
        vec2 feet = (vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) - f.own[0].xy) * f.own[0].z;
        float tall = f.pet.y * f.screen.y * f.own[0].z;
        vec2 d = (p - feet - vec2(0.10 * tall, -1.0)) / (tall * vec2(0.42, 0.10));
        c *= 1.0 - 0.70 * exp(-dot(d, d));
    }

    // the words begin under the time's box: nothing of the sheet stays behind them, by day only its deepest grey
    float fade = 1.0 - smoothstep(f.own[6].x - 290.0, f.own[6].x - 10.0, p.y);
    // in a window too low for the whole sheet its sides end inside the window: they sink into the ground there
    if (f.own[0].x > 1.0) fade *= smoothstep(0.0, 110.0, p.x) * (1.0 - smoothstep(970.0, 1080.0, p.x));
    c = mix(mix(vec3(0.0), vec3(0.006, 0.0065, 0.0072), day), c, fade);

    colour = sRGB(c * f.own[5].w, 1.0, gl_FragCoord.xy);
}
