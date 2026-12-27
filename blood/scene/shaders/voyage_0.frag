#version 450
#extension GL_GOOGLE_include_directive : require
#include "voyage.glsl"

layout(location = 0) in vec2 at;
layout(location = 1) flat in int quad;
layout(location = 2) flat in vec4 ball;
layout(location = 3) flat in vec3 body_key; // the body's own constants, from voyage_0.vert
layout(location = 4) flat in vec3 body_sun;
layout(location = 5) flat in vec3 body_axis;
layout(location = 6) flat in vec2 body_lean;
layout(location = 0) out vec4 colour;

vec3 lin_of(vec3 c) { return c * (c * 0.55 + c * c * 0.45 + 0.0) + c * c * 0.0; }

// The ring, narrower than Saturn's, at `rr` radii from the planet's middle, from Cassini's picture: its colour, and how much of it is there.
vec4 ring(float rr) {
    if (rr < 1.50 || rr > 1.96) return vec4(0.0);
    vec3 c = chart(RINGS, vec2((rr - 1.50) / 0.46, 0.5)).rgb;
    float there = smoothstep(0.015, 0.30, dot(c, vec3(0.30, 0.56, 0.14)));
    return vec4(c, there * smoothstep(1.50, 1.515, rr) * (1.0 - smoothstep(1.945, 1.96, rr)));
}

struct Skin { vec3 albedo; vec3 air; float gloss; vec2 slope; };

const vec3 LUMA = vec3(0.30, 0.56, 0.14);

// The slopes a map's own light and dark stand for, `by` texels apart.
vec2 relief(vec4 m, vec2 p, float by) {
    vec2 one = vec2(by / m.z, 0.0), two = vec2(0.0, by / m.w);
    return vec2(dot(chart(m, p + one).rgb - chart(m, p - one).rgb, LUMA), dot(chart(m, p - two).rgb - chart(m, p + two).rgb, LUMA));
}

// A map with its edges drawn a little harder than it was kept.
vec3 keen(vec4 m, vec2 p, float k) {
    vec2 one = vec2(1.3 / m.z, 0.0), two = vec2(0.0, 1.3 / m.w);
    vec3 c = chart(m, p).rgb;
    if (k == 0.0) return c; // no sharpening asked: nothing round about is read
    vec3 soft = (chart(m, p + one).rgb + chart(m, p - one).rgb + chart(m, p + two).rgb + chart(m, p - two).rgb) * 0.25;
    return clamp(c + (c - soft) * k, 0.0, 1.0);
}

