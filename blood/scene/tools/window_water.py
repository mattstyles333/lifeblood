"""blender -b --factory-startup -P tools/window_water.py -- OUT

The water a finger pushes to the edges of each figure it writes: a thin uneven film that surface tension has broken into
separate flattened beads, gathered low down, at corners and at the ends of strokes, with much of the outline left bare;
one or two fat drops at the lowest places, some of them run. Each bead's surface is the one surface tension gives its
footprint (a film under even pressure, pinned at its contact line), built as a mesh and seen from the front; its height
and normals are written to OUT/water<n>.npz, with the runs they left."""
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.dont_write_bytecode = True
import window_glass as G

SS = 3                                  # samples per art pixel each way
OUT = Path(sys.argv[sys.argv.index('--') + 1])
W, H = G.CELL_W * SS, G.CELL_H * SS
# the fat drops of each figure: how far each has run, art pixels (0: still hanging)
FAT = {0: (64,), 1: (0,), 2: (), 3: (26, 0), 4: (92,), 5: (48, 0), 6: (), 7: (78,), 8: (14,), 9: (0, 36)}


def footprint(rng, height, x, y, r, tall=1.0, flat=0.45, way=0.0, long=1.0):
    """Lays one bead's footprint: an irregular blob about r art px; its height solves the pinned film over it."""
    r *= SS
    x *= SS
    y *= SS
    reach = int(r * max(tall, long) * 1.6) + 4
    x0, x1 = max(int(x) - reach, 0), min(int(x) + reach, W)
    y0, y1 = max(int(y) - reach, 0), min(int(y) + reach, H)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    # a piece of film not yet gathered lies along the edge it was pushed from
    du, dv = xx - x, yy - y
    c, s = np.cos(way), np.sin(way)
    du, dv = (du * c + dv * s) / long, -du * s + dv * c
    du, dv = du * c - dv * s, du * s + dv * c
    u, v = du / r, dv / (r * tall)
    a = np.arctan2(v, u)
    p = rng.uniform(0, 6.28, 3)
    lumpy = min(0.15, 0.04 + r / SS * 0.014)
    edge = 1 + lumpy * (np.sin(2 * a + p[0]) * .55 + np.sin(3 * a + p[1]) * .35 + np.sin(5 * a + p[2]) * .2)
    v = v - 0.18 * (tall - 1) * (1 - u * u).clip(0)
    q = (u * u + v * v) / (edge * edge)
    # a small bead is a cap; a big one is flattened by its weight
    n = 1.0 + max(r / SS - 3.0, 0) * 0.10
    h = np.sqrt(np.clip(1 - q ** n, 0, 1)) * r * flat
    sub = height[y0:y1, x0:x1]
    np.maximum(sub, h.astype(np.float32), out=sub)


def outline(sd):
    """Points on the wiped edge, about one every two pixels, each with the way out of the stroke."""
    gy, gx = np.gradient(sd)
    pts = []
    for y, x in np.argwhere(np.abs(sd) < 0.7):
        g = np.hypot(gx[y, x], gy[y, x]) + 1e-6
        pts.append((x, y, -gx[y, x] / g, -gy[y, x] / g))
    return pts


