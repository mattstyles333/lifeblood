#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"

// Inside: the phone's own mainboard. The still board is path-traced (board.py, bake.py) with its lights apart, so here
// they are tinted and moved; the time is its plating, the signals are light under the solder mask, and both throw light
// on what stands beside them. All places are art pixels, 1080 wide, y down, 30 to the millimetre.
// own[0]: day, the art's shift down, lean x, lean y. own[1]: seconds, needs you 0..1, the minute's change 0..1 (1 done).
// own[1].w: a clock is shown. own[2]: lamp a, lamp b, where the light pools (art px). own[3].w: how bright the board
// is behind a page. own[3..15]: the signals, as inside.blood says.
layout(location = 0) out vec4 colour;
// For own[5..15], from inside_0.vert: no table of routes is read per pixel.
layout(location = 0) flat in uvec4 route[11];     // the head's place, the route's length, the pads it starts and ends at
layout(location = 11) flat in uvec4 route_box[3];  // a signal a component: where its head's light can fall

// True in the pipeline the host draws with while the board is quiet (`inside_quiet` in host/stage.c, the same test as
// `signals` returns early on): the signals are compiled out, and with them most of the registers.
layout(constant_id = 0) const bool QUIET = false;

const vec2 ATLAS = vec2(2160.0, 4720.0);
const float DAY_Y = 3280.0; // the day's own light; the rest of the atlas is shared
const vec2 ART = vec2(1080.0, 1440.0);
const float GOLD_Y0 = 580.0;
const float ZOOM = 1.2;
const vec2 WIN = vec2(90.0, 70.0);
const float FIGURE = 0.88; // the figures' size against their 200 x 290 cell
const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
const vec2 LED = vec2(800.0, 966.0);
const vec2 PERCH = vec2(908.0, 970.0); // the lid Bloody stands on: the light does not die away there
const vec3 LENS[2] = vec3[](vec3(150.0, 196.0, 72.0), vec3(322.0, 198.0, 42.0));
const vec2 GLYPH_CELL = vec2(108.0, 153.0);
const float RISE = 10.0; // art px a part moves for each mm it stands, at full lean
const vec4 SOC = vec4(500.0, 918.0, 770.0, 1188.0);
const vec4 CODEC = vec4(390.0, 380.0, 520.0, 492.0);

int DAY;

vec2 texel(vec2 p) { // the baked window's texture px for an art place
    return (p - WIN) * ZOOM;
}

vec4 layer(vec2 origin, vec2 p) {
    return textureLod(baked, (origin + clamp(texel(p), vec2(0.5), ART - 0.5)) / ATLAS, 0.0);
}

vec3 tone(vec3 c) {
    c = max(c, 0.0);
    return pow(clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0), vec3(1.0 / 2.2));
}

float pool(vec2 p, vec2 at, vec2 size) {
    vec2 d = (p - at) / size;
    return exp(-dot(d, d));
}

// The three baked lights of a texel, tinted, moved and pooled: what a white surface there would give off.
vec3 lit(vec3 baked3, vec2 p) {
    vec3 l = baked3 * baked3 * 4.0;
    vec2 at = f.own[2].zw;
    if (DAY == 0) {
        float room = 0.16 + 0.80 * pool(p, at + vec2(60.0, 200.0), vec2(520.0, 660.0));
        return vec3(0.86, 0.90, 1.0) * l.r * room * 0.95
             + vec3(1.0, 0.70, 0.42) * l.g * f.own[2].x * (0.10 + 2.6 * pool(p, at, vec2(520.0, 640.0)))
             + vec3(0.66, 0.78, 1.0) * l.b * f.own[2].y * (0.02 + 0.55 * pool(p, vec2(1180.0, 1060.0) - (at - 400.0) * 0.6, vec2(520.0, 520.0)));
    }
    // by day: the room, the window's cool light from the left, a little warm off the bench
    return vec3(0.88, 0.93, 1.0) * l.r * 0.40
         + vec3(0.76, 0.87, 1.0) * l.g * f.own[2].x * (0.10 + 1.0 * pool(p, vec2(60.0, at.y), vec2(560.0, 900.0)))
         + vec3(1.0, 0.86, 0.66) * l.b * f.own[2].y * 0.22;
}

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5);
}

float noise2(vec2 p) {
    vec2 i = floor(p), k = fract(p);
    k = k * k * (3.0 - 2.0 * k);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), k.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), k.x), k.y);
}