// `uv`: a half turn of the world one across, pole to pole one down; every map goes all the way round, two of those
// across. `spin` turns it, in turns.
Skin skin(int kind, vec2 uv, float seed, float spin, float r) {
    Skin s = Skin(vec3(0.2), vec3(0.0), 0.0, vec2(0.0));
    bool small = r < f.screen.x * 0.13;
    if (!MAPS) {
        s.albedo = kind == 3 ? vec3(0.02, 0.06, 0.14) : kind == 4 ? vec3(0.22, 0.08, 0.03) : kind == 1 || kind == 5 ? vec3(0.16)
            : vec3(0.30, 0.18, 0.09);
        return s;
    }
    float u = uv.x * 0.5 + spin;
    if (kind == 2 || kind == 6) { // Jupiter, as it is or paler
        vec2 stir = land(uv * vec2(2.0, 4.0) + seed).rg - 0.5;
        vec2 p = vec2(u + 0.41, 1.0 - uv.y) + stir * vec2(0.004, 0.006);
        vec3 c = keen(GIANT, p, 0.9);
        float grain = land(uv * vec2(9.0, 16.0) + seed).g - 0.5;
        c *= 1.0 + grain * 0.10;
        if (kind == 6) c = mix(c, vec3(1.04, 0.99, 0.87) * dot(c, LUMA), 0.55);
        s.albedo = pow(c, vec3(2.1));
        s.air = vec3(1.0, 0.70, 0.42);
    } else if (kind == 3) { // the Blue Marble and its clouds
        vec2 p = vec2(u + 0.52 + seed * 0.04, uv.y);
        vec3 c = small ? chart(OCEAN_SMALL, p).rgb : keen(OCEANS, p, 0.5);
        if (CLOUDY || RAINY) c = mix(c, vec3(0.72), smoothstep(0.35, 0.75, land(uv * vec2(2.0, 1.0) + seed).b) * 0.7);
        s.albedo = c * c;
        s.gloss = smoothstep(0.02, 0.09, c.b - c.r) * (1.0 - smoothstep(0.30, 0.50, dot(c, LUMA)));
        s.air = vec3(0.24, 0.52, 1.0);
    } else if (kind == 4) { // Mars, with its thin clouds
        vec2 p = vec2(u + 0.34, uv.y);
        vec3 c = small ? chart(RUST_SMALL, p).rgb : keen(RUSTS, p, 0.0);
        if (!small) s.slope = relief(RUSTS, p, 3.0) * 0.35;
        c *= 0.95 + 0.10 * land(uv * vec2(11.0, 16.0) + seed).g;
        s.albedo = c * c * 1.2;
        vec2 stir = land(uv * vec2(1.0, 2.0) + seed).rb - 0.5;
        float wisp = smoothstep(0.54, 0.86, land(uv * vec2(1.0, 3.5) + stir * 0.45 + seed * 0.3).b)
            * (0.35 + 0.65 * land(uv * vec2(6.0, 9.0)).g);
        s.albedo = mix(s.albedo, vec3(0.62, 0.45, 0.33), wisp * 0.34);
        s.air = vec3(0.90, 0.46, 0.24);
    } else { // the Moon: a small one, or a grey cratered world
        vec2 p = vec2(u + seed * 0.13, uv.y);
        float tone;
        if (small) {
            vec3 t = chart(MOON_SMALL, p).rgb;
            tone = t.r;
            s.slope = (t.gb - 0.5) / 0.34 * 1.4;
        } else {
            vec2 one = vec2(1.2 / GIANT.z, 0.0), two = vec2(0.0, 1.2 / GIANT.w);
            float mid = chart(GIANT, p).a, e = chart(GIANT, p + one).a, w = chart(GIANT, p - one).a;
            float below = chart(GIANT, p + two).a, above = chart(GIANT, p - two).a;
            tone = clamp(mid + (mid - (e + w + below + above) * 0.25) * 0.7, 0.0, 1.0);
            s.slope = (chart(MOON_SMALL, p).gb - 0.5) / 0.34 * 0.9 + vec2(e - w, above - below) * 2.6;
        }
        s.albedo = pow(vec3(tone), vec3(1.9)) * (kind == 1 ? vec3(0.95, 1.0, 1.06) * 1.45 : vec3(1.02, 0.99, 0.95) * 1.1);
    }
    return s;
}

// Where something is written over the great world, night has fallen on it: a wide, soft evening round each line.
float word_light() {
    float light = 1.0;
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        int kind = int(f.kinds[i].x + 0.5);
        if ((kind != 1 && kind != 3 && kind != 6) || f.boxes[i].z <= 0.0) continue;
        vec4 box = f.boxes[i] * f.screen.xyxy;
        vec2 out_by = max(max(box.xy - gl_FragCoord.xy, gl_FragCoord.xy - box.xy - box.zw), 0.0);
        light *= 1.0 - 0.97 * f.kinds[i].y * f.views.x * (1.0 - smoothstep(0.0, f.screen.x * 0.24, length(out_by)));
    }
    return light;
}

// The great world's day wanes towards the foot of the page, where the dock's letters and Search stand.
float foot_light() {
    vec2 uv = gl_FragCoord.xy / f.screen.xy;
    return 1.0 - f.views.x * smoothstep(0.66, 0.805, uv.y) * mix(0.98, 0.94, smoothstep(0.40, 0.90, uv.x));
}

