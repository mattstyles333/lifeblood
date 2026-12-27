"""Packs Dew web into host/web_art.bin: the threads and drops as numbers, the little picture the drops look through,
and the two grass layers web_grass.py rendered. Also writes shaders/web_data.glsl and web_data.blood.
python3 -P tools/web_pack.py GRASS        (GRASS holds front.png and back.png)"""
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import baked  # noqa: E402
import web_layout as lay  # noqa: E402

GRASS = Path(sys.argv[1])
ENV = 256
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
            s += rng.uniform(30, 55)
# rain's own, heavier
for x, y, r, angle, rank, blur in rng.sample([d for d in drops_web if not d[5]], 230):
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
                threads.append((a[0] + dx, a[1], b[0] + dx, b[1], 1.0, 200, k * 15.0, 100 + tag))
        # silk that hangs the figure in the web: from its outermost points out and away
        every = np.vstack(runs)
        for pick, out in ((every[:, 1].argmin(), (-30, -92)), (every[:, 1].argmin(), (64, -70)),
                          (every[:, 1].argmax(), (-58, 78)), (every[:, 1].argmax(), (40, 96)),
                          (every[:, 0].argmin(), (-52, 14)), (every[:, 0].argmax(), (54, -20))):
            a = every[pick]
            b = (a[0] + out[0] + jitter.uniform(-14, 14), a[1] + out[1] + jitter.uniform(-14, 14))
            threads.append((a[0] + dx, a[1], b[0] + dx, b[1], 0.8, 110, 0, 100 + tag))
        big, small = lay.figure_drops(digit)
        for group, kind in ((small, 2), (big, 1)):
            for x, y, r, angle in group:
                drops.append((x + dx, y, r, angle, kind, tag, 0, 0))
# the colon
for k, y in enumerate(lay.COLON[1]):
    drops.append((lay.COLON[0] + (k * 2 - 1) * 2, y, 25.0 - k, 1.4, 1, 254, 0, 0))
    for j, (ox, oy, r) in enumerate(((-4, -34, 6.0), (3, 33, 5.0), (1, 46, 3.5))):
        drops.append((lay.COLON[0] + ox, y + oy, r, 1.57, 2, 254, 0, 0))
threads.append((lay.COLON[0] - 3, 440, lay.COLON[0] + 4, 790, 0.9, 150, 0, 16))
web_threads_colon = len(threads) - 1


# ---- what the drops see: the whole sphere round them, straight ahead (behind the web) in the middle ----------------

