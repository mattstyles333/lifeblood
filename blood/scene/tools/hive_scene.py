"""Honeycomb's pictures, path traced (Cycles on the CPU): a torn piece of old wild comb, its cells dark, and honey cells
lit from behind. From blood/scene:

    blender -b --factory-startup -P tools/hive_scene.py -- OUT SAMPLES still 1405
    blender -b --factory-startup -P tools/hive_scene.py -- OUT SAMPLES bg|battery|ask|drop|patch|empty|normal [...]

Units are art pixels / 100. The camera looks straight on, so a crop of one render lies exactly on another."""
import math
import os
import random
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hive_layout as L  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT, SAMPLES, MODE, REST = args[0], int(args[1]), args[2], args[3:]
os.makedirs(OUT, exist_ok=True)

GRID = 1.5       # spacing of the wax's mesh, art px
DEPTH = 46.0     # of a cell


def world(x, y, z=0.0):
    return ((x - L.W / 2) / 100.0, (L.H / 2 - y) / 100.0, z / 100.0)


# ---------------------------------------------------------------- noise
def _hash(ix, iy, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 2246822519) & 0x7fffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0x7fffffff
    return ((h ^ (h >> 16)) & 0xffff).astype(np.float64) / 65535.0


def noise(x, y, size, seed=0):
    """Smooth value noise, -1..1."""
    u, v = x / size, y / size
    ix, iy = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fx, fy = u - ix, v - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = _hash(ix, iy, seed) * (1 - fx) + _hash(ix + 1, iy, seed) * fx
    b = _hash(ix, iy + 1, seed) * (1 - fx) + _hash(ix + 1, iy + 1, seed) * fx
    return (a * (1 - fy) + b * fy) * 2 - 1


def fbm(x, y, size, seed=0, n=4):
    s, a = 0.0, 1.0
    for i in range(n):
        s = s + a * noise(x, y, size / 2 ** i, seed + 17 * i)
        a *= 0.55
    return s / 1.9


def warp(x, y):
    """The comb is not ruled: everything flat on it is moved a little by the same field."""
    return x + 4.0 * noise(x, y, 70, 3) + 1.3 * noise(x, y, 17, 4), y + 4.0 * noise(x, y, 70, 5) + 1.3 * noise(x, y, 17, 6)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- outline
