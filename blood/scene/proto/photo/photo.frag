#version 450
#extension GL_GOOGLE_include_directive : require
#include "stage.glsl"

// The photo-real proof: two baked still layers, and between them moving parts lit live by the same lamps (bake.py), so
// they turn under highlights that stay where the room's lamps are. All places are art pixels, 1080 wide, y down.
// own[0]: balance angle, its speed (rad/s), gear A angle, day (0 or 1). own[1]: angle of wheel B and its pinion.
layout(location = 0) out vec4 colour;

const vec2 ATLAS = vec2(2160.0, 3770.0);
const vec2 ART = vec2(1080.0, 1320.0);
const vec2 BAL = vec2(690.0, 370.0);
const vec2 GEAR_A = vec2(310.0, 830.0);
const vec2 GEAR_B = vec2(596.0, 790.0);
// sprites: top-left of the first map, size; the second map stands beside it (the pinion's: under it)
const vec3 SA = vec3(0.0, 2640.0, 540.0);
const vec3 SBW = vec3(1080.0, 2640.0, 376.0);
const vec3 SBP = vec3(1832.0, 2640.0, 128.0);
const vec3 SBAL = vec3(0.0, 3180.0, 590.0);
const float PI = 3.14159265;

int DAY;
vec3 L[3], E[3];
float W[3];

void lamps() {
    DAY = int(f.own[0].w);
    if (DAY == 0) {
        L[0] = vec3(-0.55, 0.62, 0.56); E[0] = vec3(1.0, 0.78, 0.55) * 3.2; W[0] = 0.044;
        L[1] = vec3(0.86, -0.12, 0.50); E[1] = vec3(0.85, 0.90, 1.0) * 1.5; W[1] = 0.022;
        L[2] = vec3(0.10, 0.20, 0.97); E[2] = vec3(1.0, 0.86, 0.70) * 0.10; W[2] = 0.26;
    } else {
        L[0] = vec3(-0.50, 0.58, 0.64); E[0] = vec3(0.93, 0.96, 1.0) * 3.4; W[0] = 0.11;
        L[1] = vec3(0.80, -0.20, 0.56); E[1] = vec3(1.0, 0.94, 0.85) * 1.2; W[1] = 0.07;
        L[2] = vec3(0.10, 0.20, 0.97); E[2] = vec3(0.80, 0.87, 1.0) * 0.45; W[2] = 0.39;
    }
    for (int i = 0; i < 3; i++) L[i] = normalize(L[i]);
}

// bake.py's `tone`.
vec3 tone(vec3 c) {
    c = max(c, 0.0);
    return pow(clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0), vec3(1.0 / 2.2));
}

