#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"
#include "inside_paths.glsl"

// Inside: the phone's own mainboard. The still board is path-traced (board.py, bake.py) with its lights apart, so here
// they are tinted and moved; the time is its plating, the signals are light under the solder mask, and both throw light
// on what stands beside them. All places are art pixels, 1080 wide, y down, 30 to the millimetre.
// own[0]: day, the art's shift down, lean x, lean y. own[1]: seconds, needs you 0..1, the minute's change 0..1 (1 done).
// own[2]: lamp a, lamp b, where the light pools (art px). own[3..8]: pulses (group, head px, strength, tail px).
layout(location = 0) out vec4 colour;

const vec2 ATLAS = vec2(2160.0, 3280.0);
const vec2 ART = vec2(1080.0, 1440.0);
const float GOLD_Y0 = 580.0;
const float ZOOM = 1.2;
const vec2 WIN = vec2(90.0, 70.0);
const float FIGURE = 0.88; // the figures' size against their 200 x 290 cell
const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
const vec2 LED = vec2(800.0, 966.0);
const vec3 LENS[2] = vec3[](vec3(150.0, 236.0, 72.0), vec3(322.0, 238.0, 42.0));
const vec2 GLYPH_CELL = vec2(108.0, 153.0);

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
    return vec3(0.90, 0.94, 1.0) * l.r * (0.45 + 0.55 * pool(p, at + vec2(100.0, 250.0), vec2(800.0, 950.0)))
         + vec3(1.0, 0.76, 0.48) * l.g * f.own[2].x * (0.15 + 1.1 * pool(p, at, vec2(520.0, 620.0)))
         + vec3(0.82, 0.89, 1.0) * l.b * f.own[2].y * (0.2 + 0.8 * pool(p, vec2(1100.0, 700.0), vec2(700.0, 900.0)));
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
    return smoothstep(0.9, 0.2, abs(k.y - y) * cell) * smoothstep(0.5, 0.15, abs(k.x - 0.5)) * hash(i + 9.0);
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

// ---- signals

vec2 route_at(int g, float s) {
    for (int i = ROUTE_FIRST[g]; i < ROUTE_FIRST[g + 1] - 1; i++) {
        float l = distance(ROUTE[i], ROUTE[i + 1]);
        if (s <= l) return mix(ROUTE[i], ROUTE[i + 1], s / max(l, 0.01));
        s -= l;
    }
    return ROUTE[ROUTE_FIRST[g + 1] - 1];
}

const vec3 SIGNAL = vec3(1.0, 0.60, 0.22);