def outline_distance(x, y):
    """Signed distance to the torn edge, positive inside, with the tear's own raggedness."""
    x = x + 30 * fbm(x, y, 75, 11) + 3 * noise(x, y, 17, 12)
    y = y + 30 * fbm(x, y, 75, 13) + 3 * noise(x, y, 17, 14)
    P = np.array(L.OUTLINE, float)
    inside = np.zeros(x.shape, bool)
    best = np.full(x.shape, 1e18)
    for i in range(len(P)):
        ax, ay = P[i - 1]
        bx, by = P[i]
        dx, dy = bx - ax, by - ay
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
        best = np.minimum(best, (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2)
        if by != ay:
            cross = ((ay > y) != (by > y)) & (x < ax + (y - ay) * dx / dy)
            inside ^= cross
    return np.where(inside, 1.0, -1.0) * np.sqrt(best)


# ---------------------------------------------------------------- cells
class Comb:
    def __init__(self, digits):
        """`digits` is one per slot: 0..9, or None for plain grid."""
        empty, colon = L.fixed_seeds()
        seeds = list(colon)
        honey = [True] * len(colon)
        lit = [1.0] * len(colon)
        slot_of = [-1] * len(colon)
        for k, (cx, d) in enumerate(zip(L.SLOTS, digits)):
            h, e = L.slot_seeds(cx, d)
            seeds += h + e
            honey += [True] * len(h) + [False] * len(e)
            slot_of += [k] * (len(h) + len(e))
        seeds += empty
        honey += [False] * len(empty)
        slot_of += [-1] * len(empty)
        self.seeds = np.array(seeds, float)
        self.honey = np.array(honey)
        self.slot_of = slot_of
        self.battery = []
        for p in L.BATTERY:  # each its own cell
            order = np.argsort(((self.seeds - p) ** 2).sum(1))
            self.battery.append(next(int(i) for i in order if int(i) not in self.battery))
        self.ask = int(np.argmin(((self.seeds - L.ASK) ** 2).sum(1)))

    def near(self, i):
        d = np.hypot(*(self.seeds - self.seeds[i]).T)
        return [j for j in np.argsort(d)[1:25] if d[j] < 160]

    def edge(self, x, y):
        """For flat arrays of points: the nearest seed and the distance to its cell's edge."""
        S = self.seeds
        index = np.zeros(x.size, np.int32)
        dist = np.zeros(x.size)
        second = np.zeros(x.size)
        other = np.zeros(x.size, np.int32)
        # By tiles, with only the seeds that can matter.
        tx, ty = np.floor(x / 120).astype(int), np.floor(y / 120).astype(int)
        key = tx * 1000 + ty
        order = np.argsort(key, kind='stable')
        cuts = np.flatnonzero(np.diff(key[order])) + 1
        for part in np.split(order, cuts):
            mx, my = tx[part[0]] * 120 + 60, ty[part[0]] * 120 + 60
            near = np.flatnonzero((np.abs(S[:, 0] - mx) < 210) & (np.abs(S[:, 1] - my) < 210))
            if len(near) < 2:
                near = np.argsort((S[:, 0] - mx) ** 2 + (S[:, 1] - my) ** 2)[:8]
            px, py = x[part][:, None], y[part][:, None]
            d2 = (px - S[near, 0]) ** 2 + (py - S[near, 1]) ** 2
            first = np.argmin(d2, 1)
            rows = np.arange(len(part))
            own = d2[rows, first][:, None]
            span = np.hypot(S[near, 0][None, :] - S[near, 0][first][:, None],
                            S[near, 1][None, :] - S[near, 1][first][:, None])
            span[rows, first] = 1.0
            e = (d2 - own) / (2 * span)
            e[rows, first] = 1e9
            other[part] = near[e.argmin(1)]
            two = np.partition(e, 1, 1)
            index[part] = near[first]
            dist[part] = two[:, 0]
            second[part] = two[:, 1]
        # Corners are filled with wax: the two nearest edges are joined round.
        r = 13.0
        a, b = np.maximum(r - dist, 0), np.maximum(r - second, 0)
        dist = np.where((dist < r) & (second < r), r - np.hypot(a, b), dist)
        return index, dist, other


# ---------------------------------------------------------------- meshes
def mesh(name, verts, faces, material, colour=None, glow=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    for key, data in (('colour', colour), ('glow', glow)):
        if data is not None:
            a = me.attributes.new(key, 'FLOAT_COLOR', 'POINT')
            a.data.foreach_set('color', np.concatenate([data, np.ones((len(data), 1))], 1).astype(np.float32).ravel())
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def wax_field(comb, x, y):
    """Height, colour and glow of the comb's face at flat arrays of unwarped points."""
    index, d, other = comb.edge(x, y)
    sd = outline_distance(x, y)
    # at the foot the tear is thin: no tall shards there
    torn = (1 - smooth(4, 75, sd)) * (1 - 0.92 * smooth(960, 1020, y))
    wall = 4.4 + 2.6 * noise(x, y, 45, 21) + 1.4 * noise(x, y, 11, 22)
    full = comb.honey[index]
    joined = full & comb.honey[other]
    wall = np.where(full, wall * 0.6, wall)
    wall = np.where(joined, wall * 0.45, wall)
    # A thick rounded lip, uneven.
    lip = np.sqrt(np.clip(1 - (d / (wall * 1.25)) ** 2, 0, 1))
    rim = 7.0 * fbm(x, y, 90, 23) + 2.6 * noise(x, y, 14, 24) + 1.2 * noise(x, y, 5, 25) + 6.0 * lip - 3.0
    rim = np.where(full, rim - 4.0, rim)
    rim = np.where(joined, -9.0, rim)
    shard = smooth(0.0, 0.55, fbm(x, y, 40, 26))
    rim = rim + torn * (38 * shard + 7 * noise(x, y, 11, 27) - 8)
    wall = wall * (1 + 1.3 * torn * np.clip(fbm(x, y, 28, 40) + 0.3, 0, 1))
    down = smooth(wall * 0.72, wall + 8.0, d)
    centre = comb.seeds[index]
    rx, ry = x - centre[:, 0], y - centre[:, 1]
    facet = np.maximum.reduce([rx * math.cos(a) + ry * math.sin(a) for a in (0.5, 2.6, 4.7)])
    floor = -DEPTH + 0.42 * facet + 2.0 * noise(x, y, 9, 28)
    z = rim * (1 - down) + floor * down
    # Broken walls at the tear: some cells are only stumps.
    roll = 46 * fbm(x, y, 330, 37, 2)
    low = smooth(930, 1000, y)
    stump = smooth(0.15 - 0.35 * low, 0.55 - 0.3 * low, fbm(x, y, 55, 29)) * (1 - smooth(10, 60 + 40 * low, sd))
    z = z * (1 - stump) + (-DEPTH * 0.8 + 6 * noise(x, y, 10, 30)) * stump
    deep = z.copy()
    z = z + roll - 30 * (1 - smooth(0, 110, sd)) * smooth(-0.2, 0.4, fbm(x, y, 190, 47))
    # Colour: old dark brown wax, tan where it was torn and at the worn crests.
    mottled = fbm(x, y, 120, 31)
    fine = noise(x, y, 7, 32)
    base = np.stack([0.038 + 0 * x, 0.0145 + 0 * x, 0.0042 + 0 * x], 1)
    tan = np.array([0.19, 0.083, 0.019])
    black = np.array([0.018, 0.007, 0.003])
    w = np.clip(0.55 * torn * (0.6 + noise(x, y, 22, 33)) + 0.5 * smooth(0.15, 0.7, mottled) * (1 - down), 0, 1)[:, None]
    col = base * (1 - w) + tan * w
    k = smooth(0.0, 0.6, -fbm(x, y, 80, 34))[:, None]
    col = col * (1 - k) + black * k
    col = col * (1 + 0.45 * fine)[:, None]
    # The depths go black.
    # Pale patches of newer wax, and amber where it is thin.
    pale = smooth(0.2, 0.6, fbm(x, y, 150, 38))[:, None]
    col = col * (1 - 0.6 * pale) + np.array([0.24, 0.115, 0.024]) * 0.6 * pale
    col = col * (1 - 0.95 * smooth(-4, -DEPTH * 0.7, deep) * (~full))[:, None]
    # The piece is not one tone: warm and lit above left and along the lip, sunk in shadow in places.
    shade = 1.0 + 1.0 * fbm(x, y, 260, 39, 3) + 0.6 * np.exp(-((x - 120) ** 2 + (y - 200) ** 2) / 90000.0)
    shade = shade + 0.9 * (1 - smooth(0, 90, sd)) * smooth(850, 1000, y)
    col = col * np.clip(shade, 0.22, 2.2)[:, None]
    # Thin wax by honey lets the back light through.
    glow = np.zeros(x.size)
    hs = comb.seeds[comb.honey]
    if len(hs):
        best = np.full(x.size, 1e18)
        for hx, hy in hs:
            best = np.minimum(best, (x - hx) ** 2 + (y - hy) ** 2)
        glow = 0.6 * np.exp(-np.maximum(np.sqrt(best) - 36, 0) / 5.0)
        glow *= (0.35 + 0.65 * smooth(-DEPTH, -6, deep)) * (0.7 + 0.6 * noise(x, y, 23, 35))
    g = np.stack([0.20 * glow, 0.055 * glow, 0.004 * glow], 1)
    thin = (1 - smooth(6, 55, sd)) * smooth(0.0, 0.5, fbm(x, y, 70, 46)) * smooth(-DEPTH, 0, deep)
    g = g + thin[:, None] * np.array([0.10, 0.032, 0.002])
    return z, col, g, sd, np.minimum(deep, 0)


def wax(comb, material, x0, x1, y0, y1, honeyed=True):
    nx, ny = int((x1 - x0) / GRID) + 1, int((y1 - y0) / GRID) + 1
    x, y = np.meshgrid(x0 + GRID * np.arange(nx), y0 + GRID * np.arange(ny))
    x, y = x.ravel(), y.ravel()
    z, col, g, sd, deep = wax_field(comb, x, y)
    keep = (sd > 0) & ~((fbm(x, y, 34, 45) > 0.36) & (sd < 64) & (~comb.honey[comb.edge(x, y)[0]]))
    # The foot is broken cells: the floors give out first, and the thin walls run on a little and end raggedly.
    foot = y > 975
    if foot.any():
        fx, fy, fs = x[foot], y[foot], sd[foot]
        d = comb.edge(fx, fy)[1]
        floor = fs > 46 + 44 * fbm(fx, fy, 46, 80, 3)
        thin = 2.6 + 4.6 * smooth(0, 60, fs) + 1.2 * noise(fx, fy, 7, 82)
        walls = (d < thin) & (fs + 30 * fbm(fx, fy, 27, 81, 3) + 2 * noise(fx, fy, 11, 83) > 9)
        ledge = (np.abs(fx - L.FEET[0]) < 110) & (np.abs(fy - L.FEET[1]) < 22)
        keep[foot] = (sd[foot] > 0) & (floor | walls | ledge)
    # Nothing floats: only what hangs together with the middle.
    held = np.zeros(nx * ny, bool).reshape(ny, nx)
    solid = keep.reshape(ny, nx)
    held[min(int((L.MIDDLE - y0) / GRID), ny - 1), nx // 2] = True
    while True:
        more = held.copy()
        more[1:] |= held[:-1]
        more[:-1] |= held[1:]
        more[:, 1:] |= held[:, :-1]
        more[:, :-1] |= held[:, 1:]
        more &= solid
        if more.sum() == held.sum():
            break
        for _ in range(6):
            held = more
            more = held.copy()
            more[1:] |= held[:-1]
            more[:-1] |= held[1:]
            more[:, 1:] |= held[:, :-1]
            more[:, :-1] |= held[:, 1:]
            more &= solid
        held = more
    keep = held.ravel()
    # The torn face has a side: the outermost ring is turned down and back.
    at = np.arange(nx * ny).reshape(ny, nx)
    q = np.stack([at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]], -1).reshape(-1, 4)
    q = q[keep[q].any(1)]
    z = np.where(keep, z, -DEPTH - 14 + 8 * noise(x, y, 12, 36))
    wx, wy = warp(x, y)
    # The cells run down into the comb a little askew, so their upper walls show.
    wy = wy - 0.26 * deep
    if not honeyed:
        g = g * 0.0
    used = np.zeros(nx * ny, bool)
    used[q] = True
    new = np.cumsum(used) - 1
    v = np.stack([(wx - L.W / 2) / 100, (L.H / 2 - wy) / 100, z / 100], 1)[used]
    mesh('wax', v, new[q].tolist(), material, col[used], g[used])


def behind(material):
    """An older sheet behind the piece, seen past its tears and through its holes."""
    step = 3.0
    x, y = np.meshgrid(np.arange(-20, L.W + 20, step), np.arange(-20, 1230, step))
    x, y = x.ravel(), y.ravel()
    px, py = x + 9 * noise(x, y, 60, 51), y + 9 * noise(x, y, 60, 52)
    pitch = 56.0
    row = np.round(py / (pitch * 0.866))
    best = np.full(x.size, 1e9)
    second = np.full(x.size, 1e9)
    for dr in (-1, 0, 1):
        j = row + dr
        col = np.floor(px / pitch - (j % 2) / 2)
        for dc in (0, 1):
            cx, cy = (col + dc + (j % 2) / 2) * pitch, j * pitch * 0.866
            d = np.hypot(px - cx, py - cy)
            second = np.where(d < best, best, np.minimum(second, d))
            best = np.minimum(best, d)
    d = (second - best) / 2
    sd = outline_distance(x + 55, y - 40) + 30 * fbm(x, y, 90, 53)
    z = -95 - 34 * smooth(3, 11, d) + 26 * fbm(x, y, 200, 54) + 8 * noise(x, y, 17, 55)
    keep = (sd > 0) & (fbm(x, y, 50, 56) < 0.38)
    col = np.array([0.045, 0.016, 0.004]) * np.clip(0.6 + 1.4 * fbm(x, y, 140, 57), 0.1, 2)[:, None]
    col = col * (1 - 0.95 * smooth(4, 12, d))[:, None]
    nx = len(np.arange(-20, L.W + 20, step))
    at = np.arange(x.size).reshape(-1, nx)
    q = np.stack([at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]], -1).reshape(-1, 4)
    q = q[keep[q].all(1)]
    used = np.zeros(x.size, bool)
    used[q] = True
    new = np.cumsum(used) - 1
    v = np.stack([(x - L.W / 2) / 100, (L.H / 2 - y) / 100, z / 100], 1)[used]
    mesh('behind', v, new[q].tolist(), material, col[used], np.zeros((len(v), 3)))


def cell_radius(comb, i, angles, inset, shared=None):
    """How far cell `i` reaches from its seed in each direction, `inset` short of the edge."""
    s = comb.seeds[i]
    r = np.full(len(angles), 44.0)
    ux, uy = np.cos(angles), np.sin(angles)
    for j in comb.near(i):
        v = comb.seeds[j] - s
        span = np.hypot(*v)
        along = ux * v[0] / span + uy * v[1] / span
        with np.errstate(divide='ignore', invalid='ignore'):
            reach = np.where(along > 1e-6, (span / 2 - (0.3 if comb.honey[j] else inset)) / along, 1e9)
        if shared is not None:
            shared[reach < r] = 1.0 if comb.honey[j] else 0.0
        r = np.minimum(r, reach)
    # Round the corners.
    k = np.ones(11) / 11
    soft = np.convolve(np.concatenate([r[-11:], r, r[:11]]), k, 'same')[11:-11]
    round_ = np.minimum(np.minimum(r, soft + 0.6), 0.55 * soft + 0.45 * np.median(r) * 1.04)
    # Toward a filled neighbour the honey keeps its corners, so the two meet all along.
    return round_ if shared is None else np.where(shared > 0.5, r, round_)


def roll_at(x, y):
    return float(46 * fbm(np.array([x]), np.array([y]), 330, 37, 2)[0])


def honey_cell(comb, i, mats, rng, level=1.0, dome=16.0, emitter='glow'):
    """Honey in cell `i`: a domed closed body with its back light under it, bubbles and pollen in it."""
    n, rings = 72, 14
    ang = np.arange(n) * 2 * math.pi / n
    shared = np.zeros(n)
    R = cell_radius(comb, i, ang, -1.0, shared)
    ker = np.ones(9) / 9
    share = np.convolve(np.concatenate([shared[-9:], shared, shared[:9]]), ker, 'same')[9:-9]
    s = comb.seeds[i]
    top = -3.0 + rng.uniform(-2.0, 2.0)
    rise = dome * rng.uniform(0.8, 1.2)
    bottom = -DEPTH * 0.62

    def point(t, a, r, z):
        x, y = s[0] + math.cos(a) * r * t, s[1] + math.sin(a) * r * t
        wx, wy = warp(np.array([x]), np.array([y]))
        return world(float(wx[0]), float(wy[0]), z + roll_at(x, y))

    verts, faces = [], []
    ts = [math.sin((k + 1) / rings * math.pi / 2) for k in range(rings)]
    wob = [rng.uniform(0, 6.28) for _ in range(3)]
    for k, t in enumerate(ts):
        for j, (a, r) in enumerate(zip(ang, R)):
            h = top + rise * max(1 - t ** 2.2, 0) ** 0.55
            h += 0.9 * math.sin(a * 2 + wob[0] + t * 4) * t * (1 - t) * 3 + 0.5 * math.sin(a * 3 + wob[1]) * t
            h += share[j] * 0.55 * rise * t ** 3
            verts.append(point(t, a, r, h))
    verts.append(point(0, 0, 0, top + rise))
    apex = len(verts) - 1
    faces += [(apex, (j + 1) % n, j) for j in range(n)]
    for k in range(rings - 1):
        a0, a1 = k * n, (k + 1) * n
        faces += [(a0 + j, a0 + (j + 1) % n, a1 + (j + 1) % n, a1 + j) for j in range(n)]
    low = len(verts)
    for a, r in zip(ang, R):
        verts.append(point(0.9, a, r, bottom))
    a0 = (rings - 1) * n
    faces += [(a0 + j, a0 + (j + 1) % n, low + (j + 1) % n, low + j) for j in range(n)]
    faces.append(tuple(low + j for j in range(n)))
    # Outward normals.
    V = np.array(verts)
    gx, gy = V[:, 0] * 100 + L.W / 2, L.H / 2 - V[:, 1] * 100
    cloud = fbm(gx, gy, 30, 43, 3)
    speck = noise(gx, gy, 5, 44)
    t = np.concatenate([np.repeat(ts, n), [0.0], np.full(n, 1.0)])
    down = np.clip((gy - s[1]) / 34, -1, 1)
    facet_a = rng.uniform(0, 6.28)
    around = np.concatenate([np.tile(ang, rings), [0.0], ang])
    face = np.array([0.62, 1.22, 0.90])[(((around - facet_a) % 6.2832) / 2.0944).astype(int) % 3]
    face = 1 + (face - 1) * np.clip(t * 5, 0, 1) * np.clip((0.85 - t) * 5, 0, 1) * 0.55
    hot = np.exp(-(((gx - s[0] - rng.uniform(-6, 6)) ** 2 + (gy - s[1] - 9) ** 2) / 190.0))
    b = level * (0.50 + 0.20 * down + 0.45 * cloud + 0.14 * speck - 0.36 * t ** 4 + 0.42 * hot) * face * rng.uniform(0.75, 1.2)
    b = np.clip(b, 0.03, 1.4)
    # From deep amber where it is thick to pale gold where the light comes through.
    deep, gold = np.array([0.36, 0.062, 0.0]), np.array([1.0, 0.56, 0.010])
    k = smooth(0.25, 1.05, b)[:, None]
    glow = (deep * (1 - k) + gold * k) * (0.16 + 0.95 * b ** 1.4)[:, None]
    mesh('honey', verts, [f[::-1] for f in faces], mats['honey' if emitter == 'glow' else 'clear'], None, glow)
    # The light behind: a disc, brighter in the middle and in patches.
    ev, ef, eg = [], [], []
    facet = rng.uniform(0, 6.28)
    for k in range(9):
        t = k / 8
        for j, (a, r) in enumerate(zip(ang, R)):
            ev.append(point(t, a, r * 1.04, bottom - 3.0))
            x, y = s[0] + math.cos(a) * r * t, s[1] + math.sin(a) * r * t
            side = int(((a - facet) % 6.2832) / 2.0944)
            b = (1.2 - 0.62 * t ** 2) * (0.62, 1.2, 0.9)[min(side, 2)]
            b *= 1 + 0.45 * float(fbm(np.array([x]), np.array([y]), 26, 41)[0])
            eg.append((b * level, b * level, b * level))
    for k in range(8):
        a0, a1 = k * n, (k + 1) * n
        ef += [(a0 + j, a1 + j, a1 + (j + 1) % n, a0 + (j + 1) % n) for j in range(n)]
    mesh('light', ev, ef, mats[emitter], None, np.array(eg))
    for _ in range(rng.randint(4, 11)):
        a, t = rng.uniform(0, 6.28), math.sqrt(rng.random()) * 0.72
        r = R[int(a / 6.2832 * n) % n]
        blob(mats['bubble'], point(t, a, r, rng.uniform(-14, top + rise - 7)), rng.choice((1.2, 1.5, 2.0, 2.0, 3.2)) / 100)
    # Pollen and air just under the skin.
    for _ in range(rng.randint(10, 26)):
        a, t = rng.uniform(0, 6.28), math.sqrt(rng.random()) * 0.82
        r = R[int(a / 6.2832 * n) % n]
        h = top + rise * max(1 - t ** 2.2, 0) ** 0.55
        blob(mats['pollen'], point(t, a, r, h + rng.uniform(-0.7, 0.2)), rng.choice((0.6, 0.8, 0.9, 1.1, 1.7)) / 100)
    for _ in range(rng.randint(1, 5)):
        a, t = rng.uniform(0, 6.28), math.sqrt(rng.random()) * 0.7
        r = R[int(a / 6.2832 * n) % n]
        h = top + rise * max(1 - t ** 2.2, 0) ** 0.55
        blob(mats['bubble'], point(t, a, r, h + 0.3), rng.choice((1.4, 2.0, 2.6, 3.4)) / 100)


_balls = {}


def blob(material, at, radius):
    if material.name not in _balls:
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        me = bpy.data.meshes.new('ball-' + material.name)
        bm.to_mesh(me)
        bm.free()
        me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
        me.materials.append(material)
        _balls[material.name] = me
    ob = bpy.data.objects.new('ball', _balls[material.name])
    ob.location = at
    ob.scale = (radius,) * 3
    bpy.context.collection.objects.link(ob)


def lump(material, at, size, seed, colour=(0.09, 0.037, 0.008), rough=0.45, sub=5):
    """A knob of torn wax."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    co = np.array([v.co for v in bm.verts])
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    a = co[:, 0] * 97 + co[:, 2] * 41
    b = co[:, 1] * 97 + co[:, 2] * 59
    n = fbm(a, b, 80, seed) + 0.12 * noise(a, b, 17, seed + 1)
    # Deep pits, so it reads as broken comb and not as a stone.
    pit = smooth(0.1, 0.5, fbm(a, b, 46, seed + 2))
    co = co * (1 + rough * n - 0.26 * pit)[:, None]
    wx, wy = warp(np.array([at[0]]), np.array([at[1]]))
    c = np.array(world(float(wx[0]), float(wy[0]), at[2]))
    v = co * (np.array(size) / 100) + c
    tint = np.clip(0.4 + noise(a, b, 40, seed + 3) - pit, 0, 1)[:, None]
    col = np.array(colour) * (1 - tint) + np.array([0.26, 0.12, 0.026]) * tint
    mesh('lump', v, faces, material, col, np.zeros((len(v), 3)))


def molten(name, material, balls, voxel, rough, seed, colour=None, glow=(0.0, 0.0, 0.0)):
    """One skin over many balls, (x, y, z, rx, ry, rz) in art px: torn wax or lying honey."""
    import bmesh
    bm = bmesh.new()
    for x, y, z, rx, ry, rz in balls:
        wx, wy = warp(np.array([x]), np.array([y]))
        c = world(float(wx[0]), float(wy[0]), z + roll_at(x, y))
        made = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        for v in made['verts']:
            v.co = (c[0] + v.co.x * rx / 100, c[1] + v.co.y * ry / 100, c[2] + v.co.z * rz / 100)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    mod = ob.modifiers.new('r', 'REMESH')
    mod.mode = 'VOXEL'
    mod.voxel_size = voxel
    got = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    out = got.to_mesh()
    V = np.array([v.co for v in out.vertices])
    N = np.array([v.normal for v in out.vertices])
    faces = [list(f.vertices) for f in out.polygons]
    bpy.data.objects.remove(ob)
    gx, gy = V[:, 0] * 100 + L.W / 2 + V[:, 2] * 37, L.H / 2 - V[:, 1] * 100 + V[:, 2] * 53
    n = fbm(gx, gy, 26, seed, 3) + 0.25 * noise(gx, gy, 6, seed + 9) - 1.3 * smooth(0.25, 0.55, noise(gx, gy, 19, seed + 2))
    V = V + N * (rough * n / 100)[:, None]
    col = None
    if colour is not None:
        k = np.clip(0.2 + 0.9 * fbm(gx, gy, 45, seed + 4) + 0.5 * n, 0, 1)[:, None]
        col = np.array(colour) * (1 - k) + np.array([0.24, 0.10, 0.020]) * k
    g = np.array(glow) * np.clip(0.3 + 1.6 * fbm(gx, gy, 30, seed + 5), 0, 1)[:, None]
    mesh(name, V, faces, material, col, g)


def flake(material, x, y, z, wide, long, seed, lean):
    """A thin torn leaf of wax hanging from (x, y): ragged, holed, the light coming through where it is thinnest."""
    nu, nv = max(8, int(wide / 1.6)), max(10, int(long / 1.6))
    u, v = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv))
    u, v = u.ravel(), v.ravel()
    gx, gy = u * wide / 2 + seed * 131.0, v * long + seed * 71.0
    taper = 0.80 * np.clip(1 - v, 0, 1) ** 0.6 + 0.20 * np.sqrt(np.clip(1 - v ** 6, 0, 1)) + 0.02
    edge = taper * (1 + 0.30 * fbm(gx, gy, 30, 63, 3))
    px = x + u * edge * wide / 2 + lean * v * v * long + 3 * noise(gx, gy, 23, 64)
    py = y - 8 + v * long * (1 + 0.12 * noise(gx, gy, 11, 65))
    pz = z + 5 * fbm(gx, gy, 34, 66, 2) + 7 * (u * u) - 9 * v
    at = np.arange(nu * nv).reshape(nv, nu)
    q = np.stack([at[:-1, :-1], at[1:, :-1], at[1:, 1:], at[:-1, 1:]], -1).reshape(-1, 4)
    holes = (fbm(gx, gy, 22, 68, 2) > 0.40) & (v > 0.15) & (v < 0.7)
    q = q[~holes[q].all(1)]
    wx, wy = warp(px, py)
    V = np.stack([(wx - L.W / 2) / 100, (L.H / 2 - wy) / 100, (pz + roll_at(x, y)) / 100], 1)
    thin = smooth(0.0, 0.45, fbm(gx, gy, 20, 69)) * smooth(0.05, 0.4, v)
    col = np.array([0.045, 0.016, 0.004]) * np.clip(0.8 + 1.2 * noise(gx, gy, 14, 70), 0.2, 2.2)[:, None]
    g = thin[:, None] * np.array([0.34, 0.11, 0.004])
    used = np.zeros(nu * nv, bool)
    used[q] = True
    new = np.cumsum(used) - 1
    mesh('flake', V[used], new[q].tolist(), material, col[used], g[used])


def torn_edge(mats):
    """Under the broken cells: a few thin leaves of wax with the light through them, a few soft dark drips of old
    honey, and Bloody's ledge."""
    rng = random.Random(8)
    for n, (x, y, wide, long) in enumerate(((96, 1030, 60, 26), (318, 1082, 74, 30), (676, 1088, 66, 24),
                                            (884, 1066, 50, 28))):
        flake(mats['wax'], x, y, -10 - rng.random() * 14, wide, long, 40 + n, rng.uniform(-0.35, 0.35))
    for x, y, long, r in ((150, 1064, 44, 7.5), (384, 1098, 62, 8.5), (728, 1094, 34, 7.0), (842, 1074, 52, 6.0)):
        # a round-ended bead: wide where it leaves the wax, a waist, a soft tip
        spun(mats['dark'], (x, y - 8, -8),
             [(0, r * 1.15), (8, r * 0.72), (18, r * 0.52), (long * 0.6, r * 0.45), (long * 0.82, r * 0.82),
              (long, r), (long + r * 0.55, r * 0.8), (long + r * 0.9, r * 0.2)], rng.uniform(0, 6))
    fx, fy = L.FEET
    shelf = []
    for k in range(22):
        x = fx - 140 + k * 12 + rng.uniform(-4, 4)
        shelf.append((x, fy + 11 + rng.uniform(-1, 1) + 5 * math.sin(k * 0.21) + rng.uniform(-2, 2), 22, rng.uniform(18, 28),
                      rng.uniform(13, 18), rng.uniform(22, 30)))
    molten('shelf', mats['wax'], shelf, 0.025, 1.6, 131, (0.065, 0.025, 0.005), (0.008, 0.003, 0.0))


def spun(material, at, profile, seed, n=64, glow=None):
    """A body of revolution about the vertical: (drop below `at`, radius) pairs, art px."""
    verts, faces = [], []
    for k, (dy, r) in enumerate(profile):
        for j in range(n):
            a = j * 2 * math.pi / n
            rr = r * (1 + 0.03 * math.sin(3 * a + seed + k * 0.3))
            verts.append(world(at[0] + math.cos(a) * rr, at[1] + dy, at[2] + math.sin(a) * rr))
    for k in range(len(profile) - 1):
        faces += [(k * n + j, k * n + (j + 1) % n, (k + 1) * n + (j + 1) % n, (k + 1) * n + j) for j in range(n)]
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple((len(profile) - 1) * n + j for j in range(n)))
    g = None
    if glow is not None:
        g = np.array([np.array(glow) * (0.15 + 1.6 * max(0.0, (profile[k][0] - 80) / 50.0) ** 1.5 * (0.6 + 0.4 * math.cos(j * 2 * math.pi / n - 4.2)))
                      for k in range(len(profile)) for j in range(n)])
    mesh('drip', verts, faces, material, None, g)


