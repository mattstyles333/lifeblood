"""Modelled leaves for jungle_scene.py: a smooth curve for an outline, veins in relief, and our own vein maps.

A leaf lives in its own flat coordinates: x from the stalk (0) to the tip (1) along the midrib, y across, both in leaf
lengths. `outline` is a signed distance (inside > 0), cut into a mesh by marching triangles so no edge is ever stepped;
`vein_lines` are polylines, painted once into a texture and also raised out of the mesh."""
import math, random
import numpy as np

N = 1024
X0, X1 = -0.2, 1.04


def curve(points):
    """Smooth (Catmull-Rom) through (x, value) points, as a function on arrays."""
    px, pv = np.array([p[0] for p in points]), np.array([p[1] for p in points])
    m = np.gradient(pv, px)

    def f(x):
        i = np.clip(np.searchsorted(px, x, 'right') - 1, 0, len(px) - 2)
        h = px[i + 1] - px[i]
        t = np.clip((x - px[i]) / h, 0, 1)
        t2, t3 = t * t, t * t * t
        return ((2 * t3 - 3 * t2 + 1) * pv[i] + (t3 - 2 * t2 + t) * h * m[i]
                + (-2 * t3 + 3 * t2) * pv[i + 1] + (t3 - t2) * h * m[i + 1])
    return f


# half width over length. The long thin end is the drip tip.
PROFILES = {
    'ovate': [(0, 0.0), (0.012, 0.09), (0.07, 0.215), (0.2, 0.31), (0.37, 0.325), (0.55, 0.27), (0.72, 0.17), (0.84, 0.077),
              (0.9, 0.031), (0.95, 0.017), (1.0, 0.0)],
    'long': [(0, 0.0), (0.02, 0.05), (0.12, 0.15), (0.3, 0.205), (0.48, 0.2), (0.66, 0.15), (0.82, 0.07), (0.92, 0.022), (1.0, 0.0)],
    'heart': [(-0.17, 0.0), (-0.15, 0.13), (-0.09, 0.27), (0.04, 0.39), (0.2, 0.405), (0.38, 0.34), (0.56, 0.23), (0.72, 0.125),
              (0.83, 0.055), (0.9, 0.022), (1.0, 0.0)],
    'monstera': [(-0.11, 0.0), (-0.09, 0.19), (-0.02, 0.36), (0.14, 0.465), (0.34, 0.49), (0.54, 0.445), (0.72, 0.34),
                 (0.86, 0.19), (0.94, 0.07), (1.0, 0.0)],
    'leaflet': [(0, 0.0), (0.03, 0.05), (0.15, 0.115), (0.4, 0.12), (0.65, 0.082), (0.85, 0.036), (1.0, 0.0)],
}


