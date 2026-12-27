"""Packs Black ice's one picture for host/baked.c (shaders/ice.glsl says the same layout).

    python3 -P tools/ice_pack.py BAKE host/ice_art.bin

2160 x 2344. (0, 0) the landscape and surface, 1080 x 1750, and (1080, 0) the fractures under it (tools/ice_lake.py).
(0, 1750) the bubbles, 8 x 6 cells of 96, again at 48 (x 768) and 24 (x 1152): sky light, sun, front light, coverage.
From row 2328 where the bubbles lie, one row for each figure 0..9, the colon and the field round them; two texels a
bubble. The bubbles are packed into the figures here, out of Cast's distance field (host/digits_cast.h)."""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import BOTH, pack

bake, out = Path(sys.argv[1]), Path(sys.argv[2])
W, H, BG_H, ATLAS_Y, DATA_Y = 2160, 2344, 1750, 1750, 2328
# bubbles of one figure: the first DEEP of them hang below in columns, the rest are the packed face
EACH, DEEP = 1080, 300
FIELD = 1080
SQUASH = 0.5                 # a flat disc seen aslant
TALL = 300.0                 # a figure's height on the screen
FALL = 190.0                 # how far down the screen the deepest bubble hangs


def depth(i):
    return 1.0 - 0.82 * i / DEEP if i < DEEP else 0.13 * (1.0 - (i - DEEP) / (EACH - DEEP))


# ---- the figures' shapes
head = (Path(__file__).resolve().parent.parent / 'host' / 'digits_cast.h').read_text()
body = head[head.index('{') + 1:head.rindex('}')]
field = np.array([int(v) for v in re.findall(r'\d+', body)], np.float32).reshape(160, 1280)
field = (field / 255.0 - 0.5) * 2 * 16          # texels inside the edge
rows = np.where((field[:, 0:128] > 0).any(axis=1))[0]
SCALE = TALL / (rows[-1] - rows[0] + 1)         # screen px per texel
MID_V = 0.5 * (rows[0] + rows[-1] + 1)


def inside(n, x, y):
    """Screen px inside figure n's edge, at x, y from its middle."""
    u, v = x / SCALE + 64.0 - 0.5, y / SCALE + MID_V - 0.5
    if not (0 <= u < 127 and 0 <= v < 159):
        return -40.0
    i, j = int(u), int(v)
    a, b = u - i, v - j
    c = field[:, n * 128:(n + 1) * 128]
    d = (c[j, i] * (1 - a) * (1 - b) + c[j, i + 1] * a * (1 - b) + c[j + 1, i] * (1 - a) * b + c[j + 1, i + 1] * a * b)
    return d * SCALE


def lumps(rng, scale):
    g = rng.random((64, 64))

    def at(x, y):
        u, v = x / scale + 17.3, y / scale + 9.1
        i, j = int(np.floor(u)) % 63, int(np.floor(v)) % 63
        a, b = u % 1, v % 1
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (g[j, i] * (1 - a) * (1 - b) + g[j, i + 1] * a * (1 - b) + g[j + 1, i] * (1 - a) * b
                + g[j + 1, i + 1] * a * b) - 0.5
    return at


def pick_variant(rng, r):
    if r < 4.0:
        return rng.integers(36, 48)
    return rng.integers(24, 36) if rng.random() < 0.18 else rng.integers(0, 24)


def scatter(rng, sdf, box, want, r_lo, r_hi, taken, overlap, edge=0.55):
    """Up to `want` discs inside, none too near another of its own lot."""
    got = []
    tries = 0
    while len(got) < want and tries < want * 60:
        tries += 1
        x, y = rng.uniform(*box[0]), rng.uniform(*box[1])
        r = r_lo * (r_hi / r_lo) ** (rng.random() ** 1.6)
        if sdf(x, y) < r * edge:
            continue
        if any((x - a) ** 2 + ((y - b) / SQUASH) ** 2 < ((r + s) * overlap) ** 2 for a, b, s in taken):
            continue
        taken.append((x, y, r))
        got.append((x, y, r))
    return got