DROP_PROFILE = [(0, 15), (10, 9), (24, 4.6), (46, 3.2), (68, 3.6), (82, 7), (92, 12), (102, 15), (112, 14.5),
                (121, 11), (127, 6), (130, 1)]


def drip(mats, pendant):
    x, y = L.DRIP
    rng = random.Random(3)
    # Honey lying on the lip it runs from, sagging into the neck of the drop.
    balls = []
    for k in range(40):
        t = rng.random() - 0.5
        r = 15 * (1 - abs(2 * t)) + 6
        balls.append((x + t * 150 + rng.uniform(-5, 5), y - 30 + 20 * (1 - (2 * t) ** 2) + rng.uniform(-7, 5), 20,
                      r * 1.4, r * 0.9, r * 0.8))
    for k in range(9):
        r = 34 * (1 - k / 9.5) ** 2 + 4
        balls.append((x + 2 * math.sin(k * 0.7), y - 20 + k * 6.5, 24, r, 7, r * 0.7))
    molten('pool', mats['clear'], balls, 0.02, 1.2, 151)
    if pendant:
        spun(mats['clear'], (x, y - 6, 24), DROP_PROFILE, 1.0)


# ---------------------------------------------------------------- materials
def material(name, **bsdf):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes['Principled BSDF']
    for k, v in bsdf.items():
        n.inputs[k].default_value = v
    return m


