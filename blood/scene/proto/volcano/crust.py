"""The crust as a height field: pahoehoe lobes laid one over another, each with its thin skin pushed into folds by the
flow under it. Ropes follow the flow's drag (nested festoons, the middle ahead of the banks), fork and pinch out; toes
bud from the margins; a plate field has broken. `render.py` path-traces it.

    python3 -P crust.py OUT.npz [--step MILLIMETRES]
"""
import sys

import numpy as np

# The ground the camera of shaders/volcano.glsl sees, in its units (a metre or so).
X0, X1, Y0, Y1 = -0.95, 0.95, -0.95, 1.75
rng = np.random.default_rng(7)


def hash2(i, j, seed):
    h = (i.astype(np.uint32) * np.uint32(374761393)) ^ (j.astype(np.uint32) * np.uint32(668265263))
    h = (h ^ np.uint32((seed * 2246822519) & 0xffffffff)) * np.uint32(1274126177)
    h ^= h >> np.uint32(15)
    h *= np.uint32(2654435761)
    return (h >> np.uint32(8)).astype(np.float32) / np.float32(1 << 24)


def noise(x, y, seed=0):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = (x - ix).astype(np.float32), (y - iy).astype(np.float32)
    ix, iy = ix.astype(np.int64), iy.astype(np.int64)
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = hash2(ix, iy, seed), hash2(ix + 1, iy, seed)
    c, d = hash2(ix, iy + 1, seed), hash2(ix + 1, iy + 1, seed)
    return a + (b - a) * fx + (c - a + (a - b - c + d) * fx) * fy


