#version 450
#extension GL_GOOGLE_include_directive : require
#include "strand_shape.glsl"
// One liquid: how far this place is from the nearest lacquer (negative inside), and how thick it is there. Round pieces
// flow into each other with a wide smooth join, so there is no seam and no knob.
layout(location = 0) in vec2 place;
layout(location = 1) flat in uint near;
layout(location = 0) out vec4 field; // distance in two bytes, thickness, how pale

// Distance to a quadratic curve, and the parameter of the nearest point.
vec2 curve_near(vec2 p, vec2 a, vec2 b, vec2 c) {
    vec2 A = b - a, B = a - 2.0 * b + c, C = 2.0 * A, D = a - p;
    float bb = dot(B, B);
    if (bb < 1e-5) {
        vec2 ac = c - a;
        float t = clamp(dot(p - a, ac) / max(dot(ac, ac), 1e-8), 0.0, 1.0);
        return vec2(length(p - a - ac * t), t);
    }
    float kk = 1.0 / bb, kx = kk * dot(A, B);
    float ky = kk * (2.0 * dot(A, A) + dot(D, B)) / 3.0, kz = kk * dot(D, A);
    float pp = ky - kx * kx, q = kx * (2.0 * kx * kx - 3.0 * ky) + kz;
    float h = q * q + 4.0 * pp * pp * pp;
    if (h >= 0.0) {
        h = sqrt(h);
        vec2 x = 0.5 * (vec2(h, -h) - q);
        vec2 uv = sign(x) * pow(abs(x), vec2(1.0 / 3.0));
        float t = clamp(uv.x + uv.y - kx, 0.0, 1.0);
        return vec2(length(D + (C + B * t) * t), t);
    }
    float z = sqrt(-pp);
    float v = acos(q / (pp * z * 2.0)) / 3.0;
    float m = cos(v), n = sin(v) * 1.732050808;
    vec2 t = clamp(vec2(m + m, -n - m) * z - kx, 0.0, 1.0);
    vec2 u = D + (C + B * t.x) * t.x, w = D + (C + B * t.y) * t.y;
    return dot(u, u) < dot(w, w) ? vec2(length(u), t.x) : vec2(length(w), t.y);
}

// The smooth union of two (distance, thickness), joined over `k`.
vec2 join(vec2 a, vec2 b, float k) {
    float h = max(k - abs(a.x - b.x), 0.0) / k;
    float m = clamp(0.5 + 0.5 * (a.x - b.x) / k, 0.0, 1.0);
    float fill = h * h * k * 0.25;
    return vec2(min(a.x, b.x) - fill, mix(a.y, b.y, m) + fill);
}

void main() {
    vec2 all_ = vec2(9.0, 0.05);
    for (int k = 0; k < PIECES; k++) {
        if ((near & (1u << k)) == 0u) continue;
        vec3 a, b, c;
        strand_piece(k, a, b, c);
        vec2 n = curve_near(place, a.xy, b.xy, c.xy);
        float t = n.y, u = 1.0 - t;
        float r = u * u * a.z + 2.0 * u * t * b.z + t * t * c.z;
        if (n.x - r < all_.x) all_ = vec2(n.x - r, r);
    }
    if ((near & (1u << SWELL)) != 0u) {
        vec2 centre, half_;
        swell_of(centre, half_);
        vec2 p = place - centre;
        // An egg: narrower towards the top.
        p.x *= 1.0 + 0.13 * clamp(-p.y / half_.y, 0.0, 1.0);
        float k0 = length(p / half_), k1 = length(p / (half_ * half_));
        float d = k0 * (k0 - 1.0) / max(k1, 1e-5) + (1.0 - f.own[10].z) * 0.12;
        all_ = join(all_, vec2(d, half_.x), 0.11);
    }
    if ((near & (1u << BULB)) != 0u) {
        vec3 end_ = bulb();
        // A hanging drop: a little longer than wide, drawn up into the neck.
        vec2 p = (place - end_.xy) * vec2(1.0 + 0.16 * clamp((end_.y - place.y) / end_.z, 0.0, 1.0), 0.94);
        all_ = join(all_, vec2(length(p) - end_.z, end_.z), 0.055);
    }
    float pale = 0.0;
    for (int i = 0; i < MARKS; i++) {
        if ((near & (1u << (PIECES + i))) == 0u) continue;
        Arm g = arm_of(i);
        vec2 n = curve_near(place, g.from, g.bend, g.to);
        float left = pow(1.0 - n.y, 2.2);
        float r = mix(g.neck, g.root, left);
        vec2 one = vec2(n.x - r, r);
        if (g.head > 0.0) one = join(one, vec2(length(place - g.to) - g.head, g.head), 0.045);
        float k = g.pale > 0.0 ? 0.035 : 0.085;
        if (one.x < all_.x + k * 0.5) pale = mix(pale, g.pale * smoothstep(0.25, 0.95, n.y), clamp(0.5 + (all_.x - one.x) / k, 0.0, 1.0));
        all_ = join(all_, one, k);
    }
    float v = clamp((OUTSIDE - all_.x) / (OUTSIDE + INSIDE), 0.0, 1.0) * 65535.0;
    field = vec4(floor(v / 256.0) / 255.0, mod(v, 256.0) / 255.0, clamp(all_.y / THICK, 0.0, 1.0), pale);
}