vec4 world(int i) {
    vec4 b = f.own[i * 2], m = f.own[i * 2 + 1];
    vec2 p = (gl_FragCoord.xy - b.xy) / b.z * vec2(1.0, -1.0);
    float px = 1.0 / b.z, d = length(p);
    int kind = int(b.w + 0.5);
    float spin = b.w - float(kind);
    bool great = b.z > f.screen.x * 0.5;
    bool coming = m.z < -0.5;
    vec3 l = body_key;
    vec3 sun = body_sun;
    vec4 out_colour = vec4(0.0);
    if (m.z <= 0.5 && d >= 1.13 && d >= 1.0 + px) return out_colour; // past the ball and its air, and no ring
    float disc = clamp((1.0 - d) / px * 0.8 + 0.5, 0.0, 1.0);
    vec3 n = normalize(vec3(p, sqrt(max(1.0 - d * d, 0.0))));
    vec3 axis = body_axis;
    float ring_t = 0.0;
    vec4 rg = vec4(0.0);
    vec3 rq = vec3(0.0);
    // The great world's ring is drawn a little high, so that it crosses between the words and the dock.
    vec2 pr = great ? p - vec2(0.0, 0.075) : p;
    if (m.z > 0.5) {
        ring_t = -dot(axis.xy, pr) / axis.z;
        rq = vec3(pr, ring_t);
        rg = ring(length(rq));
    }
    bool covered = rg.a > 0.99 && ring_t > n.z && d < 1.0;
    if (disc > 0.0 && !covered) {
        float ct = body_lean.x, st = body_lean.y;
        vec3 q = vec3(ct * n.x - st * n.y, st * n.x + ct * n.y, n.z);
        // Its near pole leans away, so that what stands above the screen's foot is the middle of the world.
        if (great) q.yz = vec2(q.y * 0.989 - q.z * 0.149, q.z * 0.989 + q.y * 0.149);
        vec2 uv = vec2(atan(q.x, q.z) * 0.3183099, 0.5 - asin(clamp(q.y, -1.0, 1.0)) * 0.3183099);
        Skin s = skin(kind, uv, m.x, spin, b.z);
        vec3 nn = n;
        if (s.slope != vec2(0.0)) {
            vec3 east = normalize(vec3(n.z, 0.0, -n.x)), north = cross(n, east);
            nn = normalize(n - (east * s.slope.x + north * s.slope.y) * 0.55);
        }
        float ndl = dot(nn, l), round_ndl = dot(n, l);
        bool air = dot(s.air, s.air) > 0.0;
        float lit = air ? smoothstep(-0.04, 0.34, round_ndl) * (0.30 + 0.70 * max(ndl, 0.0))
            : max(ndl, 0.0) * smoothstep(-0.02, 0.14, round_ndl);
        if (m.z > 0.5 && lit > 0.0) { // (on the night side there is no light to take)
            // Its shadow on the clouds: the ring's own footing, dropped a little down the ball and softened, as a
            // sun just above the ring's plane would throw it.
            float thrown = 0.0;
            for (int j = 0; j < 3; j++) {
                vec2 at = pr + vec2(0.030, 0.070 + 0.022 * float(j));
                float rr = length(vec3(at, -dot(axis.xy, at) / axis.z));
                if (rr > 1.50 && rr < 1.96) thrown += ring(rr).a; // (the picture is read only where the ring is)
            }
            lit *= 1.0 - 0.31 * min(thrown * 1.4, 3.0);
        }
        // Its evening lies low on the left, under the question: a real line between day and night across the ball.
        if (great) lit *= mix(0.02, 1.0, smoothstep(-0.34, 0.24, dot(p, SUNWARD) + 0.24 * n.z + (s.albedo.r - 0.3) * 0.06));
        lit *= 1.0 - 0.6 * ship_shadow(gl_FragCoord.xy) * step(f.screen.x * 0.3, b.z);
        float dusk = great ? foot_light() * word_light() : 1.0;
        lit *= dusk;
        vec3 lin = s.albedo * (sun * lit * (air ? 2.7 : 3.4) + vec3(0.0003, 0.0004, 0.0007));
        if (air) {
            // The thin air: a soft veil towards the lit limb, reddened where day ends.
            float limb = pow(max(1.0 - n.z, 0.0), 2.6);
            float day = smoothstep(-0.10, 0.60, round_ndl) * dusk;
            lin = mix(lin, s.air * sun * day * 0.62, clamp(limb * 0.90, 0.0, 0.80) * mix(0.3, 1.0, dusk));
            lin += s.air * vec3(0.06, 0.018, 0.004) * (1.0 - smoothstep(0.0, 0.20, abs(round_ndl - 0.05))) * (0.25 + limb) * dusk;
        }
        if (s.gloss > 0.0) lin += dusk * sun * s.gloss * pow(max(dot(reflect(-l, n), vec3(0.0, 0.0, 1.0)), 0.0), 24.0) * 0.30;
        // A shoulder, so that white cloud keeps its grain in full sun.
        lin = lin * (1.0 + lin * 0.22) / (1.0 + lin * 0.55);
        out_colour = vec4(shown(lin), 1.0) * disc;
    }
    // The bright thread of air just off the lit limb.
    if (d > 1.0 - px * 3.0 && d < 1.13 && kind != 5 && kind != 1) {
        vec3 air = kind == 3 ? vec3(0.34, 0.62, 1.0) : kind == 4 ? vec3(1.0, 0.56, 0.32) : vec3(1.0, 0.82, 0.58);
        float day = smoothstep(0.05, 0.92, dot(p / max(d, 1e-4), SUNWARD));
        if (great) day *= foot_light() * word_light();
        float thick = max(great ? 0.0032 : 0.008, px * 1.3);
        float glow = (exp(-abs(d - 1.0 + thick) / thick) * (great ? 1.5 : 0.8) + exp(-max(d - 1.0, 0.0) / 0.018) * 0.12) * day
            * (1.0 - smoothstep(1.07, 1.13, d));
        out_colour.rgb += shown(air * sun * glow * 0.75) * (1.0 - out_colour.a * 0.35);
        out_colour.a = max(out_colour.a, min(glow, 1.0) * 0.5);
    }
    if (rg.a > 0.0 && (d >= 1.0 || ring_t > n.z)) {
        float along = dot(rq, l);
        float shade = along < 0.0 ? mix(0.04, 1.0, smoothstep(0.98, 1.03, dot(rq, rq) - along * along)) : 1.0;
        vec3 c = rg.rgb * vec3(1.06, 0.98, 0.88);
        // Finer grooves than the picture holds.
        float rr = length(rq);
        c *= 0.78 + 0.44 * land(vec2(rr * 9.0, 0.37)).a;
        c *= 0.92 + 0.16 * land(vec2(rr * 4.0, atan(rq.x, rq.z) * 1.3)).g;
        // It goes into the dark on the left, as the world does.
        vec3 lin = pow(c, vec3(1.35)) * sun * 2.5 * shade * mix(0.03, 1.0, smoothstep(-0.55, 0.25, dot(p, vec2(0.80, 0.30))))
            * (1.0 - 0.6 * ship_shadow(gl_FragCoord.xy)) * foot_light() * word_light();
        float a = rg.a * 0.96;
        out_colour = vec4(shown(lin), 1.0) * a + out_colour * (1.0 - a);
    }
    return out_colour * clamp(m.w, 0.0, 1.0);
}

