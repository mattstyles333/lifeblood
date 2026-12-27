#version 450
#define LAND_LOOK
#include "common.glsl"
layout(location = 0) in vec4 at_open;      // open to the sky, 0..1; below 0 on a tree
layout(location = 1) in vec3 normal_lit;   // x and z of the normal, and how far the light clears the skyline
// Noise too broad to change between two points of the mesh, worked out at them: the wind, the big patches and the woods.
layout(location = 2) in vec2 air_wood;
layout(location = 3) in vec3 broad;
layout(location = 5) in float mist_broad;  // the two broad octaves of the mist's top, at the mesh's points
layout(location = 4) in float course;      // `stream`, straight between two rows of the mesh
layout(location = 0) out mediump vec4 colour;

// How much of a pattern of this size is left when one pixel covers `pixel` of the ground: none before it could sparkle.
float seen(float size, float pixel) { return 1.0 - smoothstep(0.12, 0.45, pixel / size); }

mediump vec3 water(vec3 ray, float pixel, vec2 p) {
    // Two slow, uneven swells instead of waves in rows.
    vec2 w = noised(vec2(p.x * 0.5, p.y * 0.25) + drift(3.0), LOOP * 0.25).yz * 0.030
        + noised(p + drift(-5.0).yx, LOOP).yz * 0.022 * seen(1.0, pixel);
    vec3 n = normalize(vec3(-w.x, 1.0, -w.y));
    vec3 back = reflect(ray, n);
    back.y = abs(back.y);
    float fresnel = 0.04 + 0.96 * pow(1.0 - max(dot(n, -ray), 0.0), 4.0);
    float glint = max(dot(back, f.toward), 0.0);
    return mix(f.zenith * 0.22, sky(vec3(back.x, back.y * 0.8, back.z)), min(fresnel + 0.22, 1.0)) * 0.85 + f.glow * 0.5 * pow(glint, 90.0);
}

