"""Packs bake.py's layers into one texture for each mode and writes what the shader needs to know of the traces.

    python3 -P pack.py BAKE_DIR OUT_DIR     OUT_DIR/art.rgba (2160 x 4720 RGBA8), inside_art.bin (tools/baked.py's
                                            form, the one the app embeds) and inside_paths.glsl

Layout: albedo (0,0), geo (1080,0), light (0,1440), signals (1080,1440), plating's light (0,2880) 1080 x 400,
the figures' distance field (1080,2880) 540 x 306 in red,
the day's light (0,3280) and the day plating's light (1080,3280).
A light texel is three lights as sqrt(linear / 4): the room, lamp a, lamp b. Albedo is sqrt(linear).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import baked  # noqa: E402
import glyphs  # noqa: E402

W, H = 1080, 1440
ATLAS_W, ATLAS_H = 2160, 4720
DAY_Y = 3280  # where the day's own light starts: everything else the two modes share
GOLD_Y0, GOLD_Y1 = 580, 980
ZOOM, WIN = 1.2, np.array((90, 70), np.float32)  # board.py's
GROUPS = ['antenna', 'mem1', 'mem2', 'mem3', 'power', 'audio', 'feed0', 'feed1', 'feed2', 'feed3']
REACH = 30  # texels round a run that know it, for the light's soft edge through the mask
bake, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)


def load(name):
    return np.load(bake / f'{name}.npy').astype(np.float32)


def straight(a):
    return a[..., :3] / np.maximum(a[..., 3:], 1e-4)


def byte(a):
    return np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)


def soften(a, y0=0):
    """A lens's shallow focus: sharp across the middle, soft toward the head and the foot."""
    y = np.arange(a.shape[0], dtype=np.float32) + y0
    far = np.clip(np.maximum((330 - y) / 290, (y - 1150) / 230), 0, 1)[:, None, None]
    b = a
    for _ in range(3):
        b = (b * 2 + np.roll(b, 1, 0) + np.roll(b, -1, 0)) / 4
        b = (b * 2 + np.roll(b, 1, 1) + np.roll(b, -1, 1)) / 4
    return a + (b - a) * far


