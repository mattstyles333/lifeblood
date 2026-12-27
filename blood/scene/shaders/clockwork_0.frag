#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"

// Clockwork: baked still layers (tools/clockwork_bake.py) and between them the moving parts, lit live by the same lamps,
// so they turn under highlights that stay where the lamps are. Over all of it the black plate, with the time cut out of
// it. Places are art pixels, 1080 wide, y down (tools/clockwork_train.py).
// own[0]: beat, how far through it 0..1, seconds since it, day. own[1]: the clock's box in window fractions.
// own[2]: how far the winding wheels have turned, how many movers, how bright behind a page.
layout(location = 0) out vec4 colour;

const float PI = 3.14159265, TAU = 6.2831853;
const vec2 TEX = vec2(3240.0, 2508.0);
// The milled edge of each cut (tools/clockwork_rims.py), made for figures HIGH tall: 0-9, then the colon.
const vec2 CUT = vec2(256.0, 448.0);
const float CUT_TOP = 2060.0, HIGH = 396.0;
const vec2 ART = vec2(1080.0, 1440.0);
const vec2 CLOCK = vec2(540.0, 800.0);
const float WINDOW_R = 228.0; // the balance's window in the plate

const vec2 BARREL = vec2(690.0, 920.0), CENTRE = vec2(475.0, 757.0), THIRD = vec2(320.0, 594.0),
    FOURTH = vec2(508.0, 545.0), ESCAPE = vec2(610.0, 420.0), PALLET = vec2(680.0, 365.0), BAL = vec2(770.0, 280.0);
// sprites: top-left of the first map and the side; the second map stands beside it
const vec2 SEAT = vec2(905.0, 1150.0); // the screw Bloody stands on (clockwork_train.SEAT_SCREW)
const vec3 S_BARREL = vec3(0.0, 1220.0, 504.0), S_CENTRE = vec3(1008.0, 1220.0, 424.0),
    S_THIRD = vec3(1856.0, 1220.0, 368.0), S_PALLET = vec3(2592.0, 1220.0, 224.0),
    S_ESCAPE = vec3(2592.0, 1444.0, 152.0), S_FOURTH = vec3(0.0, 1724.0, 320.0),
    S_BIG = vec3(640.0, 1724.0, 336.0), S_WIND36 = vec3(1312.0, 1724.0, 208.0), S_WIND24 = vec3(1728.0, 1724.0, 144.0);
const vec2 GREAT = vec2(668.0, 640.0);

int DAY;
float depth = 1.0; // how much light gets as deep as the part being laid
vec3 L[3], E[3];
float W[3];

// The same lamps as clockwork_bake.py's.
void lamps() {
    DAY = int(f.own[0].w);
    if (DAY == 0) {
        L[0] = vec3(-0.68, 0.60, 0.40); E[0] = vec3(1.0, 0.70, 0.43) * 4.6; W[0] = 0.02;
        L[1] = vec3(0.82, -0.30, 0.42); E[1] = vec3(1.0, 0.78, 0.56) * 0.55; W[1] = 0.03;
        L[2] = vec3(0.10, 0.25, 0.96); E[2] = vec3(1.0, 0.84, 0.66) * 0.06; W[2] = 0.26;
    } else {
        L[0] = vec3(-0.80, 0.30, 0.45); E[0] = vec3(1.0, 0.83, 0.58) * 5.0; W[0] = 0.02;
        L[1] = vec3(0.60, 0.35, 0.60); E[1] = vec3(0.82, 0.88, 1.0) * 0.9; W[1] = 0.13;
        L[2] = vec3(0.10, 0.20, 0.97); E[2] = vec3(0.85, 0.88, 0.95) * 0.40; W[2] = 0.39;
    }
    for (int i = 0; i < 3; i++) L[i] = normalize(L[i]);
}

