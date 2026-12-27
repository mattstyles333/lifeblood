#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "nixie_art.glsl"
#include "nixie_near.glsl"

// Nixie: the time in four tubes on an old bench instrument. The instrument and the tubes' glass, mesh and innards are
// path traced offline (tools/nixie_scene.py, nixie_pack.py); here the ten cathodes of each tube are drawn from their
// distances (the atlas), the lit one glows, and its light is laid on everything round it. All places are art px of a
// 1080 x 2340 window, y down (tools/nixie_layout.py says the same numbers).
// own[0]: where art (0, 0) stands on screen (px), art px per screen px, calm. own[1]: lean x, y, 0, seconds.
// own[2..5]: each tube: the figure, how lit, the one before it, how lit (15: none).
// own[6]: working agents, how red the ask's lamp is, the needle's angle, how much shows behind a page. own[7]: rain.
layout(location = 0) out vec4 colour;

const float TUBES[4] = float[](135.0, 365.0, 715.0, 945.0);
const float DIGIT_V = 592.0, ART_TOP = 180.0, TUBE_TOP = 200.0;
const vec2 ATLAS_CELL = vec2(216.0, 400.0);
const float DIST_MOST = 96.0, TILT_SIN = 0.12187;
// back to front, and each one's depth (negative is nearer)
const int STACK[10] = int[](3, 8, 9, 4, 0, 5, 7, 2, 6, 1);
// how much light a figure throws, by the length of its wire
const float THROWS[10] = float[](1.05, 0.68, 0.98, 1.02, 0.94, 1.02, 1.04, 0.84, 1.18, 1.04);
const vec3 NEON = vec3(1.0, 0.22, 0.018);
const vec2 AMBER[5] = vec2[](vec2(112.0, 1180.0), vec2(196.0, 1180.0), vec2(280.0, 1180.0), vec2(364.0, 1180.0),
    vec2(448.0, 1180.0));
const vec2 RED = vec2(584.0, 1192.0), PIVOT = vec2(845.0, 1300.0);
const float NEEDLE_LONG = 132.0;

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

vec4 art(vec2 texel) { return textureLod(baked, texel / ART_SIZE, 0.0); }

// Distance from q (about the figure's middle) to figure d's wire, art px.
float wire(int d, vec2 q) {
    vec2 in_cell = q + 0.5 * ATLAS_CELL;
    if (d > 9 || any(lessThan(in_cell, vec2(0.5))) || any(greaterThan(in_cell, ATLAS_CELL - 0.5))) return DIST_MOST;
    float v = textureLod(atlas, vec2((float(d) * ATLAS_CELL.x + in_cell.x) / (10.0 * ATLAS_CELL.x), in_cell.y / NEAR_ATLAS.y), 0.0).r;
    return v * v * DIST_MOST;
}

// The figures whose wire can show at `from` a tube's middle (nixie_near.glsl), a bit each by place in STACK.
uint figures_near(vec2 from) {
    ivec2 cell = ivec2(floor((from - NEAR_FROM) / NEAR_CELL));
    if (any(lessThan(cell, ivec2(0))) || any(greaterThanEqual(cell, NEAR_SIZE))) return 0u;
    // one gather between the texel and its right-hand neighbour: .w the low byte, .x the high bits under it
    vec4 four = textureGather(atlas, vec2(float(cell.y * NEAR_SIZE.x + cell.x) + 1.0, NEAR_ATLAS.y - 1.0) / NEAR_ATLAS);
    return uint(four.w * 255.0 + 0.5) | uint(four.x * 255.0 + 0.5) << 8;
}

// The glow about a lit wire: a hot thread, the orange sheath three or four wires wide, and a little further.
vec3 sheath(float d) {
    float body = 1.0 - smoothstep(3.6, 8.6, d);
    float core = 1.0 - smoothstep(0.8, 4.2, d);
    float soft = exp(-pow(max(d - 3.0, 0.0) / 9.0, 2.0));
    return vec3(1.0, 0.13, 0.006) * (0.42 * soft + 0.07 * exp(-d / 17.0))
        + vec3(1.0, 0.21, 0.012) * 0.82 * body + vec3(0.40, 0.30, 0.09) * core;
}

