// Shared by the shaders of Glass. Mirrors `GlassFrame` in glass.blood.
layout(set = 0, binding = 0, std140) uniform GlassBlock {
    uint vertices, instances, spare_a, spare_b;
} f;
