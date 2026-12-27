"""Packs the baked crust into host/volcano_art.bin, in Clockwork's format (tools/clockwork_pack.py): each byte less the
one four before it in its row, then zlib.

    python3 -P pack.py crust.rgba OUT.bin
"""
import os
import sys
import zlib

import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from glyphs import DIGITS  # noqa: E402

tex = np.fromfile(sys.argv[1], np.uint8).reshape(2400, 1080, 4).copy()
# The lowest bit of each map is noise the deflate cannot use.
tex[:1600] &= 0xfc
tex[:1600] |= 2
# Beside the lower maps, which fill only the left half: each figure's distance to its strokes, four cells by three of
# 135 x 200, a cell covering x -0.1..1.1 and y -0.15..1.40 figure widths. Red is (0.129 - distance) / 0.6 + 0.75.
y, x = np.mgrid[0:200, 0:135] + 0.5
at = np.stack([x / 135 * 1.2 - 0.1, y / 200 * 1.55 - 0.15], -1)
for n, strokes in enumerate(DIGITS):
    best = np.full(x.shape, 9.0)
    for line in strokes:
        for a, b in zip(line, line[1:]):
            a, ab = np.array(a), np.subtract(b, a)
            q = at - a
            off = q - ab * np.clip(q @ ab / (ab @ ab), 0, 1)[..., None]
            d = 0.45 * np.linalg.norm(off, axis=-1) + 0.55 * np.abs(off).max(-1)
            best = np.minimum(best, d)
    cy, cx = 1600 + 200 * (n // 4), 540 + 135 * (n % 4)
    tex[cy:cy + 200, cx:cx + 135, 0] = np.clip(((0.129 - best) / 0.6 + 0.75) * 255 + 0.5, 0, 255)
delta = tex.copy()
delta[:, 1:] -= tex[:, :-1]
open(sys.argv[2], 'wb').write(zlib.compress(delta.tobytes(), 9))
print(len(open(sys.argv[2], 'rb').read()))
