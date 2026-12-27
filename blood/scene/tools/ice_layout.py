"""Where Black ice's air lies, in art pixels: the figures out of Cast's distance field (host/digits_cast.h), the columns
under them and the open ice about. Read by tools/ice_figures.py (inside Blender) and tools/ice_pack.py."""
import re
from pathlib import Path

import numpy as np

# bubbles of one figure: the first DEEP hang below in columns, the rest are its face
EACH, DEEP, FIELD = 1080, 300, 1080
COLON = (-58.0, 60.0)          # the two dots' middles
COLON_R = 32.5
TALL, WIDE = 270.0, 0.85       # a figure's height on the screen, and how much it is narrowed to leave ice between
SQUASH = 0.52                  # a flat disc seen aslant
FALL = 190.0                   # how far down the screen the deepest bubble hangs
FACE_W, FACE_H = 210, 320      # one figure's picture, its middle the figure's middle
SLOT = (173.0, 392.0, 688.0, 907.0, 540.0)
ROW_Y = 960.0

head = (Path(__file__).resolve().parent.parent / 'host' / 'digits_cast.h').read_text()
field = np.array([int(v) for v in re.findall(r'\d+', head[head.index('{') + 1:head.rindex('}')])],
                 np.float32).reshape(160, 1280)
field = (field / 255.0 - 0.5) * 2 * 16          # texels inside the edge
rows = np.where((field[:, 0:128] > 0).any(axis=1))[0]
SCALE = TALL / (rows[-1] - rows[0] + 1)         # screen px per texel
MID_V = 0.5 * (rows[0] + rows[-1] + 1)


def depth(i):
    return 1.0 - 0.82 * i / DEEP if i < DEEP else 0.13 * (1.0 - (i - DEEP) / (EACH - DEEP))


def inside(n, x, y):
    """Screen px inside figure n's edge (n 10: the colon), at x, y from its middle."""
    if n == 10:
        return max(COLON_R - np.hypot(x, (y - c) / 0.9) for c in COLON)
    u, v = x / (SCALE * WIDE) + 64.0 - 0.5, y / SCALE + MID_V - 0.5
    if not (0 <= u < 127 and 0 <= v < 159):
        return -40.0
    i, j = int(u), int(v)
    a, b = u - i, v - j
    c = field[:, n * 128:(n + 1) * 128]
    d = (c[j, i] * (1 - a) * (1 - b) + c[j, i + 1] * a * (1 - b) + c[j + 1, i] * (1 - a) * b + c[j + 1, i + 1] * a * b)
    return d * SCALE * 0.92


def scatter(rng, sdf, box, want, r_lo, r_hi, taken, overlap, edge, deep_in=0.0):
    """Up to `want` discs inside, none too near another; deep_in > 0 favours a stroke's middle."""
    got, tries = [], 0
    while len(got) < want and tries < want * 80:
        tries += 1
        x, y = rng.uniform(*box[0]), rng.uniform(*box[1])
        r = r_lo * (r_hi / r_lo) ** (rng.random() ** 1.5)
        d = sdf(x, y)
        if d < r * edge or (deep_in and rng.random() > min(0.25 + d / deep_in, 1.0)):
            continue
        if any((x - a) ** 2 + ((y - b) / SQUASH) ** 2 < ((r + s) * overlap) ** 2 for a, b, s in taken):
            continue
        taken.append((x, y, r))
        got.append((x, y, r))
    return got


def colon():
    """One dot's discs, laid twice, so that both are the same."""
    rng = np.random.default_rng(110)
    one = lambda x, y: COLON_R - np.hypot(x, y / 0.9)
    box = ((-COLON_R - 6, COLON_R + 6), (-COLON_R - 4, COLON_R + 4))
    dot = []
    for want, lo, hi, over, edge, a, b in ((150, 2.6, 5.0, 0.5, 0.4, 0.55, 0.8), (26, 7.0, 11.0, 0.6, 0.55, 0.62, 0.86),
                                            (4, 13.0, 17.0, 0.7, 0.7, 0.70, 0.90), (60, 1.4, 2.6, 0.7, 0.2, 0.4, 0.8)):
        for x, y, r in scatter(rng, one, box, want, lo, hi, [], over, edge):
            dot.append((x, y, r, rng.uniform(a, b)))
    return [(x, y + c, r, m) for x, y, r, m in dot for c in COLON]


def face(n):
    """A figure's face, back to front: (x, y, r, how milky) in screen px from its middle."""
    if n == 10:
        return colon()
    rng = np.random.default_rng(100 + n)
    sdf = lambda x, y: inside(n, x, y)
    box = ((-105.0, 105.0), (-TALL / 2 - 10, TALL / 2 + 10))
    got = []
    # many small ones make the body; medium ones over them; a few large ones, five to eight times a small one
    for want, lo, hi, over, edge, mid, a, b in (
            (330, 2.6, 5.5, 0.62, 0.45, 16.0, 0.40, 0.70),
            (55, 8.0, 14.0, 0.72, 0.75, 20.0, 0.55, 0.82),
            (11, 18.0, 27.0, 0.80, 0.70, 0.0, 0.66, 0.90),
            (200, 1.4, 2.8, 0.8, 0.2, 0.0, 0.4, 0.9)):
        for x, y, r in scatter(rng, sdf, box, want, lo, hi, [], over, edge, mid):
            # air deep under another lies fainter, and some of the large ones are half clear
            milky = rng.uniform(a, b) * (1.0 - 0.34 * float(np.clip(y / TALL + 0.35, 0.0, 0.85)))
            if lo >= 8.0 and rng.random() < 0.3:
                milky *= 0.55
            got.append((x, y, r, milky))
    # a very few strays just off the edge, so that no line runs round a figure
    near = lambda x, y: 99.0 if -6.0 < sdf(x, y) < -1.0 else -99.0
    for x, y, r in scatter(rng, near, box, 26, 1.0, 2.6, [], 1.6, 0.0):
        got.append((x, y, r, rng.uniform(0.2, 0.5)))
    return got[:EACH - DEEP]
