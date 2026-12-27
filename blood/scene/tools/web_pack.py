"""Packs Dew web into host/web_art.bin: the threads and drops as numbers, the path traced drops,
and the two grass layers web_grass.py rendered. Also writes shaders/web_data.glsl and web_data.blood.
python3 -P tools/web_pack.py GRASS DROPS  (GRASS holds front.png and back.png, or is an earlier web_art.bin; DROPS web_drops.py's sheets)"""
import math
import random
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import baked  # noqa: E402
import web_layout as lay  # noqa: E402

GRASS = Path(sys.argv[1])
DROPS_DIR = Path(sys.argv[2])
rng = random.Random(3)


# ---- records: four texels, eight 16 bit numbers, each (value + 1024) * 16 ------------------------------------------

def records(rows):
    a = np.array(rows, float)
    u = np.clip(np.round((a + 1024.0) * 16.0), 0, 65535).astype(np.uint16)
    b = np.zeros((len(rows), 16), np.uint8)
    b[:, 0::2] = u >> 8
    b[:, 1::2] = u & 255
    per = 1080 // 4
    tall = (len(rows) + per - 1) // per
    tex = np.zeros((tall, 1080, 4), np.uint8)
    tex.reshape(-1, 16)[:len(rows)] = b
    return tex


threads_web, drops_web = lay.web()
threads, drops = [], []  # thread: x0 y0 x1 y1 width light s group; drop: x y r angle kind tag rank*256 blur

for pts, width, light, group in threads_web:
    s = 0.0
    for a, b in zip(pts, pts[1:]):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        if max(a[1], b[1]) < 1300 and min(a[0], b[0]) < 1120 and max(a[0], b[0]) > -40 and max(a[1], b[1]) > -40:
            threads.append((*a, *b, width, light * 256, s, group))
        s += ln

for x, y, r, angle, rank, blur in drops_web:
    # out of focus toward the edges; almost nothing behind the figures
    edge = max(abs(x - 560) / 520.0, abs(y - 560) / 620.0)
    if 420 < y < 800 and 50 < x < 1030 and rng.random() < 0.88:
        continue
    if not blur and edge > 0.86 and rng.random() < (edge - 0.86) * 4:
        blur = 2.0 + 9.0 * (edge - 0.86)
    drops.append((x, y, r, angle, 4 if blur else 0, 255, rank * 256, blur))
# the radii that carry an agent's light are beaded all the way
for pts, width, light, group in threads_web:
    if group < 16:
        run = np.array(pts)
        d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))]
        s = 40.0
        while s < d[-1]:
            x, y = np.interp(s, d, run[:, 0]), np.interp(s, d, run[:, 1])
            if 0 < x < 1080 and 0 < y < 1150:
                drops.append((x, y, rng.uniform(1.4, 3.0), 0.0, 0, 255, 0, 0))
            s += rng.uniform(60, 150)
# rain's own, heavier
for x, y, r, angle, rank, blur in rng.sample([d for d in drops_web if not d[5]], 190):
    drops.append((x + rng.uniform(-3, 3), y + 3, rng.uniform(5.0, 10.0), angle, 6, 255, 0, 0))

# dew on the grass
for index, count in ((0, 26), (1, 18), (2, 12), (3, 6)):
    run = lay.catmull(lay.STALKS[index][0], 30)
    for k in range(count):
        p, t = lay.along(run, rng.random())
        r = rng.choice([2.5, 3.0, 4.0, 5.0, 7.0])
        drops.append((p[0] + t[1] * p[2] * rng.choice([-1, 1]), p[1] + p[2] * 0.6, r, 1.57, 3, 255, 0, 0))
run = lay.catmull(lay.BRANCH, 30)
for k in range(64):
    p, t = lay.along(run, rng.uniform(0.03, 0.99))
    under = rng.random() < 0.6
    r = rng.choice([3.0, 4.0, 5.0, 6.5, 9.0, 11.0])
    y = p[1] + (p[2] + r * 0.6 if under else -p[2] - r * 0.5)
    if not under and p[0] > 760:
        continue
    if y < 1200:  # the foot is for words
        drops.append((p[0], y, r, 1.57, 3, 255, 0, 0))
p, _ = lay.along(run, 0.56)
drops.append((p[0], p[1] + 27, 21.0, 1.57, 3, 255, 0, 0))

