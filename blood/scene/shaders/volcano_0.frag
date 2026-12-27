#version 450
#extension GL_GOOGLE_include_directive : require
// The crust, lit live from its baked maps, and the melt where it has broken open.
#include "volcano.glsl"

layout(location = 0) out vec4 colour;

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), u = fract(p);
    u = u * u * (3.0 - 2.0 * u);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) {
    return 0.57 * noise(p) + 0.29 * noise(mat2(1.6, 1.2, -1.2, 1.6) * p) + 0.14 * noise(mat2(1.2, -2.9, 2.9, 1.2) * p);
}
// Distance to the border between the two nearest points, and the number of the nearest one's cell.
vec2 plates(vec2 p) {
    vec2 i = floor(p), u = fract(p);
    float a = 8.0, b = 8.0, id = 0.0;
    for (int y = -1; y <= 1; y++)
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(x, y), at = g + vec2(hash(i + g), hash(i + g + 19.7)) - u;
            float d = dot(at, at);
            if (d < a) { b = a; a = d; id = hash(i + g + 5.3); } else if (d < b) b = d;
        }
    return vec2(sqrt(b) - sqrt(a), id);
}

// A black body's colour as a camera sees it, exposed for the melt: nothing below 750 K, dull red, orange, yellow-white.
vec3 glow(float kelvin) {
    float t = clamp((kelvin - 800.0) / 700.0, 0.0, 1.15);
    float r = 2.6 * pow(t, 2.2);
    return vec3(r, r * clamp(0.02 + 0.62 * pow(t, 3.0), 0.0, 0.75), r * 0.30 * pow(t, 8.0));
}

// The melt along a stroke at `c_s`, across it at `c_t`, `d` art pixels in from the wall, in kelvin: a smooth slow liquid
// under broad thin dark plates of skin that are drawn out along the stroke, fold into ropes where they drag and tear.
// How much of the last place was skin, and the light its wrinkles catch.
float skin_here = 0.0, skin_shine = 0.0;
float melt_along(float c_s, float c_t, float d) {
    float clock = f.own[0].w;
    // Held at the walls, fastest down the middle.
    float side = clamp(1.0 - d / 30.0, 0.0, 1.0);
    vec2 q = vec2(c_s - clock * 12.0 + 14.0 * side * side, c_t);
    q.y += 7.0 * (noise(q / vec2(140.0, 80.0)) - 0.5);
    float body = 1290.0 + 60.0 * (noise(q / vec2(170.0, 70.0) + 3.0) - 0.5);
    vec2 r = vec2(c_s - clock * 7.0 + 20.0 * side * side, q.y);
    // Broad plates, drawn out along the stroke, apart from one another on the bright liquid.
    vec2 bent = r + 24.0 * (vec2(noise(r / 52.0), noise(r / 52.0 + 9.0)) - 0.5);
    vec2 cell = plates(bent / vec2(112.0, 58.0));
    // Some of them are there, and none reaches the walls, so a figure keeps a bright outline.
    float there = smoothstep(0.0, 0.035, cell.x - 0.02 - 0.20 * noise(r / 39.0 + 7.0) * noise(r / 39.0 + 7.0)) * step(fract(cell.y * 5.7), 0.68) * smoothstep(4.0, 11.0, d) * step(c_s, 2500.0);
    float edge = 1.0 - smoothstep(0.07, 0.24, cell.x);
    // Ropes: the skin wrinkles across the flow at its trailing edges, bowed by the drag.
    float ridge = sin((r.x + r.y * r.y / 22.0) / 3.4 + 7.0 * noise(r / 43.0)) * smoothstep(0.25, 0.7, noise(r / vec2(29.0, 61.0) + 41.0));
    skin_here = there;
    skin_shine = there * (0.25 + pow(max(ridge, 0.0), 3.0) * (0.3 + 0.7 * edge));
    float cold = 935.0 + 40.0 * fract(cell.y * 3.1) + 130.0 * edge * edge * edge + 85.0 * ridge * (0.15 + 0.85 * edge);
    // The liquid stands a little hotter where it wells up round a plate.
    float heat = mix(body + 55.0 * smoothstep(0.0, 0.04, cell.x) * smoothstep(0.11, 0.05, cell.x), cold, there);
    return heat + 60.0 * exp(-d / 3.0) + 90.0 * (f.own[1].x - 0.5) + 12.0 * min(f.own[1].y, 5.0);
}
float melt(Cut c) {
    float t = melt_along(c.s, c.t, c.d);
    return c.w > 0.01 ? mix(t, melt_along(c.s2, c.t2, c.d), c.w) : t;
}

