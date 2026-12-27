#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "city_art.glsl"

// City: a night flight. Through a worn window a coast and its city, and the time is four dense districts. The land,
// its lamps, the figures and the window are baked (tools/city_*.py); here they drift, a minute switches its blocks
// over, and the few live lights are drawn. All places are art px of a 1080 x 2340 window, y down.
// own[0]: where art (0, 0) stands on screen (px), art px per screen px, calm. own[1]: lean x, y, seconds, 0.
// own[2], own[3]: the four figures now and before (15: none). own[4]: seconds since they changed, working agents, how
// red the beacon is, how much shows behind a page. own[5]: the battery's share for the outer suburbs.
layout(location = 0) out vec4 colour;

const float PLACES[4] = float[](130.0, 338.0, 736.0, 950.0);
const float MID_V = 568.0, FRAME_TOP = 660.0, FRAME_H = 760.0;
const vec2 CELL_ = vec2(250.0, 380.0), LAND = vec2(-60.0, -40.0);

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

// The same, leaning to the nearest art px, so a lamp one px across stays one px while the land drifts.
vec4 sharp(vec2 texel) {
    vec2 q = texel - 0.5;
    return art(floor(q) + smoothstep(vec2(0.2), vec2(0.8), fract(q)) + 0.5);
}

// The light of figure d at place i, and when its block switches.
vec4 figure(int i, int d, vec2 g) {
    vec2 q = g - vec2(PLACES[i], MID_V) + 0.5 * CELL_;
    if (d > 9 || any(lessThan(q, vec2(0.5))) || any(greaterThan(q, CELL_ - 0.5))) return vec4(0.0);
    vec4 s = sharp(vec2(float(d), float(i)) * CELL_ + q);
    return vec4(s.rgb * s.rgb * LIGHT_MOST, s.a);
}

vec3 figures(vec2 g) {
    float since = f.own[4].x;
    // the old one goes out block by block along its streets, and only then does the new one come on
    float off = clamp(since / 0.55, 0.0, 1.0) * 1.08 - 0.04, on = clamp((since - 0.62) / 0.55, 0.0, 1.0) * 1.08 - 0.04;
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 4; i++) {
        if (abs(g.x - PLACES[i]) > 125.0 || abs(g.y - MID_V) > 190.0) continue;
        int now = int(f.own[2][i]), before = int(f.own[3][i]);
        if (now == before) {
            sum += figure(i, now, g).rgb;
        } else {
            vec4 old = figure(i, before, g), fresh = figure(i, now, g);
            sum += old.rgb * smoothstep(off - 0.04, off + 0.04, old.a)
                + fresh.rgb * (1.0 - smoothstep(on - 0.04, on + 0.04, fresh.a));
        }
    }
    // at least three times as light as the land round them
    return sum * 1.16;
}

// The lamps at ground place g: the land, dimmed in its outer parts as the battery runs down, and the figures.
vec3 lamps(vec2 g) {
    vec2 q = g - LAND;
    vec3 sum = vec3(0.0);
    if (all(greaterThan(q, vec2(0.5))) && all(lessThan(q, vec2(1199.5)))) {
        vec4 s = sharp(q + vec2(0.0, 1520.0));
        float outer = max(s.a, smoothstep(190.0, 460.0, length((g - vec2(540.0, MID_V)) / vec2(1.6, 1.0))));
        float lit = mix(1.0, f.own[5].x, max(outer, 0.75));
        if (f.own[5].y > 0.0) {
            float out_ = length((g - vec2(540.0, MID_V)) / vec2(1.6, 1.0));
            float wave = pow(0.5 + 0.5 * cos(out_ / 55.0 - f.own[1].z * 1.6), 6.0);
            lit = mix(lit, 1.35, wave * f.own[5].y);
        }
        // with no time told there is no colon either: its two towns go down among the streets
        if (min(min(f.own[2].x, f.own[2].y), min(f.own[2].z, f.own[2].w)) > 9.0)
            lit *= mix(0.2, 1.0, smoothstep(38.0, 70.0, min(length(g - vec2(540.0, 514.0)), length(g - vec2(536.0, 633.0)))));
        sum = s.rgb * s.rgb * LIGHT_MOST * lit;
    }
    return sum + figures(g);
}

// Light as the eye would see it on the screen.
vec3 shown(vec3 light) { return pow(1.0 - exp(-light * 2.6), vec3(1.0 / 1.4)); }