def water(n):
    rng = np.random.default_rng(500 + n)
    sd = G.figure(n)[0]
    pts, _, _ = G.path_of(n, np.random.default_rng(1000 + n * 7))
    height = np.zeros((H, W), np.float32)
    edge = outline(sd)
    # where strokes begin, stop and turn
    jumps = [i for i in range(len(pts) - 1) if np.hypot(*(pts[i + 1] - pts[i])) > 6]
    ends = [pts[0], pts[-1]] + [pts[i] for i in jumps] + [pts[i + 1] for i in jumps]
    for i in range(12, len(pts) - 12, 4):
        a, b = pts[i] - pts[i - 12], pts[i + 12] - pts[i]
        if np.dot(a, b) < 0.45 * np.linalg.norm(a) * np.linalg.norm(b):
            ends.append(pts[i])
    # which stretches of the outline hold water: broad patches, far more of them low down
    broken = G.value_noise(rng, G.CELL_W, G.CELL_H, 26, 26)
    taken = []

    def lay(x, y, r, tall=1.0, gap=0.95, way=0.0, long=1.0):
        if any((x - a) ** 2 + (y - b) ** 2 < (gap * (r + c)) ** 2 for a, b, c in taken):
            return False
        if not (r + 2 < x < G.CELL_W - r - 2 and r + 2 < y < G.CELL_H - r * tall - 2):
            return False
        taken.append((x, y, r))
        footprint(rng, height, x, y, r, tall, flat=rng.uniform(.34, .55), way=way, long=long)
        return True

    # gathered at ends and corners, one big and a few small beside it
    for p in ends:
        near = [e for e in edge if np.hypot(e[0] - p[0], e[1] - p[1]) < G.FINGER + 7]
        if not near or rng.random() < 0.2:
            continue
        w = np.array([max(e[3], 0) * 3 + 0.3 for e in near])
        x, y, ox, oy = near[rng.choice(len(near), p=w / w.sum())]
        r = rng.uniform(5.0, 8.4)
        lay(x + ox * r * .4, y + oy * r * .4, r, 1.0 + .25 * max(oy, 0), gap=.8)
        for _ in range(int(rng.integers(2, 6))):
            r2 = rng.uniform(1.4, 3.8)
            lay(x + ox * r2 * .5 + rng.uniform(-11, 11), y + oy * r2 * .5 + rng.uniform(-11, 11), r2)
    order = rng.permutation(len(edge))
    for k in order:
        x, y, ox, oy = edge[k]
        low = max(oy, 0.0)
        if broken[y, x] < 0.60 - 0.30 * low:
            continue
        r = 1.3 + 2.0 * rng.random() + (rng.random() ** 4) * 4.6 + low * (rng.random() ** 2) * 3.4
        out = rng.uniform(-.1, .75)
        lay(x + ox * r * out, y + oy * r * out, r, 1.0 + .3 * low * rng.random(), gap=rng.uniform(.85, 1.35),
            way=np.arctan2(ox, -oy), long=rng.uniform(1.0, 1.5) if r < 4 else 1.0)
    # strays the finger flung a little way off
    for k in order[:40]:
        x, y, ox, oy = edge[k]
        far = rng.uniform(5, 16)
        lay(x + ox * far, y + oy * far, rng.uniform(.8, 2.4), gap=1.2)

    # fat drops at the lowest places, hung from the underside, and where some have run
    under = sorted((e for e in edge if e[3] > 0.75), key=lambda e: -e[1] + rng.uniform(-30, 30))
    runs, used = [], []
    for length in FAT[n]:
        for x, y, ox, oy in under:
            if all(abs(x - a) > 45 for a in used):
                break
        else:
            continue
        used.append(x)
        r = rng.uniform(8.5, 11.5)
        if not length:
            footprint(rng, height, x, y + r * .7, r, 1.3, flat=.55)
            continue
        length = min(length, G.CELL_H - y - 30)
        drift, at = 0.0, float(x)
        track = []
        for step in range(int(length / 2)):
            drift = drift * .86 + rng.normal(0, .26)
            at += drift * .7
            yy = y + 2 + step * 2
            track.append((at, yy, rng.uniform(1.9, 3.1)))
            if rng.random() < 0.11:
                footprint(rng, height, at + rng.uniform(-3, 3), yy, rng.uniform(1.1, 2.6), 1.35)
        runs.append((track, int(y), int(x)))
        footprint(rng, height, at, y + length + r * .5, r, 1.45, flat=.6)
    # a few specks the finger missed inside its track
    for _ in range(18):
        x, y = rng.integers(8, G.CELL_W - 8), rng.integers(8, G.CELL_H - 8)
        if sd[y, x] > 4:
            footprint(rng, height, x, y, rng.uniform(.8, 2.0), flat=.4)
    return height, runs


def build(height):
    """The beads as a mesh, photographed from the front: world normals and height, art px."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    ys, xs = np.mgrid[0:H, 0:W]
    verts = np.stack([xs / SS, -ys / SS, height / SS], -1).reshape(-1, 3).astype(np.float32)
    i = np.arange((H - 1) * W).reshape(H - 1, W)[:, :-1].ravel()
    faces = np.stack([i, i + W, i + W + 1, i + 1], 1)
    mesh = bpy.data.meshes.new('water')
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.update()
    normals = np.empty(len(verts) * 3, np.float32)
    mesh.vertex_normals.foreach_get('vector', normals)
    return normals.reshape(H, W, 3)


def down(a):
    return a.reshape(G.CELL_H, SS, G.CELL_W, SS, -1).mean((1, 3))


OUT.mkdir(parents=True, exist_ok=True)
for n in range(10):
    height, runs = water(n)
    normal = build(height)
    wet = (height > 0.05).astype(np.float32)[..., None]
    cover = down(wet)[..., 0]
    nx = down(normal[..., 0:1] * wet)[..., 0] / np.maximum(cover, 1e-3)
    ny = -down(normal[..., 1:2] * wet)[..., 0] / np.maximum(cover, 1e-3)   # y down, as the pane
    np.savez_compressed(OUT / f'water{n}.npz', cover=cover, nx=nx, ny=ny, height=down(height[..., None] / SS)[..., 0],
                        runs=np.array([(x, y, w, ry, rx) for track, ry, rx in runs for x, y, w in track], np.float32).reshape(-1, 5))
    print('water', n, 'cover %.3f' % (cover > .5).mean())
