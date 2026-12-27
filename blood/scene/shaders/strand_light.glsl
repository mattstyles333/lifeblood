// The room the resin stands in: black by night, deep oxblood with hard late sun through a window by day.
vec3 encode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

// Daylight 0..1: the stage's night, eased.
float daylight() { return 1.0 - clamp(f.who.w, 0.0, 1.0); }

// The window's light on the wall at `place`: panes and the shadows of their bars, seen at a slant in from the upper
// right. Hard edged, a little softer the further it has fallen. 0..1.
float window_light(vec2 place) {
    vec2 p = place - vec2(0.99, 0.20);
    // Sheared, as the sun throws it: the upright bars lean, the cross bars fall steeply to the left.
    vec2 q = vec2(p.x + 0.46 * p.y, p.y + 0.62 * p.x);
    float soft = 0.004 + 0.030 * clamp(length(p) - 0.15, 0.0, 1.0);
    // outside the window there is no bar to work out
    if (abs(q.x) >= 0.25 + soft || abs(q.y) >= 0.50 + soft * 3.0) return 0.0;
    float frame = (1.0 - smoothstep(0.25 - soft, 0.25 + soft, abs(q.x))) * (1.0 - smoothstep(0.50 - soft * 3.0, 0.50 + soft * 3.0, abs(q.y)));
    float cross_ = smoothstep(0.016 - soft, 0.016 + soft, abs(fract(q.y / 0.235 + 0.35) - 0.5) * 0.235);
    float up = smoothstep(0.014 - soft, 0.014 + soft, abs(q.x - 0.015));
    return frame * cross_ * up;
}

// How much of the sun is left at `place`: none behind the column of words on the right, from a little above its first.
// strand.blood eases where that is and how much of it.
float off_words(vec2 place) {
    float top = f.own[13].z;
    return 1.0 - f.own[13].w * smoothstep(top - 0.13, top - 0.01, place.y) * smoothstep(0.36, 0.47, place.x);
}

// The page at `place`, without the time on it, as display colours.
vec3 page_at(vec2 place) {
    float day = daylight();
    if (day <= 0.0) return vec3(0.0);
    // Oxblood plaster, falling away to the foot and the left.
    vec2 from = (place - vec2(1.0, 0.10)) / vec2(0.85, 1.05);
    float near = exp(-dot(from, from));
    vec3 c = mix(vec3(17.0, 4.0, 6.0), vec3(46.0, 11.0, 11.0), near) / 255.0;
    float lit = window_light(place);
    if (lit > 0.0) {
        lit *= off_words(place);
        c = mix(c, mix(vec3(0.36, 0.11, 0.07), vec3(0.80, 0.47, 0.25), near), lit * (0.25 + 0.75 * near));
    }
    float tooth = fract(sin(dot(floor(place * 420.0), vec2(12.9898, 78.233))) * 43758.547);
    c *= 1.0 + (tooth - 0.5) * (0.05 + 0.07 * lit);
    if (int(f.who.z) == PET_SNOW) c *= vec3(0.975, 0.99, 1.012);
    return c * day;
}