def materials():
    mats = {}
    w = material('wax', **{'Roughness': 0.40, 'IOR': 1.45, 'Coat Weight': 0.12, 'Coat Roughness': 0.05})
    t = w.node_tree
    b = t.nodes['Principled BSDF']
    for attr, to in (('colour', 'Base Color'), ('glow', 'Emission Color')):
        a = t.nodes.new('ShaderNodeAttribute')
        a.attribute_name = attr
        t.links.new(a.outputs['Color'], b.inputs[to])
    b.inputs['Emission Strength'].default_value = 1.0
    a = t.nodes.new('ShaderNodeAttribute')
    a.attribute_name = 'colour'
    lit = t.nodes.new('ShaderNodeMapRange')
    lit.inputs['From Min'].default_value = 0.004
    lit.inputs['From Max'].default_value = 0.05
    lit.inputs['To Max'].default_value = 0.5
    t.links.new(a.outputs['Fac'], lit.inputs['Value'])
    t.links.new(lit.outputs['Result'], b.inputs['Specular IOR Level'])
    weigh = t.nodes.new('ShaderNodeMath')
    weigh.operation = 'MULTIPLY'
    weigh.inputs[1].default_value = 0.8
    t.links.new(lit.outputs['Result'], weigh.inputs[0])
    t.links.new(weigh.outputs[0], b.inputs['Coat Weight'])
    grain = t.nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 16.0
    grain.inputs['Detail'].default_value = 5.0
    geo = t.nodes.new('ShaderNodeNewGeometry')
    t.links.new(geo.outputs['Position'], grain.inputs['Vector'])
    bump = t.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45
    bump.inputs['Distance'].default_value = 0.06
    t.links.new(grain.outputs['Fac'], bump.inputs['Height'])
    t.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    mats['wax'] = w
    for name, density, colour, own in (('honey', 2.2, (1.0, 0.50, 0.02, 1), 0.035), ('clear', 0.9, (1.0, 0.62, 0.10, 1), 0.015)):
        h = material(name, **{'Base Color': (1, 0.90, 0.62, 1), 'Roughness': 0.04, 'IOR': 1.47,
                              'Transmission Weight': 1.0, 'Emission Color': (1.0, 0.36, 0.0, 1),
                              'Emission Strength': own})
        t = h.node_tree
        v = t.nodes.new('ShaderNodeVolumeAbsorption')
        v.inputs['Color'].default_value = colour
        v.inputs['Density'].default_value = density
        t.links.new(v.outputs['Volume'], t.nodes['Material Output'].inputs['Volume'])
        if name == 'honey':
            a = t.nodes.new('ShaderNodeAttribute')
            a.attribute_name = 'glow'
            t.links.new(a.outputs['Color'], t.nodes['Principled BSDF'].inputs['Emission Color'])
            t.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 1.02
            t.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value = 0.68
            t.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.55, 0.22, 0.01, 1)
        mats[name] = h
    for name, colour, strength in (('glow', (1.0, 0.44, 0.015), 1.3), ('red', (0.55, 0.0, 0.0), 2.2)):
        e = bpy.data.materials.new(name)
        e.use_nodes = True
        t = e.node_tree
        t.nodes.remove(t.nodes['Principled BSDF'])
        em = t.nodes.new('ShaderNodeEmission')
        a = t.nodes.new('ShaderNodeAttribute')
        a.attribute_name = 'glow'
        mul = t.nodes.new('ShaderNodeVectorMath')
        mul.operation = 'MULTIPLY'
        mul.inputs[1].default_value = colour
        t.links.new(a.outputs['Color'], mul.inputs[0])
        t.links.new(mul.outputs[0], em.inputs['Color'])
        em.inputs['Strength'].default_value = strength
        t.links.new(em.outputs[0], t.nodes['Material Output'].inputs['Surface'])
        mats[name] = e
    dark = material('dark', **{'Base Color': (0.16, 0.045, 0.004, 1), 'Roughness': 0.06, 'IOR': 1.47,
                               'Transmission Weight': 0.55, 'Emission Color': (0.10, 0.026, 0.0, 1),
                               'Emission Strength': 0.22, 'Coat Weight': 0.6})
    mats['dark'] = dark
    mats['bubble'] = material('bubble', **{'Roughness': 0.02, 'IOR': 0.72, 'Transmission Weight': 1.0})
    mats['pollen'] = material('pollen', **{'Base Color': (0.30, 0.10, 0.006, 1), 'Roughness': 0.6})
    return mats


