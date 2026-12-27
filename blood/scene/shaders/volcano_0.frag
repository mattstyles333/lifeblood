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

// The melt at an art pixel `p`, `in_by` pixels inside its opening. Returns kelvin.
float melt(vec2 p, float in_by) {
    float clock = f.own[0].w;
    // Viscous: held at the walls, fastest down the middle. It runs down the slope, toward the viewer.
    float middle = smoothstep(0.0, 34.0, in_by);
    vec2 bend = vec2(noise(p / 220.0 + 3.1), noise(p / 220.0 + 17.7)) - 0.5;
    // One frame for the whole picture (a turning one shears far from its middle); the flow bends by being pushed about.
    vec2 way = normalize(vec2(0.14, 1.0));
    vec2 across = vec2(way.y, -way.x);
    float heat = 0.0;
    // Two layers carried in turn, each faded out before it is stretched.
    for (int k = 0; k < 2; k++) {
        float phase = fract(clock / 9.0 + 0.5 * float(k));
        float weight = 1.0 - abs(2.0 * phase - 1.0);
        vec2 q = p - way * (phase - 0.5) * 66.0 + float(k) * 71.3 + bend * 90.0;
        vec2 s = vec2(dot(q, across), dot(q, way) * 0.62);
        vec2 w = s + 30.0 * (vec2(noise(s / 47.0), noise(s / 47.0 + 5.0)) - 0.5) + 6.0 * (vec2(noise(s / 11.0), noise(s / 11.0 + 3.0)) - 0.5);
        // Churning melt: clots a little cooler than what wells up between them.
        float t = 1285.0 + 200.0 * (noise(w / 34.0) - 0.5) + 90.0 * (noise(w / 12.0 + 40.0) - 0.5) + 70.0 * (noise(w / 3.5) - 0.5);
        // Veins of the hottest drawn up between them.
        t += 90.0 * pow(1.0 - abs(2.0 * noise(w / vec2(17.0, 30.0) + 23.0) - 1.0), 5.0);
        // Rafts of dark skin: small slabs, hot in the joints, grainy, carried along.
        vec2 skin = plates((s + 26.0 * (vec2(noise(s / 23.0), noise(s / 23.0 + 3.0)) - 0.5) + 7.0 * (vec2(noise(s / 6.0), noise(s / 6.0 + 9.0)) - 0.5)) / vec2(37.0, 25.0));
        float patchy = noise(s / 58.0 + 7.0) - 0.20 * (1.0 - middle) + 0.34 * (skin.y - 0.5) - 0.06;
        float formed = smoothstep(0.52, 0.55, patchy) * smoothstep(0.05, 0.11, skin.x + 0.16 * (noise(s / 7.0) - 0.5));
        float crease = 1.0 - abs(2.0 * noise(vec2(s.x / 19.0, s.y / 5.0) + 2.5 * noise(s / 21.0)) - 1.0);
        float cold = 850.0 + 80.0 * skin.y + 120.0 * (noise(s / 3.5 + 11.0) - 0.5) + 210.0 * pow(crease, 4.0) + 260.0 * smoothstep(0.38, 0.05, skin.x);
        heat += weight * mix(t, cold, formed);
    }
    // Sheared against the wall the skin keeps tearing: a hot thread along the edge.
    heat += 150.0 * exp(-in_by / 8.0) * smoothstep(0.30, 0.75, noise(p / 17.0 - vec2(0.0, clock * 0.8)));
    return heat + 90.0 * (f.own[1].x - 0.5) + 12.0 * min(f.own[1].y, 5.0);
}