// ---- the great world as the pilot sees it ------------------------------------------------------------------------
// A whole globe small enough that the maps have the detail for it, shown the way a camera in orbit shows one: soft,
// lit by one sun, a thin haze of air at its limb and no line, no sharpening. `b.w`: kind + its turn.
// `n` by `n` readings over `by` texels each way: a blur with no ghosts of its own.
vec3 soft_chart(vec4 m, vec2 p, float by, int n) {
    vec3 sum = vec3(0.0);
    for (int y = 0; y < n; y++)
        for (int x = 0; x < n; x++) sum += chart(m, p + (vec2(x, y) / float(n - 1) - 0.5) * by / m.zw).rgb;
    return sum / float(n * n);
}

// Far magnified, a square of readings leaves the map's own grid: these lie on a spiral, and no two in line.
float soft_round(vec4 m, vec2 p, float by) {
    float sum = 0.0;
    for (int k = 0; k < 24; k++) {
        float r = sqrt((float(k) + 0.5) / 24.0) * by * 0.6, a = float(k) * 2.39996;
        sum += dot(chart(m, p + vec2(cos(a), sin(a)) * r / m.zw).rgb, LUMA);
    }
    return sum / 24.0;
}

// The sun's light going out: no edge where day ends.
float dusk_light(float ndl) {
    float x = max(ndl + 0.16, 0.0) / 1.16;
    return x * smoothstep(-0.16, 0.44, ndl);
}