void main() {
    DAY = int(f.own[0].x);
    float scale = f.screen.x / ART.x;
    vec2 screen = gl_FragCoord.xy / scale;
    vec2 p = vec2(540.0, 720.0) + (screen - vec2(540.0, f.own[0].y)) / ZOOM;
    if (p.y >= WIN.y + ART.y / ZOOM) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    // what stands higher moves further as the view leans
    vec2 lean = f.own[0].zw;
    vec2 q = p;
    for (int i = 0; i < 3; i++) q = p - lean * (layer(vec2(1080.0, 0.0), q).r * 4.0) * 7.0;
    vec4 albedo_at = layer(vec2(0.0), q);
    vec4 geo = layer(vec2(1080.0, 0.0), q);
    vec3 albedo = albedo_at.rgb * albedo_at.rgb;
    float height = geo.r * 4.0 * 30.0; // art px
    vec3 n = vec3(geo.gb * 2.0 - 1.0, 0.0);
    n.z = sqrt(max(1.0 - dot(n.xy, n.xy), 0.05));
    n.y = -n.y; // into the art's y down
    vec3 chroma = min(albedo / max(dot(albedo, LUMA), 0.0005), vec3(2.6));
    chroma = mix(vec3(1.0), chroma, clamp(dot(albedo, LUMA) * 25.0 + 0.25, 0.0, 1.0));
    vec3 c = chroma * lit(layer(vec2(0.0, 1440.0), q).rgb, p);

    // the time: plating flush in the board, its mask opening's edge catching the lamp
    if (q.y > 572.0 && q.y < 872.0) {
        vec2 ink = plating(q);
        float d = ink.x;
        if (d > -7.0) {
            vec2 slope = vec2(plating(q + vec2(1.5, 0.0)).x - plating(q - vec2(1.5, 0.0)).x,
                              plating(q + vec2(0.0, 1.5)).x - plating(q - vec2(0.0, 1.5)).x);
            vec2 outward = -slope / max(length(slope), 0.001);
            float facing = dot(outward, vec2(-0.70, -0.71));
            vec3 l = lit(textureLod(baked, (vec2(0.0, 2880.0) + texel(q) - vec2(0.0, GOLD_Y0)) / ATLAS, 0.0).rgb, p);
            float energy = min(ink.y, 1.0);
            // fine tooling on the plating, so no two places shine alike
            float grain = fract(sin(dot(floor(q * 0.8), vec2(12.99, 78.23))) * 43758.5);
            // the room's strip light lies across the plating and slides as the view leans
            float band = dot(q - f.own[2].zw, vec2(0.45, 0.89)) + 18.0 * noise2(q / 70.0);
            float sheen = exp(-pow((band - 120.0) / 90.0, 2.0)) + 0.5 * exp(-pow((band - 420.0) / 45.0, 2.0));
            // handled plating: tarnish in clouds, hair scratches every way, a few deeper ones
            float cloud = noise2(q / 46.0) * 0.65 + noise2(q / 13.0) * 0.35;
            float hair = max(scratch(q, 0.45, 19.0), max(scratch(q, -1.05, 31.0), scratch(q, 1.7, 47.0)));
            vec3 gold = vec3(1.0, 0.555, 0.145) * (l * (0.95 + 0.10 * grain) * (0.80 + 0.55 * sheen) * (0.92 + 0.16 * cloud));
            // oxide gathers along the mask's edge
            gold *= 1.15;
            gold += vec3(1.0, 0.78, 0.42) * l * hair * (0.10 + 0.35 * sheen);
            gold += vec3(1.0, 0.66, 0.26) * (DAY == 0 ? 0.14 : 0.04) * (0.75 + 0.5 * pool(q, f.own[2].zw + vec2(100.0, 200.0), vec2(600.0, 500.0)));
            vec3 dead = vec3(1.0, 0.62, 0.36) * l * 0.075;
            vec3 face = mix(dead, gold, energy) + SIGNAL * max(ink.y - 1.0, 0.0) * 1.3;
            float cover = clamp(d + 0.5, 0.0, 1.0);
            // inside: the wall of the mask shades the side the lamp comes over, lights the other
            face *= 1.0 - 0.55 * smoothstep(5.0, 1.0, d) * max(-facing, 0.0);
            face += (gold + 0.05) * 0.9 * smoothstep(5.0, 1.5, d) * max(facing, 0.0) * energy;
            // outside: the mask's own raised lip
            float lip = smoothstep(-7.0, -2.0, d) * (1.0 - cover);
            c *= 1.0 - 0.8 * smoothstep(-9.0, -1.0, d) * (1.0 - cover) * max(-facing, 0.0);
            c += vec3(0.012, 0.009, 0.006) * lip * max(facing, 0.0);
            c = mix(c, face, cover * step(height, 3.0));
        }
    }

    // signals: light under the mask where the pulse is, and the light it throws on what stands beside it
    vec4 way = texelFetch(baked, ivec2(vec2(1080.0, 1440.0) + clamp(texel(q), vec2(0.0), ART - 1.0)), 0);
    int group = int(way.r * 255.0 + 0.5) - 1;
    float along = floor(way.g * 255.0 + 0.5) * 256.0 + floor(way.b * 255.0 + 0.5);
    float cover = layer(vec2(1080.0, 1440.0), q).a;
    vec3 spill = vec3(0.0);
    float under = 0.0;
    for (int i = 3; i < 9; i++) {
        vec4 pulse = f.own[i];
        if (pulse.z <= 0.0) continue;
        int g = int(pulse.x);
        if (g == group) {
            float behind = pulse.y - along;
            under += pulse.z * (behind >= 0.0 ? exp(-behind / pulse.w) : exp(behind / 5.0));
        }
        float long_ = ROUTE_LONG[g];
        if (pulse.y > long_ + 40.0) continue;
        vec2 head = route_at(g, min(pulse.y - 8.0, long_));
        vec3 to = vec3(head - p, 9.0 - height);
        float far = dot(to, to);
        if (far > 140.0 * 140.0) continue;
        float facing = max(dot(n, to * inversesqrt(far)), 0.0);
        spill += SIGNAL * pulse.z * facing / (1.0 + far / 160.0) * (1.0 - smoothstep(90.0, 140.0, sqrt(far)));
    }
    float open = step(height, 2.5);
    c += SIGNAL * under * cover * 0.85 + vec3(1.0, 0.85, 0.6) * max(under - 0.55, 0.0) * cover * 1.1;
    c += spill * (albedo * 3.0 + 0.012);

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
        c += red * breathe * (2.6 * smoothstep(12.0, 6.0, d) + 0.10 * exp(-d * d / 900.0));
        c += vec3(1.0, 0.55, 0.45) * breathe * 1.5 * exp(-dot(p - LED + vec2(2.0, 2.0), p - LED + vec2(2.0, 2.0)) / 9.0);
    }

    // the lenses: flat coated glass over the barrel, showing the lamps small and sharp; they move as the view does
    for (int i = 0; i < 2; i++) {
        vec2 d = (p - LENS[i].xy) / LENS[i].z;
        float r = length(d);
        if (r >= 1.0) continue;
        vec2 slide = lean * 0.45;
        // a curved front element: the lamp's image is a small bent bar, its ghost a dot on the far side
        vec2 a = d - vec2(-0.40, -0.42) + slide;
        float bar = smoothstep(0.13, 0.08, abs(length(d + slide * 0.6) - 0.66)) *
                    smoothstep(0.50, 0.28, abs(atan(d.y + slide.y, d.x + slide.x) + 2.35));
        float spot = smoothstep(0.075, 0.04, length(a));
        float ghost = smoothstep(0.045, 0.02, length(d - vec2(0.20, 0.24) - slide * 0.5));
        float coat = smoothstep(0.55, 0.0, length(d - vec2(0.10, 0.14) - slide * 0.4));
        float edge = 1.0 - smoothstep(0.93, 1.0, r);
        c += (vec3(1.0, 0.80, 0.56) * (spot * 0.9 + bar * 0.16) + vec3(0.20, 0.55, 0.30) * ghost * 0.35
              + vec3(0.004, 0.012, 0.010) * coat + vec3(0.010, 0.004, 0.014) * smoothstep(0.9, 0.3, r) * (1.0 - coat)) * edge;
    }

    // out into true black: the board's foot and head, its sides; by day the bench runs on
    float board = geo.a;
    float fade = 1.0 - smoothstep(988.0, 1130.0, p.y);
    if (DAY == 0) {
        // one lamp: the light dies away toward the right and the foot (the plating, drawn above, keeps more)
        vec2 far = (p - WIN) / (ART / ZOOM);
        float die = smoothstep(0.80, 1.90, far.x + far.y);
        float kept = q.y > 572.0 && q.y < 872.0 ? clamp(plating(q).x + 0.5, 0.0, 1.0) : 0.0;
        fade *= board * (1.0 - die * (0.72 - 0.5 * kept));
    }
    c *= fade;
    vec3 shown = tone(c * (DAY == 0 ? 1.45 : 1.35));
    shown += (fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(0.0671, 0.0058)))) - 0.5) / 255.0;
    // what is next to black is black: the panel's pixels off
    colour = vec4(shown * smoothstep(3.0 / 255.0, 7.0 / 255.0, max(shown.r, max(shown.g, shown.b))), 1.0);
}
