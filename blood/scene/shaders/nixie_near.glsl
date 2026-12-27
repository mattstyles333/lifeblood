// Made by tools/nixie_near.py. Do not edit.
const ivec2 NEAR_SIZE = ivec2(19, 42);
const vec2 NEAR_FROM = vec2(-76.0, -168.0);
const float NEAR_CELL = 8.0;
// the atlas, 2160 x 402: cell (i, j)'s figures, a bit each by place in STACK, are texel j * 19 + i of row 400 (low byte)
// and of the row under it (high bits)
const vec2 NEAR_ATLAS = vec2(2160.0, 402.0);
