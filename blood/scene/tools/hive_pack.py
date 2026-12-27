#!/usr/bin/env python3
"""Lays Honeycomb's renders out in one atlas, writes host/hive_art.bin and shaders/hive_art.glsl. From blood/scene:

    python3 -P tools/hive_pack.py RENDERS [step]

RENDERS holds bg.png, patches-0..9.png, empties-0..9.png, battery-0..11.png, ask.png, drop.png (tools/hive_scene.py)
and bee-<heading>-<step>.png (tools/hive_bee.py)."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.append(str(Path(__file__).resolve().parent))
import baked  # noqa: E402
import hive_layout as L  # noqa: E402

SRC = Path(sys.argv[1])
STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 4
ROOT = Path(__file__).resolve().parent.parent
ATLAS_W, ATLAS_H = 4096, 2440   # no more rows: the art is kept decoded only up to 40 MiB (host/baked.c)
PATCH_W, PATCH_H = 223, L.PATCH_H
HALF_W, HALF_H = 112, 260
DIGITS = (range(3), range(10), range(6), range(10))   # which figures each slot can show
LEFT = [int(x - PATCH_W / 2 + 0.5) for x in L.SLOTS]
FILLED_Y = 1400
# The half-size patches lie in the room the rest leaves: 26 a row right of the comb, the last six after the full ones.
HALF_AT, HALF_ROW, HALF_REST_AT, HALF_MOST = (1088, 760), 26, (2460, 1920), 52
BEE, BEE_X = 192, 1080
ASK_AT, BATTERY_AT, DROP_AT = (1080, 600), (1200, 600), (2640, 580)


def load(name):
    return np.asarray(Image.open(SRC / (name + '.png')).convert('RGBA'), np.float64) / 255.0


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def feather(part):
    """A patch's sides fade over what is under it, so no seam shows."""
    h, w = part.shape[:2]
    x, y = np.arange(w) + 0.5, np.arange(h) + 0.5
    a = smooth(0, 7, np.minimum(x, w - x))[None, :] * smooth(0, 16, np.minimum(y, h - y))[:, None]
    part = part.copy()
    part[..., 3] *= a
    return part


def half(part):
    im = Image.fromarray((part * 255 + 0.5).astype(np.uint8))
    return np.asarray(im.resize((HALF_W, HALF_H), Image.BOX), np.float64) / 255.0


def aux(slot, digit, filled, empty):
    """Where on its dome each honey pixel lies, -1..1 both ways in the cell, and how much it is honey."""
    honey, _ = L.slot_seeds(L.SLOTS[slot], digit)
    S = np.array(honey)
    x, y = np.meshgrid(LEFT[slot] + np.arange(PATCH_W) + 0.5, L.PATCH_TOP + np.arange(PATCH_H) + 0.5)
    d = (x[..., None] - S[:, 0]) ** 2 + (y[..., None] - S[:, 1]) ** 2
    near = d.argmin(2)
    nx, ny = (x - S[near, 0]) / 32.0, (y - S[near, 1]) / 32.0
    lit = (filled[..., :3] - empty[..., :3]) @ np.array([0.3, 0.6, 0.1])
    mask = smooth(0.06, 0.30, lit) * (d.min(2) < 40.0 ** 2)
    out = np.stack([np.clip(nx * 0.5 + 0.5, 0, 1), np.clip(ny * 0.5 + 0.5, 0, 1), 0 * nx, mask], 2)
    out[mask <= 0] = 0
    return out


atlas = np.zeros((ATLAS_H, ATLAS_W, 4), np.uint8)


def put(x, y, part, premultiply=True):
    part = np.clip(part * 255 + 0.5, 0, 255).astype(np.uint8)
    # Nothing is stored where nothing shows, and the near black is black: both pack to nothing.
    part[part[..., 3] == 0] = 0
    part[..., :3][part[..., :3].max(2) < 5] = 0
    # Colour is stored premultiplied, so a sample between texels never fringes. The half-size patches stay as they are.
    if premultiply:
        part[..., :3] = (part[..., :3].astype(np.uint16) * part[..., 3:4] + 127) // 255
    h, w = part.shape[:2]
    atlas[y:y + h, x:x + w] = part


bg = load('bg')[:L.H, :L.W]
put(0, 0, bg)