// Half the glass's width at row y: the walls, and the dome drawing in above them.
float glass_half(float y) {
    float t = clamp((340.0 - y) / 72.0, 0.0, 1.0);
    return y < 340.0 ? 24.0 + 80.0 * pow(max(1.0 - t * t, 0.0), 0.41) : 104.0;
}

float soft_noise(vec2 p) { return 0.55 * noise2(p) + 0.30 * noise2(p * 2.3 + 7.0) + 0.15 * noise2(p * 5.1 + 3.0); }

// Water on tube i's glass at p: drops that stand, and a run or two on their way down. x is what it shades, y what
// catches the light.
vec2 water(int i, vec2 p, float cx, float time) {
    float x = p.x - cx;
    if (abs(x) > glass_half(p.y) - 5.0 || p.y < 276.0 || p.y > 872.0) return vec2(0.0);
    vec2 out_w = vec2(0.0);
    vec2 cell = floor(p / 27.0);
    float h = hash(cell + 3.0);
    // more of them on the dome, where they stay
    if (h > (p.y < 370.0 ? 0.45 : 0.74)) {
        vec2 mid = (cell + 0.3 + 0.4 * vec2(hash(cell), hash(cell + 9.0))) * 27.0;
        float r = 2.6 + 4.6 * hash(cell + 1.0) * hash(cell + 5.0);
        vec2 q = (p - mid) / vec2(1.0, 1.15);
        float d = length(q);
        float body = 1.0 - smoothstep(r - 1.2, r + 0.6, d);
        // a lens: dark at its upper edge, the light gathered along the lower
        out_w.x = body * smoothstep(-r, 0.4 * r, -q.y) * 0.7;
        out_w.y = body * 0.10 + body * smoothstep(0.0, r, q.y) * smoothstep(0.35 * r, r, d) * 0.85
            + (1.0 - smoothstep(0.5, 1.8, length(q - vec2(-0.35, -0.4) * r))) * 0.9;
    }
    for (int k = 0; k < 2; k++) {
        vec2 seed = vec2(float(i) * 7.0 + float(k) * 13.0 + 1.0);
        float off = (hash(seed) - 0.5) * 150.0;
        float run = fract(time * (0.045 + 0.05 * hash(seed + 2.0)) + hash(seed + 4.0));
        float head = 300.0 + 560.0 * run * run;
        float sway = 5.0 * sin(p.y / 31.0 + seed.x) + 2.5 * sin(p.y / 11.0);
        float across = abs(x - off - sway);
        float above = head - p.y;
        if (above > -9.0 && above < 190.0 && across < 9.0) {
            float tail = (1.0 - smoothstep(1.2, 2.6, across)) * step(0.0, above) * (1.0 - above / 190.0);
            vec2 q = vec2(across, p.y - head);
            float bead = 1.0 - smoothstep(4.6, 6.4, length(q / vec2(1.0, 1.4)));
            out_w.x = max(out_w.x, bead * step(q.y, 0.0) * 0.6);
            out_w.y += tail * 0.30 + bead * (0.14 + 0.7 * smoothstep(0.0, 6.0, q.y));
        }
    }
    return out_w;
}

vec3 shoulder(vec3 c) {
    return mix(c, 0.82 + 0.18 * (1.0 - exp(-(c - 0.82) / 0.18)), step(0.82, c));
}