// The crust round a figure breaks into pieces: how far this pixel's piece stands in or out (art pixels), the thickness of
// its edge, and its number.
vec3 piece(vec2 p) {
    vec2 cell = plates(p / vec2(46.0, 40.0));
    float id = cell.y;
    return vec3((fract(id * 7.31) - 0.5) * 6.0 + (noise(p / 19.0) - 0.5) * 2.0, 7.0 + 7.0 * fract(id * 3.77), id);
}

// The nearest opening at an art pixel, with the piece's edge already broken off: how far inside, how cooled over (0
// live), and which figure in which cell (cell 4 the colon).
struct Hole { float d, cooled; int i, digit; };
Hole opening(Line l, vec2 p, vec3 rock) {
    Hole best = Hole(-60.0, 0.0, 4, 0);
    // Above and below the time there is nothing to cut.
    if (p.y < l.top - 40.0 || p.y > l.top + l.tall + 40.0) return best;
    int now = int(f.own[0].x), before = int(f.own[0].y);
    float turn = f.own[0].z;
    for (int i = 0; i < 4; i++) {
        float across = p.x - cell_left(l, i);
        if (across < -0.09 * l.wide || across > 1.09 * l.wide) continue;
        int a = (now >> (12 - 4 * i)) & 15, b = (before >> (12 - 4 * i)) & 15;
        int digit = a;
        float d = inside(l, i, a, p), cooled = 0.0;
        if (a != b && turn < 1.0) {
            // The new figure cracks open from its middle out, piece by piece; the old one skins over and closes.
            float open = smoothstep(0.0, 1.0, turn * 1.45 - 0.35 * rock.z);
            d -= 46.0 * (1.0 - open) + (turn < 0.02 ? 60.0 : 0.0);
            float old = inside(l, i, b, p);
            old -= 46.0 * smoothstep(0.35, 1.0, turn + 0.3 * (rock.z - 0.5)) + (turn > 0.98 ? 60.0 : 0.0);
            if (old > d) { d = old; digit = b; cooled = smoothstep(0.0, 0.65, turn); }
        }
        if (d > best.d) best = Hole(d, cooled, i, digit);
    }
    float dots = colon(l, p).d;
    if (dots > best.d) best = Hole(dots, 0.0, 4, 0);
    best.d += rock.x;
    return best;
}

// Straight runs from one random turn to the next, -0.5..0.5.
float jag(float y, float seed) {
    float i = floor(y), u = fract(y);
    return mix(hash(vec2(i, seed)), hash(vec2(i + 1.0, seed)), u) - 0.5;
}

// The thin crack that runs from the figures to just above a question.
float crack_in(Line l, vec2 p) {
    if (f.mood.x < 0.01) return -40.0;
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        if (f.kinds[i].x != 1.0) continue;
        vec4 box = f.boxes[i] * f.screen.xyxy * art_scale();
        float top = l.top + 0.86 * l.tall, end = min(box.y - 30.0, 0.592 * f.screen.y * art_scale());
        if (p.y < top || p.y > end) return -40.0;
        float along = (p.y - top) / max(end - top, 1.0);
        if (along > f.mood.x) return -40.0;
        float from = cell_left(l, 1) + 0.60 * l.wide, to = box.x + 0.42 * box.z;
        float x = mix(from, to, along) + jag(p.y / 83.0, 1.0) * 70.0 + jag(p.y / 23.0, 2.0) * 22.0 + jag(p.y / 7.0, 3.0) * 6.0;
        float half_wide = mix(9.0, 1.4, pow(along, 0.7)) * (0.65 + 0.7 * noise(vec2(p.y / 29.0, 4.0)));
        return half_wide - abs(p.x - x);
    }
    return -40.0;
}

