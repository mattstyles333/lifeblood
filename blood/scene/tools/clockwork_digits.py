#!/usr/bin/env python3
"""tools/clockwork_digits.py   the figures cut through Clockwork's plate, as a mill would cut them

Straight sides, true arcs and one corner radius, drawn from numbers: no font. Writes host/digits_clockwork.h (ten cells
in a row, signed distance, 0.5 the edge, inside above it) and a sheet of the ten to check by eye. The field's scale is
twice the other looks': the ends are 8 cell texels (of 128) from the edge, which clockwork_0.frag divides back out.
Needs Pillow and NumPy.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H, S = 52.0, 100.0, 20.0  # a figure's width, height and stroke, in its own units
CELL_W, CELL_H, TALL = 128, 160, 134  # the cell the shader knows, and the figure's height in it
TWICE, FINE = 2, 4  # atlas texels to a cell texel, and samples to an atlas texel each way
REACH = 8  # cell texels
ROUND = 1.5  # the cutter's radius


def arc(cx, cy, r, a, b):
    """Degrees, y down: 0 is right, 90 down."""
    return [(cx + r * math.cos(math.radians(t)), cy + r * math.sin(math.radians(t))) for t in np.linspace(a, b, 90)]


def stroke(path, width=S):
    """The outline of a path swept by a flat-ended cutter."""
    p = [path[0]] + [q for i, q in enumerate(path[1:], 1) if math.dist(q, path[i - 1]) > 1e-6]
    left, right = [], []
    for i, (x, y) in enumerate(p):
        a, b = p[max(i - 1, 0)], p[min(i + 1, len(p) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        nx, ny = -dy / n * width / 2, dx / n * width / 2
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return left + right[::-1]


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def figures():
    """Each figure as (cut, kept) polygons: what is cut away, and islands left standing."""
    half, m = S / 2, W / 2
    r = m - half  # the radius of a full-width turn's middle line

    def ring(cy0, cy1, radius):
        return arc(m, cy0, radius, 180, 360) + arc(m, cy1, radius, 0, 180) + [(m - radius, cy0)]

    def bowl(cy0, cy1, radius):
        """A closed loop's outside and island."""
        out = radius + half
        inner = radius - half
        return (arc(m, cy0, out, 180, 360) + arc(m, cy1, out, 0, 180),
                arc(m, cy0, inner, 180, 360) + arc(m, cy1, inner, 0, 180))

    f = {}
    o, i = bowl(m, H - m, r)
    f[0] = ([o], [])  # open right through: the train is what fills it
    f[1] = ([box(20, 0, 20 + S, H), [(20, 0), (20 + S * 0.3, 0), (20 + S * 0.3, 17), (4, 32), (4, 16)]], [])
    # the slope leaves the turn along its tangent and lands square in the foot
    foot = (9.0, 93.0)
    ang = min(np.linspace(0.2, 1.3, 2000),
              key=lambda a: abs((foot[0] - m - r * math.cos(a)) * math.cos(a) + (foot[1] - m - r * math.sin(a)) * math.sin(a)))
    end = foot
    f[2] = ([stroke(arc(m, m, r, 180, 360 + math.degrees(ang)) + [end]), box(0, H - S, W, H)], [])
    turn = 13.0
    top = arc(m, m, r, 180, 360) + arc(W - half - turn, 50 - turn, turn, 0, 90) + [(15, 50)]
    low = [(15, 50)] + arc(W - half - turn, 50 + turn, turn, 270, 360) + arc(m, H - m, r, 0, 180)
    f[3] = ([stroke(top), stroke(low)], [])
    # the four: one straight stem, one crossbar, and the triangle of plate between them and the slope
    stem = (31.0, 31.0 + S)
    f[4] = ([[(stem[0] - 2, 0), (stem[1], 0), (stem[1], 59), (W + 1, 59), (W + 1, 76), (stem[1], 76), (stem[1], H),
              (stem[0], H), (stem[0], 76), (-1, 76), (-1, 59)]], [[(stem[0], 29), (stem[0], 59), (17.5, 59)]])
    five = [(3, 48), (W - half - 16, 48)] + arc(W - half - 16, 64, 16, 270, 360) + arc(m, H - m, r, 0, 180)
    f[5] = ([box(3, 0, W - 2, S), box(3, 0, 3 + S, 55), stroke(five)], [])
    o, i = bowl(62, H - m, r)
    f[6] = ([o, box(0, m, S, 70), stroke(arc(m, m, r, 180, 342))], [i])
    f[7] = ([box(0, 0, W, S), [(W - 16, S - 1), (W, S - 1), (W, S), (24, H), (8, H)]], [])
    o1, i1 = bowl(m - 1, 29.5, r - 1)
    o2, i2 = bowl(67.5, H - m, r)
    f[8] = ([o1, o2], [i1, i2])
    f[9] = tuple([[(W - x, H - y) for x, y in poly] for poly in part] for part in f[6])
    return [f[d] for d in range(10)]


