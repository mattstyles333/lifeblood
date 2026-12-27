#version 450
#extension GL_GOOGLE_include_directive : require
#include "web.glsl"

// A drop of water, path traced offline (tools/web_drops.py): what it shows of the dark field or the mist, and apart
// from that the low sun from three angles, which the tilt moves between. The tiny ones are only their light.

layout(location = 0) in vec2 place;
layout(location = 1) flat in vec4 look;
layout(location = 2) flat in vec4 lay;
layout(location = 3) flat in vec2 world;
layout(location = 0) out vec4 colour;

// A cell of the atlas. `what`: 0 body, 1 body by day, 2 the sun.
vec4 cell(int what, int v, vec2 uv, float wide_px) {
    bool near = wide_px > 34.0;
    float side = near ? 64.0 : 32.0;
    vec2 base = near ? (what == 0 ? vec2(0, 0) : what == 1 ? vec2(512, 0) : vec2(0, 192))
                     : (what == 0 ? vec2(512, 192) : what == 1 ? vec2(768, 192) : vec2(512, 288));
    vec2 at = base + (vec2(v % 8, v / 8) + clamp(uv, 0.5 / side, 1.0 - 0.5 / side)) * side;
    return textureLod(baked, (vec2(0.0, float(ATLAS_AT)) + at) / vec2(1080.0, TEX_TALL), 0.0);
}