# the one drop an ask lights, low on the words' side, on a thread of its own
ASK = (168.0, 1052.0)
for a, b in (((ASK[0] - 96, ASK[1] - 70), ASK), (ASK, (ASK[0] + 130, ASK[1] + 12))):
    threads.append((*a, *b, 1.0, 180, 0, 16))
drops.append((ASK[0], ASK[1] + 6, 15.0, 1.57, 5, 255, 0, 0))

# nothing below the grass: the foot is for words
drops = [d for d in drops if not (d[4] == 3 and d[1] > 1200)]
web_threads, web_drops = len(threads), len(drops)

# the figures: every digit in every place, told apart by the tag
for place in range(4):
    for digit in range(10):
        tag = place * 16 + digit
        dx = lay.CELL_X[place]
        runs = [lay._resample(r, 15.0) for r in lay.figure_runs(digit)]
        jitter = random.Random(tag)
        for run in runs:
            for k, (a, b) in enumerate(zip(run, run[1:])):
                threads.append((a[0] + dx, a[1], b[0] + dx, b[1], 1.5, 256, k * 15.0, 100 + tag))
            # the same thread runs on past an open stroke's ends, on into the web, fainter as it goes
            if np.linalg.norm(run[0] - run[-1]) < 3:
                continue
            for end, before in ((run[0], run[min(3, len(run) - 1)]), (run[-1], run[max(len(run) - 4, 0)])):
                way = (end - before) / max(np.linalg.norm(end - before), 1e-6)
                at = end
                # (a level run-on would join two figures into one word: it stays a short faint tail)
                for k, light in enumerate((80,) if abs(way[0]) > 0.85 else (200, 130, 80)):
                    to = at + way * jitter.uniform(30, 44) + (0.0, k * 2.5)
                    threads.append((at[0] + dx, at[1], to[0] + dx, to[1], 1.1, light, k * 40.0, 100 + tag))
                    at = to
        # silk that hangs the figure in the web: from its outermost points out and away
        every = np.vstack(runs)
        # three of them, never the same three, so no figure wears a pair of feelers
        silk = ((every[:, 1].argmin(), (-96, -128)), (every[:, 1].argmin(), (150, -74)),
                (every[:, 1].argmax(), (-128, 84)), (every[:, 1].argmax(), (58, 162)),
                (every[:, 0].argmin(), (-70, -22)), (every[:, 0].argmax(), (76, -34)))
        for pick, out in jitter.sample(silk, 3):
            a = every[pick]
            k = jitter.uniform(0.7, 1.25)
            b = (a[0] + out[0] * k + jitter.uniform(-24, 24), a[1] + out[1] * k + jitter.uniform(-24, 24))
            mid = (a + b) / 2 + (0.0, 5.0)
            threads.append((a[0] + dx, a[1], mid[0] + dx, mid[1], 0.8, 150, 0, 100 + tag))
            threads.append((mid[0] + dx, mid[1], b[0] + dx, b[1], 0.8, 80, 0, 100 + tag))
        big, small = lay.figure_drops(digit)
        for group, kind in ((small, 2), (big, 1)):
            for x, y, r, angle in group:
                drops.append((x + dx, y, r, angle, kind, tag, 0, 0))
# the colon
for k, y in enumerate(lay.COLON[1]):
    drops.append((lay.COLON[0] + (k * 2 - 1) * 2, y, 25.0 - k, 1.4, 1, 254, 0, 0))
    for j, (ox, oy, r) in enumerate(((-4, -34, 6.0), (3, 33, 5.0), (1, 46, 3.5))):
        drops.append((lay.COLON[0] + ox, y + oy, r, 1.57, 2, 254, 0, 0))
threads.append((lay.COLON[0] - 3, 440, lay.COLON[0] + 4, 790, 0.9, 150, 0, 100 + 254))
web_threads_colon = len(threads) - 1


# ---- the drops themselves: web_drops.py's sheets, premultiplied, at two sizes -------------------------------------

def sheet(name):
    a = np.array(Image.open(DROPS_DIR / f'{name}.png').convert('RGBA'), float) / 255.0
    return a