def fbm(x, y, seed=0, octaves=4):
    s, amp, total = 0.0, 0.5, 0.0
    for o in range(octaves):
        s = s + amp * (noise(x, y, seed + o * 17) - 0.5)
        x, y = 1.6 * x + 1.2 * y, -1.2 * x + 1.6 * y
        total += amp
        amp *= 0.5
    return s / total


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cells(x, y, seed):
    """Nearest and second nearest distance of a jittered grid, and the nearest cell's number."""
    ix, iy = np.floor(x), np.floor(y)
    a = np.full(x.shape, 9.0, np.float32)
    b = a.copy()
    who = np.zeros(x.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            gx, gy = (ix + dx).astype(np.int64), (iy + dy).astype(np.int64)
            px = (ix + dx + hash2(gx, gy, seed) - x).astype(np.float32)
            py = (iy + dy + hash2(gx, gy, seed + 1) - y).astype(np.float32)
            d = np.sqrt(px * px + py * py)
            near = d < a
            b = np.where(near, a, np.minimum(b, d))
            who = np.where(near, hash2(gx, gy, seed + 2), who)
            a = np.where(near, d, a)
    return a, b, who


class Ground:
    def __init__(self, step):
        self.step = step
        self.nx, self.ny = int((X1 - X0) / step) + 1, int((Y1 - Y0) / step) + 1
        self.x, self.y = np.meshgrid(np.linspace(X0, X1, self.nx, dtype=np.float32),
                                     np.linspace(Y0, Y1, self.ny, dtype=np.float32))
        self.h = fbm(self.x * 4, self.y * 4, 3) * 0.04
        # 0 glassy skin .. 1 rough clinkery rock.
        self.rough = np.full(self.x.shape, 0.55, np.float32)
        # 0 old grey-black .. 1 fresh silver-blue glass.
        self.glass = np.zeros(self.x.shape, np.float32)
        # 0 the crease between two folds .. 1 the back of one.
        self.crest = np.full(self.x.shape, 0.5, np.float32)

    def window(self, pts, pad):
        lo, hi = pts.min(0) - pad, pts.max(0) + pad
        i0, i1 = np.clip(((np.array([lo[0], hi[0]]) - X0) / self.step).astype(int), 0, self.nx)
        j0, j1 = np.clip(((np.array([lo[1], hi[1]]) - Y0) / self.step).astype(int), 0, self.ny)
        return np.s_[j0:j1 + 1, i0:i1 + 1]


def lobe(g, path, width, thick, rope, bow, seed, wrinkle=1.0, smooth_part=0.3, glass=0.5):
    """One tongue of lava. `path` is a Bezier from where it comes to its snout; `rope` the folds' spacing."""
    p = np.array(path, np.float32)
    t = np.linspace(0, 1, 90, dtype=np.float32)[:, None]
    n = len(p) - 1
    from math import comb
    pts = sum(comb(n, k) * (1 - t) ** (n - k) * t ** k * p[k] for k in range(n + 1))
    seg = np.diff(pts, axis=0)
    length = np.linalg.norm(seg, axis=1)
    along = np.concatenate([[0], np.cumsum(length)])
    total = along[-1]
    win = g.window(pts, width * 1.8)
    x, y = g.x[win], g.y[win]
    if x.size == 0:
        return
    # The margin wanders: knots, waists and little bays.
    wx = x + width * 0.55 * fbm(x / width * 1.3, y / width * 1.3, seed) + 0.012 * fbm(x * 22, y * 22, seed + 1)
    wy = y + width * 0.55 * fbm(x / width * 1.3, y / width * 1.3, seed + 2) + 0.012 * fbm(x * 22, y * 22, seed + 3)
    best = np.full(x.shape, 9e9, np.float32)
    s = np.zeros(x.shape, np.float32)
    side = np.zeros(x.shape, np.float32)
    for k in range(len(seg)):
        ax, ay = pts[k]
        dx, dy = seg[k]
        u = np.clip(((wx - ax) * dx + (wy - ay) * dy) / max(length[k] ** 2, 1e-9), 0, 1)
        ox, oy = wx - ax - u * dx, wy - ay - u * dy
        d = ox * ox + oy * oy
        near = d < best
        best = np.where(near, d, best)
        s = np.where(near, along[k] + u * length[k], s)
        side = np.where(near, np.sign(ox * dy - oy * dx), side)
    r = np.sqrt(best)
    # Narrow where it starts, swollen at the snout.
    w = width * (0.55 + 0.45 * smooth(0.0, 0.45 * total, s) + 0.18 * np.sin(s / total * 7 + seed))
    v = r / w
    inside = v < 1.0
    if not inside.any():
        return
    across = r * side
    vv = np.clip(v, 0, 1)

    # The skin's own coordinate: dragged ahead down the middle, so every fold is an arc.
    u = s + bow * (np.clip(1 - vv ** 2, 0, 1) - 1)
    u = u + rope * 1.9 * fbm(across / (rope * 5), s / (rope * 7), seed + 4) + rope * 0.55 * fbm(across / rope / 1.4, s / rope / 2, seed + 5)
    # Spacing: the folds crowd and open out.
    phase = u / rope + 2.6 * fbm(u / (rope * 4.5), across / (rope * 14), seed + 6)
    # Forks: each of these starts one fold more on one side of it than on the other.
    r2 = np.random.default_rng(seed)
    for _ in range(int(total * width / (rope * rope * 7)) + 2):
        qs, qt = r2.uniform(0, total), r2.uniform(-width, width)
        sign = r2.choice([-1.0, 1.0])
        phase = phase + sign * np.arctan2((across - qt) * 0.55, s - qs) / (2 * np.pi)
    f = phase - np.floor(phase)
    f = f ** 1.2
    # A rolled fold: a full round back, a narrow tight crease between.
    roll = np.clip(1 - np.abs(2 * f - 1) ** 1.9, 0, 1) ** 0.72
    # Folds swell, pinch and die out; some stretches of skin never folded.
    amp = np.clip(0.75 + 1.6 * fbm(across / (rope * 3.3), u / (rope * 1.3), seed + 7), 0.05, 1.5)
    calm = smooth(smooth_part - 0.5 - 0.1, smooth_part - 0.5 + 0.1, fbm(x / width * 1.1, y / width * 1.1, seed + 8) * 1.6)
    amp = amp * calm * (1 - smooth(0.72, 0.97, vv)) * smooth(0.0, 0.12 * total, s)
    folds = rope * 0.46 * roll * amp
    # Knots and waists along a single fold.
    folds *= np.clip(1.0 + 1.3 * fbm(across / rope * 0.8, u / rope * 1.2, seed + 16), 0.4, 1.7)
    # A second, finer folding riding on the first, and hairline wrinkles in the same sense.
    f2 = phase * 3.3 + 1.4 * fbm(across / rope * 0.9, u / rope * 0.9, seed + 9)
    folds += rope * 0.055 * wrinkle * (1 - np.abs(2 * (f2 - np.floor(f2)) - 1) ** 1.6) * np.clip(0.5 + 2 * fbm(across / rope, u / rope, seed + 10), 0, 1)
    f4 = phase * 8.7 + 2.0 * fbm(across / rope * 2.1, u / rope * 2.1, seed + 17)
    folds += rope * 0.016 * wrinkle * (1 - np.abs(2 * (f4 - np.floor(f4)) - 1))
    f3 = u / 0.0075 + 2.5 * fbm(across / 0.02, u / 0.02, seed + 11)
    folds += 0.0005 * wrinkle * (1 - np.abs(2 * (f3 - np.floor(f3)) - 1)) * np.clip(0.3 + 2.5 * fbm(across / 0.05, u / 0.05, seed + 12), 0, 1)

    # The body: a rounded tongue standing proud of what it ran over, with a rolled edge.
    dome = np.clip(1 - vv ** 2.6, 0, 1) ** 0.5
    under = g.h[win]
    # What it covers it follows only broadly.
    k = max(int(0.06 / g.step), 1)
    broad = box(box(under, k), k)
    z = broad + thick * dome + folds * (0.3 + 0.7 * dome) + 0.006 * fbm(x * 14, y * 14, seed + 13)
    edge = inside & (z > under - 0.004)
    take = edge & (vv < 0.999)
    g.h[win] = np.where(take, z, under)
    g.crest[win] = np.where(take, 0.5 + (roll - 0.55) * np.clip(amp, 0, 1), g.crest[win])
    g.glass[win] = np.where(take, glass * np.clip(0.6 + 2.0 * fbm(x * 9, y * 9, seed + 14), 0, 1), g.glass[win])
    g.rough[win] = np.where(take, 0.30 + 0.25 * (1 - amp.clip(0, 1)) * 0.3 + 0.55 * np.clip(fbm(x * 7, y * 7, seed + 15) * 2.4, 0, 1), g.rough[win])


def box(a, k):
    """Mean over (2k+1) squared, edges held."""
    for axis in (0, 1):
        pad = [(k + 1, k) if i == axis else (0, 0) for i in range(2)]
        c = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis, dtype=np.float64)
        n = a.shape[axis]
        a = (np.take(c, range(2 * k + 1, 2 * k + 1 + n), axis) - np.take(c, range(n), axis)) / (2 * k + 1)
    return a.astype(np.float32)


