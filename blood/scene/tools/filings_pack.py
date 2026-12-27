"""Packs Filings' bakes into the one picture host/baked.c reads, and writes shaders/filings_art.glsl.

    python3 -P tools/filings_pack.py BAKE

2240 x 2120, one set for dark and light (the shader makes the daylight). A figure's cell is 280 x 540; eleven of them,
eight a row (ten figures and the colon). R, G: the grains' light under the two lamps (square roots), B: the order they
arrive in, foot first, A: coverage, with the contact shadow. From row 1080 at x 0 the paper, 1080 x 1040: R, G light,
B how far along its line a grain is, A which line (1..8 the agents', 9 others, 10 strays, 255 the tufts). At x 1080 its
grains' coverage in R. Under that, at x 1080 row 2120-10, each figure's 256 places for slivers to leave and land."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baked import BOTH, pack  # noqa: E402
import filings_layout as L  # noqa: E402

bake = Path(sys.argv[1])
CW, CH, GH = L.CELL_W, L.CELL_H, L.GROUND_H
W, ROWS = CW * 8, CH * 2
TEX_H = ROWS + GH
LUMA = np.array((0.2126, 0.7152, 0.0722), np.float32)


def load(name):
    path = bake / f'{name}.npy'
    if not path.exists():
        print('missing', name)
        return None
    return np.nan_to_num(np.load(path).astype(np.float32)).clip(0, None)


def byte(x, step=1):
    b = (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint16)
    return np.minimum((b + step // 2) // step * step, 255).astype(np.uint8)


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


tex = np.zeros((TEX_H, W, 4), np.uint8)
figures = {}
for i in range(11):
    a, b, t = load(f'd{i}_a'), load(f'd{i}_b'), load(f'd{i}_t')
    if a is not None:
        figures[i] = (a, b, t)
most = max(float(np.percentile(a[..., :3][a[..., 3] > 0.5] @ LUMA, 99.5)) for a, _, _ in figures.values())
rng = np.random.default_rng(3)
points = np.zeros((10, W - 1080, 4), np.uint8)
for i, (a, b, t) in figures.items():
    y, x = (i // 8) * CH, (i % 8) * CW
    cell = tex[y:y + CH, x:x + CW]
    alpha = a[..., 3]
    # the shadow catcher's faint skirt would pack as noise
    alpha = np.where(alpha < 0.02, 0, alpha)
    for k, src in enumerate((a, b)):
        cell[..., k] = byte(np.sqrt(np.clip(src[..., :3] @ LUMA / most, 0, 1)) * (alpha > 0), 4)
    order = np.where(t[..., 3] > 0.25, t[..., 0] / np.maximum(t[..., 3], 1e-3), 0)
    cell[..., 2] = byte(order, 6)
    cell[..., 3] = byte(alpha, 5)
    # the sides of a cell fade, so that no bristle ends in a straight line
    edge = np.minimum(np.arange(CW), np.arange(CW)[::-1]) / 10.0
    cell[..., 3] = (cell[..., 3] * np.clip(edge, 0, 1)[None, :]).astype(np.uint8)
    if i < 10:
        ys, xs = np.nonzero(t[..., 3] > 0.6)
        pick = rng.choice(len(ys), 256)
        points[i, :256, 0] = byte(xs[pick] / CW)
        points[i, :256, 1] = byte(ys[pick] / CH)
        points[i, :256, 3] = 255

a, b, t = load('ground_a'), load('ground_b'), load('ground_t')
v = np.arange(GH, dtype=np.float32)[:, None] + L.GROUND_TOP
u = np.arange(1080, dtype=np.float32)[None, :] + 0.5
x, r = L.DISC[0] * 100 / 0.975 + 540.0, L.DISC[2] * 103
magnet = (((u - x) / (r + 4)) ** 2 + ((v - 899) / 40.0) ** 2 < 1.0).astype(np.float32)
cover = t[..., 3]
# The sheet goes to black behind the figures, towards the words and away from the lamp: true black, not a dim grey.
# no straight edge: the far end of the sheet comes and goes unevenly
wave = 26.0 * np.sin(u / 97.0) + 17.0 * np.sin(u / 41.0 + 2.0)
grains_there = ramp(815, 945, v + wave) * ramp(1560, 1330, v)
sheet_there = ramp(850, 990, v + wave) * ramp(1450, 1150, v) * (1.0 - 0.55 * ramp(350, 1080, u))
there = np.where((cover > 0.2) | (magnet > 0), grains_there, sheet_there)
# the figures' contact with the paper: a soft dark under each foot, thrown away from the lamp
for px in (*L.PLACES, L.COLON):
    wide, deep = (30.0, 9.0) if px == L.COLON else (58.0, 13.0)
    near = np.exp(-(((u - px - 14) / wide) ** 2 + ((v - 911) / deep) ** 2) ** 1.0)
    far = np.exp(-(((u - px - 60) / (wide * 2.0)) ** 2 + ((v - 920) / (deep * 2.4)) ** 2))
    there = there * np.where(cover > 0.35, 1.0 - 0.3 * near, (1.0 - 0.85 * near) * (1.0 - 0.45 * far))
ground_most = most
ground = tex[ROWS:ROWS + GH, :1080]


def soften(x):
    """The further down the sheet from the feet, the softer: the eye is on the figures."""
    def blur(y, n):
        for _ in range(n):
            y = (2 * y + np.roll(y, 1, 0) + np.roll(y, -1, 0)) / 4
            y = (2 * y + np.roll(y, 1, 1) + np.roll(y, -1, 1)) / 4
        return y
    one, two = blur(x, 2), blur(x, 6)
    near, far = ramp(1010, 1150, v), ramp(1150, 1330, v)
    return (x * (1 - near) + one * near) * (1 - far) + two * far


for k, src in enumerate((a, b)):
    lum = soften(np.maximum(src[..., :3] @ LUMA - 0.0016, 0)) * there
    ground[..., k] = byte(np.sqrt(np.clip(lum / ground_most, 0, 1)), 2)
# the data pass is taken a sample in two for the numbers (no blending of one line's number into another's)
kept = t[..., 3] > 0.5
ground[..., 2] = byte(np.where(kept, t[..., 0] / np.maximum(t[..., 3], 1e-3), 0), 8)
ground[..., 3] = np.where(kept, np.round(t[..., 1] / np.maximum(t[..., 3], 1e-3) * 255), 0).astype(np.uint8)
tex[ROWS:ROWS + GH, 1080:2160, 0] = byte(np.clip(soften(cover), 0, 1) * grains_there, 8)
# A soft glow round each agent's line, for its pulse: the line's number and length are carried out into the bare paper
# round it, as far as the glow goes.
glow = np.zeros((GH, 1080), np.float32)
ids, along = ground[..., 3].copy(), ground[..., 2].copy()
taken = (ids >= 1) & (ids <= 8)
for _ in range(7):
    for axis, by in ((0, 1), (0, -1), (1, 1), (1, -1)):
        near, far = np.roll(ids, by, axis), np.roll(along, by, axis)
        new = ~taken & (ids != 255) & (near >= 1) & (near <= 8)
        ids[new], along[new] = near[new], far[new]
        taken |= new
mask = (((ground[..., 3] >= 1) & (ground[..., 3] <= 8)) * 1.0).astype(np.float32)
for _ in range(14):
    mask = (2 * mask + np.roll(mask, 1, 0) + np.roll(mask, -1, 0)) / 4
    mask = (2 * mask + np.roll(mask, 1, 1) + np.roll(mask, -1, 1)) / 4
ground[..., 3], ground[..., 2] = ids, along
tex[ROWS:ROWS + GH, 1080:2160, 1] = byte(np.clip(mask * 3.5, 0, 1) * grains_there, 8)
tex[TEX_H - 10:TEX_H, 1080:] = points

(HERE.parent / 'shaders' / 'filings_art.glsl').write_text(f"""// Made by tools/filings_pack.py. Do not edit.
const vec2 ART_SIZE = vec2({W}.0, {TEX_H}.0);
const vec2 CELL_ART = vec2({CW}.0, {CH}.0);
const float CELL_TOP = {L.CELL_TOP}.0, GROUND_ROW = {ROWS}.0, GROUND_TOP = {L.GROUND_TOP}.0, GROUND_HIGH = {GH}.0;
const float LIGHT_MOST = {most:.5f};
const float PLACES[5] = float[]({', '.join(f'{p:.1f}' for p in (*L.PLACES, L.COLON))});
""")
print('light most', most)
print('packed', pack([(BOTH, 0, tex)], HERE.parent / 'host' / 'filings_art.bin'), 'bytes')