# ---------------------------------------------------------------- stage
def area(name, at, to, size, power, colour):
    d = bpy.data.lights.new(name, 'AREA')
    d.size = size
    d.energy = power
    d.color = colour
    ob = bpy.data.objects.new(name, d)
    ob.location = at
    import mathutils
    ob.rotation_euler = (mathutils.Vector(to) - mathutils.Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)
    return ob


def stage(samples):
    s = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    s.world = bpy.data.worlds.new('w')
    s.world.use_nodes = True
    s.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.0, 0.0, 0.0, 1)
    cam = bpy.data.cameras.new('c')
    cam.sensor_fit = 'VERTICAL'
    cam.angle = 2 * math.atan(L.H / 200 / 48.0)
    c = bpy.data.objects.new('c', cam)
    c.location = (0, 0, 48.0)
    s.collection.objects.link(c)
    s.camera = c
    # A low warm lamp from the upper left that rakes the comb, a soft one that fills a little, an edge from the right,
    # and two small ones whose only work is the wet points on the honey.
    area('key', (-6.0, 8.0, 3.4), (-1.5, 1.6, 0), 1.8, 1100, (1.0, 0.70, 0.42))
    area('fill', (3.0, -7.0, 10.0), (0, 0, 0), 7.0, 120, (0.75, 0.55, 0.45))
    area('edge', (9.0, -2.0, 1.8), (1.0, -2.5, 0), 1.6, 650, (1.0, 0.62, 0.30))
    area('spark', (-4.5, 5.5, 6.0), (0, 0, 0), 1.0, 650, (1.0, 0.93, 0.82))
    area('crest', (-1.0, 10.0, 1.3), (1.0, 2.0, 0), 1.2, 520, (1.0, 0.74, 0.46))
    area('rimlight', (-2.0, -5.5, 1.0), (0.3, -4.8, 0.2), 0.5, 90, (1.0, 0.72, 0.36))
    area('spark2', (5.0, 2.0, 8.0), (0, 0, 0), 0.45, 110, (1.0, 0.90, 0.75))
    s.render.engine = 'CYCLES'
    y = s.cycles
    y.samples = samples
    y.use_adaptive_sampling = True
    y.adaptive_threshold = 0.015
    y.use_denoising = True
    y.max_bounces = 8
    y.transmission_bounces = 8
    y.glossy_bounces = 4
    y.diffuse_bounces = 2
    y.sample_clamp_indirect = 6.0
    y.caustics_reflective = False
    y.caustics_refractive = False
    s.render.threads_mode = 'FIXED'
    s.render.threads = 16
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y = L.W, L.H
    s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'