def slabs(g, cx, cy, rx, ry, size, seed):
    """A crust that cooled, then was broken up and tipped by what moved under it."""
    x, y = g.x, g.y
    d = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) + 0.9 * fbm(x * 8, y * 8, seed)
    m = d < 1.0
    if not m.any():
        return
    xs = x[m] + 0.6 * size * fbm(x[m] / size, y[m] / size, seed + 1)
    ys = y[m] + 0.6 * size * fbm(x[m] / size, y[m] / size, seed + 2)
    a, b, who = cells(xs / size, ys / size, seed + 3)
    gap = (b - a) * size
    lift = (who - 0.45) * 0.028
    tx = (np.mod(who * 7.31, 1) - 0.5) * 0.45
    ty = (np.mod(who * 3.77, 1) - 0.5) * 0.45
    local = (np.mod(xs / size, 1) - 0.5) * tx + (np.mod(ys / size, 1) - 0.5) * ty
    face = lift + local * size * 0.6 + 0.008 * fbm(xs * 40, ys * 40, seed + 4)
    z = g.h[m] + 0.010 + face * smooth(0.0, 0.006, gap) - 0.016 * (1 - smooth(0.0, 0.009, gap))
    k = smooth(1.0, 0.82, d[m])
    g.h[m] = g.h[m] * (1 - k) + z * k
    g.rough[m] = np.where(k > 0.5, 0.75, g.rough[m])
    g.glass[m] *= 1 - 0.7 * k