// a sparse field of short hair scratches at one angle
float scratch(vec2 p, float angle, float cell) {
    vec2 r = mat2(cos(angle), -sin(angle), sin(angle), cos(angle)) * p;
    vec2 i = floor(r / vec2(cell * 3.0, cell)), k = r / vec2(cell * 3.0, cell) - i;
    if (hash(i) < 0.55) return 0.0;
    float y = 0.2 + 0.6 * hash(i + 3.0) + (k.x - 0.5) * 0.15 * (hash(i + 5.0) - 0.5);
    return (1.0 - smoothstep(0.2, 0.9, abs(k.y - y) * cell)) * (1.0 - smoothstep(0.15, 0.5, abs(k.x - 0.5))) * hash(i + 9.0);
}

// ---- the time

float glyph(int d, vec2 q) { // signed distance in art px, positive inside; q from the glyph's 200 x 290 corner
    if (d > 9 || q.x < -8.0 || q.y < -8.0 || q.x > 208.0 || q.y > 298.0) return -20.0;
    vec2 in_cell = clamp((q + 8.0) * 0.5, vec2(0.5), GLYPH_CELL - 0.5);
    vec2 from = vec2(1080.0, 2880.0) + vec2(float(d % 5), float(d / 5)) * GLYPH_CELL;
    return (textureLod(baked, (from + in_cell) / ATLAS, 0.0).r * 255.0 - 128.0) / 127.0 * 20.0;
}

const float LEFT[4] = float[](123.0, 319.0, 585.0, 781.0);
const float TOP = 592.0;

// The plating at p: distance inside it, and how much it is energised (0 dark, 1 lit, above 1 the front passing).
vec2 plating(vec2 p) {
    vec2 best = vec2(24.0 - min(length(p - vec2(540.0, 672.0)), length(p - vec2(540.0, 768.0))), 1.0);
    float z = f.own[1].z;
    for (int i = 0; i < 4; i++) {
        vec2 q = (p - vec2(LEFT[i], TOP)) / FIGURE;
        if (q.x < -8.0 || q.x > 208.0) continue;
        int shift = 12 - 4 * i;
        int now = (int(f.digits.x) >> shift) & 15, before = (int(f.digits.y) >> shift) & 15;
        if (now == before || z >= 1.0) return vec2(glyph(now, q) * FIGURE, 1.0);
        float up = clamp((290.0 - q.y) / 290.0, 0.0, 1.0); // 0 at the foot, where its feed comes in
        float off = z / 0.42, on = (z - 0.38) / 0.52;
        float d_old = glyph(before, q) * FIGURE, d_new = glyph(now, q) * FIGURE;
        float old_left = smoothstep(off - 0.06, off + 0.02, up);
        float new_in = smoothstep(up - 0.02, up + 0.06, on);
        float front = exp(-abs(on - up) * 14.0) * step(0.0, on) * (1.0 - smoothstep(0.9, 1.0, z));
        if (d_new > -6.0 && new_in > 0.0 && d_new >= d_old * old_left - 20.0 * (1.0 - old_left))
            return vec2(d_new, new_in + 1.4 * front);
        return vec2(d_old, old_left);
    }
    return best;
}

// Gold plate 0.1 mm proud of the mask: a rounded edge, a fine grain, and the lamp's soft image in it, which slides
// as the view leans. `light` is what reaches it (the bake, so neighbours still shade it).
vec3 plate(vec2 q, float d, vec2 outward, vec2 lean, float light) {
    float tilt = 1.25 * pow(1.0 - clamp(d / 6.0, 0.0, 1.0), 1.4);
    vec2 grain = vec2(noise2(q * 0.6), noise2(q * 0.6 + 31.0)) - 0.5;
    vec3 n = normalize(vec3(outward * sin(tilt) + grain * 0.035, cos(tilt)));
    vec3 r = vec3(2.0 * n.z * n.xy, 2.0 * n.z * n.z - 1.0);
    // where on the room this part of the plate looks: across the board, turned by its slope and by the lean
    float u = dot((q - vec2(540.0, 720.0)) / 640.0 + r.xy * 0.9 - lean * 0.75, vec2(0.46, 0.89));
    float env = 0.20 + 0.95 * exp(-pow((u + 0.30) / 0.30, 2.0)) + 0.50 * exp(-pow((u - 0.48) / 0.15, 2.0));
    vec3 lamp = normalize(vec3(-0.55, -0.65, 0.52));
    float key = pow(max(dot(r, lamp), 0.0), 12.0);
    vec3 gold = mix(vec3(0.80, 0.36, 0.055), vec3(1.0, 0.68, 0.27), smoothstep(0.15, 0.85, env));
    vec3 c = gold * env * 0.92 + vec3(1.0, 0.90, 0.68) * (max(env - 0.82, 0.0) * 1.0 + key * 1.3);
    float hair = max(scratch(q, 0.45, 19.0), scratch(q, -1.05, 31.0));
    c *= (0.975 + 0.05 * noise2(q * 0.9)) * (1.0 + 0.16 * hair);
    // the side of the edge that looks away from the lamp goes dark amber
    c *= 1.0 - 0.7 * sin(tilt) * max(-dot(outward, normalize(lamp.xy)), 0.0);
    return c * light;
}