def figure_bubbles(seed, sdf, box, scale=1.0):
    rng = np.random.default_rng(seed)
    wob, wob2 = lumps(rng, 34.0), lumps(rng, 11.0)

    def ragged(x, y):
        return sdf(x, y) + 5.0 * wob(x, y) + 4.0 * wob2(x, y) + 1.0

    # the face: big discs first, then what fills between them, then pearls; `bright` is how much frost each shows
    face = []
    taken = []
    for x, y, r in scatter(rng, ragged, box, int(26 * scale), 15.0, 26.0, taken, 0.78, 0.62):
        face.append((x, y, r, rng.uniform(0.55, 1.0)))
    for x, y, r in scatter(rng, ragged, box, int(130 * scale), 7.5, 14.5, taken, 0.62, 0.55):
        face.append((x, y, r, rng.uniform(0.45, 1.0)))
    for x, y, r in scatter(rng, ragged, box, int(340 * scale), 4.0, 7.5, taken, 0.52, 0.3):
        face.append((x, y, r, rng.uniform(0.4, 0.95)))
    for x, y, r in scatter(rng, ragged, box, int(300 * scale), 1.3, 3.0, [], 0.7, -0.6):
        face.append((x, y, r, rng.uniform(0.35, 0.9)))
    # a few strays just off the edge, so that no line runs round a figure
    for x, y, r in scatter(rng, lambda x, y: 99.0 if -14 < sdf(x, y) < -3 else -99.0, box, int(22 * scale), 1.2, 3.6,
                           [], 1.4, 0.0):
        face.append((x, y, r, rng.uniform(0.2, 0.6)))
    face.sort(key=lambda b: -b[2] + rng.uniform(-3.0, 3.0))
    face = face[:EACH - DEEP]

    # below it, columns: the same seep let go a bubble at a time
    deep = []
    for x, y, r in scatter(rng, sdf, (box[0], (box[1][1] * 0.45, box[1][1])), int(24 * scale), 8.0, 19.0, [], 1.15, 0.8):
        d = rng.uniform(0.18, 0.36)
        most = rng.uniform(0.45, 1.0)
        while d < most and len(deep) < DEEP:
            r = max(r * rng.uniform(0.82, 1.12), 3.0)
            deep.append((x + rng.normal(0, 1.8), y, r, rng.uniform(0.35, 0.95), d))
            d += rng.uniform(0.03, 0.075)
    for _ in range(int(70 * scale)):
        for x, y, r in scatter(rng, sdf, box, 1, 1.2, 3.0, [], 1.0, 0.0):
            deep.append((x, y, r, rng.uniform(0.3, 0.8), rng.uniform(0.2, 1.0)))
    deep.sort(key=lambda b: -b[4])
    deep = deep[:DEEP]

    cells = [None] * EACH
    for k, (x, y, r, bright, _) in enumerate(deep):
        i = DEEP - len(deep) + k
        cells[i] = (x, y + FALL * depth(i), r, bright, pick_variant(rng, r))
    for k, (x, y, r, bright) in enumerate(face):
        i = DEEP + k
        cells[i] = (x, y + FALL * depth(i), r, bright, pick_variant(rng, r))
    for i in range(EACH):
        if cells[i] is None:      # no bubble here: it waits, of no size, among its neighbours
            x, y = face[i % len(face)][:2]
            cells[i] = (x, y + FALL * depth(i), 0.0, 0.0, 36)
    return cells


def colon(x, y):
    return max(34.0 - np.hypot(x, (y - c) / 0.85) for c in (-66.0, 66.0))


def open_field(seed):
    """What lies about the figures: lone bubbles and columns all over the near ice, smaller the farther off."""
    rng = np.random.default_rng(seed)
    got = []

    def band(y):           # keep off the figures' own strip, so that they read and their insides stay open
        return 0.12 if 850 < y < 1170 else 1.0

    def near(y):           # perspective: the size of things at this row
        return float(np.clip((y - 560.0) / 640.0, 0.12, 1.5))

    # columns, mostly in front of and beside the figures
    for _ in range(70):
        x = rng.uniform(-40, 1120)
        y = rng.uniform(1150, 1500) if rng.random() < 0.8 else rng.uniform(720, 880)
        big = near(y) * rng.uniform(5.0, 24.0) * (1.0 if rng.random() < 0.8 else 1.5)
        d = rng.uniform(0.02, 0.2)
        fall = near(y)
        for _ in range(rng.integers(2, 11)):
            if d > 1.0:
                break
            r = max(big * rng.uniform(0.75, 1.15), 1.6)
            got.append((x + rng.normal(0, 1.5), y + FALL * fall * d, r, rng.uniform(0.55, 1.0) * band(y), d))
            d += rng.uniform(0.06, 0.13)
    # seeds of all sizes, in drifts rather than evenly
    centres = [(rng.uniform(0, 1080), rng.uniform(700, 1600)) for _ in range(26)]
    while len(got) < FIELD:
        if rng.random() < 0.6:
            cx, cy = centres[rng.integers(len(centres))]
            x, y = cx + rng.normal(0, 60), cy + rng.normal(0, 34)
        else:
            x, y = rng.uniform(-40, 1120), 640 + 1000 * rng.random() ** 0.8
        r = near(y) * 1.1 * (1.0 + 6.0 * rng.random() ** 5)
        got.append((x, y, r, rng.uniform(0.2, 0.75) * band(y), rng.random() ** 0.8))
    got.sort(key=lambda b: -b[4])
    return [(x, y, r, b, pick_variant(rng, r), d) for x, y, r, b, d in got[:FIELD]]


