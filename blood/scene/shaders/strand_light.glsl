// The room the resin stands in: black by night, deep oxblood with one patch of window light by day.
vec3 encode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

// Daylight 0..1: the stage's night, eased.
float daylight() { return 1.0 - clamp(f.who.w, 0.0, 1.0); }

// The window's light on the wall at `place`: a frame of two panes by three, seen at a slant in from the upper right,
// soft at its edges and fading away from the corner. 0..1.
float window_light(vec2 place) {
    vec2 p = place - vec2(0.98, 0.16);
    vec2 q = vec2(p.x * 0.82 + p.y * 0.57, p.y * 0.82 - p.x * 0.57);
    float frame = (1.0 - smoothstep(0.20, 0.30, abs(q.x))) * (1.0 - smoothstep(0.38, 0.80, abs(q.y - 0.05)));
    float bar = smoothstep(0.0, 0.075, abs(q.x - 0.01)) * smoothstep(0.0, 0.075, abs(fract(q.y / 0.30 + 0.5) - 0.5) * 0.30);
    return frame * mix(0.52, 1.0, bar);
}

// The page at `place`, without the time on it, as display colours. By day #17070A, the light lying on it.
vec3 page_at(vec2 place) {
    float day = daylight();
    if (day <= 0.0) return vec3(0.0);
    vec3 c = vec3(23.0, 7.0, 10.0) / 255.0;
    // The wall falls away towards the foot.
    c *= 1.15 - 0.45 * clamp(place.y / HIGH, 0.0, 1.0);
    vec2 from = (place - vec2(0.95, 0.15)) / vec2(0.9, 1.1);
    c += vec3(0.075, 0.018, 0.012) * exp(-dot(from, from) * 1.6);
    float lit = window_light(place);
    c = mix(c, vec3(0.70, 0.40, 0.23), lit * (0.20 + 0.78 * exp(-dot(from, from) * 2.6)));
    if (int(f.who.z) == PET_SNOW) c *= vec3(0.975, 0.99, 1.012);
    return c * day;
}
