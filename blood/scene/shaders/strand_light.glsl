// The room the lacquer stands in: the white page and the colours.
vec3 encode(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

vec3 page_colour() {
    // #F3F1EC by day; a warm lamp-lit paper by night; colder in snow.
    vec3 day = vec3(243.0, 241.0, 236.0) / 255.0, night = vec3(214.0, 204.0, 188.0) / 255.0;
    vec3 c = mix(day, night, f.who.w);
    if (int(f.who.z) == PET_SNOW) c *= vec3(0.975, 0.99, 1.012);
    return c + c * f.own[14].rgb; // the season's paper
}

// The lacquer on a day that has its own (year.blood): the change is made of what is red in a colour, so the white in
// the coat stays white.
vec3 season_lacquer(vec3 c) {
    return max(c + max(c.r - c.g, 0.0) * f.own[15].rgb, 0.0);
}

// The page at `place`, without the time on it.
vec3 page_at(vec2 place) {
    vec3 c = page_colour();
    // By night the lamp is up and to the left, and the far corner falls away a little.
    vec2 from = (place - vec2(0.15, 0.25)) / vec2(1.4, HIGH);
    return c * (1.0 + f.who.w * (0.05 - 0.13 * clamp(dot(from, from), 0.0, 1.0)));
}