// The boards of the room, as bake.py hangs them: what a mirroring face shows.
vec3 room(vec3 r, float soft) {
    vec3 c = DAY == 0 ? vec3(0.012, 0.010, 0.009) : vec3(0.09, 0.10, 0.12);
    float gain = DAY == 0 ? 1.0 : 1.4;
    c += vec3(1.0, 0.80, 0.58) * 1.6 * gain * smoothstep(0.90 - soft, 0.97 + soft, dot(r, vec3(-0.64, 0.588, 0.481)));
    c += vec3(0.8, 0.88, 1.0) * 1.1 * gain * smoothstep(0.965 - soft, 1.0 + soft, dot(r, vec3(0.928, -0.103, 0.361)));
    c += vec3(1.0, 0.72, 0.45) * 0.22 * gain * smoothstep(0.86 - soft, 0.93 + soft, dot(r, vec3(0.207, -0.775, 0.569)));
    c += vec3(0.95, 0.95, 1.0) * 0.55 * gain * smoothstep(0.955 - soft, 1.0 + soft, dot(r, vec3(-0.278, 0.298, 0.913)));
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
        float vh = max(h.z, 0.0);
        vec3 fh = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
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

vec4 atlas_at(vec2 px) { return textureLod(baked, px / ATLAS, 0.0); }

// A still layer (row 0 under, row 1 over) at art place `p`.
vec4 still(int row, vec2 p) {
    if (any(lessThan(p, vec2(0.5))) || any(greaterThan(p, ART - 0.5))) return row == 0 ? vec4(0, 0, 0, 1) : vec4(0);
    return atlas_at(p + vec2(float(DAY), float(row)) * ART);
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
    return atlas_at(sprite.xy + turned(p, centre, angle, sprite.z)).a;
}

// One moving part: lit, toned, premultiplied.
vec4 part(vec3 sprite, vec2 second, vec2 p, vec2 centre, float angle, float lit) {
    float radius = distance(p, centre);
    if (radius > 0.5 * sprite.z - 1.0) return vec4(0.0);
    vec2 at = turned(p, centre, angle, sprite.z);
    vec4 one = atlas_at(sprite.xy + at);
    if (one.a <= 0.0) return vec4(0.0);
    vec4 two = atlas_at(sprite.xy + second + at);
    vec2 nl = two.xy * 2.0 - 1.0;
    float c = cos(angle), s = sin(angle);
    vec3 n = vec3(c * nl.x - s * nl.y, s * nl.x + c * nl.y, sqrt(max(1.0 - dot(nl, nl), 0.05)));
    n = normalize(n);
    vec2 out_from = vec2(p.x - centre.x, centre.y - p.y) / max(radius, 1.0);
    vec3 round_grain = vec3(-out_from.y, out_from.x, 0.0);
    float rough = two.a;
    float aniso = smoothstep(0.15, 0.3, rough);
    // the fine rings a turning tool leaves, a pixel or two apart
    float k = radius * 0.62, i = floor(k);
    vec2 h = fract(sin(vec2(i, i + 1.0) * 91.7) * 4375.8);
    float ring = mix(h.x, h.y, k - i) - 0.5;
    n = normalize(n + vec3(out_from, 0.0) * ring * 0.10 * aniso);
    vec3 lin = metal(one.rgb * one.rgb, n, round_grain, rough, aniso, two.z * two.z, lit);
    return vec4(tone(lin) * one.a, one.a);
}

void over(inout vec3 base, vec4 top) { base = top.rgb + base * (1.0 - top.a); }

const float SPRING_IN = 30.0, SPRING_OUT = 150.0, SPRING_TURNS = 13.0, SPRING_END = 0.585;

// The hairspring: a true spiral whose inner end turns with the balance and whose outer end is pinned. Returns the
// distance to the strip's middle in pixels and its radius.
vec2 spring(vec2 p, float angle) {
    vec2 q = vec2(p.x - BAL.x, BAL.y - p.y);
    float r = length(q), pitch = (SPRING_OUT - SPRING_IN) / SPRING_TURNS;
    if (r < SPRING_IN - 3.0 || r > SPRING_OUT + 3.0) return vec2(1e3, r);
    float s = clamp((r - SPRING_IN) / (SPRING_OUT - SPRING_IN), 0.0, 1.0);
    float u = (r - SPRING_IN) / pitch - (atan(q.y, q.x) - angle * (1.0 - s) - SPRING_END) / (2.0 * PI);
    float d = (fract(u + 0.5) - 0.5) * pitch;
    float t = (r - SPRING_IN) / pitch;
    return vec2(t < -0.3 || t > SPRING_TURNS + 0.3 ? 1e3 : d, r);
}

void main() {
    lamps();
    float scale = f.screen.x / ART.x;
    vec2 p = gl_FragCoord.xy / scale;
    if (p.y >= ART.y) {
        colour = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    float bal = f.own[0].x, speed = f.own[0].y, a = f.own[0].z, b = f.own[1].x;
    vec2 to_key = vec2(L[0].x, -L[0].y) / L[0].z; // art pixels of offset for a pixel of height

    // under everything: the main plate, with the shadows of what turns above it
    vec3 c = still(0, p).rgb;
    vec2 s = p + to_key * 34.0;
    float shade = 0.0;
    const vec2 SOFT[4] = vec2[](vec2(3.0, 1.0), vec2(-1.0, 3.0), vec2(-3.0, -1.0), vec2(1.0, -3.0));
    for (int i = 0; i < 4; i++) {
        shade += 0.25 * max(max(cover(SA, s + 1.8 * SOFT[i], GEAR_A, a), cover(SBW, s + 1.8 * SOFT[i], GEAR_B, b)),
            cover(SBAL, s + 2.6 * SOFT[i] + to_key * 22.0, BAL, bal));
    }
    c *= 1.0 - (DAY == 0 ? 0.72 : 0.55) * shade;

    // what the still parts above keep off the key lamp
    float lit = 1.0 - 0.85 * still(1, p + to_key * 46.0).a;

    over(c, part(SBW, vec2(SBW.z, 0.0), p, GEAR_B, b, lit * (1.0 - 0.7 * cover(SA, p + to_key * 16.0, GEAR_A, a))));
    c *= 1.0 - 0.5 * cover(SA, p + to_key * 14.0, GEAR_A, a) * (1.0 - cover(SA, p, GEAR_A, a));
    over(c, part(SA, vec2(SA.z, 0.0), p, GEAR_A, a, lit));
    c *= 1.0 - 0.6 * cover(SBP, p + to_key * 12.0, GEAR_B, b) * (1.0 - cover(SBP, p, GEAR_B, b));
    over(c, part(SBP, vec2(0.0, SBP.z), p, GEAR_B, b, lit));

    // the balance: smeared along its arc by as far as it goes while a shutter of 1/125 s is open
    c *= 1.0 - 0.55 * cover(SBAL, p + to_key * 20.0, BAL, bal);
    float arc = abs(speed) * 0.008;
    int taps = int(clamp(ceil(arc * 270.0 / 3.0), 1.0, 5.0));
    vec4 sum = vec4(0.0);
    for (int i = 0; i < taps; i++) {
        float turn = bal + speed * 0.008 * ((float(i) + 0.5) / float(taps) - 0.5);
        sum += part(SBAL, vec2(SBAL.z, 0.0), p, BAL, turn, lit);
    }
    over(c, sum / float(taps));

    // the spring: its shadow, then the blued strip, its round edge lit like any grain along the coil
    float shadow = clamp(2.4 - abs(spring(p + to_key * 12.0, bal).x), 0.0, 1.0);
    c *= 1.0 - 0.45 * shadow;
    vec2 coil = spring(p, bal);
    float half_width = 1.35;
    float ink = clamp(half_width + 0.5 - abs(coil.x), 0.0, 1.0);
    if (ink > 0.0) {
        vec2 out_from = vec2(p.x - BAL.x, BAL.y - p.y) / max(coil.y, 1.0);
        float across = clamp(coil.x / half_width, -0.95, 0.95);
        vec3 n = normalize(vec3(out_from * across, sqrt(1.0 - across * across)));
        vec3 lin = metal(vec3(0.34, 0.36, 0.42), n, vec3(-out_from.y, out_from.x, 0.0), 0.26, 0.85, 1.0, lit);
        over(c, vec4(tone(lin) * ink, ink));
    }

    // over everything: the plate and the cock (and their shadow on themselves is in the bake)
    vec4 top = still(1, p);
    over(c, vec4(top.rgb * top.a, top.a));
    // a dither, so that the long falls into black don't band
    c += (fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(0.0671, 0.0058)))) - 0.5) / 255.0 * step(0.004, c);
    colour = vec4(c, 1.0);
}