tex = np.zeros((H, W, 4), np.uint8)


def texels(row, cells, with_depth=False):
    t = tex[DATA_Y + row]
    for i, c in enumerate(cells):
        x, y = (int(round((v + 2048.0) * 16.0)) for v in c[:2])
        t[2 * i] = (x >> 8, x & 255, y >> 8, y & 255)
        t[2 * i + 1] = (min(int(c[2] * 6.0 + 0.5), 255), c[4], int(np.clip(c[3], 0, 1) * 255),
                        int(c[5] * 255) if with_depth else 0)


box = ((-130.0, 130.0), (-TALL / 2 - 12, TALL / 2 + 12))
for n in range(10):
    texels(n, figure_bubbles(100 + n, lambda x, y, n=n: inside(n, x, y), box))
texels(10, figure_bubbles(171, colon, ((-44.0, 44.0), (-112.0, 112.0)), 0.26))
texels(11, open_field(7), True)

# ---- the bubbles' pictures
lights = [np.asarray(Image.open(bake / f'bubbles_{n}.png').convert('RGBA'), np.float32) / 255 for n in
          ('sky', 'sun', 'front')]
alpha = lights[0][..., 3]
prem = [l[..., 0] * l[..., 3] for l in lights]
# The thin bright line round a flat bubble, where its edge turns the sky: strongest on the far side, uneven.
soft = Image.fromarray((alpha * 255).astype(np.uint8))
within = np.asarray(soft.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
rim = np.clip(alpha - within, 0, 1)
# which way a point of the edge faces: the far edge takes the sky, the near edge shows the lens's own thickness
low = np.asarray(soft.filter(ImageFilter.GaussianBlur(9)), np.float32) / 255
gy, gx = np.gradient(low)
size = np.maximum(np.hypot(gx, gy), 1e-5)
far_side = np.clip(gy / size, 0, 1)            # alpha grows downward there
left_side = np.clip(gx / size, 0, 1)
near_side = np.clip(-gy / size, 0, 1)
rng = np.random.default_rng(3)
patch = np.asarray(Image.fromarray((rng.random((60, 80)) * 255).astype(np.uint8)).resize(
    (alpha.shape[1], alpha.shape[0]), Image.BICUBIC), np.float32) / 255
line = rim * (0.18 + 0.85 * far_side + 0.35 * near_side) * np.clip(patch * 1.9 - 0.3, 0.25, 1.15)
# the lens's near side, a dimmer band under its face
moved = np.zeros_like(alpha)
moved[:-7] = alpha[7:]
side = np.clip(moved - 0.0, 0, 1) * 0 + np.clip(alpha - moved, 0, 1)
body = prem[0] * 0.55 + alpha * 0.10
sky = np.clip(body + line * 0.80 + side * 0.10, 0, 1)
cover = np.clip(np.maximum(alpha * 0.80, line * 1.15), 0, 1)
warm = np.clip(prem[1] * 0.7 + rim * left_side * 0.75, 0, 1)
full = np.stack([sky, warm, np.clip(prem[2] * 0.7, 0, 1), cover], axis=-1)
full = np.clip(full * 255 + 0.5, 0, 255).astype(np.uint8)
for cell, left in ((96, 0), (48, 768), (24, 1152)):
    size = (cell * 8, cell * 6)
    small = np.stack([np.asarray(Image.fromarray(full[..., k]).resize(size, Image.LANCZOS)) for k in range(4)], axis=-1)
    tex[ATLAS_Y:ATLAS_Y + size[1], left:left + size[0]] = small

# ---- the lake: rock over the far shore (two lights), and the sheets under the surface
if (bake / 'range_sky.png').exists():
    sky, sun = (np.asarray(Image.open(bake / f'range_{n}.png').convert('RGBA')) for n in ('sky', 'sun'))
    cover = sky[..., 3] / 255.0
    tex[:BG_H, :1080, 0] = (np.clip(sky[..., 0] * cover * 2.2, 0, 255).astype(np.uint8) // 2) * 2
    tex[:BG_H, :1080, 1] = (np.clip(sun[..., 0] * cover * 1.0, 0, 255).astype(np.uint8) // 2) * 2
    tex[:BG_H, :1080, 3] = sky[..., 3]
if (bake / 'cracks.png').exists():
    c = np.asarray(Image.open(bake / 'cracks.png').convert('RGBA')).copy()
    c[..., :3] = (c[..., :3] // 3) * 3
    c[c[..., 3] == 0] = 0
    tex[:BG_H, 1080:] = c

print('packed', pack([(BOTH, 0, tex[:ATLAS_Y]), (BOTH, ATLAS_Y, tex[ATLAS_Y:])], out, 1), 'bytes')
