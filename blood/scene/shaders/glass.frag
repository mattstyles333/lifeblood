#version 450
#extension GL_GOOGLE_include_directive : require
#include "glass.glsl"
layout(location = 0) in vec3 ray;
layout(location = 1) in vec2 at;
layout(location = 0) out vec4 colour;

// The form is convex and `form` is a convex function, so Newton's method from outside never steps past the surface.
// These are all the steps there are: at most ENTER + BOUNCES * LEAVE of `form` for a pixel.
const int ENTER = 9, LEAVE = 3, BOUNCES = 3;
// Outside the faces pushed out this far, what hangs in the air is under half a step of 8-bit colour.
const float OUT_OF_REACH = 0.22;
const float MELT_SIDES = 0.19, MELT = 0.085;
// The broad faces swell a little, so they draw the lights behind them out into bands.
const float SWELL = 0.09;
// How far each colour bends. Wider apart than real glass, for the rainbows.
const vec3 BENDS = vec3(1.462, 1.49, 1.522);

// Below 0 inside. `way` is its gradient, and points out of the glass.
float form(vec3 p, out vec3 way) {
    vec3 d = vec3(dot(f.sides[0].xyz, p) - f.sides[0].w, dot(f.sides[1].xyz, p) - f.sides[1].w, dot(f.sides[2].xyz, p) - f.sides[2].w);
    float most = max(d.x, max(d.y, d.z));
    vec3 e = exp((d - most) / MELT_SIDES);
    float sum = e.x + e.y + e.z;
    e /= sum;
    vec3 round = f.sides[0].xyz * e.x + f.sides[1].xyz * e.y + f.sides[2].xyz * e.z;
    float swell = SWELL * dot(p, p);
    d = vec3(most + MELT_SIDES * log(sum), dot(f.faces[0].xyz, p) - f.faces[0].w + swell, dot(f.faces[1].xyz, p) - f.faces[1].w + swell);
    most = max(d.x, max(d.y, d.z));
    e = exp((d - most) / MELT);
    sum = e.x + e.y + e.z;
    e /= sum;
    way = round * e.x + f.faces[0].xyz * e.y + f.faces[1].xyz * e.z + 2.0 * SWELL * (e.y + e.z) * p;
    return most + MELT * log(sum);
}

// Where the ray `o + t d` is inside the flat sides and swelling faces, pushed out by `grow`: from x to y, none if x > y.
// `form` is never below the greatest of those, so the glass is inside this, close to it everywhere but at the edges.
vec2 hull(vec3 o, vec3 d, float grow) {
    vec3 a = vec3(dot(f.sides[0].xyz, o) - f.sides[0].w, dot(f.sides[1].xyz, o) - f.sides[1].w, dot(f.sides[2].xyz, o) - f.sides[2].w) - grow;
    vec3 b = vec3(dot(f.sides[0].xyz, d), dot(f.sides[1].xyz, d), dot(f.sides[2].xyz, d));
    b = mix(b, vec3(1e-6), lessThan(abs(b), vec3(1e-6)));
    vec3 t = -a / b;
    vec3 from = mix(t, vec3(-1e9), greaterThan(b, vec3(0.0))), to = mix(t, vec3(1e9), lessThan(b, vec3(0.0)));
    vec2 in_at = vec2(max(from.x, max(from.y, from.z)), min(to.x, min(to.y, to.z)));
    for (int i = 0; i < 2; i++) {
        float half_b = 0.5 * dot(f.faces[i].xyz, d) + SWELL * dot(o, d);
        float c = dot(f.faces[i].xyz, o) - f.faces[i].w + SWELL * dot(o, o) - grow;
        float disc = half_b * half_b - SWELL * c;
        if (disc < 0.0) return vec2(1e9, -1e9);
        // The nearer root by the form that loses no digits when the two are far apart.
        float q = -(half_b + (half_b < 0.0 ? -1.0 : 1.0) * sqrt(disc));
        float one = q / SWELL, other = c / (abs(q) < 1e-9 ? 1e-9 : q);
        in_at = vec2(max(in_at.x, min(one, other)), min(in_at.y, max(one, other)));
    }
    return in_at;
}

// The way the eye looks, and its right and up, in the form's space.
vec3 ahead, right, up;

// The colour of the light that stands around the form, by its place to the right and up.
vec3 hues(vec3 x, vec3 y) {
    return f.amber * (smoothstep(-0.1, 0.6, x) + smoothstep(0.2, 0.7, -y - 0.3 * x)) + f.violet * smoothstep(0.2, 0.7, y - 0.5 * x)
        + f.teal * smoothstep(0.1, 0.7, -x + 0.3 * y);
}

// That light: brighter in some places than others, so no edge is lit evenly.
vec3 around(vec3 x, vec3 y) {
    vec3 beat = 0.5 + 0.5 * sin(6.0 * x - 5.0 * y + 1.0);
    return (hues(x, y) + 0.10) * (0.16 + 2.6 * beat * beat * beat);
}

