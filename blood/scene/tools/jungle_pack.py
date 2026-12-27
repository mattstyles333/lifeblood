"""Packs jungle_scene.py's layers into the one texture Jungle draws from, and checks the time rule.

    python3 -P tools/jungle_pack.py LAYERS

Writes host/jungle_art.bin (tools/baked.py's form) and shaders/jungle_atlas.glsl (where each layer lies). The texture is
2048 square: the far forest at half size with the light shaft in its alpha, the middle leaves at half size, and each
near leaf at full size, cropped, colour premultiplied. All in display values, as the still (jungle_still.py) mixes them."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baked

D = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parent.parent
W, H, TALL, SIDE = 1080, 2340, 1700, 2048
FRONT = ('creeper', 'hang', 'top_l', 'top_r', 'branch', 'low_l', 'fern', 'left')
# pivot (art px), how far its far end swings (px), how it shifts with the lean (px)
MOVE = {'creeper': ((560, -200), 5.0, -5), 'hang': ((600, 720), 5.0, -6), 'top_l': ((-120, -40), 4.0, -5),
        'top_r': ((1150, -40), 6.0, -8), 'branch': ((1200, 1250), 1.5, -4), 'low_l': ((-100, 1000), 5.0, -8),
        'fern': ((-100, 1220), 3.0, -3), 'left': ((-140, 1150), 6.0, -11)}


def load(n):
    return np.asarray(Image.open(D / f'{n}.png').convert('RGBA').resize((W, H), Image.LANCZOS), np.float32)[:TALL] / 255


yy, xx = np.mgrid[0:TALL, 0:W].astype(np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def value(x, y, s, seed=0):
    r = np.random.default_rng(seed).random((64, 64)).astype(np.float32)
    X, Y = x / s, y / s
    i, j = np.floor(X).astype(int), np.floor(Y).astype(int)
    fx, fy = X - i, Y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def g(a, b):
        return r[b % 64, a % 64]
    return (g(i, j) * (1 - fx) + g(i + 1, j) * fx) * (1 - fy) + (g(i, j + 1) * (1 - fx) + g(i + 1, j + 1) * fx) * fy


def small(a, mode):
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), mode).resize((W // 2, TALL // 2), Image.BOX)


tex = np.zeros((SIDE, SIDE, 4), np.uint8)

# the far forest, only the gap overhead bright, and the shaft's light beside it
gap = np.exp(-(((xx - 560) / 230) ** 2 + ((yy - 40) / 330) ** 2))
far = load('far')[..., :3] * ((0.33 + 0.95 * gap) * smooth(1600, 1000, yy))[..., None]
shaft = np.clip(load('shaft')[..., :3] @ np.array([0.3, 0.6, 0.1], np.float32) * 1.4, 0, 1)
shaft *= smooth(1500, 950, yy) * (0.72 + 0.55 * value(np.arctan2(xx - 800, yy + 600) * 900, yy * 0.03, 23, 2))
farA = np.concatenate([np.asarray(small(far, 'RGB')), np.asarray(small(shaft, 'L'))[..., None]], -1)
tex[0:TALL // 2, 0:W // 2] = farA

# the leaves behind the time, as one
rgb, a = np.zeros((TALL, W, 3), np.float32), np.zeros((TALL, W), np.float32)
for n in ('deep', 'mid_l', 'mid_r', 'mid_c'):
    l = load(n)
    la = l[..., 3]
    rgb = l[..., :3] * (smooth(1560, 1290, yy) * la)[..., None] + rgb * (1 - la)[..., None]
    a = la + a * (1 - la)
tex[0:TALL // 2, W // 2:W] = np.concatenate([np.asarray(small(rgb, 'RGB')), np.asarray(small(a, 'L'))[..., None]], -1)

# the near leaves: cropped, packed in rows under and beside
pieces = []
alpha = {}
for n in FRONT:
    l = load(n)
    l[..., 3] *= l[..., 3] > 0.01
    l[..., :3] *= (smooth(1560, 1290, yy) * l[..., 3])[..., None]
    alpha[n] = l[..., 3] * smooth(1560, 1290, yy)
    ys, xs = np.nonzero(alpha[n] > 0.01)
    x0, y0, x1, y1 = max(xs.min() - 2, 0), max(ys.min() - 2, 0), min(xs.max() + 3, W), min(ys.max() + 3, TALL)
    pieces.append((n, int(x0), int(y0), (l[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)))

# free room: right of the two half pictures, and everything under them
used = np.zeros((SIDE // 4, SIDE // 4), bool)
used[0:(TALL // 2 + 4) // 4, 0:(W + 4) // 4] = True
where = {}
for n, x0, y0, im in sorted(pieces, key=lambda p: -p[3].shape[0]):
    h, w = im.shape[:2]
    cw, ch = (w + 7) // 4, (h + 7) // 4
    sat = np.pad(used.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    free = (sat[ch:, cw:] - sat[:-ch, cw:] - sat[ch:, :-cw] + sat[:-ch, :-cw]) == 0
    at = np.argwhere(free)
    assert len(at), f'no room for {n} {w}x{h}'
    cy, cx = at[0]
    used[cy:cy + ch, cx:cx + cw] = True
    tex[cy * 4:cy * 4 + h, cx * 4:cx * 4 + w] = im
    where[n] = (cx * 4, cy * 4, x0, y0, w, h)

size = baked.pack([(baked.BOTH, 0, tex)], ROOT / 'host/jungle_art.bin', step=4)
print(f'art {size / 1e6:.2f} MB')

# the digits: where tools/digits.py set the font in its cell, so that the figures are the still's size
FONT = str(ROOT.parents[1] / 'next/src/main/assets/fonts/cast.ttf')
probe = ImageFont.truetype(FONT, 1000)
probe.set_variation_by_axes([700])
boxes = [probe.getbbox(str(d), anchor='ls') for d in range(10)]
top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
wide = max(b[2] - b[0] for b in boxes)
em = int(1000 * min((512 - 96) / wide, (640 - 96) / (bottom - top)))
per = 350 / (em / 4)  # art px per cell texel
base = ((640 - (bottom - top) * em / 1000) / 2 - top * em / 1000) / 4

lines = ['// Made by tools/jungle_pack.py. Do not edit.', f'const float PER_TEXEL = {per:.4f}, BASELINE = {base:.3f};',
         f'const int LAYERS = {len(FRONT)};']
rows = []
for n in FRONT:
    tx, ty, x0, y0, w, h = where[n]
    rows.append(f'vec4({x0}.0, {y0}.0, {w}.0, {h}.0)')
lines.append(f'const vec4 RECT[{len(FRONT)}] = vec4[](' + ', '.join(rows) + ');')
lines.append(f'const vec2 FROM[{len(FRONT)}] = vec2[](' + ', '.join(f'vec2({where[n][0]}.0, {where[n][1]}.0)' for n in FRONT) + ');')
lines.append(f'const vec2 PIVOT[{len(FRONT)}] = vec2[](' + ', '.join(f'vec2({MOVE[n][0][0]}.0, {MOVE[n][0][1]}.0)' for n in FRONT) + ');')
lines.append(f'const float LEAN[{len(FRONT)}] = float[](' + ', '.join(f'{MOVE[n][2]}.0' for n in FRONT) + ');')
# how far each may turn: its far corner travels `swing` px
turn = []
for n in FRONT:
    tx, ty, x0, y0, w, h = where[n]
    (px, py), swing, _ = MOVE[n]
    reach = max(np.hypot(x - px, y - py) for x in (x0, x0 + w) for y in (y0, y0 + h))
    turn.append(swing / reach)
lines.append(f'const float SWING[{len(FRONT)}] = float[](' + ', '.join(f'{t:.5f}' for t in turn) + ');')
(ROOT / 'shaders/jungle_atlas.glsl').write_text('\n'.join(lines) + '\n')

# the time rule, sway included: every figure at every place under every leaf, each leaf grown by all it can move
font = ImageFont.truetype(FONT, 350 * 2)
font.set_variation_by_axes([700])
cover = np.zeros((TALL, W), np.float32)
for n in FRONT:
    _, swing, lean = MOVE[n]
    reach = int(np.ceil(swing + abs(lean)))  # spring and breeze together stay inside the swing
    grown = Image.fromarray((alpha[n] * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * reach + 1))
    cover = 1 - (1 - cover) * (1 - np.asarray(grown, np.float32) / 255)
for place, x in enumerate((140, 370, 715, 945)):
    worst = (0.0, 0)
    for d in range(10):
        m = Image.new('L', (W * 2, TALL * 2))
        ImageDraw.Draw(m).text((x * 2, 710 * 2), str(d), 255, font, anchor='ms')
        g = np.asarray(m.resize((W, TALL), Image.BOX), np.float32) / 255
        worst = max(worst, (float((g * cover).sum() / g.sum()), d))
    print(f'place {place + 1}: figure {worst[1]} covered {worst[0]:.1%} with all the movement')
