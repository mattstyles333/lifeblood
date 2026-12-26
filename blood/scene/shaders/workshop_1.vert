#version 450
#extension GL_GOOGLE_include_directive : require
#include "workshop.glsl"
layout(location = 0) in vec4 a; // x, z, height above its anchor, anchors
layout(location = 1) in vec4 b; // normal, sky, sun and lamp, material part piece
layout(location = 0) out vec3 normal;
layout(location = 1) out vec3 place;
layout(location = 2) out vec4 light; // sky, sun
layout(location = 3) out vec4 more;  // lamp, running, cable length, ambient shade
layout(location = 4) flat out int material;

const vec3 SHOULDER = vec3(0.094, 0.098, 0.020);
const vec3 ELBOW = vec3(0.140, 0.140, 0.020);
const vec3 HAND = vec3(0.168, 0.084, 0.020);

float anchor(int i) { return (1.0 - f.own[i / 4][i % 4]) * tall(); }

vec2 spin(vec2 v, float angle) {
    float c = cos(angle), s = sin(angle);
    return mat2(c, s, -s, c) * v;
}

void main() {
    int code = int(a.w + 0.5);
    int low = code & 15, high = (code >> 4) & 15;
    float along = float(code >> 8) / 255.0;
    int packed_normal = int(b.x + 0.5), sky = int(b.y + 0.5), rest = int(b.z + 0.5), what = int(b.w + 0.5);
    material = what & 15;
    int part = (what >> 4) & 15, piece = what >> 8;

    vec2 o = vec2(packed_normal >> 8, packed_normal & 255) / 127.0 - 1.0;
    vec3 n = vec3(o, 1.0 - abs(o.x) - abs(o.y));
    if (n.z < 0.0) n.xy = (1.0 - abs(n.yx)) * vec2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
    n = normalize(n);

    vec3 sl = vec3((sky >> 16) & 255, (sky >> 8) & 255, sky & 255) / 255.0;
    light = vec4(sl * sl * 1.6, 0.0);
    float su = float(rest >> 8) / 255.0, la = float(rest & 255) / 255.0;
    light.w = su * su * 2.0;
    more = vec4(la * la * 2.0, -1.0, 0.0, 1.0); // running below 0: not a machine

    float H = tall();
    vec3 p = vec3(a.x, 0.0, a.y);
    bool gone = false;
    if (piece <= 1) {
        p.y = mix(anchor(low), anchor(high), along) + a.z;
        more.z = p.y;
        p.xy += home_off();
    } else if (piece <= 3) {
        // A machine, from its foot.
        p.y = a.z;
        int kind = piece - 2, i = gl_InstanceIndex;
        int slot = i * 2 + kind;
        float on = 0.0, turned = 0.0, size = 1.0;
        vec3 foot = vec3(0.0);
        if (i < 2) {
            float there = f.own[3][slot];
            on = f.own[4][slot];
            turned = f.own[5][slot];
            float n_there = f.own[3].x + f.own[3].y + f.own[3].z + f.own[3].w;
            float gap = n_there > 2.5 ? 0.19 : 0.39;
            float first = n_there > 2.5 ? 0.115 : 0.215 + 0.19 * clamp(2.0 - n_there, 0.0, 1.0);
            size = (n_there > 2.5 ? 0.86 : 1.18) * smoothstep(0.0, 1.0, there);
            foot = vec3(first + gap * float(slot), anchor(4), -0.14) + vec3(home_off(), 0.0);
            gone = there < 0.02;
        } else {
            int m = i - 2;
            float k = f.kinds[m].x;
            gone = !(k == 2.0 || k == 4.0 || k == 1.0) || (m & 1) != kind || f.views.y < 0.001;
            on = k == 2.0 ? 1.0 : 0.0;
            turned = f.screen.z * on;
            size = min(0.86, f.boxes[m].w * H * 8.0) * f.kinds[m].y;
            foot = vec3(0.745 + 1.35 * (1.0 - f.views.y), (1.0 - f.boxes[m].y) * H, -0.09);
        }
        more.y = on;
        float t = turned * 6.2831853;
        if (part == 2 || part == 3) {
            vec2 c = part == 2 ? vec2(-0.008, 0.079) : vec2(0.033, 0.069);
            float w = part == 2 ? t * 0.16 : -t * 0.22 + 0.2;
            p.xy = c + spin(p.xy - c, w);
            n.xy = spin(n.xy, w);
        } else if (part == 4 || part == 5) {
            // The arm dips to the stack and comes back.
            float dip = on * (0.5 - 0.5 * cos(t * 0.45));
            float upper = -0.30 * dip, fore = -0.55 * dip;
            vec3 elbow = SHOULDER + vec3(spin(ELBOW.xy - SHOULDER.xy, upper), 0.0);
            if (part == 4) p.xy = SHOULDER.xy + spin(p.xy - SHOULDER.xy, upper);
            else p.xy = elbow.xy + spin(p.xy - ELBOW.xy, fore);
        } else if (part == 6) {
            p.yz = vec2(0.090, 0.064) + spin(p.yz - vec2(0.090, 0.064), t * 0.30);
            n.yz = spin(n.yz, t * 0.30);
        } else if (part == 7) {
            // Lines go down the paper with it.
            more.z = p.y + p.z - turned * 0.045;
        }
        p = foot + p * size;
    } else {
        int m = gl_InstanceIndex;
        float k = f.kinds[m].x;
        vec4 box = f.boxes[m];
        float base = (1.0 - box.y - box.w) * H, head = (1.0 - box.y) * H;
        if (piece == 4) {
            gone = !(k == 1.0 || k == 2.0 || k == 4.0) || f.kinds[m].y < 0.02;
            p.y = mix(base, head, clamp((a.z + mix(0.0, 0.1, float(low == 12))) / 0.1, 0.0, 1.0));
            if (low == 11 && high == 12) p.y = mix(base, head, along) + a.z;
            else p.y = (low == 12 ? head : base) + a.z;
            p.x += 1.35 * (1.0 - f.views.y);
        } else {
            gone = k != 6.0 || f.kinds[m].y < 0.02;
            float local = mix(low == 12 ? 0.25 : 0.0, high == 12 ? 0.25 : 0.0, along) + a.z;
            // The wall between two rows belongs to the lower one.
            p.y = head - 0.082 + local + (local > 0.2499 ? 0.056 : 0.0);
            p.y -= 1.15 * H * (1.0 - smoothstep(0.0, 1.0, f.views.z));
        }
    }

    // Leaves stir on their own, and more under a finger.
    if (part == 1 && piece == 0) {
        vec2 finger = vec2(f.touch.x, 1.0 - f.touch.y) * vec2(1.0, H);
        float near = exp(-dot(p.xy - finger, p.xy - finger) * 60.0) * exp(-f.touch.z * 1.8);
        float sway = sin(f.screen.z * 0.9 + p.y * 14.0 + p.x * 9.0) * 0.0022 + sin(f.touch.z * 11.0 + p.y * 30.0) * near * 0.016;
        p.x += sway * (1.0 - f.counts.z);
    }

    normal = n;
    place = p;
    gl_Position = gone ? vec4(0.0) : project(p);
}