// How far a direction turns from one pixel to the next. Lights are blurred by it, so none is thinner than a pixel and
// nothing glitters as the glass turns.
float spread(vec3 d) { return min(0.6 * (length(dFdx(d)) + length(dFdy(d))), 0.6); }

// The lamps in three directions at once, one for each colour: `bends * d + turn * n`.
vec3 lamps(vec3 d, vec3 n, vec3 bends, vec3 turn, float blur) {
    vec3 c = vec3(0.0);
    for (int i = 0; i < 6; i++) {
        Lamp l = f.lamps[i];
        vec3 z = bends * dot(d, l.toward) + turn * dot(n, l.toward);
        if (max(z.r, max(z.g, z.b)) < 0.05) continue; // behind
        vec3 x = abs(bends * dot(d, l.across) + turn * dot(n, l.across) + z * l.fringe * vec3(-1.0, 0.0, 1.0)); // colours a little apart
        vec3 y = abs(bends * dot(d, l.rise) + turn * dot(n, l.rise));
        vec3 by = 1.0 / max(z, 0.05);
        float soft = l.soft + blur;
        // Behind, or wide of the lamp in all three colours: it adds nothing.
        if (all(bvec3(z.r < 0.05 || x.r * by.r >= l.half_width + soft, z.g < 0.05 || x.g * by.g >= l.half_width + soft,
                z.b < 0.05 || x.b * by.b >= l.half_width + soft))) continue;
        vec3 in_x = 1.0 - smoothstep(l.half_width - soft, l.half_width + soft, x * by);
        vec3 in_y = 1.0 - smoothstep(l.half_height * 0.3, l.half_height, y * by);
        c += l.colour * in_x * in_y * step(0.05, z) * l.half_width / (l.half_width + blur);
    }
    // A thin hoop of light all the way round, well off to the side of the view: every rounded edge finds it, which draws
    // the edges as fine bright lines. Its colour goes round with it.
    vec3 z = bends * dot(d, ahead) + turn * dot(n, ahead);
    vec3 off = (z - 0.66) / (0.045 + 0.5 * blur);
    // The hoop is thin: more than this far from it, it is under a step of 8-bit colour.
    if (min(abs(off.r), min(abs(off.g), abs(off.b))) >= 3.6) return c;
    vec3 x = bends * dot(d, right) + turn * dot(n, right);
    vec3 y = bends * dot(d, up) + turn * dot(n, up);
    vec3 hoop = exp(-off * off) * 0.045 / (0.045 + 0.5 * blur) * 1.35;
    c += 0.95 * hoop * around(x, y);
    return c;
}

// Light of the agents along a straight way inside the glass.
vec3 carried(vec3 from, vec3 d, float len) {
    vec3 c = vec3(0.0);
    for (uint i = 0u; i < f.carried_count; i++) {
        vec3 to = f.carried[i].xyz - from;
        vec3 off = to - d * clamp(dot(to, d), 0.0, len);
        float near = dot(off, off);
        vec3 hue = i % 3u == 0u ? f.amber : i % 3u == 1u ? f.teal : f.violet;
        c += f.carried[i].w * (mix(hue, vec3(1.0), 0.35) * 7.0 * exp(-near * 1900.0) + hue * 0.0032 / (near + 0.004) * exp(-near * 16.0));
    }
    return c;
}

