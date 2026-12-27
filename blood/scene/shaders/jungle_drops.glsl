// Jungle's drops and the leaves' sway, for both of its shaders.
// The drops' sites: the leaf, its tip, how long a drop takes to gather and fall, and where in that it starts.
#define TIME f.own[1].x
#define RAIN f.own[2].z
const int DROPS = 9, DRY = 5; // the last four only when it rains
const int ON[9] = int[](3, 1, 0, 5, 4, 2, 3, 1, 5);
const vec2 TIP[9] = vec2[](vec2(798.0, 374.0), vec2(767.0, 1141.0), vec2(543.0, 966.0), vec2(252.0, 1316.0),
    vec2(936.0, 1418.0), vec2(385.0, 440.0), vec2(1000.0, 310.0), vec2(700.0, 1105.0), vec2(150.0, 1330.0));
const float EVERY[9] = float[](11.0, 14.0, 9.0, 13.0, 17.0, 3.1, 2.3, 2.7, 2.0);
const float PHASE[9] = float[](2.0, 9.0, 5.5, 12.0, 1.0, 1.4, 0.6, 2.1, 0.2);

float wet(int k) { return k < DRY ? 1.0 : smoothstep(0.05, 0.5, RAIN); }

// How far leaf i has turned: its own slow breathing in the breeze, and the spring when a drop lets go of it.
float turned(int i) {
    float n = float(i);
    float breeze = 0.5 * sin(TIME * (0.42 + 0.047 * n) + 2.4 * n) + 0.2 * sin(TIME * (0.93 + 0.071 * n) + 5.1 * n);
    for (int k = 0; k < DRY; k++) {
        if (ON[k] != i) continue;
        float since = mod(TIME + PHASE[k] - (EVERY[k] - 1.2), EVERY[k]);
        breeze += 0.3 * exp(-2.6 * since) * sin(11.0 * since) * (1.0 - f.own[1].w);
    }
    return SWING[i] * breeze;
}

