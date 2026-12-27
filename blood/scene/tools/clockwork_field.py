#!/usr/bin/env python3
"""tools/clockwork_field.py OUT_DIR   the cut-outs as fine signed distance fields, for clockwork_rims.py to mill

One field per figure 0-9 and one for the colon (10), on a grid of two samples an art pixel over the picture that the
shader places (SPRITE_W x SPRITE_H art pixels about the figure's middle, at a figure HIGH art pixels tall). Positive
inside the cut, in art pixels. The shapes are clockwork_digits.py's. Needs Pillow and NumPy.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clockwork_digits import H, ROUND, W, figures, nearest  # noqa: E402
from clockwork_train import CUT_H, CUT_W, HIGH  # noqa: E402

FINE = 4  # samples an art pixel while the shape is drawn
REACH = 40  # art pixels


def main(out):
    scale = HIGH / H * FINE  # samples to a figure unit
    w, h = CUT_W * FINE, CUT_H * FINE
    ox, oy = (w - W * scale) / 2, (h - H * scale) / 2
    shapes = []
    for cut, kept in figures():
        img = Image.new("1", (w, h))
        draw = ImageDraw.Draw(img)
        for polys, ink in ((cut, 1), (kept, 0)):
            for poly in polys:
                draw.polygon([(ox + x * scale, oy + y * scale) for x, y in poly], fill=ink)
        inside = np.asarray(img).copy()
        inside[:int(oy)] = inside[int(oy + H * scale):] = False
        r = int(ROUND * scale)  # the cutter is round: no sharp corner, in or out
        inside = nearest(~inside, r + 1) > r
        inside = nearest(inside, r + 1) <= r
        inside = nearest(inside, r + 1) <= r
        inside = nearest(~inside, r + 1) > r
        shapes.append(inside)
    yy, xx = np.mgrid[0:h, 0:w]
    dots = np.zeros((h, w), bool)
    for side in (-0.19, 0.19):
        dots |= np.hypot(xx - w / 2, yy - h / 2 - side * HIGH * FINE) < 0.068 * HIGH * FINE
    shapes.append(dots)
    for i, inside in enumerate(shapes):
        reach = REACH * FINE
        signed = (nearest(~inside, reach) - nearest(inside, reach)) / FINE
        half = signed.reshape(CUT_H * 2, FINE // 2, CUT_W * 2, FINE // 2).mean(axis=(1, 3))
        np.save(Path(out) / f"field{i}.npy", half.astype(np.float32))
        print("field", i, flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