def nearest(inside, reach):
    far = float(reach * reach * 2)
    column = np.where(inside, 0.0, far)
    for d in range(1, reach + 1):
        for shift in (d, -d):
            column = np.where(np.roll(inside, shift, axis=0), np.minimum(column, d * d), column)
    best = column.copy()
    for d in range(1, reach + 1):
        for shift in (d, -d):
            best = np.minimum(best, np.roll(column, shift, axis=1) + d * d)
    return np.minimum(np.sqrt(best), reach)


def main():
    scale = TALL * TWICE * FINE / H  # samples to a unit
    w, h = CELL_W * TWICE * FINE, CELL_H * TWICE * FINE
    ox, oy = (w - W * scale) / 2, (h - H * scale) / 2
    reach = REACH * TWICE * FINE
    cells = []
    for cut, kept in figures():
        img = Image.new("1", (w, h))
        draw = ImageDraw.Draw(img)
        for polys, ink in ((cut, 1), (kept, 0)):
            for poly in polys:
                draw.polygon([(ox + x * scale, oy + y * scale) for x, y in poly], fill=ink)
        inside = np.asarray(img).copy()
        inside[:int(oy)] = inside[int(oy + H * scale):] = False
        # the cutter is round: it leaves no sharp corner, in or out
        r = int(ROUND * scale)
        inside = nearest(~inside, r + 1) > r  # worn in by r
        inside = nearest(inside, r + 1) <= r  # and back out
        inside = nearest(inside, r + 1) <= r
        inside = nearest(~inside, r + 1) > r
        signed = (nearest(~inside, reach) - nearest(inside, reach)) / (TWICE * FINE)  # cell texels
        small = signed.reshape(CELL_H * TWICE, FINE, CELL_W * TWICE, FINE).mean(axis=(1, 3))
        cells.append(np.clip(np.round((small / REACH * 0.5 + 0.5) * 255), 0, 255).astype(np.uint8))
    atlas = np.concatenate(cells, axis=1)
    lines = ["// Made by tools/clockwork_digits.py. Do not edit.", "#include <stdint.h>",
             f"#define DIGITS_CLOCKWORK_W {atlas.shape[1]}", f"#define DIGITS_CLOCKWORK_H {atlas.shape[0]}",
             "static const uint8_t DIGITS_CLOCKWORK[] = {"]
    flat = atlas.ravel()
    lines += [",".join(map(str, flat[i:i + 64].tolist())) + "," for i in range(0, flat.size, 64)]
    out = Path(__file__).resolve().parent.parent / "host" / "digits_clockwork.h"
    out.write_text("\n".join(lines + ["};"]) + "\n")
    two = np.concatenate([atlas[:, :1280], atlas[:, 1280:]], axis=0)
    Image.fromarray(np.where(two > 127, 235, 12).astype(np.uint8)).save("/tmp/opencode/clockwork-build/digits.png")


if __name__ == "__main__":
    main()