def render(name, box=None):
    """Writes OUT/name.png, the whole art or only `box` (x, y, w, h in art px)."""
    r = bpy.context.scene.render
    r.use_border = r.use_crop_to_border = box is not None
    if box:
        x, y, w, h = box
        r.border_min_x, r.border_max_x = x / L.W, (x + w) / L.W
        r.border_min_y, r.border_max_y = 1 - (y + h) / L.H, 1 - y / L.H
    r.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)


def build(digits, mats, window=None, extra=(), pendant=False, seed=9, honeyed=True):
    comb = Comb(digits)
    x0, x1, y0, y1 = window or (-10, L.W + 10, -10, L.H - 60)
    wax(comb, mats['wax'], x0, x1, y0, y1, honeyed)
    behind(mats['wax'])
    torn_edge(mats)
    drip(mats, pendant)
    for i in np.flatnonzero(comb.honey) if honeyed else ():
        s = comb.seeds[i]
        if x0 < s[0] < x1 and y0 < s[1] < y1:
            honey_cell(comb, i, mats, random.Random(seed + int(s[0]) * 7919 + int(s[1])))
    for i, kind in extra_cells(comb, extra):
        if kind == 'ask':
            honey_cell(comb, i, mats, random.Random(77), level=1.0, dome=9.0, emitter='red')
        else:
            honey_cell(comb, i, mats, random.Random(300 + i), level=0.7)
    return comb


