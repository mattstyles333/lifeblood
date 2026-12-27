"""Packs City's bakes into the one picture host/baked.c reads, and writes shaders/city_art.glsl with the numbers the
shader needs.

    python3 -P tools/city_pack.py BAKE

2500 x 2880, the same by night and by day. Lamps are square roots of their light, to keep the dim end.
  rows    0..1520: the figures, ten across and a row a place, 250 x 380 each; alpha: when each block switches.
  rows 1520..2720: the land at x 0, 1200 x 1200; alpha: how much of the light there is outer suburb.
  rows 1520..2280: at x 1200 the window, art rows 660..1420, premultiplied and already in the screen's curve; it is
                   opaque below the glass, and clear glass carries its scratches and glints as added light.
  rows 2280..2880: at x 1200 the land's tone for the blue hour (red) and its water (green), half size."""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baked import BOTH, pack  # noqa: E402
import city_land as L  # noqa: E402

bake = Path(sys.argv[1])
TW, TH, MOST = 2500, 2880, 4.0
FRAME_TOP, FRAME_H = 660, 760

q, _ = L.spline(L.RIM, 2.0)
rim = np.interp(np.arange(-60, 1140) + 0.5, q[:, 0], q[:, 1])


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def root(light):
    return np.sqrt(np.clip(light / MOST, 0, 1))


def byte(x):
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


tex = np.zeros((TH, TW, 4), np.uint8)
figs = np.load(bake / 'digits.npy', mmap_mode='r')
for p in range(4):
    for d in range(10):
        cell = np.array(figs[p, d])
        rgb = root(cell[..., :3])
        rgb[rgb < 0.022] = 0  # the faintest of the lens's glow costs much and shows nothing
        tex[p * L.CELL_H:(p + 1) * L.CELL_H, d * L.CELL_W:(d + 1) * L.CELL_W, :3] = byte(rgb)
        tex[p * L.CELL_H:(p + 1) * L.CELL_H, d * L.CELL_W:(d + 1) * L.CELL_W, 3] = byte(cell[..., 3])

# the land, softer where it nears the window's edge
ground = np.load(bake / 'ground.npy')
aux = np.load(bake / 'aux.npy')
yy, xx = np.mgrid[0:L.H, 0:L.W]
near = smooth(90, 6, rim[None, :] - (yy + L.TOP))[..., None]
soft = L.blur(ground.astype(np.float64), 1.6)
ground = ground * (1 - near) + soft * near
rgb = root(ground)
rgb[rgb < 0.02] = 0
tex[1520:1520 + L.H, 0:L.W, :3] = byte(rgb)
tex[1520:1520 + L.H, 0:L.W, 3] = byte(np.round(aux[..., 0] * 15) / 15)

# the window
im = np.asarray(Image.open(bake / 'frame.png').convert('RGBA'), np.float32) / 255
assert im.shape[:2] == (FRAME_H, 1080)
fy, fx = np.mgrid[0:FRAME_H, 0:1080]
v = fy + FRAME_TOP + 0.5
edge = rim[fx + 60]
a = im[..., 3].copy()
colour = im[..., :3] * a[..., None]
colour *= (1 - smooth(200, 275, v - edge) * 0.9)[..., None]
colour *= (1 - smooth(1290, 1385, v))[..., None]
a = np.maximum(a, smooth(8, 18, v - edge))

rng = np.random.default_rng(77)
inside = 1 - a


def scratch(n, long_, lum, thick):
    """Fine scratches, short arcs; they catch what light there is."""
    out = np.zeros((FRAME_H, 1080))
    for _ in range(n):
        x = rng.uniform(0, 1080)
        y = np.interp(x + 60, np.arange(1200), rim) - FRAME_TOP - abs(rng.normal(0, 110)) - 6
        ang, bend = rng.normal(-0.5, 0.35), rng.normal(0, 0.02)
        k = int(rng.uniform(0.3, 1.0) * long_)
        s = np.arange(k)
        px = x + np.cumsum(np.cos(ang + bend * s))
        py = y + np.cumsum(np.sin(ang + bend * s))
        ok = (px >= 0) & (px < 1079) & (py >= 0) & (py < FRAME_H - 1)
        fade = np.sin(math.pi * (s + 0.5) / max(k, 1))
        np.add.at(out, (py[ok].astype(int), px[ok].astype(int)), lum * fade[ok] * rng.uniform(0.4, 1.3))
    return L.blur(out, thick)


# the sill: years of bags and elbows on it, and the city's light falling on it from the pane
spill = L.blur(ground.astype(np.float64), 14.0)
along_rim = np.array([spill[int(np.clip(rim[u + 60] - 60 - L.TOP, 0, L.H - 1)), u + 60] for u in range(1080)])
along_rim = L.blur(np.tile(along_rim.sum(-1) / 3, (9, 1)), 40.0)[4]
along_rim = 0.55 + 0.45 * along_rim / max(along_rim.max(), 1e-6)
d_rim = v - edge
ledge = a * smooth(34, 60, d_rim) * (1 - smooth(150, 176, d_rim))
lum = colour.mean(-1)