// Working agents: each a road of its own, faintly lit from end to end, and a train of cool white light running along
// it: a soft head and a trail that bends with the road. Cool, so that it is told from every lamp at a glance.
vec3 convoys(vec2 g, float time) {
    vec3 sum = vec3(0.0);
    int agents = min(int(f.own[4].y + 0.5), 5);
    for (int i = 0; i < agents; i++) {
        vec4 box = ROAD_BOX[i];
        if (any(lessThan(g, box.xy)) || any(greaterThan(g, box.zw))) continue;
        // where each is as the window opens: all five on screen
        const float FROM[5] = float[](0.55, 0.70, 0.45, 0.35, 0.60);
        float head = fract(time * 34.0 / ROAD_LONG[i] + FROM[i]);
        float size = clamp((g.y + 260.0) / 828.0, 0.7, 1.35);
        float nearest = 1e9, trail = 0.0, front = 0.0, run = 0.0;
        int part = -1;
        bool near = false;
        for (int k = 0; k < 23; k++) {
            // a quarter of the road at a time is passed over where it is nowhere near
            int quarter = ((k + 1) * 4 - 1) / 23;
            if (quarter != part) {
                part = quarter;
                vec4 q = ROAD_PART[i * 4 + part];
                near = all(greaterThan(g, q.xy)) && all(lessThan(g, q.zw));
            }
            if (!near) continue;
            vec2 a = ROADS[i * 24 + k], along_ = ROADS[i * 24 + k + 1] - a, d = g - a;
            float t = clamp(dot(d, along_) / max(dot(along_, along_), 0.001), 0.0, 1.0);
            vec2 off = d - along_ * t;
            float r = dot(off, off) / (size * size);
            nearest = min(nearest, r);
            // how far behind the head this place of the road lies, px
            float behind = head * ROAD_LONG[i] - (float(k) + t) * ROAD_LONG[i] / 23.0;
            if (r < 140.0 && behind > 0.0 && behind < 130.0 * size) {
                float fade = 1.0 - behind / (130.0 * size);
                trail = max(trail, fade * fade * (exp(-r / 6.0) + 0.10 * exp(-r / 40.0)));
            }
        }
        vec2 d = g - mix(ROADS[i * 24 + int(head * 22.999)], ROADS[i * 24 + int(head * 22.999) + 1], fract(head * 22.999));
        float r = dot(d, d) / (size * size);
        if (r < 1600.0) front = exp(-r / 20.0) + 0.14 * exp(-r / 260.0);
        sum += vec3(0.56, 0.80, 1.0) * (3.0 * front + 1.5 * trail + 0.16 * exp(-nearest / 2.5));
    }
    return sum;
}

// Rain on the pane: drops that stand and a few on their way down. xy: how the drop bends what is behind, z: shade,
// w: what catches the light.
vec4 drops(vec2 p, float time) {
    vec4 found = vec4(0.0);
    vec2 cell = floor(p / 44.0);
    if (hash(cell + 3.0) > 0.45) {
        vec2 q = p - (cell + 0.3 + 0.4 * vec2(hash(cell), hash(cell + 9.0))) * 44.0;
        float r = 4.5 + 10.0 * hash(cell + 1.0) * hash(cell + 5.0);
        float body = 1.0 - smoothstep(r - 1.5, r + 0.5, length(q));
        found = vec4(-q * 2.2 * body, 0.45 * body, body * smoothstep(0.2 * r, r, q.y) * 0.8);
    }
    for (int k = 0; k < 6; k++) {
        vec2 seed = vec2(float(k) * 13.0 + 1.0, 4.0);
        float run = fract(time * (0.05 + 0.06 * hash(seed + 2.0)) + hash(seed + 4.0));
        float head = -60.0 + 1260.0 * run * run;
        float x = 90.0 + 180.0 * float(k) + (hash(seed) - 0.5) * 120.0 + 7.0 * sin(p.y / 37.0 + seed.x) - (p.y - 500.0) * 0.12;
        float above = head - p.y, across = abs(p.x - x);
        if (above < -12.0 || above > 220.0 || across > 12.0) continue;
        vec2 q = vec2(p.x - x, p.y - head);
        float bead = 1.0 - smoothstep(6.0, 8.0, length(q / vec2(1.0, 1.4)));
        float tail = (1.0 - smoothstep(1.0, 3.0, across)) * step(0.0, above) * (1.0 - above / 220.0);
        found = vec4(mix(found.xy, -q * 2.4, bead), max(found.z, bead * 0.5), found.w + 0.18 * tail + bead * smoothstep(0.0, 8.0, q.y) * 0.8);
    }
    return found;
}