void main() {
    vec3 at = at_open.xyz;
    vec3 path = at - f.eye;
    float far = length(path);
    vec3 ray = path / far;
    vec2 p = at.xz;
    vec2 across = fwidth(p);
    float pixel = max(max(across.x, across.y), fwidth(p.y + at.y)); // small patterns use the height too
    mediump float lit = smoothstep(0.0, 1.0, normal_lit.z);

    // The wind: long slow waves of it always, and a front where a finger came down.
    float gust = 0.0;
    vec2 push = vec2(0.0);
    // Asked once for all four: a loop with nothing to do still costs.
    int gusts = f.gusts[0].w + f.gusts[1].w + f.gusts[2].w + f.gusts[3].w > 0.0 ? 4 : 0;
    for (int i = 0; i < gusts; i++) {
        if (f.gusts[i].w <= 0.0) continue;
        vec2 from = p - f.gusts[i].xy;
        from.y -= LOOP * floor(from.y / LOOP + 0.5); // the strip may have started over since the touch
        float away = length(from);
        float behind = (f.gusts[i].z - away) / (5.0 + 0.16 * f.gusts[i].z);
        float front = f.gusts[i].w * exp(-behind * behind * (behind < 0.0 ? 3.0 : 0.35));
        gust += front;
        push += from / max(away, 1.0) * front;
    }

    mediump vec3 c;
    vec3 n = vec3(normal_lit.x, 0.0, normal_lit.y);
    n.y = sqrt(max(1.0 - dot(n, n), 0.02));
    mediump vec3 fill = mix(f.horizon * 0.40, shade_air() * 1.35, 0.5 + 0.5 * n.y);
    if (at_open.w < 0.0) {
        // Needles let little light through; the edges against it glow.
        mediump float rim = pow(max(dot(ray, f.toward), 0.0), 8.0);
        mediump vec3 needles = f.low * vec3(0.34, 0.42, 0.75);
        // Firs stay dark in winter; in autumn most of them turn, each its own way, as larch and birch do.
        if (f.snow > 0.0) needles = mix(needles, vec3(0.010, 0.017, 0.012), f.snow);
        if (f.turn > 0.0) {
            float pick = noise(p / 2.0 + 17.0, LOOP / 2.0);
            mediump vec3 leaf = mix(vec3(0.26, 0.135, 0.012), vec3(0.19, 0.040, 0.008), smoothstep(0.48, 0.60, pick));
            needles = mix(needles, leaf, f.turn * smoothstep(0.34, 0.42, pick));
        }
        c = needles * (fill * 0.75 + f.glow * lit * (0.30 + 0.55 * rim)) * -at_open.w * 1.3;
    } else {
        mediump float open = at_open.w;
        mediump vec3 big = broad;
        // Height goes in too, or small patterns would smear down steep slopes.
        vec2 on = vec2(p.x, p.y + at.y);
        mediump vec3 mid = askew(on / 5.12, LOOP / 5.12);
        mediump float mid_seen = seen(4.0, pixel), fine_seen = seen(1.0, pixel), blade_seen = seen(0.3, pixel), crown_seen = seen(0.57, pixel);
        // What has faded out is not worked out.
        mediump vec3 fine = vec3(0.5, 0.0, 0.0), crown = fine;
        if (fine_seen > 0.0) fine = mix(fine, askew(on * 0.75, LOOP * 0.75), fine_seen);
        mediump float rough_mid = mid.x; // before it fades
        mid = mix(vec3(0.5, 0.0, 0.0), mid, mid_seen);
        mediump float steep = 1.0 - n.y;

        // Rock breaks through where it is steep, and in outcrops along the crests.
        mediump float rocky = smoothstep(0.34, 0.44, steep * 0.80 + (big.x - 0.5) * 0.55 + (mid.x - 0.5) * 0.30 + (open - 0.72) * 0.75);
        // Woods lie on the damp lower slopes, with ragged edges.
        mediump float wood = smoothstep(0.46, 0.55, air_wood.y * 0.75 + mid.x * 0.22 + (0.72 - open) * 0.5 + steep * 0.15);
        wood *= (1.0 - rocky) * smoothstep(WATER + 1.0, WATER + 5.0, at.y);
        // Crowns show only in woods: none is worked out on open ground or rock.
        if (crown_seen > 0.0 && wood > 0.0) crown = askew(on.yx * 1.75 + rough_mid * 1.5, LOOP * 1.75);

        mediump vec3 grass = f.low * mix(vec3(0.70, 0.78, 0.8), vec3(1.45, 1.22, 0.9), big.x * 0.6 + mid.x * 0.4);
        mediump float blades = blade_seen > 0.0 ? mix(0.5, noise(on * 4.0 + fine.yz * 0.5 + 3.0, LOOP * 4.0), blade_seen) : 0.5;
        grass *= 0.45 + 0.60 * fine.x + 0.50 * blades;
        mediump vec3 base = mix(grass, f.low * vec3(0.30, 0.40, 0.62) * (0.25 + 0.7 * fine.x + 1.2 * mix(0.3, crown.x * crown.x, crown_seen) + 0.5 * (mid.x - 0.5)), wood);
        // Autumn: the woods turn crown by crown, and bracken rusts in patches on the lower slopes. The grass between
        // only dries to straw (year.blood).
        if (f.turn > 0.0) {
            // Crown by crown: fir green, then gold and russet. The colour is the wood's own, not the straw's.
            float crowns = mix(0.4, crown.x, crown_seen) - 0.4;
            mediump vec3 leaf = mix(vec3(0.112, 0.066, 0.014), vec3(0.082, 0.031, 0.012),
                smoothstep(0.35, 0.65, noise(p / 4.0 + 11.0, LOOP / 4.0) + 0.5 * crowns));
            // Which crowns are still green is a matter of its own, or each patch would be ringed.
            leaf = mix(leaf, vec3(0.030, 0.034, 0.012), smoothstep(0.58, 0.72, noise(p / 2.0 + 41.0, LOOP / 2.0) + 0.6 * crowns));
            // Bracken: broken stands with ragged edges, never a wash.
            float patchy = noise(p / 8.0 + 31.0, LOOP / 8.0) * 0.40 + noise(p / 2.0 + 5.0, LOOP / 2.0) * 0.30
                + mix(0.5, noise(on * 1.5 + 9.0, LOOP * 1.5), seen(0.7, pixel)) * 0.30;
            float bracken = f.turn * smoothstep(0.50, 0.66, patchy + 0.20 * (blades - 0.5) + 0.10 * (fine.x - 0.5))
                * (1.0 - rocky) * (1.0 - smoothstep(WATER + 34.0, WATER + 52.0, at.y + 14.0 * big.x));
            mediump vec3 fern = mix(vec3(0.100, 0.038, 0.014), vec3(0.150, 0.078, 0.022), noise(p + 61.0, LOOP));
            base = mix(base, fern * (0.20 + 1.0 * fine.x + 0.9 * blades), 0.9 * bracken);
            // The woods over it, their edge broken into single crowns so no straw rings them.
            float edge = clamp(wood * 1.6 - 0.3 + 1.3 * (mix(0.4, crown.x, crown_seen) - 0.45) * step(0.01, wood), 0.0, 1.0);
            base = mix(base, leaf * (0.30 + 0.7 * fine.x + 1.2 * mix(0.3, crown.x * crown.x, crown_seen)), f.turn * edge);
        }
        mediump vec3 bump = vec3(mid.yz * 0.13 + big.yz * 0.05, 0.0) + vec3(fine.yz * mix(0.16, 0.24, wood) + crown.zy * 0.22 * wood * crown_seen, 0.0);
        if (rocky > 0.0) {
            // Slabs of stone lean one way, each with a lit top and a dark gap under the next, and are broken across.
            vec3 warp = noised(vec2(p.x * 0.30 + at.y * 0.10, p.y * 0.25), LOOP * 0.25);
            float slab = at.y * 0.30 + p.x * 0.34 + p.y * 0.125 + warp.x * 0.9 + (mid.x - 0.5) * 0.8 + fine.x * 0.45;
            float slab_seen = seen(2.4, pixel), t = fract(slab);
            // Cracks run down across the slabs, and each slab breaks in its own places.
            float split = fract(p.y * 0.1875 + p.x * 0.13 - at.y * 0.12 + warp.x + 0.375 * floor(slab));
            mediump float face = t * (1.0 - smoothstep(0.86, 1.0, t)) * mix(0.55, 1.0, smoothstep(0.0, 0.10, split)) * (0.75 + 0.5 * split);
            mediump vec3 stone = f.high * mix(0.62, 0.22 + 1.05 * face, slab_seen) * (0.55 + 0.9 * mid.x) * (0.80 + 0.40 * fine.x);
            base = mix(base, stone, rocky);
            vec2 rough = (vec2(0.40, 0.12) * (t - 0.45) + vec2(-0.10, 0.34) * (split - 0.5)) * slab_seen + warp.yz * 0.25 + mid.yz * 0.22;
            bump.xy = mix(bump.xy, rough + fine.yz * 0.12, rocky);
        }
        // Spring: new grass in the valley bottom; the tops are still last year's.
        if (f.fresh > 0.0) {
            float low_down = 1.0 - smoothstep(WATER + 8.0, WATER + 30.0, at.y + 14.0 * (big.x - 0.5) + 5.0 * (mid.x - 0.5));
            float open_grass = f.fresh * (1.0 - rocky) * (1.0 - wood);
            base = mix(base, base * vec3(1.45, 0.98, 0.95), open_grass * (1.0 - low_down));
            base = mix(base, vec3(0.078, 0.165, 0.012) * (0.45 + 0.60 * fine.x + 0.50 * blades), open_grass * low_down);
        }
        // Grass bends away from the wind and shows its paler side.
        mediump float sway = (0.35 * smoothstep(0.55, 0.85, air_wood.x) + 2.0 * gust) * (1.0 - rocky) * (1.0 - 0.6 * wood);
        n = normalize(n - vec3(bump.x, 0.0, bump.y) + vec3(push.x, 0.0, push.y) * 0.18 * (1.0 - rocky));

        mediump float facing = dot(n, f.toward);
        mediump float direct = max((facing + 0.12) / 1.12, 0.0);
        // Light through the blades, looking towards it.
        mediump float through = (1.0 - rocky) * (1.0 - 0.7 * wood) * pow(max(dot(ray, f.toward), 0.0), 6.0) * smoothstep(-0.35, 0.25, facing);
        c = base * (f.glow * lit * (direct * 1.5 + through * vec3(1.0, 0.85, 0.30)) + fill * open * (1.30 + 0.80 * facing));
        if (sway > 0.0) {
            mediump float streak = 0.55 + 0.9 * (blade_seen > 0.0 ? mix(0.5, noise(vec2(p.x * 2.0, p.y * 0.75) - push * 1.2 + drift(4.0), LOOP * 0.75), blade_seen) : 0.5);
            c += (grass * 1.2 + f.low * 0.35) * (fill + f.glow * lit * 0.7) * sway * streak;
        }

        // Winter: snow lies on what faces up. Where it is steep it is thin, so grass and rock come through, and the
        // woods stand dark out of it.
        if (f.snow > 0.0) {
            vec3 ground = vec3(normal_lit.x, 0.0, normal_lit.y);
            ground.y = sqrt(max(1.0 - dot(ground, ground), 0.02));
            float grit = blade_seen > 0.0 ? blades - 0.5 : 0.0;
            float lie = ground.y + 0.20 * (mid.x - 0.5) + 0.16 * (fine.x - 0.5) + 0.12 * grit + 0.06 * (big.x - 0.5);
            mediump float cover = smoothstep(0.56, 0.80, lie);
            if (rocky > 0.0) {
                // On rock it stays only on the ledges: the lit top of each slab.
                vec3 warp = noised(vec2(p.x * 0.30 + at.y * 0.10, p.y * 0.25), LOOP * 0.25);
                float slab = at.y * 0.30 + p.x * 0.34 + p.y * 0.125 + warp.x * 0.9 + (mid.x - 0.5) * 0.8 + fine.x * 0.45;
                float ledge = smoothstep(0.50, 0.72, fract(slab) + 0.5 * (ground.y - 0.72) + 0.25 * (fine.x - 0.5));
                // Drifted over in places, so the ledges don't run like stripes.
                float drifted = smoothstep(0.42, 0.66, noise(p / 4.0 + 23.0, LOOP / 4.0) + 0.3 * (ground.y - 0.7) + 0.2 * (fine.x - 0.5));
                cover = mix(cover, max(mix(0.35, ledge * 0.85, seen(2.4, pixel)), drifted * 0.9), rocky);
            }
            cover *= 1.0 - wood * (0.55 + 0.30 * smoothstep(0.25, 0.75, mix(0.5, mid.x, mid_seen)));
            // Snow rounds off what is under it.
            vec3 smooth_n = normalize(ground - vec3(mid.y * 0.07 + big.y * 0.05, 0.0, mid.z * 0.07 + big.z * 0.05));
            mediump float face = dot(smooth_n, f.toward);
            mediump vec3 snow = vec3(0.62, 0.65, 0.68) * (0.93 + 0.14 * fine.x)
                // In shadow only the sky lights it, so only there is it blue.
                * (f.glow * lit * max((face + 0.05) / 1.05, 0.0) * 1.0 + fill * vec3(0.95, 1.08, 1.35) * (0.55 + 0.45 * open) * (1.10 + 0.20 * face));
            c = mix(c, snow, cover * f.snow);
        }

        // The course is worked out exactly only near the water: between two rows the mesh's own is off by less than 0.5.
        float edge = 0.35 + across.x;
        float bank = abs(p.x - course);
        if (bank < 6.3 + edge) bank = abs(p.x - stream(p.y));
        if (bank < 5.8 + edge) {
            float shore = 1.5 + 1.9 * big.x + 1.2 * (mid.x - 0.5);
            c *= mix(0.45, 1.0, smoothstep(shore, shore + 1.8, bank));
            float dry = smoothstep(shore - edge, shore + edge, bank);
            if (dry < 1.0) {
                vec3 wet = water(ray, pixel, p);
                if (f.snow > 0.0) wet *= 1.0 - 0.62 * f.snow; // near black between white banks
                c = mix(wet, c, dry);
            }
        }
    }

    // By moonlight the eye sees little colour.
    c = mix(c, dot(c, vec3(0.25, 0.60, 0.15)) * vec3(0.72, 0.98, 1.25), 0.62 * f.stars);

    // Air: blue with distance, gold towards the sun.
    mediump vec3 haze = hazy(ray);
    float thick = far * f.haze;
    c = mix(haze, c, exp(-thick * thick * 1.1 - thick * 0.25));

    // Mist lies in the valleys up to a top that rises and falls. What counts is how much of it the view passes through.
    // No mist is ever higher than this, and above it none of what follows shows.
    if (at.y < WATER + 31.5) {
    vec2 q = p - path.xz * 0.12 + push * -9.0;
    // Too broad to change between two points of the mesh, unless a gust is blowing the mist about.
    float swell = mist_broad;
    if (gust > 0.0) swell = noise(q / 64.0 + drift(0.7), LOOP / 64.0) * 0.62 + noise(q / 16.0 + drift(-1.3), LOOP / 16.0) * 0.27;
    float rise = 40.0 * (0.75 + 0.25 * smoothstep(60.0, 260.0, far));
    // Above the highest the small octave could lift it, there is no mist and nothing more to work out.
    if (at.y < WATER - 9.0 + rise * (swell + 0.11)) {
    swell += mix(0.5, noise(q / 4.0 + drift(2.2), LOOP / 4.0), seen(4.0, pixel)) * 0.11;
    float top = WATER - 9.0 + rise * swell;
    float deep = max(top - at.y, 0.0);
    float through_mist = deep / max(f.eye.y - at.y, 1.0) * far;
    mediump float mist = 1.0 - exp(-through_mist * 0.035 * smoothstep(0.0, 9.0, deep));
    // The noon sun dries most of it up.
    mist *= (1.0 - 0.85 * min(gust, 1.0)) * (1.0 - 0.45 * smoothstep(0.20, 0.55, f.toward.y) * f.sun);
    // Clear cold air in winter; autumn keeps no more than the plain day's, though its sun stands lower.
    if (f.snow > 0.0 || f.turn > 0.0) mist *= 1.0 - (0.62 * f.snow + 0.40 * f.turn) * f.sun;
    mediump float ahead = max(dot(ray, f.toward), 0.0);
    mediump vec3 mist_colour = shade_air() * 1.05 + f.glow * (0.030 + 0.17 * pow(ahead, 14.0)) * mix(0.45, 1.0, lit);
    mist_colour *= 0.68 + 0.75 * swell;
    c = mix(c, mix(mist_colour, haze, smoothstep(120.0, 420.0, far)), mist);
    }
    }
    // The end of what is built looks like the painted hills behind it (sky.frag), so nothing appears there.
    c = mix(c, mix(haze, far_hill(), 0.55 * smoothstep(-48.0, 6.0, at.y)), smoothstep(330.0, 500.0, far));

    // Lamps: one for each working agent, going down the valley over the water. A count below 0 is a still picture.
    bool still = f.lamps < 0.0;
    int lamps = f.lamps != 0.0 ? 8 : 0;
    for (int i = 0; i < lamps; i++) {
        float power = clamp(abs(f.lamps) - float(i), 0.0, 1.0);
        if (power <= 0.0) break;
        // Each keeps its own place in the line, so no two start together and none of a few starts faded.
        float place = float(i) * 0.618 + 0.3;
        float along, ends = 1.0;
        if (still) {
            // Evenly down the screen, however far that is along the valley.
            along = 1.0 / mix(1.0 / 110.0, 1.0 / 270.0, fract(place));
        } else {
            // Moving on through the view, and fading at both ends of it.
            along = 100.0 + 200.0 * fract(place + f.ripple * (i % 2 == 0 ? 2.0 : 3.0) / (10.0 * TAU));
            ends = smoothstep(100.0, 125.0, along) * (1.0 - smoothstep(265.0, 300.0, along));
        }
        vec3 lamp = vec3(stream(f.eye.z + along), WATER + 3.5, f.eye.z + along) - f.eye;
        // A still one has to be seen: it stays within the screen's width and no hill hides it.
        float middle = along * f.ahead.x / f.ahead.z;
        if (still) lamp.x = clamp(lamp.x, middle - 0.19 * along, middle + 0.19 * along);
        float reach = dot(lamp, ray);
        vec3 off = lamp - ray * (still ? reach : min(reach, far));
        float near = dot(off, off);
        c += vec3(1.0, 0.52, 0.16) * power * ends * (1.6 / (1.0 + near * 5.0) + 0.16 * exp(-near * 0.045));
    }
    colour = finish(c, gl_FragCoord.xy);
}