// The bake's curve (tools/clockwork_bake.py): leaning on the brightest channel, so gold stays red-gold.
vec3 curve(vec3 v) { return clamp((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0.0, 1.0); }

vec3 tone(vec3 c) {
    c = max(c, 0.0);
    float top = max(max(c.r, c.g), max(c.b, 1e-6));
    return pow(0.3 * curve(c) + 0.7 * c * curve(vec3(top)).x / top, vec3(1.0 / 2.2));
}

// The boards of the room, as the bake hangs them: what a mirroring face shows.
vec3 room(vec3 r, float soft) {
    vec3 c = DAY == 0 ? vec3(0.010, 0.008, 0.007) : vec3(0.055, 0.045, 0.038);
    float gain = DAY == 0 ? 1.0 : 1.2;
    c += vec3(1.0, 0.76, 0.50) * 2.0 * gain * smoothstep(0.90 - soft, 0.97 + soft, dot(r, vec3(-0.645, 0.572, 0.52)));
    c += vec3(1.0, 0.85, 0.66) * 1.0 * gain * smoothstep(0.955 - soft, 1.0 + soft, dot(r, vec3(0.872, -0.308, 0.381)));
    c += vec3(1.0, 0.72, 0.45) * 0.20 * gain * smoothstep(0.86 - soft, 0.93 + soft, dot(r, vec3(0.207, -0.775, 0.569)));
    c += vec3(1.0, 0.94, 0.86) * 0.45 * gain * smoothstep(0.95 - soft, 1.0 + soft, dot(r, vec3(-0.254, 0.326, 0.926)));
    return c;
}

// Metal with grain along `t` (anisotropic GGX), seen straight on. `lit` is how much of the key lamp reaches it.
vec3 metal(vec3 f0, vec3 n, vec3 t, float rough, float aniso, float occlusion, float lit) {
    t = normalize(t - n * dot(n, t));
    vec3 b = cross(n, t);
    float a = max(rough * rough, 0.004);
    float nv = max(n.z, 0.08);
    vec3 fresnel = f0 + (1.0 - f0) * pow(1.0 - nv, 5.0);
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        float ax = a * (1.0 - 0.6 * aniso) + W[i], ay = a * (1.0 + 2.4 * aniso) + W[i];
        vec3 h = normalize(L[i] + vec3(0.0, 0.0, 1.0));
        float x = dot(t, h) / ax, y = dot(b, h) / ay, z = max(dot(n, h), 0.0);
        float q = x * x + y * y + z * z;
        float d = 1.0 / (PI * ax * ay * q * q);
        vec3 fh = f0 + (1.0 - f0) * pow(1.0 - max(h.z, 0.0), 5.0);
        sum += fh * E[i] * d * 0.25 / max(nv, 0.3) * step(0.0, dot(n, L[i])) * (i == 0 ? lit : 1.0);
    }
    vec3 r = 2.0 * n.z * n - vec3(0.0, 0.0, 1.0);
    float soft = a * 0.6;
    vec3 env = room(r, soft);
    if (aniso > 0.05) { // grain smears what is mirrored across itself
        float s = a * (1.0 + 2.4 * aniso) * 1.3;
        env = 0.4 * env + 0.3 * (room(normalize(r + b * s), soft) + room(normalize(r - b * s), soft));
    }
    return (sum + env * fresnel) * occlusion;
}

vec4 tex(vec2 px) { return textureLod(baked, px / TEX, 0.0); }

// A still layer (0 back, 1 front, 2 plate) at art place `p`, only the rows that can show. The texture holds the set
// of the mode shown (host/stage.c).
vec4 still(int which, vec2 p) {
    float top = which == 2 ? 0.0 : 40.0, rows = which == 2 ? 1220.0 : 1040.0;
    if (p.x < 0.5 || p.x > ART.x - 0.5 || p.y < top + 0.5 || p.y > top + rows - 0.5) return vec4(0.0);
    float x = which == 2 ? 0.0 : (which == 0 ? ART.x : 2.0 * ART.x);
    return tex(vec2(x + p.x, p.y - top));
}

// The one pool of light: how much of it falls at `p`, as the bake has it.
float pool(vec2 p) {
    float d = length((p - vec2(150.0, 480.0)) * vec2(1.0, 0.85)) / 1000.0;
    float fade = (1.0 - pow(clamp((p.y - 1050.0) / 170.0, 0.0, 1.0), 1.3)) * clamp((p.y - 20.0) / 130.0, 0.0, 1.0);
    if (DAY == 0) return clamp(1.30 - d * d * 1.05, 0.16, 1.15) * fade;
    float bar = exp(-pow(((p.y - 620.0) + (p.x - 540.0) * 0.45) / 420.0, 2.0));
    return clamp(1.05 - d * d * 0.5, 0.35, 1.05) * (0.55 + 0.75 * bar) * fade;
}

// Where art place `p` lies on a sprite turned by `angle`, in the sprite's pixels.
vec2 turned(vec2 p, vec2 centre, float angle, float size) {
    vec2 q = vec2(p.x - centre.x, centre.y - p.y);
    float c = cos(angle), s = sin(angle);
    q = vec2(c * q.x + s * q.y, -s * q.x + c * q.y);
    return vec2(q.x, -q.y) + 0.5 * size;
}

float cover(vec3 sprite, vec2 p, vec2 centre, float angle) {
    if (distance(p, centre) > 0.5 * sprite.z - 1.0) return 0.0;
    return tex(sprite.xy + turned(p, centre, angle, sprite.z)).a;
}