void main() {
    float each = f.own[0].z;
    vec2 p = (gl_FragCoord.xy - f.own[0].xy) * each;
    float time = f.own[1].z;
    float day = 1.0 - clamp(f.who.w, 0.0, 1.0);
    vec2 lean = f.own[1].xy;
    vec3 c = vec3(0.0);

    // the window moves against the tilt, the land beyond it with it
    vec2 at = p + lean * vec2(3.0, 2.0);
    vec4 frame = vec4(0.0);
    vec2 in_frame = at - vec2(0.0, FRAME_TOP);
    if (in_frame.y > 0.5 && in_frame.y < FRAME_H - 0.5 && in_frame.x > 0.5 && in_frame.x < 1079.5)
        frame = art(in_frame + vec2(1200.0, 1520.0));
    else if (at.y >= FRAME_TOP + FRAME_H - 0.5) frame = vec4(0.0, 0.0, 0.0, 1.0);

    if (frame.a < 0.999) {
        // the slow drift of flight
        vec2 g = p - lean * vec2(9.0, 6.0) + vec2(20.0 * sin(time * 0.052), 9.0 * sin(time * 0.037));
        vec4 wet = f.sky.x > 0.0 ? drops(p, time) * f.sky.x : vec4(0.0);
        g += wet.xy;
        vec3 light = lamps(g);
        // lamps barely twinkle
        float h = hash(floor(g / 5.0));
        if (h > 0.72 && f.own[0].w < 0.5) light *= 1.0 + 0.16 * sin(time * (0.8 + 9.0 * (h - 0.72)) + h * 91.0);
        light *= 1.0 + 0.12 * f.air.z * sin(f.air.w);
        light += convoys(g, time);
        vec3 land = shown(light);
        if (day > 0.0) {
            // the blue hour: the sea and the land just to be told apart, haze toward the far side
            vec2 t = art((g - LAND) * 0.5 + vec2(1200.0, 2280.0)).rg;
            vec3 sky = mix(vec3(0.030, 0.046, 0.088), vec3(0.075, 0.100, 0.160), t.r);
            sky = mix(sky, vec3(0.040, 0.075, 0.140), t.g);
            sky += vec3(0.055, 0.075, 0.120) * (1.0 - smoothstep(0.0, 620.0, p.y));
            land = mix(land, sky + land * 0.92 * (1.0 - sky), day);
        }
        c = land;

        // thin cloud passing below
        float cover = max(f.sky.z * 0.9, f.sky.w);
        if (cover > 0.0) {
            vec2 q = (g + vec2(time * 9.0, time * 2.0)) / vec2(240.0, 130.0);
            float n = 0.55 * noise2(q) + 0.30 * noise2(q * 2.3 + 7.0) + 0.15 * noise2(q * 5.3 + 3.0);
            float thick = smoothstep(0.34, 0.66, n) * cover * (1.0 - 0.55 * (1.0 - smoothstep(150.0, 260.0, abs(p.y - MID_V))));
            c = mix(c, mix(vec3(0.105, 0.082, 0.064) * clamp((n - 0.46) * 3.2, 0.0, 1.0), vec3(0.17, 0.20, 0.29), day) + c * 0.16, thick * 0.92);
        }
        // a drop is a small lens: it gathers the lamps below into itself and catches light along its foot
        if (wet.z > 0.0) c = c * (1.0 - min(wet.z, 0.8)) + shown(lamps(g - wet.xy * 3.0) * 0.8 + lamps(g + vec2(14.0, -9.0)) * 0.5) * wet.z;
        c += vec3(0.46, 0.39, 0.32) * wet.w;

        // the one red light: something needs you
        if (f.own[4].z > 0.0) {
            vec2 d = g - BEACON;
            float r = dot(d, d) / 3.0;
            if (r < 9600.0) {
                float streak = exp(-d.x * d.x / 16.0) * exp(-max(d.y, 0.0) / 40.0) * step(8.0, d.y) * (0.4 + noise2(vec2(d.y / 3.0, time)));
                float a = f.own[4].z * (exp(-r / 40.0) + 0.30 * exp(-r / 420.0) + 0.07 * exp(-r / 3200.0) + 0.35 * streak);
                c = mix(c, vec3(1.0, 0.04, 0.03), clamp(a, 0.0, 1.0)) + vec3(0.5, 0.25, 0.2) * f.own[4].z * exp(-r / 6.0);
            }
        }
    }
    vec3 window = frame.rgb * mix(vec3(1.0), vec3(0.85, 0.98, 1.3), day);
    c = c * (1.0 - frame.a) + window;

    // where Bloody stands: the soft dark under the feet
    if (f.pet.w > 0.5) {
        vec2 feet = (vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) - f.own[0].xy) * each;
        float tall = f.pet.y * f.screen.y * each;
        vec2 d = (p - feet - vec2(0.16 * tall, -1.0)) / (tall * vec2(0.72, 0.15));
        vec2 under = (p - feet - vec2(0.0, -2.0)) / (tall * vec2(0.40, 0.07));
        c *= (1.0 - 0.70 * exp(-dot(d, d))) * (1.0 - 0.85 * exp(-dot(under, under)));
    }

    // a window smaller than the screen is wide comes up out of black at its sides
    float narrow = clamp((f.screen.x * each - 1080.0) / 80.0, 0.0, 1.0);
    c *= mix(1.0, smoothstep(0.0, 150.0, min(p.x, 1080.0 - p.x)), narrow);
    c *= f.own[4].w;
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0 * step(0.012, max(c.r, max(c.g, c.b)));
    colour = vec4(clamp(c, 0.0, 1.0), 1.0);
}