// ---- signals

const vec3 AMBER = vec3(1.0, 0.50, 0.14);
const vec3 WARM = vec3(1.0, 0.86, 0.60);

float box_in(vec2 p, vec4 box) { // distance inside a box, below zero outside
    vec2 d = min(p - box.xy, box.zw - p);
    return min(d.x, d.y);
}

// What the signals give at a texel: xyz the light under the mask (seen through it along the run), and what it throws
// on whatever stands there.
void signals(vec2 q, vec2 p, vec3 albedo, vec3 n, float height, inout vec3 c) {
    // most frames nothing runs, charges, plays or works: then the board has no light of its own to add
    if (QUIET) return;
    int used = int(route_box[2].w);
    if (used == 0 && f.own[3].x <= 0.0 && f.own[3].z <= 0.0 && f.own[4].x <= 0.0 && f.own[4].y <= 0.0) return;
    vec4 way = texelFetch(baked, ivec2(vec2(1080.0, 1440.0) + clamp(texel(q), vec2(0.0), ART - 1.0)), 0);
    int group = int(way.r * 255.0 + 0.5) - 1;
    float along = floor(way.g * 255.0 + 0.5) * 256.0 + floor(way.b * 255.0 + 0.5);
    float off = way.a * 255.0 / 8.0; // texels from the run's middle
    // under a part the light is hidden
    float open = 1.0 - smoothstep(0.20, 0.45, height / 30.0);
    float core = (1.0 - smoothstep(1.6, 3.4, off)) * open;
    float soft = exp(-off * off / 90.0) * open;
    float gold = smoothstep(0.04, 0.30, albedo.r - albedo.b);
    float amber = 0.0, hot = 0.0;
    vec3 spill = vec3(0.0);
    for (int i = 0; i < used; i++) {
        vec4 pulse = f.own[5 + i];
        if (pulse.z <= 0.0) continue;
        uvec4 way = route[i];
        float long_ = uintBitsToFloat(way.y), head = pulse.y * long_, back = pulse.w < 0.0 ? -1.0 : 1.0, tail = abs(pulse.w);
        if (int(pulse.x) == group) {
            float behind = (head - along) * back;
            float run = behind >= 0.0 ? exp(-behind / tail) : exp(behind / 7.0);
            amber += pulse.z * run;
            hot += pulse.z * exp(-behind * behind / 420.0);
        }
        // it starts at one pad and ends at another: each flares as it leaves and as it arrives
        float left = back > 0.0 ? head : long_ - head, gone = left - long_;
        vec4 ends = vec4(way.z & 0xffffu, way.z >> 16, way.w & 0xffffu, way.w >> 16) / 10.0 - 1024.0;
        vec2 from = p - ends.xy, to_end = p - ends.zw;
        float d2 = dot(from, from);
        if (d2 < 3600.0 && left > -20.0) {
            float flare = exp(-max(left, 0.0) / 60.0);
            if (flare > 0.01) spill += AMBER * pulse.z * flare * open * (exp(-d2 / 110.0) * (0.25 + gold) + 0.06 * exp(-d2 / 700.0));
        }
        d2 = dot(to_end, to_end);
        if (d2 < 3600.0 && gone > -15.0) {
            float flare = exp(-max(gone, 0.0) / 120.0);
            if (flare > 0.01) spill += AMBER * pulse.z * flare * open * (exp(-d2 / 110.0) * (0.25 + gold) + 0.06 * exp(-d2 / 700.0));
        }
        vec4 reach = unpackUnorm4x8(route_box[i / 4][i % 4]) * 4096.0 - 1024.0;
        if (any(lessThan(p, reach.xy)) || any(greaterThan(p, reach.zw))) continue;
        vec2 at = unpackUnorm2x16(way.x) * 4096.0 - 1024.0;
        vec3 to = vec3(at - p, 14.0 - height);
        float far = dot(to, to);
        if (far > 150.0 * 150.0) continue;
        float facing = max(dot(n, to * inversesqrt(far)), 0.0);
        float near = pulse.z * (1.0 - smoothstep(90.0, 150.0, sqrt(far)));
        spill += AMBER * near * (facing / (1.0 + far / 260.0) * (albedo * 3.2 + 0.02) + gold * albedo * 2.2 * exp(-far / 2500.0));
    }
    // the supply: a slow stream of soft swells from the foot to the battery's connector; low, a faint steady glow
    if (group == 4 && (f.own[3].x > 0.0 || f.own[3].z > 0.0)) {
        float swell = pow(0.5 + 0.5 * cos((along - f.own[3].y) * 0.035), 4.0);
        amber += f.own[3].x * (0.22 + 0.95 * swell) + f.own[3].z * 0.26;
        hot += f.own[3].x * pow(swell, 4.0) * 0.45;
    }
    if (group == 5) amber += f.own[4].x * 0.75;
    c += AMBER * amber * (core * 0.95 + soft * 0.22 + gold * soft * albedo.r * 1.6) + WARM * hot * (core * 1.2 + soft * 0.10);
    c += spill;
    // the codec breathes with what plays
    float chip = box_in(q, CODEC);
    if (f.own[4].x > 0.0 && chip > -60.0) c += AMBER * f.own[4].x * (0.05 * exp(-chip * chip / 180.0) + 0.012 * exp(-max(-chip, 0.0) / 20.0)) * (0.3 + albedo * 6.0);
    // the processor's edge pins shimmer while it works
    float ring = box_in(q, SOC);
    if (f.own[4].y > 0.0 && ring > -6.0 && ring < 26.0) {
        float round_ = q.x + q.y * 1.7;
        float spark = pow(noise2(vec2(round_ / 13.0, f.own[1].x * 3.2)), 3.0);
        c += mix(AMBER, WARM, spark) * f.own[4].y * spark * (gold * 2.2 + 0.015) * smoothstep(-6.0, 2.0, ring);
    }
}