// Lays one moving part over `c`.
void part(inout vec3 c, vec3 sprite, vec2 p, vec2 centre, float angle, float lit) {
    float radius = distance(p, centre);
    if (radius > 0.5 * sprite.z - 1.0) return;
    vec2 at = turned(p, centre, angle, sprite.z);
    vec4 one = tex(sprite.xy + at);
    if (one.a <= 0.0) return;
    vec4 two = tex(sprite.xy + vec2(sprite.z, 0.0) + at);
    vec2 nl = two.xy * 2.0 - 1.0;
    float cs = cos(angle), sn = sin(angle);
    vec3 n = vec3(cs * nl.x - sn * nl.y, sn * nl.x + cs * nl.y, sqrt(max(1.0 - dot(nl, nl), 0.05)));
    vec2 out_from = vec2(p.x - centre.x, centre.y - p.y) / max(radius, 1.0);
    float rough = two.a;
    float aniso = smoothstep(0.15, 0.3, rough);
    // the fine rings a turning tool leaves
    float k = radius * 0.55, i = floor(k);
    vec2 h = fract(sin(vec2(i, i + 1.0) * 91.7) * 4375.8);
    n = normalize(n + vec3(out_from, 0.0) * (mix(h.x, h.y, k - i) - 0.5) * 0.11 * aniso);
    vec3 lin = metal(one.rgb * one.rgb, n, vec3(-out_from.y, out_from.x, 0.0), rough, aniso, two.z * two.z, lit);
    // the flank and tip of a tooth stand toward the eye's side and catch the lamp: that edge is what reads
    lin *= (1.0 + 1.6 * smoothstep(0.30, 0.75, length(nl))) * vec3(1.14, 0.90, 0.58);
    // a face brushed in rings shows the lamp as two bright wedges that stay put while it turns
    float along_lamp = dot(out_from, vec2(-0.75, 0.66));
    lin *= mix(1.0, 0.45 + 1.5 * pow(along_lamp * along_lamp, 3.0), aniso * (1.0 - smoothstep(0.2, 0.5, length(nl))));
    // every edge turned to the lamp is a hair of light, the one turned away a line of black: teeth read one by one
    vec2 toward_lamp = normalize(vec2(L[0].x, -L[0].y));
    float open_to = clamp(one.a - tex(sprite.xy + turned(p + toward_lamp * 3.0, centre, angle, sprite.z)).a, 0.0, 1.0);
    float open_from = clamp(one.a - tex(sprite.xy + turned(p - toward_lamp * 3.0, centre, angle, sprite.z)).a, 0.0, 1.0);
    lin += E[0] * one.rgb * one.rgb * 0.30 * open_to * lit;
    lin *= 1.0 - 0.75 * open_from;
    c = c * (1.0 - one.a) + tone(lin * max(pool(p), 0.75 * step(p.y, 1050.0)) * (DAY == 1 ? 2.0 : 2.8) * depth) * one.a;
}

// A strip `half_width` wide at signed distance `d` from its middle, rounded across `side` (the way out from the coil).
void strip(inout vec3 c, float d, float half_width, vec2 side, vec3 f0, float lit, vec2 p) {
    float ink = clamp(half_width + 0.5 - abs(d), 0.0, 1.0);
    if (ink <= 0.0) return;
    float across = clamp(d / half_width, -0.95, 0.95);
    vec3 n = normalize(vec3(side * across, sqrt(1.0 - across * across)));
    c = mix(c, tone(metal(f0, n, vec3(-side.y, side.x, 0.0), 0.28, 0.85, 1.0, lit) * pool(p)), ink);
}

// The mainspring in its barrel: a long flat coil, closer at the wall. Its inner end turns with the arbor.
void mainspring(inout vec3 c, vec2 p, float lit) {
    vec2 q = vec2(p.x - BARREL.x, BARREL.y - p.y);
    float r = length(q);
    if (r < 40.0 || r > 196.0) return;
    float s = (r - 40.0) / 156.0, a = atan(q.y, q.x);
    // turns as a function of radius: open near the arbor, packed at the wall
    float turns = 12.0 * s + 12.0 * s * s * s - a / TAU;
    float pitch = 156.0 / (12.0 + 36.0 * s * s);
    float d = (fract(turns + 0.5) - 0.5) * pitch;
    c *= 0.25; // the dark of the drum
    strip(c, d, pitch * 0.34, q / r, vec3(0.34, 0.28, 0.20), max(lit, 0.7), p);
}

const float SPRING_IN = 20.0, SPRING_OUT = 76.0, SPRING_TURNS = 11.0, SPRING_END = -1.96;

// The hairspring: a flat spiral whose inner end turns with the balance, and the raised curve out to its stud.
void hairspring(inout vec3 c, vec2 p, float angle, float lit) {
    vec2 q = vec2(p.x - BAL.x, BAL.y - p.y);
    float r = length(q), a = atan(q.y, q.x);
    if (r > 100.0) return;
    vec2 side = q / max(r, 1.0);
    float pitch = (SPRING_OUT - SPRING_IN) / SPRING_TURNS;
    float t = (r - SPRING_IN) / pitch;
    if (t > -0.3 && t < SPRING_TURNS + 0.3) {
        float s = clamp(t / SPRING_TURNS, 0.0, 1.0);
        float u = t - (a - angle * (1.0 - s) - SPRING_END) / TAU;
        strip(c, (fract(u + 0.5) - 0.5) * pitch, 1.15, side, vec3(0.30, 0.31, 0.36), lit, p);
    }
    float along = (a - SPRING_END) / (-0.40 - SPRING_END);
    if (along > 0.0 && along < 1.0) {
        strip(c, r - mix(SPRING_OUT, 91.0, smoothstep(0.0, 0.7, along)), 1.5, side, vec3(0.30, 0.31, 0.36), 1.0, p);
    }
}