filled = {d: load('patches-%d' % d)[:PATCH_H] for d in range(10)}
empties = {d: load('empties-%d' % d) for d in range(10)}
at = 0
for slot, digits in enumerate(DIGITS):
    for d in digits:
        cut = slice(LEFT[slot], LEFT[slot] + PATCH_W)
        f, e = filled[d][:PATCH_H, cut], empties[d][:PATCH_H, cut]
        put((at % 18) * PATCH_W, FILLED_Y + (at // 18) * PATCH_H, feather(f))
        for k, part in ((at, half(feather(e))), (at + 29, half(aux(slot, d, f, e)))):
            if k < HALF_MOST:
                put(HALF_AT[0] + (k % HALF_ROW) * HALF_W, HALF_AT[1] + (k // HALF_ROW) * HALF_H, part, False)
            else:
                put(HALF_REST_AT[0] + (k - HALF_MOST) * HALF_W, HALF_REST_AT[1], part, False)
        at += 1
assert at == 29

for h in range(8):
    for s in range(4):
        k = h * 4 + s
        put(BEE_X + (k % 15) * BEE, (k // 15) * BEE, load('bee-%d-%d' % (h, s)))

# A cell's own light: the crop where it differs from the dark comb.
under = load('bg')


def overlay(name, seed):
    part = load(name)
    part = np.pad(part, ((0, 1), (0, 1), (0, 0)), mode='edge')[:120, :120]  # a border rounds to 119..121
    x, y = int(seed[0]) - 60, int(seed[1]) - 60
    base = under[y:y + 120, x:x + 120]
    differ = np.abs(part[..., :3] - base[..., :3]).max(2)
    r = np.hypot(*np.meshgrid(np.arange(120) - 59.5, np.arange(120) - 59.5))
    # One clean-edged cell: the light's spill on the walls, a broken fringe, is left out.
    core = Image.fromarray(((differ > 0.13) & (r < 44)).astype(np.uint8) * 255)
    core = core.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    core = core.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    core = core.filter(ImageFilter.GaussianBlur(1.1))
    part[..., 3] *= np.asarray(core, np.float64) / 255.0 * (1 - smooth(48, 60, r))
    return part, (x, y)


# The cells' seeds, as tools/hive_scene.py's Comb chooses them.
empty_seeds, colon = L.fixed_seeds()
seeds = list(colon)
for cx in L.SLOTS:
    seeds += L.slot_seeds(cx, None)[1]
seeds = np.array(seeds + empty_seeds)


def nearest(p):
    return seeds[((seeds - p) ** 2).sum(1).argmin()]


battery, taken = [], []
for k, p in enumerate(L.BATTERY):
    i = next(int(i) for i in np.argsort(((seeds - p) ** 2).sum(1)) if int(i) not in taken)
    taken.append(i)
    part, corner = overlay('battery-%d' % k, seeds[i])
    put(BATTERY_AT[0] + k * 120, BATTERY_AT[1], part)
    battery.append(corner)
part, ask = overlay('ask', nearest(L.ASK))
put(ASK_AT[0], ASK_AT[1], part)
drop = load('drop')
put(DROP_AT[0], DROP_AT[1], drop[:160, :60])

size = baked.pack([(baked.BOTH, 0, atlas)], ROOT / 'host' / 'hive_art.bin', step=STEP)
print('hive_art.bin %.2f MB' % (size / 1e6))


def vec2s(name, points):
    return 'const vec2 %s[%d] = vec2[](%s);' % (name, len(points), ', '.join('vec2(%.1f, %.1f)' % tuple(p) for p in points))


(ROOT / 'shaders' / 'hive_art.glsl').write_text('\n'.join([
    '// Made by tools/hive_pack.py. Do not edit.',
    'const vec2 ART_SIZE = vec2(%d.0, %d.0);' % (ATLAS_W, ATLAS_H),
    'const vec2 BG_SIZE = vec2(%d.0, %d.0);' % (L.W, L.H),
    'const vec2 PATCH = vec2(%d.0, %d.0), HALF_PATCH = vec2(%d.0, %d.0);' % (PATCH_W, PATCH_H, HALF_W, HALF_H),
    'const float PATCH_TOP = %d.0, FILLED_Y = %d.0;' % (L.PATCH_TOP, FILLED_Y),
    'const vec2 HALF_AT = vec2(%d.0, %d.0), HALF_REST_AT = vec2(%d.0, %d.0);' % (*HALF_AT, *HALF_REST_AT),
    'const int HALF_ROW = %d, HALF_MOST = %d;' % (HALF_ROW, HALF_MOST),
    'const float LEFT[4] = float[](%s);' % ', '.join('%d.0' % x for x in LEFT),
    'const int FIRST[4] = int[](0, 3, 13, 19);',
    'const int FIGURES[4] = int[](3, 10, 6, 10);',
    'const vec2 BEE_AT = vec2(%d.0, 0.0);' % BEE_X,
    'const float BEE = %d.0;' % BEE,
    'const vec2 ASK_AT = vec2(%d.0, %d.0), ASK_ON = vec2(%d.0, %d.0);' % (*ASK_AT, *ask),
    'const vec2 BATTERY_AT = vec2(%d.0, %d.0);' % BATTERY_AT,
    vec2s('BATTERY_ON', battery),
    'const vec2 DROP_AT = vec2(%d.0, %d.0), DROP_ON = vec2(%.1f, %.1f);' % (*DROP_AT, int(L.DRIP[0]) - 30,
                                                                           int(L.DRIP[1]) - 10),
    'const vec2 FEET = vec2(%.1f, %.1f);' % L.FEET,
]) + '\n')
