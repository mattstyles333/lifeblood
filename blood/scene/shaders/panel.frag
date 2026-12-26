#version 450
#extension GL_GOOGLE_include_directive : require
#include "flat.glsl"
layout(location = 0) in flat uint which;
layout(location = 0) out vec4 colour;

// The small copies are read between their pixels with a smooth curve, or their squares would show.
vec3 smooth_read(sampler2D from, vec2 at) {
    vec2 size = vec2(textureSize(from, 0));
    vec2 p = at * size - 0.5, i = floor(p), x = p - i;
    vec2 w0 = (1.0 - x) * (1.0 - x) * (1.0 - x) / 6.0, w3 = x * x * x / 6.0;
    vec2 w1 = 2.0 / 3.0 - 0.5 * x * x * (2.0 - x), w2 = 1.0 - w0 - w1 - w3;
    vec2 low = w0 + w1, high = w2 + w3;
    vec2 a = (i - 0.5 + w1 / low) / size, b = (i + 1.5 + w3 / high) / size;
    return low.y * (low.x * textureLod(from, a, 0.0).rgb + high.x * textureLod(from, vec2(b.x, a.y), 0.0).rgb)
        + high.y * (low.x * textureLod(from, vec2(a.x, b.y), 0.0).rgb + high.x * textureLod(from, b, 0.0).rgb);
}

// What a light picture stands on: the light end of the small copy, warm as it is.
vec3 ground() {
    vec3 sum = vec3(0.0);
    float all = 0.0;
    for (int i = 0; i < 15; i++) {
        vec3 c = textureLod(second, vec2((float(i % 3) + 0.5) / 3.0, (float(i / 3) + 0.5) / 5.0), 0.0).rgb;
        float y = dot(c, vec3(0.2126, 0.7152, 0.0722));
        float w = y * y * y;
        w = w * w * w + 1e-6;
        sum += c * w;
        all += w;
    }
    return sum / all;
}

void main() {
    vec4 box = f.panels[which].box;
    float corner = f.panels[which].look.x, strength = f.panels[which].look.y;
    vec2 half_size = 0.5 * box.zw;
    vec2 q = abs(gl_FragCoord.xy - box.xy - half_size) - half_size + corner;
    float outside = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - corner;
    float cover = clamp(0.5 - outside, 0.0, 1.0) * smoothstep(0.0, 0.2, strength);
    if (cover <= 0.0) discard;
    // The first copy is a quarter of the picture, the second a sixteenth; both round up.
    vec3 near = smooth_read(first, gl_FragCoord.xy / 4.0 / vec2(textureSize(first, 0)));
    vec3 deep = smooth_read(second, gl_FragCoord.xy / 16.0 / vec2(textureSize(second, 0)));
    vec3 soft = mix(near, deep, smoothstep(0.1, 0.7, strength));
    vec3 c = soft * mix(1.0, 0.5, strength);
    // Over a light picture, darkening gives grey: it is drawn in towards its own ground instead.
    if (f.paper > 0.0) c = mix(c, mix(soft, ground(), 0.6 * smoothstep(0.0, 0.5, strength)), f.paper);
    c += (hash(gl_FragCoord.xy) - 0.5) / 255.0;
    colour = vec4(c * cover, cover);
}