// How much of the arc from `from`, `span` radians, lies in pieces `wide` radians long that come every `every`.
float swept(float from, float span, float wide, float every) {
    float x0 = from + 0.5 * wide, x1 = x0 + span;
    float a = floor(x0 / every) * wide + min(mod(x0, every), wide);
    float b = floor(x1 / every) * wide + min(mod(x1, every), wide);
    return (b - a) / span;
}

// The balance, drawn from its shape so that the shutter's smear along the arc is whole: two arms, the rim and its
// timing screws. `turn` is where it stands, `arc` how far it goes while the shutter is open.
void balance(inout vec3 c, vec2 p, float turn, float arc, float lit) {
    vec2 q = vec2(p.x - BAL.x, BAL.y - p.y);
    float r = length(q), a = atan(q.y, q.x);
    if (r > 196.0) return;
    vec2 out_from = q / max(r, 1.0);
    vec3 along = vec3(-out_from.y, out_from.x, 0.0);
    float soft = max(abs(arc), 1.2 / max(r, 1.0));
    float from = a - turn - 0.5 * soft;
    float light = pool(p);

    // the arms: steel bars through the staff
    if (r < 172.0 && r > 6.0) {
        float half_width = mix(15.0, 8.0, smoothstep(20.0, 70.0, r)) + 7.0 * smoothstep(140.0, 172.0, r);
        float wide = 2.0 * asin(min(half_width / r, 0.99));
        float part_in = swept(from, soft, wide, PI);
        if (part_in > 0.0) {
            float across = clamp(sin(mod(a - turn + 0.5 * PI, PI) - 0.5 * PI) * r / half_width, -1.0, 1.0);
            float bevel = smoothstep(0.55, 1.0, abs(across)) * sign(across) * (1.0 - smoothstep(0.05, 0.3, abs(arc)));
            vec3 n = normalize(vec3(along.xy * bevel * 0.9, 1.0));
            vec3 lin = metal(vec3(0.62, 0.57, 0.48), n, vec3(out_from, 0.0), 0.34, 0.8, 1.0, lit);
            c = mix(c, tone(lin * light * (1.3 + 4.0 * min(abs(arc), 0.5))), min(part_in * (1.0 + 3.0 * min(abs(arc), 0.5)), 1.0));
        }
    }
    // the rim: a ring with a rounded edge each side, grained round
    float rim = clamp(8.0 - abs(r - 165.0), 0.0, 1.0);
    if (rim > 0.0) {
        float across = clamp((r - 165.0) / 7.5, -1.0, 1.0);
        vec3 n = normalize(vec3(out_from * across * across * across * 1.4, 1.0));
        float i = floor(r * 0.7);
        n = normalize(n + vec3(out_from, 0.0) * (fract(sin(i * 91.7) * 4375.8) - 0.5) * 0.12);
        vec3 lin = metal(vec3(0.74, 0.48, 0.24), n, along, 0.30, 0.75, 1.0, lit);
        c = mix(c, tone(lin * light), rim);
    }
    float ring = clamp(6.0 - abs(r - 175.0), 0.0, 1.0);
    if (ring > 0.0) {
        float part_in = swept(from, soft, 11.0 / 175.0, TAU / 14.0) * ring;
        float dome = clamp((r - 175.0) / 6.0, -1.0, 1.0);
        vec3 n = normalize(vec3(out_from * dome, 0.8));
        c = mix(c, tone(metal(vec3(0.80, 0.62, 0.32), n, along, 0.22, 0.2, 1.0, lit) * light), part_in);
    }
}

// Clockwork's own figures (tools/clockwork_digits.py) store twice the slope of the other looks'.
float figure(int d, vec2 at) { return 0.5 * digit_distance(d, at); }

// What the cuts' edges lay over `p`, as laid over black: the metal's light, the second lamp's, warmth, cover.
vec4 rim = vec4(0.0);

void edge(int n, vec2 at, float seen) {
    at += 0.5 * CUT;
    if (at.x <= 0.5 || at.y <= 0.5 || at.x >= CUT.x - 0.5 || at.y >= CUT.y - 0.5) return;
    vec4 one = tex(vec2(float(n) * CUT.x, CUT_TOP) + at) * seen;
    rim = one + rim * (1.0 - one.a);
}