def extra_cells(comb, extra):
    out = []
    if 'battery' in extra:
        out += [(i, 'battery') for i in comb.battery]
    if 'ask' in extra:
        out.append((comb.ask, 'ask'))
    return out


def main():
    stage(SAMPLES)
    mats = materials()
    if MODE == 'still':
        for k, text in enumerate(REST):
            if k:
                stage(SAMPLES)
                mats = materials()
                _balls.clear()
            build([int(c) for c in text], mats, pendant=True)
            render('still-' + text)
    elif MODE in ('patches', 'empties'):
        # One render holds a figure in every slot; the packer cuts the four apart.
        band = (0, L.PATCH_TOP, L.W, L.PATCH_H)
        for d in (int(a) for a in REST):
            stage(SAMPLES)
            mats = materials()
            _balls.clear()
            build([d] * 4, mats, window=(-10, L.W + 10, L.PATCH_TOP - 90, L.PATCH_TOP + L.PATCH_H + 90),
                  honeyed=MODE == 'patches')
            render('%s-%d' % (MODE, d), band)
    elif MODE == 'foot':
        build([None] * 4, mats, window=(-10, L.W + 10, 820, L.H - 60))
        render('foot', (0, 880, L.W, 400))
    elif MODE == 'bg':
        build([None] * 4, mats)
        render('bg')
    elif MODE == 'overlays':
        comb = build([None] * 4, mats, extra=('battery', 'ask'))
        for name, i in [('battery-%d' % k, i) for k, i in enumerate(comb.battery)] + [('ask', comb.ask)]:
            x, y = comb.seeds[i]
            render(name, (int(x) - 60, int(y + roll_at(x, y) * 0) - 60, 120, 120))
    elif MODE == 'drop':
        spun(mats['clear'], (L.DRIP[0], L.DRIP[1] - 6, 24), DROP_PROFILE, 1.0)
        render('drop', (int(L.DRIP[0]) - 30, int(L.DRIP[1]) - 10, 60, 160))


main()
