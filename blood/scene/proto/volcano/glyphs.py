"""Six places inside each figure of the digit atlas, where the shader stands the melt's lamps.

    python3 -P glyphs.py host/digits_volcano.h shaders/volcano_glyphs.glsl
"""
import re
import sys

import numpy as np

text = open(sys.argv[1]).read()
body = text[text.index('{') + 1:text.rindex('}')]
atlas = np.array([int(v) for v in re.findall(r'\d+', body)], np.uint8).reshape(160, 1280)
out = ['// Made by proto/volcano/glyphs.py from the digit atlas. Do not edit.', 'const vec2 LAMP_AT[60] = vec2[60](']
rows = []
for d in range(10):
    cell = atlas[:, d * 128:(d + 1) * 128]
    ys, xs = np.nonzero(cell > 134)
    p = np.stack([xs, ys], 1).astype(float)
    # k-means from the farthest points apart.
    k = [p[0]]
    for _ in range(5):
        k.append(p[np.argmax(np.min([((p - c) ** 2).sum(1) for c in k], axis=0))])
    k = np.array(k)
    for _ in range(30):
        near = np.argmin(((p[:, None] - k[None]) ** 2).sum(2), 1)
        k = np.array([p[near == i].mean(0) for i in range(6)])
    rows.append(', '.join(f'vec2({x / 128:.3f}, {y / 160:.3f})' for x, y in k))
out.append(',\n'.join(rows) + ');')
open(sys.argv[2], 'w').write('\n'.join(out) + '\n')