def toes(g, x, y, heading, count, size, seed):
    r = np.random.default_rng(seed)
    for i in range(count):
        a = heading + r.uniform(-0.9, 0.9)
        sx, sy = x + r.uniform(-1.6, 1.6) * size, y + r.uniform(-0.8, 0.8) * size
        ln = size * r.uniform(1.3, 2.8)
        bend = a + r.uniform(-0.8, 0.8)
        mid = (sx + np.cos(a) * ln * 0.5, sy + np.sin(a) * ln * 0.5)
        end = (mid[0] + np.cos(bend) * ln * 0.5, mid[1] + np.sin(bend) * ln * 0.5)
        lobe(g, [(sx, sy), mid, end], size * r.uniform(0.35, 0.75), size * r.uniform(0.2, 0.38), size * r.uniform(0.11, 0.2),
             size * 0.4, seed + 31 * i, wrinkle=1.0, smooth_part=0.62, glass=0.9)


def build(step):
    g = Ground(step)
    # Old ground at the back: broad low flows and broken plates.
    lobe(g, [(-1.1, 1.3), (-0.3, 1.0), (0.5, 1.35), (1.1, 1.15)], 0.34, 0.07, 0.075, 0.22, 11, smooth_part=0.25, glass=0.2)
    slabs(g, -0.45, 0.95, 0.5, 0.35, 0.11, 12)
    slabs(g, 0.75, 0.75, 0.35, 0.4, 0.085, 13)
    lobe(g, [(1.1, 0.95), (0.55, 0.6), (0.0, 0.66), (-0.45, 0.45)], 0.19, 0.055, 0.042, 0.16, 21, glass=0.35)
    # The sheet the time is broken into: two tongues meeting, their folds crossing the screen at a slant.
    lobe(g, [(-1.15, 0.7), (-0.6, 0.35), (-0.25, 0.05), (0.15, -0.12)], 0.33, 0.045, 0.05, 0.24, 31, smooth_part=0.18)
    lobe(g, [(1.2, 0.45), (0.75, 0.2), (0.45, -0.05), (0.18, -0.22)], 0.27, 0.052, 0.038, 0.19, 41, smooth_part=0.3)
    # A narrow tongue forced between them.
    lobe(g, [(0.12, 0.62), (-0.02, 0.36), (0.1, 0.2), (0.04, 0.02)], 0.10, 0.04, 0.022, 0.09, 51, glass=0.7)
    toes(g, -0.62, 0.38, -1.2, 4, 0.085, 61)
    # The foreground: the great ropy lobe coming toward us and to the left, and what spills over it.
    lobe(g, [(0.75, 0.0), (0.3, -0.25), (-0.05, -0.38), (-0.5, -0.72)], 0.31, 0.06, 0.047, 0.27, 71, smooth_part=0.12, glass=0.55)
    lobe(g, [(-0.95, -0.05), (-0.55, -0.22), (-0.4, -0.4), (-0.22, -0.52)], 0.17, 0.05, 0.028, 0.13, 81, smooth_part=0.3, glass=0.6)
    toes(g, -0.2, -0.55, -1.9, 3, 0.09, 91)
    slabs(g, 0.62, -0.55, 0.28, 0.25, 0.075, 14)
    lobe(g, [(0.95, -0.2), (0.6, -0.33), (0.42, -0.45), (0.30, -0.62)], 0.12, 0.05, 0.024, 0.1, 101, glass=0.85)
    toes(g, 0.36, -0.62, -2.2, 3, 0.07, 111)
    # Blisters and clinker: grain that no fold explains.
    g.h += 0.0024 * fbm(g.x * 75, g.y * 75, 201) + 0.0045 * fbm(g.x * 24, g.y * 24, 202) * g.rough
    a, b, who = cells(g.x / 0.11 + fbm(g.x * 12, g.y * 12, 203), g.y / 0.11 + fbm(g.x * 12, g.y * 12, 204), 205)
    # Cooling cracks across the skin, here and there.
    crack = (1 - smooth(0.0, 0.022, b - a)) * smooth(0.02, 0.2, fbm(g.x * 6, g.y * 6, 206))
    g.h -= 0.006 * crack
    return g


if __name__ == '__main__':
    step = float(sys.argv[sys.argv.index('--step') + 1]) / 1000 if '--step' in sys.argv else 0.0014
    g = build(step)
    np.savez(sys.argv[1], h=g.h.astype(np.float32), rough=g.rough.astype(np.float32), crest=g.crest.astype(np.float32), glass=g.glass.astype(np.float32),
             extent=np.array([X0, X1, Y0, Y1], np.float32))
    print(g.h.shape, float(g.h.min()), float(g.h.max()))
