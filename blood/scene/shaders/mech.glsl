// The suit's frame. Mirrors `MechBlock` in ../host/mech.c.
layout(set = 0, binding = 0, std140) uniform MechBlock {
    vec4 view;        // clip x and y under his feet, clip units per unit
    vec4 pose;        // cos and sin of the yaw, how dim, seconds
    vec4 key, rim, key_colour, rim_colour, sky, ground, left, right, scene; // as `PetLight`
    vec4 misc;        // the lamp's light, and the pet's colour
    vec4 bones[30];   // ten bones of three rows
} f;

// Materials: host/mech.c has the same.
const int BODY = 0, IRON = 1, BRASS = 2, CAVITY = 3, GLASS = 4, LAMP = 5, SHADOW = 6, CREAM = 7, RED = 8, PAPER = 9,
    ALLOY = 10, WOOD = 11, SCREEN = 12,
    SKIN = 13;
// The porthole: its middle, the lean of its plane, and the radius of the hole in the body.
const vec3 PORT = vec3(0.0, 2.42, 1.33);
const float PORT_TILT = 0.19, HOLE = 0.80;