float ggx(vec3 N, vec3 H, float a) {
    float d = clamp(dot(N, H), 0.0, 1.0);
    d = d * d * (a * a - 1.0) + 1.0;
    return a * a / (3.14159 * d * d);
}

vec3 filmic(vec3 x) { return clamp((x * (2.3 * x + 0.04)) / (x * (2.2 * x + 0.62) + 0.13), 0.0, 1.0); }

layout(location = 0) flat in int over;

void main() {
    vec2 screen_p = gl_FragCoord.xy;
    vec2 p = screen_p * art_scale();
    // The second draw goes over him: the rope his feet are behind, and the melt's light on him.
    float tall = f.pet.y * f.screen.y * art_scale();
    vec2 from_feet = (p - vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y) * art_scale()) / max(tall, 1.0);
    if (over == 1 && (f.pet.w < 0.5 || abs(from_feet.x) > 0.9 || from_feet.y > 0.3 || from_feet.y < -1.1)) discard;
    // The foot of the screen is black, and costs nothing: words are there.
    float shown = 1.0 - smoothstep(0.52, 0.625, screen_p.y / f.screen.y);
    // Over the far swells the night takes it: ragged, as rock is, not a ruled line.
    shown *= smoothstep(0.10, 0.245, screen_p.y / f.screen.y + (fbm(p / vec2(260.0, 90.0)) - 0.5) * 0.09
        - 0.05 * smoothstep(0.62, 0.95, screen_p.x / f.screen.x));
    if (p.y >= ART_H - 1.0 || (shown <= 0.0 && f.mood.x < 0.01)) { colour = vec4(0.0, 0.0, 0.0, 1.0); return; }
    bool day = f.who.w < 0.5;
    float clock = f.own[0].w;
    Line l = time_box();
    bool has_time = f.clock.z > 0.0;

    // The view shifts a little with the pages and the phone: what stands higher moves further.
    float rise = height_at(p) - 0.01;
    vec2 ap = p + vec2(f.mood.z * 190.0 + f.mood.y * 260.0, f.mood.w * 140.0) * rise;
    // Heat shimmer over the openings.
    if (has_time && f.own[1].z < 0.5) {
        float above = smoothstep(260.0, 40.0, l.top + 40.0 - p.y) * step(p.y, l.top + 40.0)
            * step(abs(p.x - 540.0), 1.7 * l.wide);
        ap.x += above * (noise(vec2(p.x / 26.0, p.y / 17.0 + clock * 3.3)) - 0.5) * 3.2;
    }
    vec4 map = under(ap);
    vec4 geo = textureLod(baked, clamp(ap, vec2(0.5), vec2(1079.5, ART_H - 0.5)) / TEX, 0.0);
    float z = map.r * 0.35 - 0.10;
    vec3 N = vec3(geo.rg * 2.0 - 1.0, 0.0);
    N.z = sqrt(max(1.0 - dot(N.xy, N.xy), 0.0));
    float ao = geo.b, gloss = geo.a;
    vec3 P = world_at(ap, z);
    vec3 V = normalize(cam_from() - P);

    vec3 broke = has_time && p.y > l.top - 60.0 && p.y < l.top + l.tall + 60.0 ? piece(p) : vec3(0.0, 9.0, 0.5);
    Hole hole = Hole(-60.0, 0.0, 4, 0);
    if (has_time) hole = opening(l, p, broke);
    float thin = has_time ? crack_in(l, p) : -40.0;
    float e = max(hole.d, thin);
    bool cracked = thin > hole.d;
    float cooled = cracked ? 0.0 : hole.cooled;

    // ---- the rock
    // Its broken lip: each piece round an opening is a slab, tipped its own way, its brink catching the light.
    float lip = smoothstep(-20.0, -10.0, e) * step(e, 0.0);
    float brink = 0.0;
    if (lip > 0.0 && !cracked) {
        vec2 grad = vec2(opening(l, p + vec2(3.0, 0.0), broke).d - opening(l, p - vec2(3.0, 0.0), broke).d,
            opening(l, p + vec2(0.0, 3.0), broke).d - opening(l, p - vec2(0.0, 3.0), broke).d);
        vec2 inward = length(grad) > 0.01 ? normalize(grad) : vec2(0.0);
        vec2 tip = vec2(fract(broke.z * 17.3), fract(broke.z * 29.1)) - 0.5;
        N = normalize(mix(N, normalize(vec3(tip * 0.8, 1.0)), 0.75 * lip));
        brink = smoothstep(-7.0, -2.0, e);
        N = normalize(N + vec3(inward.x, -inward.y, 0.0) * brink * 0.9);
        ao = mix(ao, 0.95, 0.7 * lip);
        // A near edge (the opening above it) shows the slab's top, whole and lit; where pieces meet, a dark fracture.
        ao *= 1.0 - 0.8 * (1.0 - smoothstep(0.015, 0.05, plates(p / vec2(46.0, 40.0)).x)) * lip * step(0.45, fract(broke.z * 11.3));
    }

    vec4 field = textureLod(earlier, screen_p / f.screen.xy, 0.0);
    vec3 dir = vec3(field.rg * 2.0 - 1.0, field.b);
    float light = field.a * field.a * 400.0;
    // Charge and work make it hotter; a slow uneven breathing as skins form and tear.
    float power = (0.86 + 0.28 * f.own[1].x + 0.03 * f.own[1].y) * (0.93 + 0.14 * noise(vec2(clock * 0.7, p.x / 260.0)));
    vec3 fire = vec3(1.0, 0.27, 0.035) * light * power * 0.0175;

    float rough = clamp(0.68 - 0.45 * gloss, 0.30, 0.8);
    float a = rough * rough;
    vec3 albedo = vec3(0.030, 0.029, 0.030) * (0.55 + 0.9 * gloss);

    // The melt's light: it rakes, and the glassy skin throws it on toward the eye.
    float how = clamp(length(dir), 0.0, 1.0);
    vec3 Ld = how > 0.01 ? normalize(dir) : vec3(0.0, 0.0, 1.0);
    float ndl = clamp((dot(N, Ld) * how + (1.0 - how) * 0.35 - 0.12) / 0.88, 0.0, 1.0);
    vec3 H = normalize(Ld + V);
    float fresnel = 0.045 + 0.955 * pow(1.0 - clamp(dot(V, H), 0.0, 1.0), 5.0);
    vec3 rock = fire * ndl * ao * (albedo * 4.2 + ggx(N, H, max(a, 0.09)) * fresnel * 0.9 / (0.3 + dot(N, V)));
    // Light that has bounced among the ropes.
    rock += fire * albedo * 0.08 * ao * ao;

    // The night sky: a low cold moon behind and to the left, and the sky's own dim shine on the glass.
    vec3 moon = normalize(vec3(-0.55, 0.62, 0.40));
    vec3 Hm = normalize(moon + V);
    float fm = 0.045 + 0.955 * pow(1.0 - clamp(dot(V, Hm), 0.0, 1.0), 5.0);
    float mdl = clamp(dot(N, moon), 0.0, 1.0);
    vec3 R = reflect(-V, N);
    float sky_up = clamp(R.z, 0.0, 1.0);
    float grazing = 0.04 + 0.96 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0);
    if (!day) {
        // The pool of it on the ground: beyond lies nothing but black.
        float pool = smoothstep(90.0, 620.0, ap.y) * (1.0 - 0.45 * smoothstep(0.2, 0.75, abs(ap.x / 1080.0 - 0.42)));
        vec3 cold = vec3(0.62, 0.70, 0.84);
        rock += cold * mdl * ao * ao * pool * (albedo * 0.7 + ggx(N, Hm, max(a, 0.11)) * fm * 0.85);
        rock += cold * ao * ao * pool * gloss * grazing * 0.075 * (0.3 + sky_up);
    } else {
        // Blue hour before sunrise: a broad dim sky, brightest low in the east.
        float reach = smoothstep(20.0, 400.0, ap.y);
        vec3 zenith = vec3(0.19, 0.29, 0.52), low = vec3(0.55, 0.56, 0.66);
        vec3 sky = mix(low, zenith, sqrt(sky_up));
        rock += ao * reach * (albedo * vec3(0.30, 0.42, 0.66) * (0.5 + 0.5 * N.z) * 1.6
            + sky * grazing * (0.25 + 1.2 * gloss) * ao * 0.55);
        rock += vec3(0.55, 0.66, 0.90) * mdl * ao * reach * ggx(N, Hm, max(a, 0.09)) * fm * 0.55;
    }
    // Close to the melt the crust is still faintly red hot in its seams.
    

    // The rim stands dark against the melt, with a thin hot edge where the light gets over it.
    rock *= 1.0 - 0.7 * smoothstep(-20.0, -6.0, e) * step(e, 0.0) * (0.5 + map.g * 0.5);
    vec3 lit = rock;
    // ---- the melt, seen down in the opening
    if (e > -1.2) {
        vec3 in_hole;
        // The slab's own edge: a face `thick` deep on every side that turns to us, its underside lit by the melt.
        float thick = cracked ? 4.0 : broke.y;
        float under_far = cracked ? 1.0 : opening(l, p - vec2(0.0, thick * 1.9), broke).d;
        float under_side = cracked ? 1.0 : min(opening(l, p - vec2(thick * 0.75, 0.0), broke).d,
            opening(l, p + vec2(thick * 0.75, 0.0), broke).d);
        if (under_far > 0.0 && under_side > 0.0) {
            Cut flow = Cut(thin, p.y * 1.3, 0.0, 0.0, 0.0, 0.0);
            if (!cracked) {
                flow = hole.i == 4 ? colon(l, p) : figure(l, hole.i, hole.digit, p);
                flow.d = hole.d;
            }
            float t = melt(flow);
            // It lies below, in the shade of the far wall just here.
            if (!cracked) t -= 90.0 * (1.0 - smoothstep(0.0, 16.0, opening(l, p - vec2(0.0, thick * 1.9 + 14.0), broke).d));
            t -= cooled * 520.0;
            in_hole = glow(t) + vec3(0.004, 0.003, 0.003) + vec3(0.050, 0.030, 0.024) * skin_shine * (1.0 - cooled);
        } else {
            // How near the foot of the face this is: 0 under the brink, 1 at the melt.
            float foot = 0.0;
            vec2 way = under_far <= 0.0 ? vec2(0.0, thick * 1.9)
                : vec2(opening(l, p + vec2(thick * 0.75, 0.0), broke).d <= 0.0 ? -thick * 0.75 : thick * 0.75, 0.0);
            for (int k = 1; k <= 4; k++) {
                if (opening(l, p - way * float(k) / 4.0, broke).d <= 0.0) break;
                foot = float(k) / 4.0;
            }
            float band = noise(vec2(p.x / 21.0, p.y / 4.0));
            float t = 830.0 + 390.0 * foot + 50.0 * (band - 0.5);
            in_hole = glow(t - cooled * 420.0) * (0.75 + 0.5 * band)
                + vec3(0.040, 0.013, 0.004) * (0.3 + foot) * (0.6 + 0.8 * fract(broke.z * 5.1));
        }
        lit = mix(rock, in_hole, smoothstep(-1.2, 1.2, e));
    }
    // The brink of each slab: thin, and hot where the melt shines over it.
    lit += glow(1150.0 - cooled * 400.0) * 0.45 * smoothstep(-3.0, -0.5, e) * step(e, 0.0);

    // ---- rare sparks, thrown up from the figures
    if (has_time && f.own[1].z < 0.5 && p.y < l.top + l.tall && p.y > l.top - 330.0) {
        for (int k = 0; k < 7; k++) {
            float every = 7.0 + 1.7 * float(k);
            float turn = floor((clock + 3.1 * float(k)) / every), age = fract((clock + 3.1 * float(k)) / every) * every;
            if (age > 1.1 || hash(vec2(turn, float(k))) > 0.7) continue;
            vec2 from = vec2(l.left + l.wide * (0.3 + 2.6 * hash(vec2(turn, float(k) + 9.0))), l.top + 0.22 * l.tall);
            vec2 v = vec2((hash(vec2(turn, 3.0)) - 0.5) * 170.0, -240.0 - 170.0 * hash(vec2(turn, 4.0)));
            vec2 at = from + v * age + vec2(0.0, 0.5 * 300.0 * age * age);
            vec2 tail = (v + vec2(0.0, 300.0 * age)) * 0.030;
            vec2 q = p - at;
            float along = clamp(dot(q, -tail) / max(dot(tail, tail), 1.0), 0.0, 1.0);
            float d = length(q + tail * along);
            lit += glow(1420.0 - 380.0 * age) * smoothstep(1.7, 0.4, d) * (1.0 - age / 1.1) * (1.0 - 0.7 * along);
        }
    }

    // Words are on true black: nothing under a question or a line, the crack stops above the question.
    float clear = shown;
    for (int i = 0; i < int(f.counts.x + 0.5); i++) {
        if (f.kinds[i].x == 6.0) continue;
        vec4 box = f.boxes[i] * f.screen.xyxy;
        clear *= 1.0 - f.kinds[i].y * smoothstep(box.y - 46.0, box.y - 6.0, screen_p.y)
            * smoothstep(box.y + box.w + 46.0, box.y + box.w + 6.0, screen_p.y);
    }
    if (thin > -3.0) clear = max(clear, smoothstep(-3.0, 0.0, thin));
    // His own shadow on the crust.
    if (f.pet.w > 0.5) {
        vec2 q = (screen_p - vec2(f.counts.w * f.screen.x, f.pet.x * f.screen.y)) / (f.pet.y * f.screen.y);
        lit *= 1.0 - 0.6 * exp(-dot(q * vec2(2.3, 8.0), q * vec2(2.3, 8.0)));
    }
    vec3 out_colour = pow(filmic(lit * clear), vec3(1.0 / 2.2));
    // A toe, so that the deep shade between ropes is the screen's own black.
    out_colour = max(out_colour - 0.022, 0.0) / 0.978;
    // Dithered, but black stays black.
    float grain = (hash(screen_p) - 0.5) / 255.0;
    colour = vec4(out_colour + grain * step(vec3(0.004), out_colour), 1.0);
    if (over == 1) {
        float crest = -0.075 + 0.05 * from_feet.x * from_feet.x + 0.02 * (noise(p / 23.0) - 0.5);
        float rope = smoothstep(crest - 0.01, crest + 0.012, from_feet.y) * smoothstep(0.9, 0.55, abs(from_feet.x));
        // His body: a ball above his feet.
        vec2 q = (from_feet - vec2(0.0, -0.52)) / vec2(0.46, 0.46);
        float body = smoothstep(1.15, 0.85, length(q)) * (1.0 - rope);
        float facing = dot(q, vec2(-0.78, -0.62));
        float dark = body * 0.72 * smoothstep(0.45, -0.75, facing);
        vec3 warm = vec3(0.30, 0.13, 0.02) * body * smoothstep(0.05, 0.95, facing) * shown;
        colour = vec4(colour.rgb * rope + warm, max(rope, dark));
    }
}