// How far inside an opening an art pixel is, in art pixels, and how cooled over that opening is (0 live, 1 skinned).
vec2 opening(Line l, vec2 p, vec4 map) {
    // The edge breaks along the baked plates, so it is slabs and not a stencil.
    float ragged = (map.g - 0.5) * 6.0 + (map.b - 0.5) * 7.0 + (noise(p / 9.0) - 0.5) * 4.0 + (noise(p / 31.0) - 0.5) * 11.0;
    int now = int(f.own[0].x), before = int(f.own[0].y);
    float turn = f.own[0].z;
    vec2 best = vec2(-40.0, 0.0);
    // Above and below the time there is nothing to cut.
    if (p.y < l.top - 50.0 || p.y > l.top + l.tall + 50.0) return best;
    for (int i = 0; i < 4; i++) {
        int a = (now >> (12 - 4 * i)) & 15, b = (before >> (12 - 4 * i)) & 15;
        float d = figure(l, i, now, p);
        if (a != b && turn < 1.0) {
            // The new figure cracks open from its middle out, plate by plate.
            float open = smoothstep(0.0, 1.0, turn * 1.45 - 0.35 * map.g);
            float fresh = d - 34.0 * (1.0 - open) - (turn < 0.02 ? 40.0 : 0.0);
            // The old one skins over, darkens, and the plates close on it.
            float shut = smoothstep(0.35, 1.0, turn + 0.3 * (map.b - 0.5));
            float old = figure(l, i, before, p) - 34.0 * shut - (turn > 0.98 ? 40.0 : 0.0);
            if (old > fresh) { if (old + ragged > best.x) best = vec2(old + ragged, smoothstep(0.0, 0.65, turn)); continue; }
            d = fresh;
        }
        if (d + ragged > best.x) best = vec2(d + ragged, 0.0);
    }
    float dots = colon(l, p) + ragged * 0.6;
    if (dots > best.x) best = vec2(dots, 0.0);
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
        float top = l.top + 0.86 * l.tall, end = box.y - 30.0;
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

void main() {
    vec2 screen_p = gl_FragCoord.xy;
    vec2 p = screen_p * art_scale();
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
    N = normalize(N + vec3(noise(ap / 3.1) - 0.5, noise(ap / 3.1 + 31.0) - 0.5, 0.0) * 0.34
        + vec3(noise(ap / 7.0 + 5.0) - 0.5, noise(ap / 7.0 + 57.0) - 0.5, 0.0) * 0.22);
    vec3 P = world_at(ap, z);
    vec3 V = normalize(cam_from() - P);

    vec2 cut = has_time ? opening(l, p, map) : vec2(-40.0, 0.0);
    float thin = has_time ? crack_in(l, p) : -40.0;
    float e = max(cut.x, thin);
    float cooled = cut.x >= thin ? cut.y : 0.0;

    // ---- the rock
    // Its broken lip: the edge of the slab round an opening stands up and leans in.
    float lip = smoothstep(-30.0, -8.0, e) * step(e, 0.0);
    if (lip > 0.0) {
        vec2 grad = vec2(opening(l, p + vec2(3.0, 0.0), map).x - opening(l, p - vec2(3.0, 0.0), map).x,
            opening(l, p + vec2(0.0, 3.0), map).x - opening(l, p - vec2(0.0, 3.0), map).x);
        if (thin > cut.x) grad = vec2(crack_in(l, p + vec2(3.0, 0.0)) - crack_in(l, p - vec2(3.0, 0.0)), 0.0);
        vec2 inward = length(grad) > 0.01 ? normalize(grad) : vec2(0.0);
        // Each plate tipped its own way; the brink rounds over into the hole.
        vec3 tipped = normalize(vec3((map.g - 0.5) * 0.9, (map.b - 0.5) * 0.9, 1.0));
        N = normalize(mix(N, tipped, 0.5 * lip));
        float brink = smoothstep(-17.0, -1.0, e);
        N = normalize(N + vec3(inward.x, -inward.y, 0.0) * brink * 0.55);
        ao = mix(ao, 0.9, 0.6 * lip);
        // The joints between the plates of the lip.
        N.xy *= 1.0 - 0.5 * map.a * lip;
        ao *= 1.0 - 0.75 * map.a * lip;
    }

    vec4 field = textureLod(earlier, screen_p / f.screen.xy, 0.0);
    vec3 dir = vec3(field.rg * 2.0 - 1.0, field.b);
    float light = field.a * field.a * 400.0;
    // Charge and work make it hotter; a slow uneven breathing as skins form and tear.
    float power = (0.86 + 0.28 * f.own[1].x + 0.03 * f.own[1].y) * (0.93 + 0.14 * noise(vec2(clock * 0.7, p.x / 260.0)));
    vec3 fire = vec3(1.0, 0.27, 0.035) * light * power * 0.0135;

    float rough = clamp(0.66 - 0.55 * gloss, 0.17, 0.8);
    float a = rough * rough;
    vec3 albedo = vec3(0.030, 0.029, 0.030) * (0.55 + 0.9 * gloss);

    // The melt's light: it rakes, and the glassy skin throws it on toward the eye.
    float how = clamp(length(dir), 0.0, 1.0);
    vec3 Ld = how > 0.01 ? normalize(dir) : vec3(0.0, 0.0, 1.0);
    float ndl = clamp(dot(N, Ld) * how + (1.0 - how) * 0.55, 0.0, 1.0);
    vec3 H = normalize(Ld + V);
    float fresnel = 0.045 + 0.955 * pow(1.0 - clamp(dot(V, H), 0.0, 1.0), 5.0);
    vec3 rock = fire * ndl * ao * ao * (albedo * 0.7 + ggx(N, H, max(a, 0.05)) * fresnel * 1.7 / (0.3 + dot(N, V)));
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
    rock += glow(1050.0) * 0.7 * map.a * smoothstep(-22.0, -4.0, e) * step(e, 0.0) * step(0.55, map.b) * (1.0 - cooled);

    // The rim stands dark against the melt, with a thin hot edge where the light gets over it.
    rock *= 1.0 - 0.7 * smoothstep(-20.0, -6.0, e) * step(e, 0.0) * (0.5 + map.g * 0.5);
    vec3 lit = rock;
    // ---- the melt, seen down in the opening
    if (e > -1.2) {
        float deep = thin > cut.x ? 9.0 : (16.0 + 34.0 * noise(vec2(p.x / 23.0, 7.0)) + 8.0 * noise(vec2(p.x / 6.0, 9.0))) - 10.0 * cooled;
        // Looking down and away, the far wall shows under the upper edge: what is `deep` further up is still open.
        vec2 up = p - vec2(0.0, deep);
        float there = thin > cut.x ? thin : opening(l, up, under(up)).x;
        vec3 in_hole;
        if (there > 0.0) {
            float t = melt(up, max(there, e * 0.6));
            t -= cooled * 520.0 + cooled * 90.0 * (noise(p / 9.0) - 0.5);
            // Beside the walls the depth is in its own shade of crust.
            t -= 70.0 * smoothstep(9.0, 0.0, there) * smoothstep(0.45, 0.7, noise(p / 15.0));
            // Under the far wall it lies in that wall's shade of cooling skin.
            t -= 120.0 * (1.0 - smoothstep(0.0, 14.0, opening(l, p - vec2(0.0, deep + 12.0), under(p - vec2(0.0, deep + 12.0))).x));
            in_hole = glow(t) + vec3(0.004, 0.003, 0.003);
        } else {
            // The wall: broken crust, glowing from below, dripped and ledged.
            float above = 0.0;
            for (int k = 1; k <= 5; k++) {
                vec2 q = p - vec2(0.0, deep * float(k) / 5.0);
                if (thin <= cut.x && opening(l, q, under(q)).x <= 0.0) break;
                above = float(k) / 5.0;
            }
            // `above` is near 1 at the wall's foot, near 0 at its brink. The wall is the broken ends of slabs.
            vec2 bent = p + 7.0 * (vec2(noise(p / 9.0), noise(p / 9.0 + 8.0)) - 0.5);
            vec2 block = plates(bent / vec2(19.0, 26.0));
            float grain = noise(p / 3.5) - 0.5;
            above = clamp(above + (noise(bent / vec2(8.0, 5.0)) - 0.5) * 0.30, 0.0, 1.0);
            float t = 640.0 + 540.0 * above * above + 110.0 * (block.y - 0.5) + 90.0 * grain;
            float joint = smoothstep(0.16, 0.02, block.x);
            in_hole = glow(t - cooled * 420.0) * (1.0 - 0.75 * joint * (1.0 - above)) * (0.45 + 1.1 * fract(block.y * 7.3)) * 0.8
                // Black rock, warmed by the melt below on the faces that turn to it.
                + vec3(0.050, 0.014, 0.004) * fract(block.y * 13.1) * (0.6 + grain) * (1.0 - joint);
        }
        lit = mix(rock, in_hole, smoothstep(-1.2, 1.2, e));
    }
    // The brink itself is thin and still soft: a hot line under the far edge of each slab.
    lit += glow(1230.0 - cooled * 400.0) * 0.7 * smoothstep(-4.0, -0.5, e) * step(e, 0.0)
        * smoothstep(0.25, 0.65, fbm(p / 14.0));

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
        lit *= 1.0 - 0.86 * exp(-dot(q * vec2(2.3, 8.0), q * vec2(2.3, 8.0)));
    }
    vec3 out_colour = pow(filmic(lit * clear), vec3(1.0 / 2.2));
    // A toe, so that the deep shade between ropes is the screen's own black.
    out_colour = max(out_colour - 0.022, 0.0) / 0.978;
    // Dithered, but black stays black.
    float grain = (hash(screen_p) - 0.5) / 255.0;
    colour = vec4(out_colour + grain * step(vec3(0.004), out_colour), 1.0);
}