def sill_marks(n, long_, lum_, thick, slope):
    out = np.zeros((FRAME_H, 1080))
    for _ in range(n):
        x = rng.uniform(0, 1080) if rng.random() < 0.5 else rng.uniform(640, 1080)
        y = np.interp(x + 60, np.arange(-60, 1140), rim) - FRAME_TOP + rng.uniform(55, 165)
        ang = math.atan(np.interp(x + 66, np.arange(-60, 1140), rim) / 12 - np.interp(x + 54, np.arange(-60, 1140), rim) / 12) + rng.normal(0, slope)
        k = int(rng.uniform(0.25, 1.0) * long_)
        s = np.arange(k)
        px, py = x + np.cos(ang) * s, y + np.sin(ang) * s + rng.normal(0, 0.012) * s * s / 4
        ok = (px >= 0) & (px < 1079) & (py >= 0) & (py < FRAME_H - 1)
        np.add.at(out, (py[ok].astype(int), px[ok].astype(int)), lum_ * np.sin(math.pi * (s + 0.5) / max(k, 1))[ok] * rng.lognormal(0, 0.6))
    return L.blur(out, thick)


worn = sill_marks(520, 46, 0.20, 0.55, 0.45) + sill_marks(46, 150, 0.22, 0.6, 0.15)
dents = sill_marks(120, 22, 0.55, 1.1, 1.2)
scuff = np.clip(L.fbm(L.Noise(91), fx / 26.0, v / 9.0, 5) - 0.52, 0, 1) * 3.0
specks = (rng.random((FRAME_H, 1080)) > 0.9965) * rng.uniform(0.2, 1.0, (FRAME_H, 1080))
colour = colour * (1 - np.clip(dents * 0.8, 0, 0.6) * ledge)[..., None]
light_on = np.exp(-np.clip(d_rim - 40, 0, None) / 75.0) * along_rim[fx] * ledge
colour = colour + ((worn + scuff * 0.13 + specks * 0.3) * (0.25 + 1.6 * np.sqrt(lum)) * light_on * 0.75)[..., None] * np.array((1.0, 0.80, 0.56))
colour = colour + (light_on * (0.028 + 0.05 * lum))[..., None] * np.array((1.0, 0.64, 0.32))

marks = scratch(260, 40, 0.11, 0.55) + scratch(14, 130, 0.13, 0.6)
# the rim mirrored once, faintly, in the outer pane
above = edge - v
ghost = 0.075 * np.exp(-((above - 34) / 2.2) ** 2) + 0.030 * np.exp(-((above - 46) / 7.0) ** 2) + 0.022 * np.exp(-above.clip(0) / 60)
ghost *= smooth(40, 500, fx) * 0.6 + 0.4
# frost and grime in the corner the rim makes
grime = 0.016 * np.exp(-above.clip(0) / 26) * (0.5 + L.fbm(L.Noise(81), fx / 3.0, v / 3.0))
glint = (marks + ghost + grime) * inside * (above > 0)
colour = colour + glint[..., None] * np.array((1.0, 0.86, 0.66))
tex[1520:1520 + FRAME_H, 1200:2280, :3] = byte(colour)
tex[1520:1520 + FRAME_H, 1200:2280, 3] = byte(a)

half = np.stack([aux[..., 1], np.load(bake / 'wet.npy').astype(np.float32)], -1)
half = half.reshape(600, 2, 600, 2, 2).mean((1, 3))
tex[2280:2880, 1200:1800, :2] = byte(half)
tex[2280:2880, 1200:1800, 3] = 255

Image.fromarray(tex[..., :3]).save(bake / 'tex.png')
size = pack([(BOTH, 0, tex)], HERE.parent / 'host' / 'city_art.bin', step=3)

roads = json.loads((bake / 'roads.json').read_text())
lines = ['// Written by tools/city_pack.py.',
         f'const vec2 ART_SIZE = vec2({TW}.0, {TH}.0);',
         f'const float LIGHT_MOST = {MOST:.1f};',
         f'const vec2 BEACON = vec2({roads["beacon"][0]:.1f}, {roads["beacon"][1]:.1f});']
pts = [p for r in roads['roads'] for p in r['points']]
lines.append(f'const vec2 ROADS[{len(pts)}] = vec2[](' + ',\n    '.join(f'vec2({x:.0f}.0, {y:.0f}.0)' for x, y in pts) + ');')
lines.append('const float ROAD_LONG[5] = float[](' + ', '.join(f'{r["length"]:.0f}.0' for r in roads['roads']) + ');')
box = [np.array(r['points']) for r in roads['roads']]
lines.append('const vec4 ROAD_BOX[5] = vec4[](' + ', '.join(
    f'vec4({b[:, 0].min() - 30:.0f}.0, {b[:, 1].min() - 30:.0f}.0, {b[:, 0].max() + 30:.0f}.0, {b[:, 1].max() + 30:.0f}.0)' for b in box) + ');')
parts = []
for b in box:
    for n in range(4):
        q_ = b[n * 23 // 4:(n + 1) * 23 // 4 + 1]
        parts.append(f'vec4({q_[:, 0].min() - 18:.0f}.0, {q_[:, 1].min() - 18:.0f}.0, {q_[:, 0].max() + 18:.0f}.0, {q_[:, 1].max() + 18:.0f}.0)')
lines.append('const vec4 ROAD_PART[20] = vec4[](' + ',\n    '.join(parts) + ');')
(HERE.parent / 'shaders' / 'city_art.glsl').write_text('\n'.join(lines) + '\n')
print('city_art.bin', size)