vec4 seat_world(int i) {
    vec4 b = f.own[i * 2], m = f.own[i * 2 + 1];
    vec2 p = (gl_FragCoord.xy - b.xy) / b.z * vec2(1.0, -1.0);
    float px = 1.0 / b.z, d = length(p);
    if (d > 1.09) return vec4(0.0);
    int kind = int(b.w + 0.5);
    float spin = b.w - float(kind);
    // Towards the sun as the world has it: up and to the right, where it is seen, so that night lies to the lower left.
    vec3 l = normalize(vec3(0.70 + 0.10 * clamp(SUN.x * 3.0, -1.0, 1.0), 0.66, 0.30));
    vec3 n = normalize(vec3(p, sqrt(max(1.0 - d * d, 0.0))));
    // Its axis leans, its near pole just out of sight.
    vec3 q = vec3(0.940 * n.x - 0.342 * n.y, 0.342 * n.x + 0.940 * n.y, n.z);
    q.yz = vec2(q.y * 0.956 + q.z * 0.292, q.z * 0.956 - q.y * 0.292);
    vec2 uv = vec2(atan(q.x, q.z) * 0.1591549 + spin, 0.5 - asin(clamp(q.y, -1.0, 1.0)) * 0.3183099);
    float ndl = dot(n, l);
    vec3 albedo, haze = vec3(0.0);
    float thick = 0.0, diffuse, gloss = 0.0;
    if (kind == 4) { // Mars in its own colours: rust to ochre, the dark country grey-brown
        vec2 at = uv + vec2(0.93, 0.0);
        float t = soft_round(RUSTS, at, 7.0), broad = soft_round(RUSTS, at, 22.0);
        t = broad + (t - broad) * 0.5;
        vec3 c = mix(vec3(0.25, 0.175, 0.14), vec3(0.54, 0.33, 0.20), smoothstep(0.24, 0.39, t));
        c = mix(c, vec3(0.70, 0.50, 0.31), smoothstep(0.39, 0.50, t));
        c = mix(c, vec3(0.84, 0.76, 0.66), smoothstep(0.60, 0.86, t));
        albedo = pow(c, vec3(2.2)) * 1.15;
        haze = vec3(0.62, 0.36, 0.24); thick = 0.014;
        diffuse = dusk_light(ndl);
    } else if (kind == 3) {
        vec2 at = uv + vec2(0.55, 0.0);
        vec3 c = soft_chart(OCEANS, at, 1.2, 2);
        albedo = pow(c, vec3(2.2));
        gloss = smoothstep(0.02, 0.09, c.b - c.r) * (1.0 - smoothstep(0.30, 0.50, dot(c, LUMA)));
        haze = vec3(0.20, 0.45, 0.95); thick = 0.022;
        diffuse = dusk_light(ndl);
    } else if (kind == 2 || kind == 6) {
        vec2 stir = land(uv * vec2(4.0, 4.0)).rg - 0.5;
        vec3 c = soft_chart(GIANT, vec2(uv.x + 0.62, 1.0 - uv.y) + stir * vec2(0.003, 0.004), 1.4, 2);
        // The map is kept bright and strong; through a lens it is paler and calmer.
        c = mix(vec3(dot(c, LUMA)), c, 0.66) * vec3(0.93, 0.90, 0.86);
        albedo = pow(c, vec3(2.0));
        haze = vec3(0.46, 0.42, 0.37); thick = 0.012;
        diffuse = dusk_light(ndl) * pow(max(n.z, 0.0), 0.28);
    } else { // bare rock: the Moon, or a grey world
        vec2 at = uv + vec2(kind == 5 ? 0.0 : 0.62, 0.0);
        // Seen very small, it is read over all a pixel covers, or its craters boil.
        vec3 t = kind == 5 ? soft_chart(MOON_SMALL, at, MOON_SMALL.z * 0.2 / b.z, 5) : soft_chart(MOON_SMALL, at, 1.2, 2);
        float tone = kind == 5 ? t.r : mix(chart(GIANT, at).a, t.r, 0.25);
        vec2 sl = (t.gb - 0.5) / 0.34;
        vec3 east = normalize(vec3(n.z, 0.0, -n.x) + vec3(1e-4, 0.0, 0.0)), north = cross(n, east);
        vec3 nn = normalize(n - (east * sl.x + north * sl.y) * 0.75);
        float mu = max(dot(nn, l), 0.0);
        albedo = vec3(pow(tone, 1.8)) * vec3(0.54, 0.52, 0.49);
        // Dust sends the sun straight back: a full limb is as bright as the middle.
        diffuse = mix(mu, 2.0 * mu / (mu + max(n.z, 0.05)), 0.6) * smoothstep(-0.03, 0.22, ndl);
    }
    vec3 sun = mix(vec3(1.0), sunlight(), 0.25);
    float disc = clamp((1.0 - d) / px / 1.6 + 0.5, 0.0, 1.0);
    vec3 lin = albedo * sun * diffuse * 2.7 + albedo * vec3(0.002, 0.003, 0.005);
    float day = smoothstep(-0.22, 0.40, dot(n, l));
    if (thick > 0.0) {
        // Looking along the air at the limb: more of it, and bluer or paler than the ground.
        float veil = exp(-max(n.z, 0.0) / (thick * 9.0));
        lin = mix(lin, haze * sun * day * 0.55, veil * 0.62);
    }
    if (gloss > 0.0) lin += sun * gloss * pow(max(dot(reflect(-l, n), vec3(0.0, 0.0, 1.0)), 0.0), 40.0) * 0.16;
    lin = lin * (1.0 + lin * 0.22) / (1.0 + lin * 0.55);
    // Rust burns out to a flat orange where the sun strikes it: a long shoulder instead.
    if (kind == 4) {
        vec3 over = max(lin - 0.22, 0.0);
        lin += over / (1.0 + 2.2 * over) - over;
    }
    // A grain as a camera has it.
    vec3 rgb = shown(lin) + (hash1(dot(floor(gl_FragCoord.xy), vec2(0.131, 0.217))) - 0.5) * 0.022 * smoothstep(0.0, 0.08, dot(lin, LUMA));
    vec4 out_colour = vec4(max(rgb, 0.0), 1.0) * disc;
    if (thick > 0.0 && d > 1.0 - px) {
        float a = exp(-max(d - 1.0, 0.0) / (thick * 0.75)) * (1.0 - disc) * day;
        out_colour += vec4(shown(haze * sun * day * 0.55) * a, a * 0.8);
    }
    return out_colour * clamp(m.w, 0.0, 1.0);
}