def shrink(a, k):
    return np.dstack([np.array(Image.fromarray(a[..., i].astype(np.float32)).resize(
        (a.shape[1] // k, a.shape[0] // k), Image.LANCZOS)) for i in range(a.shape[2])]).clip(0, 1)


def atlas():
    body, day = sheet('body'), sheet('body_day')
    glint = np.zeros_like(body)
    for i in range(3):
        g = sheet(f'glint{i}')
        v = g[..., :3].max(-1) * g[..., 3]
        # the path tracer's grain: keep what is there in the pixel's neighbourhood too, and nothing faint
        im = Image.fromarray(np.round(v * 255).astype(np.uint8))
        med = np.array(im.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(0.8)), float) / 255.0
        glint[..., i] = np.clip((np.minimum(v, med * 1.6 + 0.02) - 0.07) / 0.93, 0, 1)
    glint[..., 3] = 1.0
    out = np.zeros((384, 1080, 4), np.uint8)
    pre = [np.dstack([x[..., :3] * x[..., 3:], x[..., 3]]) for x in (body, day)] + [glint]
    near = [shrink(x, 2) for x in pre]
    far = [shrink(x, 4) for x in pre]
    for tex, x, y in ((near[0], 0, 0), (near[1], 512, 0), (near[2], 0, 192), (far[0], 512, 192),
                      (far[1], 768, 192), (far[2], 512, 288)):
        out[y:y + tex.shape[0], x:x + tex.shape[1]] = np.round(tex * 63).astype(np.uint16) * 255 // 63
    return out


def grass(name, gain, soft=0.0):
    im = Image.open(GRASS / f'{name}.png').convert('RGBA')
    if soft:
        im = im.filter(ImageFilter.GaussianBlur(soft))
    a = np.array(im, float)
    alpha = a[..., 3:] / 255.0
    rgb = np.clip(a[..., :3] * gain, 0, 255) * alpha
    out = np.zeros(a.shape, np.uint8)
    out[..., :3] = np.round(rgb / 3) * 3
    out[..., 3] = np.round(a[..., 3] / 5) * 5
    out[out[..., 3] == 0] = 0
    # the grass sinks into the dark, no cut edge
    fade = np.clip((lay.FOOT - np.arange(out.shape[0])) / 170.0, 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    out = np.round(out * fade[:, None, None]).astype(np.uint8)
    return out


def kept(path, tall=1440):
    """The two grass layers of an art file already packed, so the grass need not be rendered again."""
    data = path.read_bytes()
    count = int.from_bytes(data[:4], 'little')
    at = 4 + 16 * count
    rows = {}
    for k in range(count):
        _, top, high, size = (int.from_bytes(data[4 + 16 * k + 4 * i:8 + 16 * k + 4 * i], 'little') for i in range(4))
        part = np.frombuffer(zlib.decompress(data[at:at + size]), np.uint8).reshape(high, 1080, 4).copy()
        for x in range(1, 1080):
            part[:, x] += part[:, x - 1]
        at += size
        for y in range(high):
            rows[top + y] = part[y]
    # its last two layers
    total = max(rows) + 1
    tex = np.stack([rows[y] for y in range(total)])
    return tex[total - 2 * tall:total - tall], tex[total - tall:]


if GRASS.suffix == '.bin':
    front, back = kept(GRASS)
else:
    front = grass('front', 2.1)
    back = grass('back', 0.9, 2.0)
tex_drops, tex_threads = records(drops), records(threads)
drop_atlas = atlas()
parts, top, at = [], 0, {}
for name, tex in (('DROPS', tex_drops), ('THREADS', tex_threads), ('ATLAS', drop_atlas), ('FRONT', front), ('BACK', back)):
    at[name] = top
    parts.append((baked.BOTH, top, tex))
    top += tex.shape[0]

size = baked.pack(parts, HERE.parent / 'host/web_art.bin')
(HERE.parent / 'shaders/web_data.glsl').write_text(
    '// Made by tools/web_pack.py. Do not edit.\n'
    + ''.join(f'const int {k}_AT = {v};\n' for k, v in at.items())
    + f'const float TEX_TALL = {top}.0;\nconst float LAYER_TALL = {front.shape[0]}.0;\n'
    + f'const vec2 HUB = vec2({lay.HUB[0]}, {lay.HUB[1]});\n'
    + f'const vec4 CELLS = vec4({", ".join(str(c) for c in lay.CELL_X)});\n'
    + f'const float CELL_W = {lay.CELL_W};\n')
(HERE.parent / 'web_data.blood').write_text(
    '/// Made by tools/web_pack.py. Do not edit.\n'
    'namespace scene\n\n'
    f'priv const WEB_THREADS: u32 = {len(threads)}\n'
    f'priv const WEB_DROPS: u32 = {len(drops)}\n'
    f'priv const WEB_TALL: u32 = {top}\n')
print(f'{len(threads)} threads ({web_threads} web), {len(drops)} drops ({web_drops} web), 1080x{top}, {size} bytes')
