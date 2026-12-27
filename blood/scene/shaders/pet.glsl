// Bloody's frame. Mirrors `PetFrame` in ../pet_body.blood and `PetLight` in ../pet_light.blood.
struct Part { vec4 a, b, s, ink; }; // end and radius, other end and radius, stretch and kind, colour and gloss
layout(set = 0, binding = 0, std140) uniform PetBlock {
    vec4 view;        // clip x and y under his feet, clip units per unit
    vec4 turn[3];     // the body's turn, by rows
    vec4 size;        // the body's squash, and the hop in w
    vec4 pose;        // cos and sin of the yaw, how dim, seconds
    vec4 key, rim, key_colour, rim_colour, sky, ground, left, right, scene;
    vec4 shade[4];    // what shades the egg: x, y, z, radius
    Part parts[64];
    vec4 toy[3];      // picked up: on, offset, squash / stretch, held point / limbs' lag, own page (../host/scene.c)
} f;

// The kinds of part, and the egg: pet_body.blood has the same.
const int EGG = 0, BEAN = 1, DOME = 2, LINE = 3, RING = 4, GROUND = 5, CAP = 6, KNOLL = 7, ARM = 8, TUFT = 9;
const int STAR = 14;
const int LAND = 0, SIGNAL = 1, GLASS = 2;
const float MID = 1.13, HALF_W = 1.0, HALF_H = 0.95, HALF_D = 0.92, TAPER = 0.14;
const float TAU = 6.28318530718;