// How far inside the cut of the time `p` is, art pixels; negative on the plate. The digits are `high` tall.
float cut(vec2 p, vec4 box) {
    float high = box.y, far = -60.0;
    if (high <= 0.0) return far;
    float cell_h = high * CELL.y / 134.0, cell_w = cell_h * CELL.x / CELL.y; // the figure is 134 texels tall
    // (a hair of plate stays between any two figures: their milled edges are up to 0.62 high wide)
    float step_x = high * 0.645, colon = high * 0.23;
    float wear = high / HIGH; // art pixels to one of the edge's picture
    for (int i = 0; i < 4; i++) {
        float x = box.x + step_x * (float(i) - 1.5) + colon * (i < 2 ? -0.5 : 0.5);
        vec2 at = (p - vec2(x, CLOCK.y)) / vec2(cell_w, cell_h) + 0.5;
        if (at.x <= 0.0 || at.x >= 1.0 || at.y <= 0.0 || at.y >= 1.0) continue;
        int shift = 12 - 4 * i;
        int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
        float d;
        vec2 of_cut = (p - vec2(x, CLOCK.y)) / wear;
        if (now == before || f.digits.z >= 0.8) {
            d = figure(now, at) * cell_w / CELL.x;
            edge(now, of_cut, 1.0);
        } else {
            // 560 ms: falls, overshoots a hair, and settles, as a sprung jumper does
            float t = f.digits.z / 0.8 - 1.0;
            float gone = 1.0 + 2.2 * t * t * t + 1.2 * t * t;
            float slide = gone * 1.12;
            d = max(figure(now, at + vec2(0.0, 1.12 - slide)), figure(before, at - vec2(0.0, slide)))
                * cell_w / CELL.x;
            float open = high * 0.53 - abs(p.y - CLOCK.y); // the window the figure slides in
            d = min(d, open);
            float seen = clamp(open / 6.0 + 1.0, 0.0, 1.0);
            edge(before, of_cut - vec2(0.0, slide * cell_h / wear), seen);
            edge(now, of_cut + vec2(0.0, (1.12 - slide) * cell_h / wear), seen);
        }
        far = max(far, d);
    }
    for (int i = 0; i < 2; i++) {
        vec2 dot_at = vec2(box.x, CLOCK.y + high * (i == 0 ? -0.19 : 0.19));
        far = max(far, high * 0.068 - length(p - dot_at));
    }
    edge(10, (p - vec2(box.x, CLOCK.y)) / wear, 1.0);
    return far;
}

float grain(vec2 p) {
    vec2 i = floor(p), f2 = fract(p);
    f2 = f2 * f2 * (3.0 - 2.0 * f2);
    vec4 h = fract(sin(vec4(dot(i, vec2(127.1, 311.7)), dot(i + vec2(1.0, 0.0), vec2(127.1, 311.7)),
        dot(i + vec2(0.0, 1.0), vec2(127.1, 311.7)), dot(i + 1.0, vec2(127.1, 311.7)))) * 43758.5453);
    return mix(mix(h.x, h.y, f2.x), mix(h.z, h.w, f2.x), f2.y);
}

// The polished chamfer round the balance's window, in the plate's own metal (the time's cuts have pictures of their
// own, `edges`). `d` is how far inside the cut (negative on the plate), `in_way` the
// way into the cut, y up.
void bevel(inout vec3 c, vec2 p, float d, vec2 in_way) {
    const float WIDE = 16.0;
    d += 0.4 * (grain(p / 5.0 + 9.0) - 0.5);
    if (d < -WIDE - 6.0 || d > 0.5) return;
    float face = dot(in_way, vec2(-0.75, 0.66)); // 1: a slope that looks away from the lamp's side, at the eye's glance
    float near = length((p - vec2(50.0, 560.0)) * vec2(1.0, 0.85)) / 520.0;
    float reach = 0.62 + 1.1 * exp(-near * near);
    float t = clamp((d + WIDE) / WIDE, 0.0, 1.0); // 0 the outer corner, 1 the lip
    float slow = grain(p / 46.0), mid = grain(p / 11.0 + 3.0), fine = grain(p / 2.3 + 21.0);
    float lit = 0.17 + 0.10 * smoothstep(-0.6, 0.7, face) + 0.90 * pow(max(face, 0.0), 3.0) + 0.20 * pow(max(-face, 0.0), 3.0);
    lit *= reach * (0.55 + 0.90 * slow);
    // a rounded polish mirrors the dark room along its middle and the lamp at its corners
    lit *= 1.0 - 0.42 * smoothstep(0.12, 0.42, t) * (1.0 - smoothstep(0.55, 0.92, t));
    // the cutter's fine lines, and nicks
    lit *= 0.80 + 0.40 * grain(vec2(d * 0.9, (p.x + p.y) * 0.014));
    lit *= 1.0 - 0.45 * smoothstep(0.76, 0.90, grain(p / 3.0 + 57.0));
    lit = max(lit, 0.15);
    float outer = clamp(1.7 - abs(d + WIDE - 1.3), 0.0, 1.0), lip = clamp(1.4 - abs(d + 1.1), 0.0, 1.0);
    lit += outer * reach * (0.10 + 0.50 * max(face + 0.3, 0.0)) * (0.3 + 1.4 * mid);
    lit += lip * reach * (0.10 + 0.30 * max(-face + 0.2, 0.0)) * (0.3 + 1.4 * slow);
    // where the polish throws the lamp straight back: short blazes
    lit += 2.2 * reach * smoothstep(0.66, 0.90, mid) * smoothstep(0.35, 0.85, fine) * max(outer, lip) * max(abs(face), 0.3);
    vec3 metal_colour = DAY == 0 ? mix(vec3(1.0, 0.68, 0.38), vec3(1.0, 0.88, 0.70), smoothstep(0.5, 1.6, lit))
                                 : vec3(0.92, 0.90, 0.88);
    if (DAY == 1) lit = lit * 1.1 + 0.04;
    float slope = clamp(d + WIDE + 0.5, 0.0, 1.0) * clamp(0.5 - d, 0.0, 1.0);
    // a black seam where the coating ends
    c *= 1.0 - 0.8 * exp(-pow(d + WIDE + 1.8, 2.0) / 2.0);
    c = mix(c, tone(metal_colour * lit), slope);
    // the lamp's bloom about the brightest of it
    c += metal_colour * 0.10 * max(reach - 0.95, 0.0) * max(face, 0.0) * exp(-pow(d + WIDE, 2.0) / 30.0);
}

