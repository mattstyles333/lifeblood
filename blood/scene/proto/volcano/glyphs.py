"""The ten figures as straight strokes, for Volcano's shaders: they are cracks in rock, so no curve is a curve, and the
melt flows along the strokes. A cell is 1 wide and 1.25 tall.

    python3 -P glyphs.py shaders/volcano_glyphs.glsl
"""
import math
import sys

O = [[(.26, .36), (.26, .89), (.39, 1.11), (.61, 1.11), (.74, .89), (.74, .36), (.61, .14), (.39, .14), (.26, .36)]]
SIX = [[(.68, .15), (.50, .17), (.35, .40), (.29, .68), (.29, .93), (.40, 1.11), (.60, 1.11), (.71, .94), (.71, .78),
        (.60, .63), (.31, .66)]]
DIGITS = [
    O,
    [[(.31, .36), (.56, .14), (.56, 1.11)]],
    [[(.28, .33), (.40, .14), (.61, .14), (.72, .31), (.71, .49), (.30, 1.11), (.75, 1.11)]],
    [[(.28, .14), (.70, .14), (.46, .55), (.62, .57), (.72, .75), (.71, .95), (.60, 1.11), (.40, 1.11), (.28, .99)]],
    [[(.63, 1.11), (.63, .14), (.25, .85), (.79, .85)]],
    [[(.69, .14), (.34, .14), (.31, .57), (.58, .54), (.71, .72), (.71, .93), (.59, 1.11), (.40, 1.11), (.28, 1.00)]],
    SIX,
    [[(.26, .14), (.73, .14), (.43, 1.11)]],
    [[(.37, .14), (.63, .14), (.70, .27), (.70, .43), (.60, .61), (.40, .61), (.30, .43), (.30, .27), (.37, .14)],
     [(.40, .61), (.28, .79), (.28, .96), (.39, 1.11), (.61, 1.11), (.72, .96), (.72, .79), (.60, .61)]],
    [[(1 - x, 1.25 - y) for x, y in SIX[0]]],
]
LAMPS = 5

segments, starts, lamps = [], [], []
for strokes in DIGITS:
    starts.append(len(segments))
    mine = []
    along = 0.0
    for line in strokes:
        for a, b in zip(line, line[1:]):
            mine.append((a, b, along))
            along += math.dist(a, b)
    segments += mine
    for k in range(LAMPS):
        want = along * (k + 0.5) / LAMPS
        a, b, at = [s for s in mine if s[2] <= want][-1]
        t = (want - at) / math.dist(a, b)
        lamps.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
starts.append(len(segments))
n = len(segments)
out = ['// Made by proto/volcano/glyphs.py. Do not edit.',
       f'const vec4 SEGMENT[{n}] = vec4[{n}](',
       ',\n'.join(f'vec4({a[0]:.3f}, {a[1]:.3f}, {b[0]:.3f}, {b[1]:.3f})' for a, b, _ in segments) + ');',
       f'const float ALONG[{n}] = float[{n}]({", ".join(f"{s[2]:.3f}" for s in segments)});',
       f'const int FIRST[11] = int[11]({", ".join(map(str, starts))});',
       f'const vec2 LAMP_AT[{len(lamps)}] = vec2[{len(lamps)}](',
       ',\n'.join(f'vec2({x:.3f}, {y:.3f})' for x, y in lamps) + ');']
if __name__ == '__main__':
    open(sys.argv[1], 'w').write('\n'.join(out) + '\n')