void main() {
    vec3 d = normalize(ray);
    float middle = -dot(f.eye, d);
    vec3 nearest = f.eye + d * middle;
    float room = f.reach * f.reach - dot(nearest, nearest);
    colour = vec4(0.0);
    ahead = -normalize(f.eye); right = normalize(f.right); up = normalize(f.up);
    if (room <= 0.0) return;

    vec2 wide = hull(f.eye, d, OUT_OF_REACH);
    if (wide.x > wide.y) return;

    // In: to the surface, or to the place that passes closest to it.
    float t = middle - sqrt(room), past = 1e9, past_slope = 0.0, away = 0.0, closest = 1.0;
    vec3 n;
    for (int i = 0; i < ENTER; i++) {
        away = form(f.eye + d * t, n);
        closest = min(closest, max(away, 0.0));
        float slope = dot(n, d);
        if (slope >= 0.0 && away > 0.0) { past = t; past_slope = slope; t -= 0.5 * away; continue; }
        if (abs(away) < 0.0004) break;
        // Past the glass, on the way down to the place closest to it: the convex `form` can fall no further than its
        // slope times what is left to where it rose again.
        if (away > 0.0 && slope * (t - past) < (away > 8.0 * f.pixel * t ? max(0.001, 0.02 * away) : 2e-4)) break;
        float next = t - away / min(slope, -0.02);
        t = next < past ? next : mix(t, past, clamp(-slope / (past_slope - slope), 0.1, 0.9));
    }
    vec3 p = f.eye + d * t;
    float pixel = f.pixel * t;
    float cover = 1.0 - smoothstep(0.0, 1.5 * pixel, closest);

    vec3 air = vec3(0.0);
    if (cover < 1.0) {
        // Outside, a little of the brightest edges' light hangs in the air.
        vec3 out_to = normalize(p);
        air = smoothstep(0.0, 0.25, room) * 0.02 * exp(-closest * 26.0) * hues(vec3(dot(out_to, right)), vec3(dot(out_to, up)));
    }

    vec3 c = vec3(0.0);
    // A few pixels beyond the edge are followed too, so that `spread` is right at the edge itself.
    if (closest < 4.0 * pixel) {
        n = normalize(n);
        float facing = clamp(-dot(d, n), 0.0, 1.0);
        float mirror = 0.04 + 0.96 * pow(1.0 - facing, 5.0);
        vec3 back = reflect(d, n);
        c = mirror * lamps(back, n, vec3(1.0), vec3(0.0), 0.04 + spread(back));
        // The outline mirrors what stands just behind it.
        float outline = 1.0 - smoothstep(0.0, 0.34, facing);
        float corner = smoothstep(0.72, 1.05, length(p.xy));
        if (outline > 0.0) c += outline * outline * (4.5 + 7.0 * corner) * around(vec3(dot(n, right)), vec3(dot(n, up)));
        // A sweep of light shows where the glass is rounded, not on its broad faces.
        float rounded = 1.0 - smoothstep(0.35, 0.95, max(dot(n, f.faces[0].xyz), dot(n, f.faces[1].xyz)));
        float angle = f.sweeps[0].z + f.sweeps[1].z > 0.0 ? atan(p.y, p.x) : 0.0;
        for (int i = 0; i < 2; i++) {
            if (f.sweeps[i].z <= 0.0) continue;
            float round_to = abs(mod(angle - f.sweeps[i].x + 9.42477796, 6.28318531) - 3.14159265);
            float off = (round_to - f.sweeps[i].y) / f.sweeps[i].w;
            c += f.sweeps[i].z * exp(-off * off) * (0.22 * rounded + 5.0 * outline * outline) * mix(f.amber, vec3(1.0), 0.45);
        }

        vec3 through = vec3(1.0 - mirror);
        d = refract(d, n, 1.0 / BENDS.g);
        for (int i = 0; i < BOUNCES; i++) {
            // Out: from the faces, or the far side of the sphere if nearer, back to the surface.
            float ahead = dot(p, d);
            float len = -ahead + sqrt(max(ahead * ahead - dot(p, p) + f.reach * f.reach, 0.0));
            len = max(min(len, hull(p, d, 0.0).y), 0.0);
            for (int k = 0; k < LEAVE; k++) {
                float step_back = form(p + d * len, n) / max(dot(n, d), 0.05);
                len = max(len - step_back, 0.0);
                // There already, as on the broad faces the first step is: another would move nothing that shows.
                if (abs(step_back) < 1e-4) break;
            }
            // The agents' lights are seen once each, not again in every reflection.
            if (i == 0) c += through * carried(p, d, len);
            p += d * len;
            n = normalize(n);
            float facing_out = clamp(dot(d, n), 0.001, 1.0);
            vec3 cosine = sqrt(max(1.0 - BENDS * BENDS * (1.0 - facing_out * facing_out), 0.0));
            vec3 side = (BENDS * facing_out - cosine) / (BENDS * facing_out + cosine);
            vec3 along = (facing_out - BENDS * cosine) / (facing_out + BENDS * cosine);
            vec3 kept = 0.5 * (side * side + along * along);
            vec3 weight = through * (1.0 - kept) * smoothstep(0.0, 0.35, cosine);
            // Worked out for every pixel: `spread` looks at its neighbours.
            float blur = 0.02 + 0.05 * float(i) + spread(BENDS.g * d + (cosine.g - BENDS.g * facing_out) * n);
            if (max(weight.r, max(weight.g, weight.b)) > 1e-4) c += weight * lamps(d, n, BENDS, cosine - BENDS * facing_out, blur);
            through *= kept;
            d = reflect(d, n);
        }
    }
    // Where the clock and the lines under it stand, nothing gets too bright for white text.
    vec2 from_top = vec2(at.x * 0.5 + 0.5, 0.5 - at.y * 0.5);
    float text = (1.0 - smoothstep(0.36, 0.40, from_top.y)) * smoothstep(0.08, 0.11, from_top.y) * (1.0 - smoothstep(0.68, 0.80, from_top.x));
    float light = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c *= mix(1.0, 1.0 / (1.0 + light / 0.16), text);
    // Covered after the bright light has rolled off, or the edge of a bright rim would be a hard step.
    vec3 inside = cover > 0.0 ? shown(c, gl_FragCoord.xy) * cover : vec3(0.0);
    colour = vec4(inside + (cover < 1.0 ? shown(air, gl_FragCoord.xy) * (1.0 - cover) : vec3(0.0)), cover);
}