// The few places the lamp finds, deep under the plate: a wheel's arc, a jewel. Art place, reach.
float found(vec2 p) {
    const vec3 AT[11] = vec3[](vec3(130.0, 672.0, 62.0), vec3(142.0, 868.0, 46.0), vec3(318.0, 790.0, 48.0),
        vec3(408.0, 668.0, 58.0), vec3(420.0, 902.0, 40.0), vec3(742.0, 662.0, 80.0), vec3(690.0, 915.0, 58.0),
        vec3(540.0, 718.0, 30.0), vec3(948.0, 655.0, 66.0), vec3(955.0, 795.0, 46.0), vec3(880.0, 940.0, 40.0));
    float sum = 0.0;
    for (int i = 0; i < 11; i++) {
        vec2 q = (p - AT[i].xy) / AT[i].z;
        sum += exp(-dot(q, q) * dot(q, q));
    }
    return min(sum, 1.0);
}

// What the openings show of the movement, lit from within: brightest where the lamp finds a wheel or a stone.
vec3 deep(vec3 c, vec2 p) {
    float light = found(p);
    // a stone is deep red, not a lamp
    float red = smoothstep(1.6, 2.8, c.r / max(c.g, 0.02)) * smoothstep(0.08, 0.20, c.r);
    c = mix(c, c * c.r * vec3(1.0, 0.45, 0.7), red);
    c = mix(c, c * c * (3.0 - 2.0 * min(c, 1.0)), 0.55); // dark between, bright where lit
    c *= mix(DAY == 0 ? 1.15 : 1.35, 2.0, light);
    float top = max(max(c.r, c.g), max(c.b, 1e-4));
    const float FROM = 0.55, MOST = 0.92;
    float held = top <= FROM ? top : FROM + (MOST - FROM) * (1.0 - exp((FROM - top) / (MOST - FROM)));
    return c * (held / top);
}

// Lays the cuts' edges, lit by the plate's lamp: dimmer the further from it, and with a gleam that runs along them as
// the phone tilts.
void edges(inout vec3 c, vec2 p, vec2 drift) {
    float cover_of = rim.a;
    vec2 to_lamp = (p - vec2(60.0, 560.0)) * vec2(1.0, 0.85) / 760.0;
    float reach = 0.62 + 0.62 * exp(-dot(to_lamp, to_lamp));
    float run = (p.x * 0.75 + p.y * 0.66) / 260.0 + drift.x * 0.09 - drift.y * 0.07;
    float gleam = 0.18 + 0.9 * pow(0.5 + 0.5 * sin(run * 2.3), 6.0);
    float warm = rim.b / max(rim.a, 0.001);
    if (DAY == 1) warm *= 0.45;
    vec3 tint = vec3(1.0, 1.0 - 0.46 * warm, 1.0 - min(warm, 0.92));
    vec3 lit = tint * (rim.r / dot(tint, vec3(0.3, 0.55, 0.15))) * reach * (DAY == 0 ? 1.0 : 1.18);
    lit += vec3(1.0, 0.90, 0.72) * rim.g * gleam * reach;
    c = c * (1.0 - cover_of) + lit;
}

