"""Writes host/digits_nixie.h: the ten cathodes and the colon's cell as distances to the wire, in art px, stored as
sqrt(d / DIST_MOST). Ten cells in a row, CELL_W x CELL_H each.

    python3 -P tools/nixie_digits.py"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import nixie_layout as L  # noqa: E402

xs = np.arange(L.CELL_W) + 0.5 - L.CELL_W / 2
ys = np.arange(L.CELL_H) + 0.5 - L.CELL_H / 2
X, Y = np.meshgrid(xs, ys)
atlas = np.zeros((L.CELL_H, L.CELL_W * 10), np.uint8)
for digit in range(10):
    best = np.full(X.shape, 1e9)
    for line in L.stroke_points(digit):
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            vx, vy = bx - ax, by - ay
            t = np.clip(((X - ax) * vx + (Y - ay) * vy) / max(vx * vx + vy * vy, 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(X - ax - t * vx, Y - ay - t * vy))
    atlas[:, digit * L.CELL_W:(digit + 1) * L.CELL_W] = np.clip(np.sqrt(best / L.DIST_MOST) * 255 + 0.5, 0, 255)

out = HERE.parent / 'host' / 'digits_nixie.h'
rows = [','.join(map(str, atlas.ravel()[i:i + 64])) + ',' for i in range(0, atlas.size, 64)]
out.write_text('\n'.join(['// Made by tools/nixie_digits.py. Do not edit.', '#include <stdint.h>',
                          f'#define DIGITS_NIXIE_W {atlas.shape[1]}', f'#define DIGITS_NIXIE_H {atlas.shape[0]}',
                          'static const uint8_t DIGITS_NIXIE[] = {', *rows, '};', '']))
print(out, atlas.shape)