void main() {
    DAY = int(f.own[0].x);
    float scale = f.screen.x / ART.x;
    vec2 screen = gl_FragCoord.xy / scale;
    vec2 p = vec2(540.0, 720.0) + (screen - vec2(540.0, f.own[0].y)) / ZOOM;
    if (p.y >= WIN.y + ART.y / ZOOM) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    if (DAY != 0 && p.y >= 1190.0) { // by day the board has fallen into black
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    // what stands higher moves further as the view leans
    vec2 lean = f.own[0].zw;
    vec2 q = p;
    float sway = length(lean);
    if (sway * 2.6 * RISE > 1.0) {
        int steps = int(clamp(sway * 9.0, 2.0, 8.0));
        float step_ = 2.6 / float(steps), h = 2.6, over = -1.0;
        for (int i = 0; i <= steps; i++) {
            float under = textureLod(baked, (vec2(1080.0, 0.0) + clamp(texel(p - lean * h * RISE), vec2(0.5), ART - 0.5)) / ATLAS, 0.0).r * 4.0 - h;
            if (under >= 0.0) {
                if (i > 0) h += step_ * under / max(under - over, 0.001);
                break;
            }
            over = under;
            h = max(h - step_, 0.0);
        }
        q = p - lean * h * RISE;
    }
    vec4 geo = layer(vec2(1080.0, 0.0), q);
    // Where the light has ended and nothing below adds any back, the pixel is black.
    float edge = 0.0;
    if (DAY == 0) {
        if (geo.a <= 0.0) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
        if (p.y > 690.0) {
            edge = 940.0 + 80.0 * pool(vec2(p.x, 0.0), vec2(f.own[2].z + 80.0, 0.0), vec2(380.0, 1.0))
                 + 150.0 * (noise2(p / 170.0) - 0.5) + 60.0 * (noise2(p / 55.0) - 0.5) + geo.r * 4.0 * 30.0 * 0.7;
            if (p.y >= edge + 130.0 && pool(p, PERCH, vec2(130.0, 90.0)) < 1e-5) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
        }
    }
    vec4 albedo_at = layer(vec2(0.0), q);
    vec3 albedo = albedo_at.rgb * albedo_at.rgb;
    float height = geo.r * 4.0 * 30.0; // art px
    vec3 n = vec3(geo.gb * 2.0 - 1.0, 0.0);
    n.z = sqrt(max(1.0 - dot(n.xy, n.xy), 0.05));
    n.y = -n.y; // into the art's y down
    vec3 chroma = min(albedo / max(dot(albedo, LUMA), 0.0005), vec3(2.6));
    chroma = mix(vec3(1.0), chroma, clamp(dot(albedo, LUMA) * 25.0 + 0.25, 0.0, 1.0));
    vec3 c = chroma * lit(layer(vec2(0.0, DAY == 0 ? 1440.0 : DAY_Y), q).rgb, p);

    // metal that stands up catches a strip of the room, which slides over it as the view leans
    float bright = dot(albedo, LUMA), mm = height / 30.0;
    if (mm > 0.25 && bright > 0.10) {
        float u = dot(p, vec2(0.80, 0.60)) - 620.0 + (lean.x + 0.5 * lean.y) * (420.0 + 160.0 * mm);
        float strip = exp(-pow(u / 70.0, 2.0)) + 0.6 * exp(-pow((u - 330.0) / 40.0, 2.0));
        c += vec3(1.0, 0.86, 0.66) * albedo * strip * dot(c, LUMA) / bright * 0.9 * smoothstep(0.10, 0.25, bright);
    }

    // the time: raised gold plate
    float kept = 0.0;
    if (f.own[1].w > 0.5 && q.y > 572.0 && q.y < 884.0 && mm < 0.5) {
        vec2 ink = plating(q);
        float d = ink.x;
        float cover = clamp(d + 0.5, 0.0, 1.0);
        kept = cover;
        // its contact shadow, down and to the right of the lamp's side
        if (cover < 1.0) {
            float cast_ = plating(q - vec2(4.0, 6.0)).x;
            c *= 1.0 - (1.0 - cover) * (0.80 * smoothstep(-4.0, 3.0, cast_) + 0.35 * smoothstep(-8.0, 0.0, d));
        }
        if (cover > 0.0) {
            vec2 slope = vec2(plating(q + vec2(1.5, 0.0)).x - plating(q - vec2(1.5, 0.0)).x,
                              plating(q + vec2(0.0, 1.5)).x - plating(q - vec2(0.0, 1.5)).x);
            vec2 outward = -slope / max(length(slope), 0.001);
            vec2 gold_at = (DAY == 0 ? vec2(0.0, 2880.0) : vec2(1080.0, DAY_Y)) + texel(q) - vec2(0.0, GOLD_Y0);
            vec3 l = vec3(0.0);
            for (int k = 0; k < 4; k++) {
                vec2 tap = vec2(k < 2 ? -9.0 : 9.0, (k & 1) == 0 ? -9.0 : 9.0);
                l += textureLod(baked, (gold_at + tap) / ATLAS, 0.0).rgb * 0.25;
            }
            float light = clamp(0.42 + dot(lit(l, p), LUMA) * 1.25, 0.0, 1.12);
            float energy = min(ink.y, 1.0);
            vec3 face = plate(q, d, outward, lean, light) * (DAY == 0 ? 0.62 : 0.55);
            face = mix(vec3(0.010, 0.006, 0.003), face, energy) + AMBER * max(ink.y - 1.0, 0.0) * 1.3;
            c = mix(c, face, cover);
        }
    }

    // signals: light under the mask where the pulse is, and the light it throws on what stands beside it
    vec3 before = c;
    signals(q, p, albedo, n, height, c);
    c = mix(c, before, kept);

    if (f.pet.w > 0.0) {
        float tall = f.pet.y * f.screen.y / scale;
        vec2 feet = vec2(540.0, 720.0) + (vec2(f.counts.w * ART.x, f.pet.x * f.screen.y / scale) - vec2(540.0, f.own[0].y)) / ZOOM;
        tall /= ZOOM;
        vec2 d = (p - feet - vec2(tall * 0.12, 0.0)) / vec2(tall * 0.40, tall * 0.11);
        c *= 1.0 - 0.8 * f.pet.w * exp(-dot(d, d));
    }

    // needs you: one real status LED, lit, and the parts round it red with it
    float need = f.own[1].y;
    if (need > 0.0) {
        float breathe = need * (0.82 + 0.18 * sin(f.own[1].x * 2.6));
        float d = distance(p, LED);
        vec3 to = vec3(LED - p, 16.0 - height);
        float far = dot(to, to);
        float facing = max(dot(n, to * inversesqrt(far)), 0.0);
        vec3 red = vec3(1.0, 0.035, 0.015);
        c += red * breathe * facing * (albedo * 7.0 + 0.04) / (1.0 + far / 900.0) * 2.0;
        c += red * breathe * (2.6 * (1.0 - smoothstep(6.0, 12.0, d)) + 0.10 * exp(-d * d / 900.0));
        c += vec3(1.0, 0.55, 0.45) * breathe * 1.5 * exp(-dot(p - LED + vec2(2.0, 2.0), p - LED + vec2(2.0, 2.0)) / 9.0);
    }

    // the lenses: flat coated glass over the barrel, showing the lamps small and sharp; they move as the view does
    for (int i = 0; i < 2; i++) {
        vec2 d = (p - LENS[i].xy) / LENS[i].z;
        float r = length(d);
        if (r >= 1.0) continue;
        vec2 slide = lean * 0.7;
        // a curved front element: the lamp's image is a small bent bar, its ghost a dot on the far side
        vec2 a = d - vec2(-0.40, -0.42) + slide;
        float bar = (1.0 - smoothstep(0.08, 0.13, abs(length(d + slide * 0.6) - 0.66))) *
                    (1.0 - smoothstep(0.28, 0.50, abs(atan(d.y + slide.y, d.x + slide.x) + 2.35)));
        float spot = 1.0 - smoothstep(0.04, 0.075, length(a));
        float ghost = 1.0 - smoothstep(0.02, 0.045, length(d - vec2(0.20, 0.24) - slide * 0.5));
        float coat = 1.0 - smoothstep(0.0, 0.55, length(d - vec2(0.10, 0.14) - slide * 0.4));
        float edge = 1.0 - smoothstep(0.93, 1.0, r);
        c += (vec3(1.0, 0.80, 0.56) * (spot * 0.9 + bar * 0.16) + vec3(0.20, 0.55, 0.30) * ghost * 0.35
              + vec3(0.004, 0.012, 0.010) * coat + vec3(0.010, 0.004, 0.014) * (1.0 - smoothstep(0.3, 0.9, r)) * (1.0 - coat)) * edge;
    }

    // out into true black where the lamp's light ends: further down under the lamp and on what stands up, never level.
    // By day the parts are lit too evenly for that (it cuts them into patches): one long smooth fall instead, over
    // before the baked window ends.
    float board = geo.a;
    float fade = 1.0;
    if (DAY != 0) {
        fade = pow(1.0 - smoothstep(800.0, 1190.0, p.y), 1.6);
    } else if (p.y > 690.0) {
        fade = 1.0 - smoothstep(edge - 140.0, edge + 90.0, p.y);
        float glint = 1.0 - smoothstep(edge + 10.0, edge + 130.0, p.y);
        fade = mix(fade, glint, 0.30 * smoothstep(0.10, 0.45, dot(c, LUMA)));
    }
    if (DAY == 0) {
        // one lamp: the light dies away toward the right (the plating keeps more)
        vec2 far = (p - WIN) / (ART / ZOOM);
        float perch = pool(p, PERCH, vec2(130.0, 90.0));
        float die = smoothstep(0.80, 1.90, far.x + far.y) * (1.0 - perch);
        fade = mix(fade, 1.0, perch * 0.8);
        c *= 1.0 + 0.8 * perch;
        fade *= board * (1.0 - die * (0.72 - 0.5 * kept));
    } else if (board < 1.0) {
        // the watchmaker's bench the board lies on: oiled walnut, the window from the left
        float ray = noise2(vec2(p.x / 90.0 + 2.0 * noise2(p / 260.0), p.y / 5.0));
        vec3 wood = vec3(0.060, 0.032, 0.016) * (0.55 + 0.8 * ray) * (1.4 - p.x / 1100.0);
        c = mix(wood, c, board);
    }
    // Behind a page's rows the time sinks further than the board, so its figures never compete with the words.
    c *= fade * f.own[3].w * (1.0 - 0.75 * kept * (1.0 - f.own[3].w));
    vec3 shown = tone(c * (DAY == 0 ? 1.45 : 1.35));
    shown += (fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(0.0671, 0.0058)))) - 0.5) / 255.0;
    // what is next to black is black: the panel's pixels off
    // and black at the middle of the ease between day and dark, where the look changes
    shown *= smoothstep(3.0 / 255.0, 7.0 / 255.0, max(shown.r, max(shown.g, shown.b)));
    colour = vec4(shown * min(abs(f.who.w * 2.0 - 1.0), 1.0), 1.0);
}