// The movement under the plate, as it shows at art place `p`; `drift` is how a tilt moves its depths.
vec3 movement(vec2 p, vec2 drift) {
    float beat = f.own[0].x, part_of = clamp(f.own[0].y / 0.16, 0.0, 1.0);
    float eased = part_of * part_of * (3.0 - 2.0 * part_of);
    // each wheel's place from the train's ratios; the constants set tooth into space (clockwork_train.mesh_phase)
    float t_barrel = -TAU * (mod(beat, 144000.0) + eased) / 144000.0;
    float t_centre = -0.0038 + TAU * (mod(beat, 18000.0) + eased) / 18000.0;
    float t_third = -1.43 - TAU * (mod(beat, 2250.0) + eased) / 2250.0;
    float t_fourth = 2.9436 + TAU * (mod(beat, 300.0) + eased) / 300.0;
    float t_escape = 1.7817 - TAU * (mod(beat, 30.0) + eased) / 30.0;
    float fork = (mod(beat, 2.0) < 0.5 ? 1.0 : -1.0) * (1.0 - 2.0 * eased) * -0.13;
    float phase = PI * (mod(beat, 2.0) + f.own[0].y);
    float swing = 4.5 * sin(phase);
    float speed = 4.5 * PI * 5.0 * cos(phase);
    if (f.counts.z > 0.5) { swing = 2.2; speed = 0.0; }
    // a shutter of 1/30 s, a frame at rest; held short of the sweep where the arms would thin to nothing
    float arc = clamp(speed / 30.0, -0.55, 0.55);
    vec2 flat_p = p;
    vec2 to_key = vec2(L[0].x, -L[0].y) / L[0].z; // art pixels of offset for a pixel of height
    vec3 c = still(0, p - drift * 1.4).rgb;
    p -= drift;
    // the shadows of what turns above the main plate
    float shade = 0.0;
    const vec2 SOFT[4] = vec2[](vec2(3.0, 1.0), vec2(-1.0, 3.0), vec2(-3.0, -1.0), vec2(1.0, -3.0));
    for (int i = 0; i < 4; i++) {
        vec2 s = p + to_key * 30.0 + 2.6 * SOFT[i];
        shade += 0.25 * max(max(cover(S_BARREL, s, BARREL, t_barrel), cover(S_CENTRE, s, CENTRE, t_centre)),
            max(cover(S_THIRD, s, THIRD, t_third), cover(S_FOURTH, s, FOURTH, t_fourth)));
    }
    c *= 1.0 - (DAY == 0 ? 0.75 : 0.60) * shade;
    // what the bridges keep off the key lamp
    float lit = 1.0 - 0.85 * still(1, p + to_key * 40.0).a;

    // the movers from the deepest up: one loop with a count the compiler can't see, so `part` is built once
    float wound = f.own[2].x;
    float t_big = 0.5 * wound - t_centre * 56.0 / 46.0;
    vec2 wa[2] = vec2[](vec2(96.0, 700.0), vec2(968.0, 692.0)), wb[2] = vec2[](vec2(146.0, 841.0), vec2(928.0, 837.0));
    float way0 = atan(wa[0].y - wb[0].y, wb[0].x - wa[0].x), way1 = atan(wa[1].y - wb[1].y, wb[1].x - wa[1].x);
    vec3 sprite[11] = vec3[](S_WIND36, S_WIND24, S_WIND36, S_WIND24, S_BARREL, S_BIG, S_CENTRE, S_THIRD, S_FOURTH,
        S_ESCAPE, S_PALLET);
    vec2 at[11] = vec2[](wa[0], wb[0], wa[1], wb[1], BARREL, GREAT, CENTRE, THIRD, FOURTH, ESCAPE, PALLET);
    float turn[11] = float[](way0 + wound, way0 + PI + PI / 16.0 - 1.5 * wound, way1 + wound,
        way1 + PI + PI / 16.0 - 1.5 * wound, t_barrel, t_big, t_centre, t_third, t_fourth, t_escape, fork);
    // how deep light gets; how far down and how dark its shadow on what lies below
    const float GETS[11] = float[](1.0, 1.0, 1.0, 1.0, 1.15, 1.0, 0.85, 1.0, 1.0, 0.45, 0.45);
    const vec2 CAST[11] = vec2[](vec2(0.0), vec2(0.0), vec2(0.0), vec2(0.0), vec2(0.0), vec2(26.0, 0.7), vec2(20.0, 0.6),
        vec2(18.0, 0.6), vec2(14.0, 0.6), vec2(0.0), vec2(0.0));
    int parts = int(f.own[2].y);
    for (int i = 0; i < parts; i++) {
        if (i == 4) mainspring(c, p, lit);
        if (CAST[i].y > 0.0) c *= 1.0 - CAST[i].y * cover(sprite[i], p + to_key * CAST[i].x, at[i], turn[i]);
        depth = GETS[i];
        part(c, sprite[i], p, at[i], turn[i], lit);
    }
    depth = 0.45;
    float under = length(p + to_key * 24.0 - BAL);
    c *= 1.0 - 0.4 * clamp(9.0 - abs(under - 166.0), 0.0, 1.0);
    balance(c, p, swing, arc, lit);
    hairspring(c, p, swing, lit);

    p = flat_p;
    vec4 top = still(1, p - drift * 0.45);
    if (top.a > 0.9 && top.r < top.g * 1.7) {
        vec2 q = p - drift * 0.45;
        float band = fract((q.x * 0.82 + q.y * 0.57) / 30.0 + drift.x * 0.035 + drift.y * 0.02);
        top.rgb *= 0.78 + 0.44 * smoothstep(0.0, 0.7, band) * (1.0 - smoothstep(0.85, 1.0, band));
    }
    c = mix(c, top.rgb, top.a);
    // Red is for what needs the owner: at rest every stone is a dark smoky one.
    float ruby = smoothstep(1.6, 2.6, c.r / max(c.g, 0.02)) * smoothstep(0.06, 0.16, c.r);
    c = mix(c, vec3(dot(c, vec3(0.30, 0.55, 0.15))) * vec3(1.05, 0.95, 0.82), ruby);
    if (f.mood.x > 0.004) {
        float r = length(p - drift - BAL);
        float breathe = f.counts.z > 0.5 ? 1.0 : 0.8 + 0.2 * sin(f.screen.z * 2.6);
        float stone = 1.0 - smoothstep(10.0, 19.0, r);
        vec3 glow = vec3(1.0, 0.05, 0.08) * stone + vec3(0.75, 0.02, 0.05) * exp(-r * r / 2600.0) * 0.8;
        c += glow * f.mood.x * breathe * (1.0 - 0.6 * smoothstep(0.0, 6.0, r - 19.0) * (1.0 - exp(-r / 40.0)));
    }

    return c;
}