void main() {
    float r = look.x, show = look.z, blur = look.w;
    int kind = int(look.y + 0.5);
    float own = lay.z;
    vec3 sunny = mix(SUN, vec3(0.93, 0.96, 0.92), DAY * 0.6);
    float light = sunlit(world);
    float hush = quiet(world.y);

    if (kind == 4) { // far off: a soft disc
        float R = r + blur;
        float disc = clamp((R - length(place)) / (0.35 * R), 0.0, 1.0);
        float ring = 0.75 + 0.25 * smoothstep(0.55, 0.9, length(place) / R);
        float a = disc * ring * show * clamp(3.0 * r * r / (R * R) + 0.03, 0.0, 0.35) * (0.3 + 0.8 * light) * hush;
        colour = vec4(min(sunny * a * 0.8, vec3(1.0)) * SHOWN, a * 0.2 * SHOWN);
        return;
    }
    vec3 col = vec3(0.0);
    float alpha = 0.0;
    float t = clamp(LEAN.x, -1.0, 1.0);
    vec3 tilt = vec3(max(-t, 0.0), 1.0 - abs(t), max(t, 0.0));
    if (r < 4.6) {
        // a bead: a thin crescent toward the sun and its glint
        vec2 n = place / r;
        float rr = length(n);
        float cover = clamp((1.0 - rr) * r / EACH + 0.5, 0.0, 1.0);
        float rim = smoothstep(0.35, 0.95, rr) * pow(max(dot(n / max(rr, 1e-4), normalize(vec2(-0.7, 0.5))), 0.0), 2.0);
        vec2 g = n - vec2(-0.38 + 0.25 * t, -0.40);
        col = sunny * (0.10 + 0.55 * rim) + vec3(1.0, 0.9, 0.72) * exp(-dot(g, g) / 0.10) * 0.9;
        col *= cover * (0.45 + 0.75 * light) * (kind == 1 || kind == 2 ? 1.3 : 1.05);
        alpha = cover * 0.3;
    } else {
        vec2 uv = place / (2.6 * r) + 0.5;
        float wide_px = 2.6 * r / EACH;
        // a little of its own lean, so two of a kind don't match
        float turn = (chance(own * 3.7) - 0.5) * 0.35;
        uv = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * (uv - 0.5) + 0.5;
        float deg = -degrees(atan(lay.y, lay.x));
        int bin = int(mod(floor(deg / 30.0 + 0.5), 6.0));
        int shape = clamp((r < 10.0 ? 0 : r < 15.0 ? 1 : r < 19.0 ? 2 : 3) + int(fract(own * 17.0) * 3.0) - 1, 0, 3);
        int v = shape * 6 + bin;
        if (abs(uv.x - 0.5) < 0.5 && abs(uv.y - 0.5) < 0.5) {
            vec4 body = DAY < 1.0 ? cell(0, v, uv, wide_px) : vec4(0.0);
            if (DAY > 0.0) body = mix(body, cell(1, v, uv, wide_px), DAY);
            float sun = dot(cell(2, v, uv, wide_px).rgb, tilt);
            bool figure = kind == 1 || kind == 2 || kind == 5;
            float gain = (figure ? 1.6 : 0.55 + 0.5 * light) * (0.82 + 0.3 * fract(own * 5.0));
            // each holds its own amber: a third nearly clear, half as much in half, a third full; figures hold the best
            float kin = fract(own * 31.0);
            float amber = kin < 0.34 ? 0.18 : kin < 0.67 ? 0.5 : 1.0;
            float warm = max(body.r - body.b, 0.0) * (1.0 - DAY);
            col = max(body.rgb - warm * (1.0 - amber) * vec3(1.0, 0.62, 0.22), 0.0) * gain;
            if (figure && kin > 0.93) col *= 1.3;
            col += mix(SUN, vec3(1.0, 0.95, 0.84), smoothstep(0.45, 0.95, sun)) * sun * (figure ? 1.1 : 0.5 + 0.5 * light) * mix(1.0, 0.8, DAY);
            alpha = body.a * (figure ? 0.92 : 0.8);
            vec2 n = place / r;
            float rr = length(n);
            float clear_ = 1.0 - DAY * 0.55 * (1.0 - smoothstep(0.35, 0.95, rr));
            col *= clear_;
            alpha *= clear_;
            // past the water only a trace of the thread: the web draws its own
            float out_ = 1.0 - 0.85 * smoothstep(1.02, 1.18, rr);
            col *= out_;
            alpha *= out_;
            if (figure) {
                // the rim the whole chain reads by, on the sun's side, and the light gathered along the foot
                float rim = smoothstep(0.66, 0.90, rr) * (1.0 - smoothstep(0.92, 1.03, rr));
                vec2 dir = n / max(rr, 1e-4);
                float side = 0.2 + 0.8 * pow(max(dot(dir, normalize(vec2(-0.72, 0.62))), 0.0), 2.0) + 0.7 * pow(max(dir.y, 0.0), 3.0);
                col += mix(sunny, vec3(1.0, 0.9, 0.72), max(dir.y, 0.0)) * rim * side * 0.6 * body.a;
            }
            if (kind == 5 && lay.w > 0.0) {
                float beat = CALM > 0.5 ? 1.0 : 0.82 + 0.18 * sin(SECONDS * 3.0);
                float lum = dot(body.rgb, vec3(0.3, 0.6, 0.1));
                vec3 red = vec3(1.0, 0.03, 0.02) * (lum * 2.2 + 0.12 * body.a) * beat + vec3(1.0, 0.6, 0.5) * sun * 0.8;
                col = mix(col, red, lay.w);
            }
        }
    }
    // the brightest star, as through a lens
    if ((kind == 1 || kind == 5) && r > 13.0 && fract(own * 13.0) > 0.86) {
        vec2 g = place / r - vec2(-0.38 + 0.12 * t, -0.44);
        vec2 g45 = vec2(g.x + g.y, g.x - g.y) * 0.707;
        float rays = exp(-abs(g.x) * 30.0 - abs(g.y) * 2.6) + exp(-abs(g.y) * 30.0 - abs(g.x) * 2.6)
            + 0.45 * (exp(-abs(g45.x) * 30.0 - abs(g45.y) * 4.0) + exp(-abs(g45.y) * 30.0 - abs(g45.x) * 4.0));
        float fade = clamp((1.3 - length(place) / r) * 3.0, 0.0, 1.0);
        vec3 tint = kind == 5 && lay.w > 0.0 ? vec3(0.8, 0.02, 0.01) : mix(sunny, vec3(1.0), 0.4);
        col += tint * (exp(-dot(g, g) * 14.0) * 0.9 + rays * 1.2) * fade
            + vec3(1.0, 0.52, 0.14) * exp(-dot(g, g) * 3.0) * 0.7 * fade;
    }
    if (kind == 1 || kind == 2) col *= fall(world.x);
    colour = vec4(min(col * show, vec3(1.0)) * SHOWN * hush, alpha * show * SHOWN * hush);
}
