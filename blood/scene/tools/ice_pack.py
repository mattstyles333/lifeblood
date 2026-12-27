"""Packs Black ice's one picture for host/baked.c (shaders/ice.glsl says the same layout).

    python3 -P tools/ice_pack.py BAKE host/ice_art.bin

2160 x 2984. (0, 0) the landscape and surface, 1080 x 1750, and (1080, 0) the fractures under it (tools/ice_lake.py).
(0, 2344) each figure and the colon as one body (tools/ice_figures.py), 210 x 320, ten to a row.
(0, 1750) the bubbles, 8 x 6 cells of 96, again at 48 (x 768) and 24 (x 1152): sky light, sun, front light, coverage.
From row 2328 where the bubbles lie, one row for each figure 0..9, the colon and the field round them; two texels a
bubble. The bubbles are packed into the figures here, out of Cast's distance field (host/digits_cast.h)."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import BOTH, pack
from ice_layout import DEEP, EACH, FACE_H, FACE_W, FALL, FIELD, SLOT, TALL, depth, face, inside, scatter

bake, out = Path(sys.argv[1]), Path(sys.argv[2])
W, H, BG_H, ATLAS_Y, DATA_Y, FACE_Y = 2160, 2984, 1750, 1750, 2328, 2344


def pick_variant(rng):
    return rng.integers(0, 48)


def figure_bubbles(n):
    rng = np.random.default_rng(300 + n)
    sdf = lambda x, y: inside(n, x, y)
    top = TALL / 2
    front = face(n)
    # below it, columns: the same seep let go a bubble at a time, out of its lower strokes
    deep = []
    seeds = scatter(rng, sdf, ((-100.0, 100.0), (top * 0.45, top)), 5 if n == 10 else 16, 7.0, 17.0, [], 1.15, 0.8)
    for x, y, r in seeds:
        d, most = rng.uniform(0.2, 0.36), rng.uniform(0.45, 1.0)
        while d < most and len(deep) < DEEP:
            r = float(np.clip(r * rng.uniform(0.82, 1.12), 3.0, 19.0))
            deep.append((x + rng.normal(0, 1.8), y, r, rng.uniform(0.35, 0.85), d))
            d += rng.uniform(0.04, 0.085)
    deep.sort(key=lambda b: -b[4])
    cells = [None] * EACH
    for k, (x, y, r, bright, _) in enumerate(deep):
        i = DEEP - len(deep) + k
        cells[i] = (x, y + FALL * depth(i), r, bright, pick_variant(rng))
    for k, (x, y, r, bright) in enumerate(front):
        cells[DEEP + k] = (x, y, r, bright, pick_variant(rng))
    for i in range(EACH):
        if cells[i] is None:      # no bubble here: it waits, of no size, among its neighbours
            x, y = front[i % len(front)][:2]
            cells[i] = (x, y, 0.0, 0.0, 0)
    return cells


def open_field(seed):
    """What lies about the figures: lone bubbles and columns over the near ice, smaller the farther off."""
    rng = np.random.default_rng(seed)
    got = []
    clear = lambda x, y: 790 < y < 1150 and 50 < x < 1030      # the figures' own strip stays dark and open

    def near(y):
        return float(np.clip((y - 560.0) / 640.0, 0.12, 1.5))

    for _ in range(64):
        x = rng.uniform(-40, 1120)
        y = rng.uniform(1160, 1480) if rng.random() < 0.8 else rng.uniform(690, 770)
        big = near(y) * rng.uniform(5.0, 22.0)
        d = rng.uniform(0.02, 0.2)
        fall = near(y)
        for _ in range(rng.integers(2, 10)):
            if d > 1.0:
                break
            yy = y + FALL * fall * d
            if not clear(x, yy):
                got.append((x + rng.normal(0, 1.5), yy, max(big * rng.uniform(0.75, 1.15), 1.6), rng.uniform(0.4, 0.8), d))
            d += rng.uniform(0.07, 0.14)
    centres = [(rng.uniform(0, 1080), rng.uniform(660, 1550)) for _ in range(26)]
    while len(got) < FIELD:
        if rng.random() < 0.6:
            cx, cy = centres[rng.integers(len(centres))]
            x, y = cx + rng.normal(0, 60), cy + rng.normal(0, 34)
        else:
            x, y = rng.uniform(-40, 1120), 620 + 960 * rng.random() ** 0.8
        if clear(x, y):
            continue
        r = near(y) * 1.1 * (1.0 + 5.0 * rng.random() ** 5)
        got.append((x, y, r, rng.uniform(0.2, 0.65), rng.random() ** 0.8))
    got.sort(key=lambda b: -b[4])
    return [(x, y, r, b, pick_variant(rng), d) for x, y, r, b, d in got[:FIELD]]


tex = np.zeros((H, W, 4), np.uint8)


def texels(row, cells, with_depth=False):
    t = tex[DATA_Y + row]
    for i, c in enumerate(cells):
        x, y = (int(round((v + 2048.0) * 16.0)) for v in c[:2])
        t[2 * i] = (x >> 8, x & 255, y >> 8, y & 255)
        t[2 * i + 1] = (min(int(c[2] * 6.0 + 0.5), 255), c[4], int(np.clip(c[3], 0, 1) * 255),
                        int(c[5] * 255) if with_depth else 0)


for n in range(11):
    texels(n, figure_bubbles(n))
    at_x, at_y = n % 10 * FACE_W, FACE_Y + n // 10 * FACE_H
    tex[at_y:at_y + FACE_H, at_x:at_x + FACE_W] = np.asarray(Image.open(bake / f'face_{n}.png').convert('RGBA'))
texels(11, open_field(7), True)

# ---- the lone discs
full = np.asarray(Image.open(bake / 'bubbles.png').convert('RGBA'))
for cell, left in ((96, 0), (48, 768), (24, 1152)):
    size = (cell * 8, cell * 6)
    small = np.asarray(Image.fromarray(full).resize(size, Image.LANCZOS))
    tex[ATLAS_Y:ATLAS_Y + size[1], left:left + size[0]] = small

# ---- the lake: the far shore, and the sheets under the surface
for name, at in (('range', 0), ('cracks', 1080)):
    p = bake / f'{name}.png'
    if p.exists():
        c = np.asarray(Image.open(p).convert('RGBA')).copy()
        c[..., :3] = (c[..., :3] // 2) * 2
        c[c[..., 3] == 0] = 0
        tex[:BG_H, at:at + 1080] = c

print('packed', pack([(BOTH, 0, tex[:ATLAS_Y]), (BOTH, ATLAS_Y, tex[ATLAS_Y:])], out, 1), 'bytes')