vec4 sun_disc() {
    vec3 l = SUN;
    float there = smoothstep(-0.55, -0.05, l.z) * DIM;
    vec2 on = at * (0.64 / 0.235); // in the disc's radii
    float d = length(on);
    if (d > 2.5 || there <= 0.0) return vec4(0.0);
    float disc = clamp((1.0 - d) * f.screen.x * 0.235 * 0.45 + 0.5, 0.0, 1.0);
    vec4 face = vec4(0.0);
    if (d < 1.02) {
        vec3 n = vec3(on, sqrt(max(1.0 - d * d, 0.0)));
        vec2 uv = on / (n.z + 1.25);
        float turn = f.screen.z / 3600.0 * 3.0;
        float a = chart(SUNS, uv * 0.72 + vec2(turn, 0.0)).r;
        float b = chart(SUNS, uv * 0.31 + vec2(0.37, turn)).r;
        float heat = clamp((MAPS ? a * 0.66 + b * 0.44 : 0.66) * 1.05 - 0.22 + pow(n.z, 2.0) * 0.12, 0.0, 1.0);
        vec3 c = mix(vec3(0.62, 0.17, 0.015), vec3(0.97, 0.50, 0.09), smoothstep(0.10, 0.52, heat));
        c = mix(c, vec3(1.0, 0.76, 0.34), smoothstep(0.52, 0.86, heat));
        c = mix(c, vec3(1.0, 0.93, 0.72), smoothstep(0.84, 1.0, heat));
        c *= 0.78 + 0.22 * smoothstep(0.0, 0.55, n.z);
        c += vec3(0.30, 0.13, 0.0) * pow(1.0 - n.z, 3.0);
        face = vec4(c, 1.0) * disc;
    }
    // A soft corona with a few reaching tongues, gone well before the quad's edge.
    float out_by = max(d - 1.0, 0.0);
    float tongue = chart(SUNS, vec2(atan(on.y, on.x) * 0.3183 * 2.0, d * 0.09 - f.screen.z / 3600.0 * 5.0)).b;
    float glow = (exp(-out_by * 22.0) * 0.75 + exp(-out_by * 7.0) * (0.04 + 0.24 * smoothstep(0.45, 0.8, tongue))) * (1.0 - smoothstep(1.3, 2.5, d));
    vec3 halo = mix(vec3(1.0, 0.36, 0.05), vec3(1.0, 0.72, 0.30), exp(-out_by * 14.0));
    face += vec4(halo * glow, glow * 0.35) * (1.0 - face.a);
    return face * there;
}