def signals():
    """Which run is nearest a pixel and how far along it: group + 1, the way from its start in art pixels, then the
    distance to it in eighths of a texel."""
    paths = json.loads((bake / 'traces.json').read_text())
    tex = np.zeros((H, W, 4), np.uint8)
    best = np.full((H, W), float(REACH), np.float32)
    longest = {g: [] for g in GROUPS}
    for group, pts in paths:
        g = GROUPS.index(group)
        longest[group].append(pts)
        done = 0.0
        for a, b in zip(pts, pts[1:]):
            a, b = (np.array(a, np.float32) - WIN) * ZOOM, (np.array(b, np.float32) - WIN) * ZOOM
            d = b - a
            length = float(np.hypot(*d))
            if length < 0.01:
                continue
            x0, y0 = np.floor(np.minimum(a, b) - REACH).astype(int)
            x1, y1 = np.ceil(np.maximum(a, b) + REACH).astype(int)
            x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32) + 0.5
            t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / length ** 2, 0, 1)
            dist = np.hypot(xx - a[0] - t * d[0], yy - a[1] - t * d[1])
            near = dist < best[y0:y1, x0:x1]
            best[y0:y1, x0:x1][near] = dist[near]
            s = ((done + t * length) / ZOOM).astype(np.int32)
            cell = tex[y0:y1, x0:x1]
            cell[near, 0] = g + 1
            cell[near, 1] = (s // 256)[near]
            cell[near, 2] = (s % 256)[near]
            done += length
    tex[..., 3] = byte(np.clip(best * 8 / 255, 0, 1))
    return tex, longest


def glsl(longest):
    """One polyline for each group, for the light a pulse throws on what stands beside it."""
    lines = ['// Written by pack.py from the bake: where each signal runs, in art pixels.']
    points, first, lengths = [], [], []
    for g in GROUPS:
        runs = longest[g]
        way = runs[0]
        first.append(len(points))
        points += way
        lengths.append(sum(math.dist(a, b) for a, b in zip(way, way[1:])))
    first.append(len(points))
    lines.append(f'const vec2 ROUTE[{len(points)}] = vec2[](' + ', '.join(f'vec2({x:.1f}, {y:.1f})' for x, y in points) + ');')
    lines.append(f'const int ROUTE_FIRST[{len(first)}] = int[](' + ', '.join(map(str, first)) + ');')
    lines.append(f'const float ROUTE_LONG[{len(GROUPS)}] = float[](' + ', '.join(f'{v:.1f}' for v in lengths) + ');')
    boxes = []
    for i in range(len(GROUPS)):  # where a run's light can be thrown: nothing outside looks for it
        xs, ys = zip(*points[first[i]:first[i + 1]])
        boxes.append(f'vec4({min(xs) - 150:.0f}, {min(ys) - 150:.0f}, {max(xs) + 150:.0f}, {max(ys) + 150:.0f})')
    lines.append(f'const vec4 ROUTE_BOX[{len(GROUPS)}] = vec4[](' + ', '.join(boxes) + ');')
    (out / 'inside_paths.glsl').write_text('\n'.join(lines) + '\n')


albedo = soften(straight(load('albedo')) * (load('albedo')[..., 3:] > 0.01))
geo = load('geo')
geo_rgb = straight(geo)
geo_rgb[geo[..., 3] < 0.01] = (0, 0.5, 0.5)
sig, longest = signals()
glsl(longest)
tex = np.zeros((ATLAS_H, ATLAS_W, 4), np.uint8)
tex[:H, :W, :3] = byte(np.sqrt(np.clip(albedo, 0, 1)))
tex[:H, :W, 3] = byte(load('albedo')[..., 3])
tex[:H, W:, :3] = byte(geo_rgb)
tex[:H, W:, 3] = byte(geo[..., 3])  # the board's own cover: by day a bench lies round it
tex[H:2 * H, W:] = sig
field = glyphs.field()
tex[2 * H:2 * H + field.shape[0], W:W + field.shape[1], 0] = field
rows = GOLD_Y1 - GOLD_Y0
for mode, light_y, gold_x, gold_y in (('dark', H, 0, 2 * H), ('day', DAY_Y, W, DAY_Y)):
    if not (bake / f'{mode}_base.npy').exists():
        print('no', mode, 'bake: left black')
        continue
    for i, part in enumerate(('base', 'a', 'b')):
        a = load(f'{mode}_{part}')
        tex[light_y:light_y + H, :W, i] = byte(np.sqrt(np.clip(soften(straight(a)) @ (0.2126, 0.7152, 0.0722) / 4, 0, 1)) *
                                               (a[..., 3] > 0.01))
        g = load(f'gold_{mode}_{part}')
        tex[gold_y:gold_y + rows, gold_x:gold_x + W, i] = byte(np.sqrt(np.clip(
            soften(straight(g), GOLD_Y0) @ (0.2126, 0.7152, 0.0722) / 4, 0, 1)))
# Colour, light and normals round to even steps so they pack under the size limit; height and the runs stay exact.
def coarse(part, step):
    part[...] = np.minimum((part.astype(np.int16) + step // 2) // step * step, 255).astype(np.uint8)


coarse(tex[:H, :W, :3], 2)
coarse(tex[:H, W:, 1:3], 2)
coarse(tex[H:2 * H, :W, :3], 2)
coarse(tex[DAY_Y:, :, :3], 4)
# The foot (texture rows, 1.2 to an art pixel) shows only as dim glints under the fade: it can be far coarser.
FOOT = 1300
coarse(tex[FOOT:H, :W, :3], 8)
coarse(tex[FOOT:H, W:, 1:3], 8)
coarse(tex[H + FOOT:2 * H, :W, :3], 8)
coarse(tex[DAY_Y + FOOT:DAY_Y + H, :W, :3], 8)
tex.tofile(out / 'art.rgba')
print('packed', baked.pack([(baked.BOTH, 0, tex)], out / 'inside_art.bin'), 'bytes of', tex.nbytes)