class Shape:
    """One species of leaf drawn once: outline, veins, slits and holes, and the maps the shader reads."""

    def __init__(self, kind, seed=0, slits=0, holes=0, lop=0.06, uneven=False):
        rng = random.Random(seed)
        self.kind, self.seed = kind, seed
        self.uneven = uneven
        self.h = curve(PROFILES[kind])
        self.lop = (1 + rng.uniform(-lop, lop), 1 + rng.uniform(-lop, lop))
        self.xmin = PROFILES[kind][0][0]
        self.ymax = float(self.h(np.linspace(self.xmin, 1, 400)).max()) * (1 + lop) + 0.02
        self.lines = []  # (points (n, 2), half width at start, at end, major)
        self.cuts = []  # slits and ovals taken out
        self.veins(rng)
        if slits or holes:
            self.pierce(rng, slits, holes)
        self.maps = None

    def half(self, x, sign):
        lobes = 1
        if self.kind == 'leaflet':  # a fern's pinna: rounded lobes down both margins
            lobes = 0.62 + 0.38 * np.abs(np.sin(x * np.pi * 10 + 0.4)) ** 0.45
        return np.maximum(self.h(x), 0) * lobes * np.where(sign > 0, self.lop[0], self.lop[1])

    def veins(self, rng):
        mid = np.array([[x, 0.012 * math.sin(x * 3.1 + self.seed)] for x in np.linspace(min(self.xmin * 0.1, 0), 0.985, 60)])
        self.mid = mid
        self.lines.append((mid, 0.014 if self.kind != 'leaflet' else 0.008, 0.0015, True))
        n = {'ovate': 7, 'long': 9, 'heart': 5, 'monstera': 8, 'leaflet': 9}[self.kind]
        self.sec = {-1: [], 1: []}
        for sign in (-1, 1):
            for i in range(n):
                q = (i + (0.15 if sign > 0 else 0.55)) / n
                if self.kind == 'heart':  # fan from the stalk, bending to the tip
                    start = np.array([0.0 + 0.55 * max(q - 0.4, 0) ** 1.2, 0.0])
                    ang = math.radians(132 - 98 * min(q * 1.5, 1) + rng.uniform(-5, 5))
                else:
                    start = np.array([0.02 + 0.82 * q ** 1.05 + rng.uniform(-0.015, 0.015), 0.0])
                    ang = math.radians((74 if self.kind == 'monstera' else 70) - 28 * q + rng.uniform(-5, 5))
                pts, p, step = [start.copy()], start.copy(), 0.014
                for k in range(90):
                    p = p + step * np.array([math.cos(ang), sign * (math.sin(ang) + 0.11 * math.sin(k * 0.55 + i * 2.3))])
                    pts.append(p.copy())
                    ang = max(ang - math.radians(1.9 if self.kind != 'monstera' else 0.9), math.radians(6))
                    if abs(p[1]) > self.half(p[0], sign) * 0.93 or p[0] > 0.97:
                        break
                pts = np.array(pts)
                self.sec[sign].append(pts)
                w = 0.0046 * (1 - 0.45 * q)
                self.lines.append((pts, w, 0.0005, False))

    def pierce(self, rng, slits, holes):
        """Monstera's: slits follow the side veins out past the margin, uneven and rounded at the lobes' tips; holes
        of different sizes sit close to the midrib."""
        def between(sign, i):
            a, b = self.sec[sign][i], self.sec[sign][i + 1]
            m = min(len(a), len(b))
            return (a[:m] + b[:m]) / 2
        self.slit = {-1: [], 1: []}
        gaps = [(s, i) for s in (-1, 1) for i in range(0, len(self.sec[s]) - 1)]
        rng.shuffle(gaps)
        chosen = gaps[:slits]
        deep = {}
        for sign, i in chosen:
            line = between(sign, i)
            inner = rng.choice((0.2, 0.34, 0.45, 0.6, 0.72)) + rng.uniform(-0.07, 0.07)
            if self.uneven:  # some slits bite to the midrib's side, some only nick the margin
                inner = (0.14, 0.82, 0.45, 0.9, 0.25, 0.68, 0.55)[len(deep) % 7]
            deep[(sign, i)] = inner
            line = line[int((len(line) - 1) * inner):]
            d = line[-1] - line[max(len(line) - 5, 0)]
            d = d / max(np.linalg.norm(d), 1e-6)
            line = np.vstack([line, line[-1] + d * 0.08 + [0.015, 0], line[-1] + d * 0.2 + [0.05, 0]])
            ends = rng.uniform(0.002, 0.007), rng.uniform(0.018, 0.052)
            if self.uneven:
                ends = ends[0], (0.022, 0.07, 0.008, 0.035, 0.085, 0.012, 0.05)[(len(deep) - 1) % 7]
            self.cuts.append(('slit', line, *ends))
            self.slit[sign].append(line)
        rng.shuffle(gaps)
        made = 0
        for sign, i in gaps:
            if made >= holes:
                break
            if deep.get((sign, i), 1) < 0.34:
                continue
            line = between(sign, i)
            k = min(int((len(line) - 1) * rng.uniform(0.09, 0.2)), len(line) - 4)
            c, d = line[k], line[k + 3] - line[k]
            ra = rng.choice((0.014, 0.024, 0.038, 0.056)) * rng.uniform(0.85, 1.15)
            self.cuts.append(('oval', c, d / np.linalg.norm(d), ra, ra * rng.uniform(0.28, 0.45)))
            made += 1

    def lobe(self, x, y):
        """Which lobe a place lies in, as (number, side)."""
        side = np.where(y > 0, 1, -1)
        n = np.zeros(x.shape, int)
        for s in (-1, 1):
            for line in getattr(self, 'slit', {}).get(s, []):
                ay = np.abs(line[:, 1])
                order = np.argsort(ay)
                at = np.interp(np.abs(y), ay[order], line[order, 0])
                n += ((side == s) & (x > at)).astype(int)
        return n, side

    def rib(self, x, y):
        """Distance to the nearest vein."""
        d = np.full(x.shape, 9.0)
        for pts, _, _, mid in self.lines:
            for k in range(0, len(pts) - 1, 3):
                a, b = pts[k], pts[min(k + 3, len(pts) - 1)]
                v = b - a
                t = np.clip(((x - a[0]) * v[0] + (y - a[1]) * v[1]) / max(v @ v, 1e-12), 0, 1)
                d = np.minimum(d, np.hypot(x - a[0] - v[0] * t, y - a[1] - v[1] * t) * (0.6 if mid else 1))
        return d

    def sdf(self, x, y):
        h = self.half(x, np.sign(y))
        f = h - np.abs(y)
        f = np.where((x < self.xmin) | (x > 1), -0.01, f)
        if self.xmin < 0:  # the notch where the stalk goes in
            f = np.minimum(f, np.abs(y) - (-x) * 0.55 + 0.004)
        for c in self.cuts:
            if c[0] == 'slit':
                _, line, w0, w1 = c
                g = np.full(np.shape(x), 9.0)
                n = len(line) - 1
                for k in range(0, n, 2):
                    a, b = line[k], line[min(k + 2, n)]
                    d = b - a
                    t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / max(d @ d, 1e-12), 0, 1)
                    u = np.clip((k + t * 2) / n, 0, 1)
                    g = np.minimum(g, np.hypot(x - a[0] - d[0] * t, y - a[1] - d[1] * t) - (w0 + (w1 - w0) * u ** 1.7))
                r = 0.05  # a smooth meet rounds the lobes' corners
                f = np.minimum(f, g) - np.maximum(r - np.abs(f - g), 0) ** 2 / (4 * r)
            else:
                _, p, d, ra, rb = c
                u = (x - p[0]) * d[0] + (y - p[1]) * d[1]
                v = -(x - p[0]) * d[1] + (y - p[1]) * d[0]
                f = np.minimum(f, (np.hypot(u / ra, v / rb) - 1) * rb)
        return f

    def mesh(self, step=0.0065):
        """(points (n, 2), faces, boundary edges)."""
        nx = int((X1 - self.xmin) / step) + 4
        ny = int(2 * self.ymax / step) + 4
        gx = self.xmin - 2 * step + np.arange(nx) * step
        gy = -self.ymax - 2 * step + np.arange(ny) * step
        X, Y = np.meshgrid(gx, gy, indexing='ij')
        F = self.sdf(X, Y)
        F = np.where(np.abs(F) < 1e-6, 1e-6, F)
        pts, ids, faces = [], {}, []

        def grid(i, j):
            k = (i, j)
            if k not in ids:
                ids[k] = len(pts)
                pts.append((X[i, j], Y[i, j]))
            return ids[k]
        cross = set()

        def edge(a, b):
            k = (a, b) if a < b else (b, a)
            if k not in ids:
                t = F[k[0]] / (F[k[0]] - F[k[1]])
                ids[k] = len(pts)
                cross.add(len(pts))
                pts.append((X[k[0]] + (X[k[1]] - X[k[0]]) * t, Y[k[0]] + (Y[k[1]] - Y[k[0]]) * t))
            return ids[k]
        pos = F > 0
        for i in range(nx - 1):
            for j in range(ny - 1):
                if not (pos[i, j] or pos[i + 1, j] or pos[i, j + 1] or pos[i + 1, j + 1]):
                    continue
                for tri in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))):
                    poly = []
                    for k in range(3):
                        a, b = tri[k], tri[(k + 1) % 3]
                        if pos[a]:
                            poly.append(grid(*a))
                        if pos[a] != pos[b]:
                            poly.append(edge(a, b))
                    if len(poly) > 2:
                        faces.append(poly)
        border = []
        for f in faces:
            for k in range(len(f)):
                a, b = f[k], f[(k + 1) % len(f)]
                if a in cross and b in cross:
                    border.append((a, b))
        return np.array(pts), faces, border

    def uv(self, x, y):
        return (x - X0) / (X1 - X0), 0.5 + y / (2 * self.ymax)

    def paint(self):
        """major vein, fine net, height and cell tone, as (N, N, 4)."""
        if self.maps is not None:
            return self.maps
        xs = np.linspace(X0, X1, N)
        ys = np.linspace(-self.ymax, self.ymax, N)
        sx, sy = xs[1] - xs[0], ys[1] - ys[0]
        major = np.zeros((N, N), np.float32)  # [y, x]
        relief = np.zeros((N, N), np.float32)
        for pts, w0, w1, mid in self.lines:
            s = np.linspace(0, 1, len(pts))
            for k in range(len(pts) - 1):
                a, b = pts[k], pts[k + 1]
                w = w0 + (w1 - w0) * s[k]
                pad = w * 4
                i0, i1 = np.searchsorted(xs, [min(a[0], b[0]) - pad, max(a[0], b[0]) + pad])
                j0, j1 = np.searchsorted(ys, [min(a[1], b[1]) - pad, max(a[1], b[1]) + pad])
                if i1 <= i0 or j1 <= j0:
                    continue
                X, Y = np.meshgrid(xs[i0:i1], ys[j0:j1])
                d = b - a
                t = np.clip(((X - a[0]) * d[0] + (Y - a[1]) * d[1]) / max(d @ d, 1e-12), 0, 1)
                r = np.hypot(X - a[0] - d[0] * t, Y - a[1] - d[1] * t)
                q = min(max((s[k] - 0.35) / 0.55, 0), 1)
                fade = 1.0 if mid else 0.75 * (1 - q * q * (3 - 2 * q))  # side veins die before the edge
                np.maximum(major[j0:j1, i0:i1], np.clip(1.5 - r / w, 0, 1) * fade, out=major[j0:j1, i0:i1])
                amp = min(w / 0.008, 1) * (1.0 if mid else 0.6 * fade)
                np.maximum(relief[j0:j1, i0:i1], np.exp(-(r / (w * 2.4)) ** 2) * amp, out=relief[j0:j1, i0:i1])
        X, Y = np.meshgrid(xs, ys)
        rng = np.random.default_rng(self.seed + 7)

        def cells(size, warp):
            """Worley borders: 1 on the net, 0 inside a cell; and a tone per cell."""
            wx = X + warp * np.sin(Y * 37 + X * 11) + warp * np.sin(Y * 91)
            wy = Y + warp * np.sin(X * 43 - Y * 13) + warp * np.sin(X * 83)
            u, v = wx / size, wy / size
            iu, iv = np.floor(u).astype(int), np.floor(v).astype(int)
            jit = rng.random((257, 257, 3)).astype(np.float32)
            d1 = np.full(X.shape, 9.0, np.float32)
            d2 = d1.copy()
            tone = np.zeros(X.shape, np.float32)
            for du in (-1, 0, 1):
                for dv in (-1, 0, 1):
                    a, b = iu + du, iv + dv
                    j = jit[a % 257, b % 257]
                    d = np.hypot(a + j[..., 0] - u, b + j[..., 1] - v).astype(np.float32)
                    near = d < d1
                    d2 = np.where(near, d1, np.minimum(d2, d))
                    tone = np.where(near, j[..., 2], tone)
                    d1 = np.where(near, d, d1)
            return d2 - d1, tone
        e1, tone = cells(0.055, 0.006)
        e2, tone2 = cells(0.017, 0.002)
        net = np.maximum(np.clip(1 - e1 / 0.12, 0, 1) * 0.9, np.clip(1 - e2 / 0.16, 0, 1) * 0.45)
        height = -relief + 0.10 * net - 0.07 * np.clip(e1, 0, 0.6)
        self.maps = np.stack([major, net.astype(np.float32), height.astype(np.float32), 0.6 * tone + 0.4 * tone2], -1).astype(np.float32)
        self.relief = relief
        return self.maps

    def sample(self, x, y):
        self.paint()
        u, v = self.uv(x, y)
        i = np.clip((u * (N - 1)).astype(int), 0, N - 1)
        j = np.clip((v * (N - 1)).astype(int), 0, N - 1)
        return self.relief[j, i]