void main() {
    float each = f.own[0].z;
    vec2 p = (gl_FragCoord.xy - f.own[0].xy) * each;
    float time = f.own[1].w;
    float day = 1.0 - clamp(f.who.w, 0.0, 1.0);
    vec2 lean = f.own[1].xy;
    vec3 ground = mix(vec3(0.0), vec3(0.0042, 0.0034, 0.0030), day);
    // neon breathes a little with music, never in time with it
    float breathe = 1.0 + f.air.z * 0.10 * sin(f.air.w);

    // what each tube throws now
    vec4 throws = vec4(0.0);
    for (int i = 0; i < 4; i++) {
        vec4 t = f.own[2 + i];
        int now = int(t.x), before = int(t.z);
        throws[i] = ((now < 10 ? THROWS[now] * t.y : 0.0) + (before < 10 ? THROWS[before] * t.w : 0.0)) * breathe;
    }

    vec2 at = p - lean * vec2(3.0, 2.0);
    vec3 c = ground;
    if (at.y > ART_TOP + 0.5 && at.y < 1419.5 && at.x > 0.5 && at.x < 1079.5) {
        vec2 uv = vec2(at.x, at.y - ART_TOP);
        vec3 room = art(uv).rgb;
        room *= room;
        vec4 g = art(uv + vec2(0.0, 1950.0));
        room += dot(g * g, throws) * LIGHT_MOST * NEON * 2.6;
        // by day the bench fades into the dark of the room above and at the sides
        float there = mix(1.0, smoothstep(190.0, 640.0, at.y) * smoothstep(0.0, 70.0, at.x)
            * smoothstep(0.0, 70.0, 1080.0 - at.x) * (1.0 - smoothstep(1395.0, 1420.0, at.y)), day);
        c = mix(ground, room, there);
    }

    // ---- the lamps: amber for the agents, the one red for an ask
    int agents = int(f.own[6].x + 0.5);
    for (int i = 0; i <= agents; i++) {
        bool ask = i == agents;
        float on = ask ? f.own[6].y : 0.86 + 0.14 * sin(time * 1.7 + 2.3 * float(i));
        if (on <= 0.0) continue;
        vec2 q = at - (ask ? RED : AMBER[min(i, 4)]);
        float r = length(q);
        if (r > 98.0) continue;
        vec3 s = art(vec2(ask ? 1280.0 : 1080.0, 710.0) + q + 100.0).rgb;
        c += s * s * (ask ? vec3(0.95) : vec3(0.95, 0.82, 0.60)) * on * (1.0 - smoothstep(58.0, 98.0, r));
    }
    // one small glint on each jewel's face, lit or not
    if (abs(at.y - 1180.0) < 30.0 && at.x < 640.0) {
        for (int i = 0; i < 6; i++) {
            vec2 spot = i == 5 ? RED + vec2(-11.0, -13.0) : AMBER[i] + vec2(-8.0, -10.0);
            vec2 q = (at - spot) * vec2(1.0, 1.5);
            c += vec3(0.30, 0.26, 0.20) * exp(-dot(q, q) / 7.0) * f.own[6].w;
        }
    }

    // ---- the meter's needle: the battery
    vec2 to = vec2(sin(f.own[6].z), -cos(f.own[6].z));
    vec2 from_pivot = at - PIVOT;
    if (length(from_pivot) < NEEDLE_LONG + 12.0) {
        for (int pass = 0; pass < 2; pass++) {
            vec2 q = from_pivot - (pass == 0 ? vec2(5.0, 7.0) : vec2(0.0));
            float along = clamp(dot(q, to), 22.0, NEEDLE_LONG - 6.0);
            float d = length(q - to * along);
            float wide = mix(2.6, 1.0, along / NEEDLE_LONG);
            float cover = 1.0 - smoothstep(wide - 0.8, wide + 0.8, d);
            c = pass == 0 ? c * (1.0 - 0.45 * cover) : mix(c, c * 0.06 + vec3(0.002), cover);
        }
    }

    // ---- the tubes
    for (int i = 0; i < 4; i++) {
        float cx = TUBES[i];
        if (abs(p.x - cx) > 114.0 || p.y < TUBE_TOP + 1.0 || p.y > 908.0) continue;
        vec4 t = f.own[2 + i];
        int now = int(t.x), before = int(t.z);
        float i_now = t.y * breathe, i_before = t.w * breathe;
        float glow = throws[i];
        vec2 home = vec2(cx, DIGIT_V);
        float near_lit = min(i_now > 0.0 ? wire(now, p - home) : DIST_MOST, DIST_MOST);
        float near_old = i_before > 0.0 ? wire(before, p - home) : DIST_MOST;
        // neon light at this point from the lit wires, for whatever stands close to them
        float close = i_now * exp(-near_lit / 30.0) + i_before * exp(-near_old / 30.0);

        // behind the cathodes: the back of the anode, the rods, the mica
        vec2 behind = p + lean * vec2(4.2, 3.0);
        vec2 uv = clamp(behind - vec2(0.0, TUBE_TOP), vec2(0.5), vec2(1079.5, 709.5));
        vec4 back = art(uv + vec2(1080.0, 0.0));
        vec4 lit = art(uv + vec2(1080.0, 1950.0));
        lit *= lit;
        c = c * (1.0 - back.a) + back.rgb * back.rgb + NEON * (lit.r * LIT_MOST.x * glow * 0.55 + back.a * close * 0.030);
        // the gas about the lit figure, faintly, inside the anode
        vec2 cup = (p - vec2(cx, 590.0)) / vec2(84.0, 218.0);
        float in_cup = 1.0 - smoothstep(0.75, 1.05, max(abs(cup.x), abs(cup.y)));
        c += vec3(1.0, 0.16, 0.01) * in_cup * (0.010 * glow + 0.030 * close);

        // the ten cathodes, back to front
        uint shown = figures_near(p - home);
        for (int k = 0; k < 10; k++)
            if ((STACK[k] == now && i_now > 0.0) || (STACK[k] == before && i_before > 0.0)) shown |= 1u << uint(k);
        // only the lit ones and those whose wire can show here, back to front (bit k is STACK[k])
        for (int k = 0; k < 10; k++) {
            if ((shown >> uint(k)) == 0u) break;
            k += findLSB(shown >> uint(k));
            int d = STACK[k];
            float level = (d == now ? i_now : 0.0) + (d == before ? i_before : 0.0);
            float y = -40.0 + 8.6 * float(9 - k);
            vec2 q = p - vec2(cx, DIGIT_V - y * TILT_SIN) + lean * vec2(y * 0.075, y * 0.05);
            float dist = wire(d, q);
            if (dist >= DIST_MOST - 0.5) continue;
            float cover = 1.0 - smoothstep(0.9, 2.3, dist);
            if (cover > 0.0) {
                // bare wire: a dull thread with a line of sheen, warmed by whichever figure burns near it
                float sheen = (1.0 - smoothstep(0.0, 1.3, dist)) * (0.5 + noise2(q / 9.0 + float(d) * 3.0));
                float depth = 1.0 - 0.055 * float(9 - k);
                vec3 metal = vec3(0.050, 0.034, 0.024) * (0.6 + sheen) * depth * (1.0 + 1.0 * day)
                    + NEON * (close * (0.16 + 0.30 * sheen) + glow * 0.012 * sheen) * depth;
                c = mix(c, metal, cover * (d == 1 ? 0.8 : 0.92));
            }
            if (level > 0.0 && dist < 60.0) {
                float uneven = 0.86 + 0.28 * noise2(q / 17.0 + float(d) * 7.0);
                c += sheath(dist) * level * uneven;
            }
        }

        // the front of the anode and what is screwed to it
        vec2 before_it = clamp(p - lean * vec2(4.0, 2.8) - vec2(0.0, TUBE_TOP), vec2(0.5), vec2(1079.5, 709.5));
        vec4 mesh = art(before_it + vec2(0.0, 1240.0));
        vec4 lit_front = art(before_it + vec2(1080.0, 1950.0));
        c = c * (1.0 - min(mesh.a * 1.25, 0.96)) + mesh.rgb * mesh.rgb * 1.5
            + NEON * (lit_front.g * lit_front.g * LIT_MOST.y * glow * 0.60 + mesh.a * (close * 0.13 + glow * 0.022))
            + vec3(0.010, 0.0075, 0.0055) * mesh.a * min(glow, 1.0);

        // the getter's film in the dome: silver gone brown, a different patch in every tube
        float dx = p.x - cx;
        float wide_here = glass_half(p.y);
        if (p.y < 392.0 && p.y > 270.0 && abs(dx) < wide_here - 3.0) {
            vec2 seed = vec2(float(i) * 41.0, float(i) * 17.0);
            float blot = soft_noise((p + seed) / vec2(46.0, 27.0));
            float side = i % 2 == 0 ? -dx : dx;
            float reach = 318.0 + 0.34 * side + 44.0 * (soft_noise((p + seed) / 23.0) - 0.5);
            float film = (1.0 - smoothstep(reach - 26.0, reach + 14.0, p.y)) * smoothstep(0.24, 0.62, blot);
            vec3 silver = vec3(0.040, 0.027, 0.017) * (0.3 + 1.4 * soft_noise((p + seed) / 9.0)) * (1.0 + 1.5 * day)
                + NEON * 0.012 * glow;
            c = mix(c, c * 0.35 + silver, film * 0.82);
        }
        // the lit figure again, faintly and squeezed, in the curve of the wall and under the dome
        if (i_now > 0.0 && abs(dx) < wide_here - 4.0) {
            float ghost = 0.0;
            if (abs(dx) > 62.0 && p.y > 420.0 && p.y < 780.0) {
                vec2 q = vec2((abs(dx) - 90.0) * (dx < 0.0 ? 3.4 : -3.4) - 0.0015 * (p.y - DIGIT_V) * (p.y - DIGIT_V) * sign(dx),
                              (p.y - DIGIT_V) * 1.04);
                ghost = (dx < 0.0 ? 0.11 : 0.065) * (1.0 - smoothstep(2.0, 17.0, wire(now, q)));
            } else if (p.y < 344.0) {
                vec2 q = vec2(dx * 1.7, (318.0 + 0.004 * dx * dx - p.y) * 7.5);
                ghost = 0.12 * (1.0 - smoothstep(2.0, 20.0, wire(now, q)));
            }
            c += vec3(1.0, 0.24, 0.03) * ghost * i_now;
        }

        // the glass: what it mirrors of the room and of the glows
        vec2 on_glass = p - vec2(0.0, TUBE_TOP);
        vec3 glass = art(on_glass + vec2(1080.0, 1240.0)).rgb;
        vec4 lit_glass = art(on_glass + vec2(1080.0, 1950.0));
        c += glass * glass * mix(vec3(0.46, 0.38, 0.30), vec3(0.75), day)
            + NEON * lit_glass.b * lit_glass.b * LIT_MOST.z * glow * 0.45;

        // rain: drops that stand on the glass and runs down it, lit by what is in the tube
        if (f.sky.x > 0.0) {
            vec2 w = water(i, p, cx, time) * f.sky.x;
            c = c * (1.0 - min(w.x, 0.8)) + (vec3(0.17, 0.16, 0.15) * (1.0 + 0.6 * day) + NEON * 0.34 * glow) * w.y;
        }
    }

    // ---- the colon: two neon points in their own small bulb
    vec2 colon = vec2(abs(at.x - 540.0), min(abs(at.y - 556.0), abs(at.y - 624.0)));
    float dot_at = max(length(colon) - 11.0, 0.0);
    if (dot_at < 46.0 && (int(f.own[2].x) < 10 || int(f.own[3].x) < 10)) c += sheath(dot_at * 1.0) * 0.92 * breathe;

    // ---- where Bloody stands: the soft dark under the feet
    if (f.pet.w > 0.5) {
        vec2 feet = (vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) - f.own[0].xy) * each;
        float tall = f.pet.y * f.screen.y * each;
        vec2 d = (at - feet - vec2(0.10 * tall, -2.0)) / (tall * vec2(0.46, 0.085));
        c *= 1.0 - 0.72 * exp(-dot(d, d));
    }

    c *= f.own[6].w;
    c = shoulder(max(c, 0.0));
    vec3 out_c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
    out_c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.004, max(out_c.r, max(out_c.g, out_c.b)));
    colour = vec4(clamp(out_c, 0.0, 1.0), 1.0);
}