void main() {
    lamps();
    float scale = f.screen.x / ART.x;
    vec4 clock = f.own[1];
    vec2 middle = (clock.xy + 0.5 * clock.zw) * f.screen.xy;
    vec2 p = (gl_FragCoord.xy - middle) / scale + CLOCK;
    if (p.y >= ART.y || p.y <= 0.0) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    // the digits' height and their middle, in art pixels
    float high = 0.0;
    if (f.clock.z > 0.0) high = min(clock.w * f.screen.y, clock.z * f.screen.x / 2.70) / scale;
    vec4 box = vec4(CLOCK.x, high, 0.0, 0.0);
    // below the fall into black only the screw keeps its light
    if (p.y >= 1208.0 && distance(p, SEAT) >= 68.0) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    vec2 flat_p = p;
    // depth: a tilt or a swipe moves what lies deeper further under the plate; calm holds it all still
    vec2 drift = f.counts.z > 0.5 ? vec2(0.0) : vec2(f.mood.z * 16.0 - f.mood.y * 14.0, -f.mood.w * 16.0);


    // the plate, and the time cut through it
    float d = high > 0.0 ? cut(p, box) : -60.0;
    vec4 plate = still(2, p);
    float round_window = WINDOW_R - distance(p, BAL);
    // Where the plate is whole and away from the cuts, nothing under it is seen, so none of it is worked out.
    float over = plate.a * clamp(0.5 - (d + 7.0) * scale, 0.0, 1.0);
    vec3 c = plate.rgb;
    if (over < 1.0 || d > -10.0) {
        c = movement(p, drift);
        if (d > -10.0) c = deep(c, p - drift) * (d > 0.0 ? 1.0 : 0.6);
        // (the plate ends under the chamfer's middle)
        c = mix(c, plate.rgb, over);
    }
    if (rim.a > 0.0) edges(c, p, drift);
    if (round_window > -18.0 && round_window < 0.5 && d < -14.0) {
        bevel(c, p, min(round_window * 1.6, 0.6), normalize(vec2(BAL.x - p.x, p.y - BAL.y)));
    }
    // where Bloody stands: the lamp throws his shadow down and to the right
    if (f.pet.w > 0.001) {
        vec2 foot = (gl_FragCoord.xy - vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y)) / max(f.pet.y * f.screen.y, 1.0);
        foot -= vec2(0.10, 0.0);
        c *= 1.0 - 0.75 * f.pet.w * exp(-dot(foot * vec2(2.2, 12.0), foot * vec2(2.2, 12.0)));
    }
    // one long smooth fall into true black under the figures, over before the picture ends; the screw keeps its own light
    float fall = pow(1.0 - smoothstep(1000.0, 1208.0, flat_p.y), 1.5);
    c *= max(fall, 1.0 - smoothstep(52.0, 68.0, distance(flat_p, SEAT))) * f.own[2].z;
    // a dither, so that the long falls into black don't band
    c += (fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(0.0671, 0.0058)))) - 0.5) / 255.0 * step(0.004, c);
    // black at the middle of the ease between day and dark, where the art changes
    colour = vec4(c * min(abs(f.who.w * 2.0 - 1.0), 1.0), 1.0);
}