// The sun as an eye behind a window has it: a small blinding disc, its glare, and six faint spokes off the pane.
vec4 glare(vec2 p) {
    float d = length(p), turn = atan(p.y, p.x);
    float disc = 1.0 - smoothstep(0.115, 0.135, d);
    float spokes = pow(abs(cos(turn * 3.0 + 0.4)), 90.0) * exp(-d * 3.6) * 0.30;
    float bloom = max(exp(-d * 9.0) * 0.9 + 0.018 / (d * d + 0.05) + spokes - 0.03, 0.0);
    vec3 warm = sunlight();
    vec3 c = mix(warm * vec3(1.0, 0.92, 0.80), vec3(1.0, 0.99, 0.95), disc) * max(disc, min(bloom, 1.0));
    return vec4(c * (1.0 - smoothstep(0.6, 1.0, d)), disc);
}

void main() {
    // From the pilot's seat only what the window shows is ever seen.
    if (f.own[13].x > 0.5 && distance(seat_art(gl_FragCoord.xy), SEAT_PANE) > 515.0) discard;
    if (quad == 80 && f.own[13].x > 0.5) {
        colour = glare(at) * vec4(vec3(DIM), DIM);
        return;
    }
    // Home's words stand on the night side by the worlds' own light; only the lists of Sessions have them quieter.
    float low = 1.0 - 0.45 * f.views.y * smoothstep(0.10, 0.40, gl_FragCoord.xy.y / f.screen.y);
    if (quad < 80) {
        float d = length(at);
        float a = (1.0 - smoothstep(0.55, 1.0, d)) * (0.40 + 0.6 * hash1(float(quad) + 13.0)) * DIM;
        vec3 tone = mix(vec3(1.0, 0.90, 0.78), vec3(0.82, 0.88, 1.0), hash1(float(quad) + 29.0));
        colour = vec4(tone * a, a);
    } else if (quad == 80) {
        colour = sun_disc();
        if (colour.a <= 0.0) discard;
    } else if (quad < 87) {
        int i = quad - 81;
        if (f.own[13].x > 0.5) {
            colour = seat_world(i);
            colour.rgb *= DIM;
            colour.a *= DIM;
            return;
        }
        colour = world(i);
        if (colour == vec4(0.0)) discard; // nothing of it here: nothing to blend
        // A coming world keeps its light; the rest stand back behind lists and apps.
        bool coming = f.own[i * 2 + 1].z < -0.5;
        colour.rgb *= coming ? max(f.views.x, DIM) : DIM * low;
        colour.a = min(colour.a, 1.0);
    } else {
        vec2 p = at * 1.1;
        float d = length(p), cover = clamp((1.0 - d) * ball.z + 0.5, 0.0, 1.0);
        if (cover <= 0.0) discard;
        vec3 n = vec3(p, sqrt(max(1.0 - d * d, 0.0)));
        vec3 t = chart(MOON_SMALL, p * 0.07 + float(quad) * 0.173).rgb;
        n = normalize(n - vec3((t.gb - 0.5) / 0.34, 0.0) * 0.8);
        vec3 tint = quad == 89 ? vec3(0.9, 0.52, 0.30) : quad == 91 ? vec3(0.95, 0.80, 0.60) : vec3(0.75, 0.72, 0.68);
        vec3 lin = tint * t.r * t.r * sunlight() * max(dot(n, key(0.45)), 0.0) * 3.2 + 0.002;
        colour = vec4(shown(lin), 1.0) * cover * ball.w * DIM;
    }
}