def environment():
    n = ENV
    v, u = np.mgrid[0:n, 0:n]
    x = (u + 0.5) / n * 2 - 1
    y = 1 - (v + 0.5) / n * 2
    r = np.sqrt(x * x + y * y)
    theta = np.clip(r, 0, 1) * math.pi
    dx = np.where(r > 0, x / np.maximum(r, 1e-6), 0) * np.sin(theta)
    dy = np.where(r > 0, y / np.maximum(r, 1e-6), 0) * np.sin(theta)
    dz = np.cos(theta)

    def noise(scale, seed):
        g = np.random.default_rng(seed).random((scale, scale)).astype(np.float32)
        return np.array(Image.fromarray(g).resize((n, n), Image.BICUBIC))

    cloud = noise(17, 1) * 0.6 + noise(41, 2) * 0.4

    def band(lo, hi, v):
        t = np.clip((v - lo) / (hi - lo), 0, 1)
        return t * t * (3 - 2 * t)

    env = np.ones((n, n, 3)) * (np.array([0.012, 0.007, 0.003]) + np.array([0.09, 0.048, 0.016]) * band(0.50, 0.85, noise(34, 8))[..., None])
    # the open sky, pale and broken by leaves: it stands in the foot of every drop
    cap = band(0.22, 0.72, dy + (cloud - 0.5) * 0.7) * band(-0.45, 0.35, dz)
    env += cap[..., None] * np.array([0.80, 0.88, 1.0]) * (0.25 + 2.2 * band(0.35, 0.75, cloud))[..., None]
    # everything else is small: specks of lit straw, far dew, twigs
    im = Image.new('RGB', (n * 2, n * 2), 0)
    d = ImageDraw.Draw(im)
    g = random.Random(9)
    tones = [(255, 150, 45), (255, 196, 110), (230, 225, 215), (170, 95, 30)]
    for k in range(420):
        x0, y0 = g.gauss(256, 70), g.gauss(262, 62)
        a, ln = g.uniform(0, math.pi), g.uniform(3, 26)
        tone = g.choice(tones)
        dim = g.random()
        d.line([(x0, y0), (x0 + math.cos(a) * ln, y0 + math.sin(a) * ln)], fill=tuple(int(c * dim) for c in tone),
               width=g.choice([2, 2, 3, 4]))
    for k in range(60):
        x0, y0, rad = g.gauss(256, 90), g.gauss(270, 80), g.uniform(2, 6)
        d.ellipse([x0 - rad, y0 - rad, x0 + rad, y0 + rad], fill=g.choice(tones[1:3]))
    for k in range(34):
        x0, y0 = g.uniform(100, 412), g.uniform(240, 440)
        d.line([(x0, y0), (x0 + g.uniform(-40, 40), y0 - g.uniform(30, 100))], fill=(0, 0, 0), width=g.choice([5, 9, 14]))
    env += (np.array(im.resize((n, n), Image.LANCZOS), float) / 255.0) ** 1.4 * 1.8
    # the low sun, behind and up to the right
    sun = np.array([0.66, 0.50, 0.56])
    sun /= np.linalg.norm(sun)
    ang = np.arccos(np.clip(dx * sun[0] + dy * sun[1] + dz * sun[2], -1, 1))
    env += np.exp(-(ang / 0.09) ** 2)[..., None] * np.array([14.0, 8.5, 3.0])
    env += np.exp(-(ang / 0.30) ** 2)[..., None] * np.array([0.20, 0.09, 0.02])
    out = np.zeros((n, 1080, 4), np.uint8)
    out[:, :n, :3] = np.clip(np.sqrt(np.clip(env / 8.0, 0, 1)) * 255 + 0.5, 0, 255)
    out[..., 3] = 255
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


front = grass('front', 2.1)
back = grass('back', 0.9, 2.0)
tex_drops, tex_threads = records(drops), records(threads)
env = environment()
parts, top, at = [], 0, {}
for name, tex in (('DROPS', tex_drops), ('THREADS', tex_threads), ('ENV', env), ('FRONT', front), ('BACK', back)):
    at[name] = top
    parts.append((baked.BOTH, top, tex))
    top += tex.shape[0]

size = baked.pack(parts, HERE.parent / 'host/web_art.bin')
(HERE.parent / 'shaders/web_data.glsl').write_text(
    '// Made by tools/web_pack.py. Do not edit.\n'
    + ''.join(f'const int {k}_AT = {v};\n' for k, v in at.items())
    + f'const float TEX_TALL = {top}.0;\nconst float LAYER_TALL = {front.shape[0]}.0;\n'
    + f'const float ENV_SIDE = {ENV}.0;\nconst vec2 HUB = vec2({lay.HUB[0]}, {lay.HUB[1]});\n'
    + f'const vec4 CELLS = vec4({", ".join(str(c) for c in lay.CELL_X)});\n'
    + f'const float CELL_W = {lay.CELL_W};\n')
(HERE.parent / 'web_data.blood').write_text(
    '/// Made by tools/web_pack.py. Do not edit.\n'
    'namespace scene\n\n'
    f'priv const WEB_THREADS: u32 = {len(threads)}\n'
    f'priv const WEB_DROPS: u32 = {len(drops)}\n'
    f'priv const WEB_TALL: u32 = {top}\n')
print(f'{len(threads)} threads ({web_threads} web), {len(drops)} drops ({web_drops} web), 1080x{top}, {size} bytes')
