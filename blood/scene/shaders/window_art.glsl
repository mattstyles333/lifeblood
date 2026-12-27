// Written by tools/window_pack.py: where things are in Window's texture, and the dark rooms across the street.
const vec2 ART = vec2(2240.0, 3817.0);
const vec2 CELL_PX = vec2(280.0, 460.0);
const float PANE_Y = 1380.0, STREET_Y = 2580.0, SILL_Y = 3593.0;
const vec2 PANE = vec2(1080.0, 1200.0), SHARP = vec2(945.0, 1013.0);
const vec4 MID = vec4(1890.0, 0.0, 315.0, 338.0);
const vec4 SOFT = vec4(1890.0, 340.0, 158.0, 169.0);
const vec4 WIDE = vec4(1890.0, 512.0, 79.0, 85.0);
const vec2 STREET_FROM = vec2(-90.0, -90.0), STREET_SIZE = vec2(1260.0, 1350.0);
const float SILL_TOP = 1056.0, SILL_H = 224.0;
const vec4 ROOMS[8] = vec4[](
    vec4(455.0, 553.0, 49.9, 58.7),
    vec4(1009.4, 553.0, 49.9, 58.7),
    vec4(566.2, 553.0, 49.9, 58.7),
    vec4(155.3, 553.0, 49.9, 58.7),
    vec4(155.3, 439.1, 49.9, 58.7),
    vec4(888.9, 553.0, 49.9, 58.7),
    vec4(33.8, 553.0, 49.9, 58.7),
    vec4(33.8, 439.1, 49.9, 58.7));
