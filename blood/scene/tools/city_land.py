"""City's land by night, made here: the coast, the streets and every lamp, seen from an aeroplane. No map data.

    python3 -P tools/city_land.py BAKE

Places are art px of a 1080 x 2340 window, y down. The ground is a plane under a camera whose horizon stands 260 px
above the window: streets are laid out on the ground and seen in perspective, so what is higher is further, smaller,
closer together and hazier. Every lamp is a point of light one px sharp, their brightness spread over more than two
powers of ten; only the few very bright ones get a halo, and thick places a faint warm glow. Writes into BAKE: `ground.npy` (linear
light, the canvas), `aux.npy` (how much of a place is outer suburb, the land's tone for the blue hour), `digits.npy`
(each figure in each place, light and the order its blocks switch in), and `roads.json`."""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent

# The canvas: art px -60..1140 across, -40..1160 down.
LEFT, TOP, W, H = -60, -40, 1200, 1200
# Figures: each place's middle, their middle down, their size, and the cell each is baked in.
PLACES = [138.0, 350.0, 730.0, 942.0]
MID_V, DIGIT_W, DIGIT_H = 568.0, 166.0, 290.0
CELL_W, CELL_H = 250, 380
COLON = [(540.0, 514.0), (536.0, 633.0)]
HORIZON, FOCAL = -260.0, 1380.0
HEIGHT = MID_V - HORIZON  # of the eye over the ground; one unit of ground is one px across at the figures
BEACON = (668.0, 232.0)
# The window's lower edge, art px: tools/city_scene.py sweeps the frame along it, tools/city_pack.py covers below it.
RIM = [(-160, 850), (-40, 990), (110, 1072), (300, 1112), (520, 1110), (720, 1072), (880, 996), (1010, 890), (1130, 752), (1230, 600)]

SODIUM = np.array((1.00, 0.47, 0.11))
WARM = np.array((1.00, 0.70, 0.40))
COOL = np.array((0.80, 0.89, 1.00))
GREEN = np.array((0.25, 1.00, 0.55))
BLUE = np.array((0.25, 0.45, 1.00))


def world(u, v):
    k = np.maximum(v - HORIZON, 60.0)
    return (u - 540.0) * HEIGHT / k, FOCAL * HEIGHT / k


def screen(x, z):
    v = FOCAL * HEIGHT / z + HORIZON
    return 540.0 + x * (v - HORIZON) / HEIGHT, v


def scale_at(v):
    """Screen px per unit of ground across, over the same at the figures."""
    return (v - HORIZON) / (MID_V - HORIZON)


class Noise:
    def __init__(self, seed, size=256):
        self.t = np.random.default_rng(seed).random((size, size))
        self.n = size

    def __call__(self, x, y):
        x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
        i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        a, b = x - i, y - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        t, n = self.t, self.n
        return ((t[j % n, i % n] * (1 - a) + t[j % n, (i + 1) % n] * a) * (1 - b)
                + (t[(j + 1) % n, i % n] * (1 - a) + t[(j + 1) % n, (i + 1) % n] * a) * b)


def fbm(noise, x, y, octaves=4):
    out, amp, f, total = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        out = out + amp * noise(x * f + 17.0 * o, y * f + 31.0 * o)
        total += amp
        amp *= 0.55
        f *= 2.03
    return out / total


class Lamps:
    """Points of light: place (art px), colour, energy."""

    def __init__(self):
        self.u, self.v, self.c, self.e, self.tag = [], [], [], [], []

    def add(self, u, v, colour, energy, tag=0.0):
        u = np.atleast_1d(np.asarray(u, np.float64))
        n = len(u)
        if n == 0:
            return
        self.u.append(u)
        self.v.append(np.broadcast_to(np.asarray(v, np.float64), n).copy())
        self.c.append(np.broadcast_to(np.asarray(colour, np.float64), (n, 3)).copy())
        self.e.append(np.broadcast_to(np.asarray(energy, np.float64), n).copy())
        self.tag.append(np.broadcast_to(np.asarray(tag, np.float64), n).copy())

    def all(self):
        return tuple(np.concatenate(a) for a in (self.u, self.v, self.c, self.e, self.tag))


def splat(u, v, c, e, w, h, left, top):
    """Lamps onto a linear buffer, each over the pixels round it, drawn to the nearest one so they stay sharp."""
    out = np.zeros((h, w, 3))
    x, y = u - left - 0.5, v - top - 0.5
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    a, b = np.clip((x - i - 0.5) * 2.2 + 0.5, 0, 1), np.clip((y - j - 0.5) * 2.2 + 0.5, 0, 1)
    flat = out.reshape(-1, 3)
    for di, dj, k in ((0, 0, (1 - a) * (1 - b)), (1, 0, a * (1 - b)), (0, 1, (1 - a) * b), (1, 1, a * b)):
        ii, jj = i + di, j + dj
        ok = (ii >= 0) & (ii < w) & (jj >= 0) & (jj < h)
        np.add.at(flat, jj[ok] * w + ii[ok], c[ok] * (e[ok] * k[ok])[:, None])
    return out


def blur(img, sigma):
    """A gaussian, by the transform; the edges are padded with nothing."""
    pad = int(sigma * 3) + 2
    h, w = img.shape[:2]
    H2, W2 = h + 2 * pad, w + 2 * pad
    fy = np.fft.fftfreq(H2)[:, None]
    fx = np.fft.rfftfreq(W2)[None, :]
    g = np.exp(-2.0 * (math.pi * sigma) ** 2 * (fx * fx + fy * fy))
    planes = img if img.ndim == 3 else img[..., None]
    out = np.zeros_like(planes)
    for k in range(planes.shape[2]):
        big = np.zeros((H2, W2))
        big[pad:pad + h, pad:pad + w] = planes[..., k]
        out[..., k] = np.fft.irfft2(np.fft.rfft2(big) * g, s=(H2, W2))[pad:pad + h, pad:pad + w]
    out = np.maximum(out, 0.0)
    return out if img.ndim == 3 else out[..., 0]


def lens(points, glow=0.035):
    """What the camera makes of the points: nearly sharp, the bright ones bloom, thick places glow warm in the haze."""
    hot = np.maximum(points - 1.3, 0.0)
    haze = np.maximum(blur(points, 11.0).sum(-1) / 3.0 - 0.012, 0.0)
    return (points + blur(points, 0.9) * 0.10 + blur(hot, 2.2) * 0.55 + blur(hot, 7.0) * 0.30
            + haze[..., None] * glow * np.array((1.0, 0.66, 0.36)) * 3.0)


# ---- lines on the ground ----

def spline(pts, step=1.0):
    """Catmull-Rom through art-px points, sampled about every `step` px: (n, 2) and the length along."""
    p = np.array(pts, np.float64)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        n = max(int(np.linalg.norm(p2 - p1) / step), 2)
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2:-1])
    q = np.vstack(out)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    return q, s


def along(q, s, at):
    """Places and unit directions at lengths `at`."""
    x, y = np.interp(at, s, q[:, 0]), np.interp(at, s, q[:, 1])
    dx = np.interp(np.minimum(at + 2, s[-1]), s, q[:, 0]) - np.interp(np.maximum(at - 2, 0), s, q[:, 0])
    dy = np.interp(np.minimum(at + 2, s[-1]), s, q[:, 1]) - np.interp(np.maximum(at - 2, 0), s, q[:, 1])
    n = np.maximum(np.hypot(dx, dy), 1e-6)
    return x, y, dx / n, dy / n


# ---- the coast ----

FAR_SHORE = [(-80, -60), (190, -30), (330, 75), (430, 150), (520, 170), (640, 128), (760, 150), (880, 120), (980, 170), (1160, 190)]
NEAR_SHORE = [(-80, 90), (140, 130), (300, 205), (420, 235), (520, 290), (590, 300), (690, 296), (770, 345), (900, 362), (1000, 405), (1160, 430)]
ISLAND = (905.0, 232.0, 62.0, 24.0)
wob = Noise(5)


def shore(line, u):
    q, _ = spline(line, 4.0)
    order = np.argsort(q[:, 0])
    base = np.interp(u, q[order, 0], q[order, 1])
    return base + (fbm(wob, np.asarray(u) / 46.0, 0.3, 5) - 0.5) * 46.0


def water(u, v):
    u, v = np.asarray(u, np.float64), np.asarray(v, np.float64)
    bay = (v > shore(FAR_SHORE, u)) & (v < shore(NEAR_SHORE, u + 3.0))
    cx, cy, rx, ry = ISLAND
    ragged = (fbm(wob, u / 17.0, v / 9.0) - 0.5) * 1.2
    isle = ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2 + ragged < 1.0
    return bay & ~isle


parks = Noise(11)
patch = Noise(23)


def park(u, v):
    """True where nothing is built: woods, fields, lakes."""
    x, z = world(u, v)
    return fbm(parks, x / 130.0, z / 130.0, 5) > 0.64


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def band(u, v):
    """How much a place is the country right behind the figures, 0..1, with a ragged edge."""
    n = (fbm(patch, u / 60.0, v / 60.0) - 0.5) * 90.0
    return np.clip((v + n - 385.0) / 55.0, 0, 1) * np.clip((760.0 - v - n) / 65.0, 0, 1)


def figure_clear(u, v):
    """The colon's ground: nothing else built close to its two round places."""
    out = np.ones(np.shape(u), bool)
    for cu, cv in COLON:
        out &= np.hypot(u - cu, v - cv) > 41.0
    return out


def lookup(field, u, v):
    i = np.clip((u - LEFT).astype(np.int64), 0, W - 1)
    j = np.clip((v - TOP).astype(np.int64), 0, H - 1)
    return field[j, i]


def far_dim(v):
    """A lamp further off is fainter, and the haze takes some more of it near the top."""
    return np.clip(scale_at(v), 0.25, 1.5) ** 0.55 * (0.62 + 0.38 * smooth(20.0, 420.0, v))


class Town:
    """Where the land is built (`density`, a field of the canvas), and what colour its lamps are by area."""

    def __init__(self):
        yy, xx = np.mgrid[0:H, 0:W]
        self.u, self.v = xx + LEFT + 0.5, yy + TOP + 0.5
        self.wet = water(self.u, self.v)
        self.density = np.zeros((H, W))

    def build(self, road_raster, hubs):
        u, v = self.u, self.v
        x, z = world(u, v)
        big = fbm(Noise(71), x / 430.0, z / 430.0, 5)
        d = smooth(0.32, 0.58, big)
        near = blur(road_raster, 13.0)
        d = np.maximum(d, np.clip(near * 9.0, 0, 0.8) * smooth(0.28, 0.5, big + 0.1))
        for hu, hv, r in hubs:
            k = scale_at(hv)
            d = np.maximum(d, np.exp(-(((u - hu) ** 2 + ((v - hv) * 1.6) ** 2) / (r * k) ** 2) ** 1.4))
        # ragged, never an even field
        d *= np.clip(0.25 + 1.5 * fbm(Noise(72), x / 75.0, z / 75.0, 4), 0.1, 1.15)
        hills = fbm(Noise(73), x / 620.0, z / 620.0, 6)
        d *= 1.0 - 0.93 * smooth(0.40, 0.33, hills)
        d = np.where(park(u, v), d * 0.04, d)
        # thinner the further from the figures
        away = np.hypot((u - 540.0) / 1.5, v - MID_V)
        d *= 0.60 + 0.55 * np.exp(-(away / 470.0) ** 2) + 0.25 * smooth(260.0, 0.0, v)
        d *= 1.0 - 0.30 * band(u, v)
        # the figures' own ground is nearly left to them
        for pu in PLACES:
            q = np.hypot(np.maximum(np.abs(u - pu) - 60.0, 0), np.maximum(np.abs(v - MID_V) - 130.0, 0))
            d *= 0.22 + 0.78 * smooth(8.0, 62.0, q)
        d[self.wet] = 0.0
        for cu, cv in COLON:
            d *= smooth(38.0, 50.0, np.hypot(u - cu, v - cv))
        self.density = np.clip(d, 0, 1)


def tints(rng, x, z):
    """Lamp colour belongs to the area: old sodium here, warm white there, white LED elsewhere."""
    a = fbm(Noise(81), x / 300.0, z / 300.0, 4)
    b = fbm(Noise(82), x / 190.0, z / 190.0, 4)
    out = np.where((a > 0.55)[:, None], COOL, np.where((b > 0.57)[:, None], WARM, SODIUM))
    stray = rng.random(len(x)) < 0.07
    out[stray] = np.array((SODIUM, WARM, COOL))[rng.choice(3, int(stray.sum()))]
    return out


def put_ground(lamps, town, rng, x, z, energy, colour=None, thin=1.0, suburb=0.0):
    """Lamps given on the ground: kept where it is built."""
    u, v = screen(x, z)
    ok = (u > LEFT) & (u < LEFT + W) & (v > TOP) & (v < TOP + H)
    u, v, x, z, energy = u[ok], v[ok], x[ok], z[ok], energy[ok]
    d = lookup(town.density, u, v)
    keep = rng.random(len(u)) < np.clip(d * thin, 0, 1)
    u, v, x, z, d, energy = u[keep], v[keep], x[keep], z[keep], d[keep], energy[keep]
    colour = tints(rng, x, z) if colour is None else np.broadcast_to(colour, (len(u), 3))
    outer = np.where((v < 190) | (v > 880) | (np.abs(u - 540) > 440), 1.0, suburb)
    lamps.add(u, v, colour, energy * (0.45 + 0.55 * d) * far_dim(v) * (1.0 - 0.4 * band(u, v)), outer)


def blocks(lamps, town, rng):
    """Street grids: the ground cut into quarters, each laid out at its own angle and block size."""
    gap = 150.0
    x0, x1, z0, z1 = -2500.0, 2500.0, 720.0, 5500.0
    nx, nz = int((x1 - x0) / gap) + 1, int((z1 - z0) / gap) + 1
    sx = x0 + (np.arange(nx)[None, :] + rng.uniform(0.05, 0.95, (nz, nx))) * gap
    sz = z0 + (np.arange(nz)[:, None] + rng.uniform(0.05, 0.95, (nz, nx))) * gap
    turns = fbm(Noise(83), sx / 700.0, sz / 700.0, 3) * 3.6 + rng.normal(0, 0.28, (nz, nx))

    def mine(x, z, i, j):
        ci = np.clip(((x - x0) / gap).astype(np.int64), 1, nx - 2)
        cj = np.clip(((z - z0) / gap).astype(np.int64), 1, nz - 2)
        best, bi, bj = np.full(len(x), 1e18), ci.copy(), cj.copy()
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                d = (x - sx[cj + dj, ci + di]) ** 2 + (z - sz[cj + dj, ci + di]) ** 2
                near = d < best
                best, bi, bj = np.where(near, d, best), np.where(near, ci + di, bi), np.where(near, cj + dj, bj)
        return (bi == i) & (bj == j)

    bend = Noise(84)
    for j in range(1, nz - 1):
        for i in range(1, nx - 1):
            cx, cz = sx[j, i], sz[j, i]
            u, v = screen(cx, cz)
            if not (LEFT - 220 < u < LEFT + W + 220 and TOP - 60 < v < TOP + H + 160):
                continue
            if lookup(town.density, np.array(u), np.array(v)) < 0.02 and rng.random() < 0.6:
                continue
            ca, sa = math.cos(turns[j, i]), math.sin(turns[j, i])
            far = min(max(900.0 / cz, 0.3), 1.0)
            for axis, wide in ((0, rng.uniform(17.0, 25.0)), (1, rng.uniform(27.0, 46.0))):
                line = -1.4 * gap + rng.uniform(0, wide)
                while line < 1.4 * gap:
                    main = rng.random() < 0.09
                    # a long lamp-lit street, or a quiet one
                    loud = (2.6 if main else 1.0) * rng.lognormal(-0.15, 0.6)
                    # lamps a few px apart as the eye sees them
                    near_ = max(1500.0 / max(cz, 700.0), 0.45)
                    step = (3.0 if main else 4.0) / near_
                    t = np.arange(-1.4 * gap, 1.4 * gap, step) + rng.uniform(0, step)
                    a, b = (np.full(len(t), line), t) if axis == 0 else (t, np.full(len(t), line))
                    x = cx + a * ca - b * sa + (fbm(bend, a / 120.0 + i, b / 120.0 + j, 3) - 0.5) * 12
                    z = cz + a * sa + b * ca + (fbm(bend, a / 120.0 + 9, b / 120.0 + j, 3) - 0.5) * 20
                    ok = mine(x, z, i, j)
                    if not main:
                        ok &= fbm(bend, t / 55.0, np.full(len(t), line / 7.0 + i), 2) > 0.36
                    n = int(ok.sum())
                    put_ground(lamps, town, rng, x[ok] + rng.normal(0, 0.3, n), z[ok] + rng.normal(0, 0.45, n),
                               0.40 * loud * rng.lognormal(-0.2, 0.65, n), thin=3.0 if main else 2.5)
                    if main or loud > 0.8:
                        fine = np.arange(-1.4 * gap, 1.4 * gap, 0.9 / near_)
                        a, b = (np.full(len(fine), line), fine) if axis == 0 else (fine, np.full(len(fine), line))
                        x = cx + a * ca - b * sa + (fbm(bend, a / 120.0 + i, b / 120.0 + j, 3) - 0.5) * 20
                        z = cz + a * sa + b * ca + (fbm(bend, a / 120.0 + 9, b / 120.0 + j, 3) - 0.5) * 20
                        ok = mine(x, z, i, j)
                        put_ground(lamps, town, rng, x[ok], z[ok],
                                   (0.16 if main else 0.055) * loud * np.clip(2.4 * fbm(bend, fine[ok] / 30.0, fine[ok] * 0 + line, 3) - 0.5, 0.1, 1.6), thin=2.4)
                    line += wide * rng.uniform(0.8, 1.3)


def scatter(rng, n):
    """Ground places spread evenly over what the window sees."""
    u, v = rng.uniform(LEFT, LEFT + W, n), rng.uniform(TOP, TOP + H, n)
    return u, v


def roofs(lamps, town, rng):
    """Very many tiny faint lights, and a scattering of brighter yards."""
    for n, e, spread, thin in ((60000, 0.055, 1.0, 1.5), (7000, 0.24, 1.1, 1.3), (2200, 1.1, 1.2, 1.1)):
        # more to the far side, where they crowd together
        u = rng.uniform(LEFT, LEFT + W, n)
        v = TOP + H * rng.random(n) ** 1.45
        x, z = world(u, v)
        put_ground(lamps, town, rng, x, z, e * rng.lognormal(-0.3, spread, n), thin=thin)
    # lone farms and lanes' lamps in the dark country
    n = 2600
    u, v = scatter(rng, n)
    ok = ~water(u, v) & ~park(u, v) & figure_clear(u, v) & (rng.random(n) > band(u, v) * 0.6)
    x, z = world(u[ok], v[ok])
    lamps.add(u[ok], v[ok], tints(rng, x, z), 0.05 * rng.lognormal(0, 1.0, int(ok.sum())) * far_dim(v[ok]), 1.0)


def road(lamps, rng, pts, energy, colour=SODIUM, width=0.0, over_water=False, gap=7.0, unbroken=0.6, suburb=0.0):
    """A road as an almost unbroken line of light, brighter and dimmer by the stretch, with its lamps standing out."""
    q, s = spline(pts)
    if s[-1] < 8:
        return q, s
    wobble = Noise(int(rng.integers(1 << 30)))
    sides = (-1.0, 1.0) if width else (0.0,)
    for side in sides:
        at = np.arange(0.0, s[-1], 0.8)
        x, y, dx, dy = along(q, s, at)
        k = np.clip(scale_at(y), 0.25, 1.5)
        x, y = x - dy * side * width * k, y + dx * side * width * k
        run = np.clip(3.6 * fbm(wobble, at / 38.0, at * 0 + side, 4) - 1.25, 0.04, 1.8)
        flicker = 0.55 + 0.9 * wobble(at / 3.1, at * 0 + 40 + side)
        e = energy * unbroken * 0.20 * run * flicker * far_dim(y)
        stand = np.cumsum(rng.gamma(2.0, gap / 2.0, int(s[-1] / gap * 2.5) + 4))
        stand = stand[stand < s[-1]]
        px, py, ddx, ddy = along(q, s, stand)
        k = np.clip(scale_at(py), 0.25, 1.5)
        px, py = px - ddy * side * width * k, py + ddx * side * width * k
        pe = energy * 0.40 * rng.lognormal(-0.4, 1.0, len(stand)) * far_dim(py)
        for u, v, ee in ((x, y, e), (px, py, pe)):
            keep = figure_clear(u, v)
            if not over_water:
                keep &= ~water(u, v)
            lamps.add(u[keep], v[keep], colour, (ee * (1.0 - 0.55 * band(u, v)))[keep], suburb)
    return q, s


def wander(rng, a, b, bends=4, by=0.12):
    """A road from a to b that bends as roads do."""
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    n = np.array((-d[1], d[0])) / max(np.linalg.norm(d), 1e-6)
    pts = [a]
    for i in range(1, bends):
        pts.append(a + d * (i + rng.normal(0, 0.18)) / bends + n * rng.normal(0, by * np.linalg.norm(d) * 0.22))
    pts.append(b)
    out = [a]
    for p, q in zip(pts, pts[1:]):
        out += [p + (q - p) * t + n * rng.normal(0, 0.8) for t in (0.2, 0.4, 0.6, 0.8)] + [q]
    return out


# Roads the agents' convoys run along, where they can be seen: under the figures, and along the coast.
CONVOYS = [
    [(-70, 905), (150, 838), (330, 812), (520, 782), (700, 800), (860, 758), (1150, 650)],
    [(-70, 402), (150, 386), (330, 352), (470, 372), (640, 366), (790, 376), (960, 388), (1150, 392)],
    [(160, 1130), (250, 960), (370, 880), (430, 780), (500, 752), (640, 740), (770, 716), (1150, 742)],
    [(470, 160), (610, 222), (760, 284), (895, 350), (1010, 372), (1150, 360)],  # over the bridge
    [(1150, 935), (880, 880), (690, 905), (520, 862), (300, 930), (-70, 985)],
]
BRIDGE = CONVOYS[3]


def old_town(lamps, rng, cu, cv):
    """One dot of the colon: a dense round old town, its ring road, tight crooked lanes, a lit square in the middle."""
    a = np.linspace(0, 2 * math.pi, 240, endpoint=False)
    rr = 31.0 + (fbm(wob, a * 2.1 + cu, a * 0 + cv) - 0.5) * 6.0
    lit = fbm(wob, a * 1.3 + cv, a * 0 + 4) > 0.40
    lamps.add((cu + np.cos(a) * rr)[lit], (cv + np.sin(a) * rr * 0.93)[lit], SODIUM, 0.55 * rng.lognormal(0, 0.8, int(lit.sum())))
    for part in range(5):
        turn = rng.uniform(0, math.pi)
        ca, sa = math.cos(turn), math.sin(turn)
        t = np.arange(-32.0, 32.0, 2.6)
        for line in np.arange(-32.0, 32.0, 7.5) + rng.uniform(0, 5):
            x = t * ca - line * sa + (fbm(wob, t / 14.0, t * 0 + line) - 0.5) * 7
            y = t * sa + line * ca + (fbm(wob, t / 14.0 + 5, t * 0 + line) - 0.5) * 7
            ang = (np.arctan2(y, x) + math.pi) / (2 * math.pi) * 5
            ok = (np.hypot(x, y) < 29) & (ang.astype(int) % 5 == part) & ((np.abs(x) > 7) | (np.abs(y) > 6))
            n = int(ok.sum())
            lamps.add(cu + x[ok] + rng.normal(0, 0.5, n), cv + y[ok] * 0.93 + rng.normal(0, 0.5, n),
                      SODIUM if part % 2 else WARM, 0.75 * rng.lognormal(-0.2, 0.8, n))
    n = 500
    r, t = 29 * np.sqrt(rng.random(n)), rng.uniform(0, 6.283, n)
    lamps.add(cu + r * np.cos(t), cv + r * np.sin(t) * 0.93, WARM, 0.18 * rng.lognormal(0, 0.8, n))
    for turn in rng.uniform(0, 6.283, 5):
        t = np.arange(31.0, rng.uniform(42, 62), 2.4)
        bend = turn + (t - 31) * rng.normal(0, 0.012)
        lamps.add(cu + np.cos(bend) * t + rng.normal(0, 0.5, len(t)), cv + np.sin(bend) * t * 0.93, SODIUM,
                  0.4 * np.exp(-(t - 31) / 20.0) * rng.lognormal(0, 0.6, len(t)))
    for x0, y0, x1, y1 in ((-7, -5, 7, -5), (7, -5, 7, 5), (7, 5, -7, 5), (-7, 5, -7, -5)):
        t = np.linspace(0, 1, 9)
        lamps.add(cu + x0 + (x1 - x0) * t, cv + y0 + (y1 - y0) * t, WARM, 0.8 * rng.lognormal(0, 0.3, 9))
    lamps.add(cu + 1.0, cv - 1.0, COOL, 5.0)


def stadium(lamps, rng, u, v, r):
    a = np.linspace(0, 2 * math.pi, 46, endpoint=False)
    lamps.add(u + np.cos(a) * r + rng.normal(0, 0.8, 46), v + np.sin(a) * r * 0.55 + rng.normal(0, 0.8, 46), COOL, 0.35 * rng.lognormal(0, 0.8, 46))
    yy, xx = np.mgrid[-4:5, -8:9]
    lamps.add(u + xx.ravel(), v + yy.ravel(), GREEN * 0.4 + COOL * 0.6, 0.07)
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        lamps.add(u + dx * r * 0.8, v + dy * r * 0.45, COOL, 6.0)


def heroes(lamps, town, rng, roads_):
    """The few extremely bright ones: junctions, shopping streets, yards under floodlights."""
    pts = np.vstack([q[::9] for q, _ in roads_])
    ok = (~water(pts[:, 0], pts[:, 1])) & figure_clear(pts[:, 0], pts[:, 1]) & (band(pts[:, 0], pts[:, 1]) < 0.3)
    pts = pts[ok]
    for u, v in pts[rng.choice(len(pts), 130, replace=False)]:
        e = min(2.2 * (1.0 + rng.pareto(1.1)), 30.0) * float(far_dim(v))
        m = int(rng.integers(2, 9))
        tint = (COOL, WARM, SODIUM)[rng.choice(3, p=(0.55, 0.3, 0.15))]
        k = float(scale_at(v))
        lamps.add(u, v, tint, e)
        lamps.add(u + rng.normal(0, 5 * k, m), v + rng.normal(0, 3 * k, m), tint, 0.5 * rng.lognormal(0, 0.6, m))
    made = 0
    while made < 26:
        u, v = rng.uniform(0, 1080), rng.uniform(40, 1050)
        if lookup(town.density, np.array(u), np.array(v)) < 0.35 or 390 < v < 750:
            continue
        made += 1
        k = float(scale_at(v))
        ang = rng.uniform(-0.6, 0.6) + (math.pi / 2 if rng.random() < 0.35 else 0)
        t = np.arange(0, rng.uniform(30, 85) * k, 2.0)
        tint = COOL if rng.random() < 0.6 else WARM
        lamps.add(u + np.cos(ang) * t + rng.normal(0, 0.6, len(t)), v + np.sin(ang) * t * 0.6 + rng.normal(0, 0.6, len(t)),
                  tint, 0.9 * rng.lognormal(-0.2, 0.7, len(t)) * float(far_dim(v)))
    for u, v in ((806, 806), (236, 388)):
        stadium(lamps, rng, u, v, 11 * float(scale_at(v)))


HUBS = [(70, 205, 90), (235, 300, 110), (430, 345, 100), (575, 362, 80), (800, 425, 90), (985, 470, 90), (40, 430, 90),
        (170, 790, 130), (420, 880, 80), (705, 850, 110), (945, 800, 100), (330, 1030, 90), (640, 985, 120),
        (860, 1050, 80), (50, 945, 90), (1040, 625, 90), (240, 40, 130), (640, 45, 170), (890, 75, 140), (1060, 120, 110)]


def land():
    rng = np.random.default_rng(20261227)
    lamps = Lamps()
    # where the roads run, first: the suburbs grow along them
    hubs = [(u, v) for u, v, _ in HUBS]
    lanes = []
    for i, (u, v) in enumerate(hubs):
        near = sorted(range(len(hubs)), key=lambda j: math.dist(hubs[i], hubs[j]))[1:4]
        for j in near:
            if j > i or rng.random() < 0.4:
                lanes.append(wander(rng, hubs[i], hubs[j], 4, 0.3))
    for _ in range(42):
        i = int(rng.integers(len(hubs)))
        u, v = hubs[i]
        k = float(scale_at(v))
        lanes.append(wander(rng, hubs[i], (u + rng.normal(0, 230) * k, v + rng.normal(0, 120) * k), 4, 0.4))
    raster = np.zeros((H, W))
    for line in lanes + CONVOYS[:3] + CONVOYS[4:]:
        q, _ = spline(line, 2.0)
        i, j = (q[:, 0] - LEFT).astype(int), (q[:, 1] - TOP).astype(int)
        ok = (i >= 0) & (i < W) & (j >= 0) & (j < H)
        raster[j[ok], i[ok]] = 1.0
    town = Town()
    town.build(raster, HUBS)

    blocks(lamps, town, rng)
    roofs(lamps, town, rng)

    drawn = []
    # motorways in pairs of carriageways
    for i, line in enumerate(CONVOYS):
        if i == 3:
            continue
        e = (1.7, 0.95, 1.05, 0, 1.0)[i]
        drawn.append(road(lamps, rng, line, e, SODIUM if i != 2 else WARM, width=2.0 if i in (0, 2) else 0.0,
                          gap=8.0, unbroken=1.0))
    for n, line in enumerate(lanes):
        tint = (SODIUM, SODIUM, WARM, COOL)[rng.integers(4)]
        drawn.append(road(lamps, rng, line, rng.uniform(0.3, 1.0), tint, gap=rng.uniform(5, 11), unbroken=rng.uniform(0.35, 1.0),
                          suburb=1.0 if n % 3 == 0 else 0.0))
    # the far shore's promenade and the quays
    road(lamps, rng, [(u, float(shore(FAR_SHORE, u)) - 3) for u in range(200, 1141, 36)], 1.3, SODIUM, over_water=True, gap=5.0)
    road(lamps, rng, [(u, float(shore(NEAR_SHORE, u)) + 4) for u in range(-60, 1141, 30)], 1.3, SODIUM, over_water=True, gap=6.0)
    heroes(lamps, town, rng, drawn)

    # the island
    n = 420
    a, b = rng.normal(0, 0.42, n), rng.normal(0, 0.42, n)
    ok = a * a + b * b < 0.8
    lamps.add(ISLAND[0] + a[ok] * ISLAND[2], ISLAND[1] + b[ok] * ISLAND[3], WARM, 0.14 * rng.lognormal(0, 1.0, int(ok.sum())))
    harbour(lamps, rng)
    bridge(lamps, rng)
    # ships lying off
    for u, v, n in ((250, 118, 9), (786, 205, 14), (1012, 290, 7), (505, 205, 5), (130, 62, 6)):
        t = np.linspace(-n, n, n)
        lamps.add(u + t, v + t * 0.16 + rng.normal(0, 0.5, n), WARM, rng.lognormal(-1.4, 0.7, n))
        lamps.add(u - n * 0.7, v - 3.0, COOL, 2.5)
    for cu, cv in COLON:
        old_town(lamps, rng, cu, cv)
    return lamps


def harbour(lamps, rng):
    """Quays and piers lit by high floodlights, a breakwater, a yard of stacked boxes."""
    for k, (u, length) in enumerate(((548, 46), (585, 62), (622, 40), (707, 54), (742, 36))):
        v = float(shore(NEAR_SHORE, u))
        t = np.arange(0, length, 5.0)
        for side in (-4.0, 4.0):
            kept = t[rng.random(len(t)) > 0.3] * 0.8
            n = len(kept)
            lamps.add(u + side + kept * 0.85 + rng.normal(0, 1.1, n), v - kept * 0.62 + rng.normal(0, 0.8, n),
                      COOL if k % 2 else WARM, 0.8 * rng.lognormal(0, 0.6, n))
        lamps.add(u + length * 0.68, v - length * 0.5, COOL, 3.5)
        m = 26
        a = rng.uniform(0, 0.8, m) * length
        lamps.add(u + a * 0.85 + rng.normal(0, 5, m), v - a * 0.62 + rng.normal(0, 3, m), SODIUM, rng.lognormal(-1.0, 0.6, m))
    for i in range(6):
        for j in range(3):
            u, v = 600 + i * 17 + j * 5, 312 + j * 11 + i * 1.5
            lamps.add(u + rng.normal(0, 2), v + rng.normal(0, 1), WARM if (i + j) % 3 else COOL, rng.uniform(2.5, 6.0))
            m = 16
            lamps.add(u + rng.uniform(-8, 8, m), v + rng.uniform(-4, 4, m), SODIUM, rng.lognormal(-0.7, 0.4, m))
    q, s = spline([(770, 340), (740, 280), (690, 240), BEACON])
    at = np.arange(0, s[-1] - 4, 8.0)
    x, y, _, _ = along(q, s, at)
    lamps.add(x, y, SODIUM, 0.55 * rng.lognormal(0, 0.3, len(at)))


def bridge(lamps, rng):
    q, s = spline(BRIDGE[:4])
    at = np.arange(0, s[-1], 0.9)
    x, y, dx, dy = along(q, s, at)
    lamps.add(x, y, WARM, 0.22 * np.clip(3.0 * fbm(patch, at / 30.0, at * 0) - 0.7, 0.2, 1.6))
    at = np.arange(0, s[-1], 6.4)
    x, y, dx, dy = along(q, s, at)
    lamps.add(x, y, WARM, 1.9 * rng.lognormal(0, 0.18, len(at)))
    lamps.add(x + dy * 4.0 + dx * 3.0, y - dx * 4.0 + dy * 3.0, SODIUM, 0.8 * rng.lognormal(0, 0.3, len(at)))
    for f in (0.34, 0.62):
        cx, cy, dx, dy = along(q, s, np.array([f * s[-1]]))
        h = 34.0
        for t in np.arange(0, h, 3.0):
            lamps.add(cx, cy - t, COOL, 0.35)
        lamps.add(cx, cy - h, COOL, 5.0)
        for side in (-1.0, 1.0):
            r = np.linspace(0.04, 1, 22)
            px = cx[0] + side * dx[0] * r * 85
            py = cy[0] + side * dy[0] * r * 85 - h * (1 - r) ** 2
            lamps.add(px, py, WARM, 0.42)


def ground_light(lamps):
    u, v, c, e, tag = lamps.all()
    pts = splat(u, v, c, e, W, H, LEFT, TOP)
    light = lens(pts)
    # the far side lies in thicker air: softer
    yy_ = np.arange(H) + TOP + 0.5
    hazy = smooth(330.0, 30.0, yy_)[:, None, None]
    light = light * (1 - hazy * 0.75) + blur(light, 1.1) * hazy * 0.75
    # what the water throws back: each lamp by the shore drawn down into a broken streak
    yy, xx = np.mgrid[0:H, 0:W]
    wet = water(xx + LEFT + 0.5, yy + TOP + 0.5)
    shine = np.zeros_like(pts)
    for d in range(2, 20):
        k = math.exp(-d / 7.0) * 0.085
        shine[d:] += pts[:-d] * k
    ripple = 0.25 + 1.5 * np.clip(fbm(Noise(41), xx / 9.0, yy / 2.2, 3) - 0.3, 0, 1)
    shine = blur(shine, 0.9) * ripple[..., None]
    light = light + shine * wet[..., None]
    suburb = blur(splat(u, v, np.ones((len(u), 3)), e * tag, W, H, LEFT, TOP)[..., 0], 5.0)
    everything = blur(splat(u, v, np.ones((len(u), 3)), e, W, H, LEFT, TOP)[..., 0], 5.0)
    return light, np.clip(suburb / (everything + 1e-6), 0, 1), wet


def tone(wet):
    """The land as the blue hour shows it: water, fields, woods, the built places a little paler."""
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx + LEFT + 0.5, yy + TOP + 0.5
    x, z = world(u, v)
    fields = fbm(Noise(61), x / 45.0, z / 45.0, 5)
    hills = fbm(Noise(62), x / 620.0 * 4.0, z / 620.0 * 4.0, 6)
    ridge = np.zeros_like(hills)
    ridge[2:, 2:] = hills[2:, 2:] - hills[:-2, :-2]
    out = 0.42 + 0.55 * (fields - 0.5) + 4.0 * ridge
    out = np.where(park(u, v), out * 0.62, out)
    out = np.where(wet, 0.16 + 0.05 * (fbm(Noise(63), u / 60.0, v / 7.0) - 0.5), out)
    return np.clip(out, 0, 1)


# ---- the figures ----

def arc(cx, cy, rx, ry, a0, a1, n=20):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def strokes(d):
    """Figure `d` as roads in a box 100 x 200."""
    if d == 0:
        return [arc(50, 56, 48, 56, 180, 360) + arc(50, 144, 48, 56, 0, 180) + [(2, 56)]]
    if d == 1:
        return [[(14, 44), (62, 0), (62, 200)]]
    if d == 2:
        return [arc(50, 52, 46, 52, 185, 372) + [(85, 92), (58, 126), (28, 160), (3, 200)], [(3, 200), (99, 200)]]
    if d == 3:
        return [arc(48, 50, 43, 50, 205, 450) + [(34, 100)], [(48, 100)] + arc(48, 148, 49, 52, 270, 515)]
    if d == 4:
        return [[(72, 200), (72, 0)], [(72, 0), (2, 136)], [(2, 136), (100, 136)]]
    if d == 5:
        return [[(90, 0), (14, 0)], [(14, 0), (9, 92)], [(9, 92)] + arc(47, 136, 50, 64, 226, 512)]
    if d == 6:
        return [[(80, 0), (44, 34), (16, 82), (4, 134)], arc(50, 137, 47, 63, 180, 545)]
    if d == 7:
        return [[(2, 0), (97, 0)], [(97, 0), (62, 80), (38, 200)]]
    if d == 8:
        return [arc(50, 49, 39, 49, 90, 450), arc(50, 149, 48, 51, 270, 630)]
    six = strokes(6)
    return [[(100 - x, 200 - y) for x, y in line] for line in six]


def figure(place, d):
    """A district shaped as figure `d`: an avenue down each stroke, streets beside it and across it, roofs between,
    ragged at the edges. Returns its light in its own cell and the order in which its blocks come on."""
    rng = np.random.default_rng(1000 + place * 10 + d)
    lamps = Lamps()
    cu, cv = PLACES[place], MID_V
    left, top = round(cu - CELL_W / 2), round(cv - CELL_H / 2)
    lines = [spline([(cu + (x / 100 - 0.5) * DIGIT_W, cv + (y / 200 - 0.5) * DIGIT_H) for x, y in line] if len(line) > 3 else
                    dense([(cu + (x / 100 - 0.5) * DIGIT_W, cv + (y / 200 - 0.5) * DIGIT_H) for x, y in line]), 1.0)
             for line in strokes(d)]
    total = sum(s[-1] for _, s in lines)
    main = SODIUM if rng.random() < 0.6 else WARM
    other = WARM if main is SODIUM else SODIUM
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W]
    every = np.vstack([q for q, _ in lines])[::2]
    far = np.full(xx.shape, 1e9)
    for px, py in every:
        far = np.minimum(far, (xx + left - px) ** 2 + (yy + top - py) ** 2)
    far = np.sqrt(far)
    warp = Noise(int(rng.integers(1 << 30)))

    def dist(x, y):
        i = np.clip((x - left).astype(int), 0, CELL_W - 1)
        j = np.clip((y - top).astype(int), 0, CELL_H - 1)
        return far[j, i]

    def put(x, y, colour, energy, jitter=0.35):
        n = len(x)
        lamps.add(x + rng.normal(0, jitter, n), y + rng.normal(0, jitter, n), colour, energy)

    for q, s in lines:
        # an avenue down each side of the stroke, nearly unbroken, and a quieter street between them
        for o0, strong, tint in ((-15.0, 1.0, main), (14.0, 0.72, main if rng.random() < 0.6 else other), (-1.0, 0.28, other)):
            for step, base in ((0.8, 0.55), (4.5, 2.2)):
                at = np.arange(0, s[-1], step)
                x, y, dx, dy = along(q, s, at)
                o = o0 + (fbm(warp, at / 30.0, at * 0 + o0) - 0.5) * 7.0
                run = np.clip(2.6 * fbm(warp, at / 27.0, at * 0 + 50 + o0, 3) - 0.60, 0.30, 1.9)
                e = base * strong * run * 1.25
                if step > 1:
                    e = e * rng.lognormal(-0.3, 0.85, len(at))
                put(x - dy * o, y + dx * o, tint, e, 0.45)
        # fine cross streets, each a little askew
        at = 2.0
        while at < s[-1]:
            x, y, dx, dy = along(q, s, np.array([at]))
            tilt = rng.normal(0, 0.14)
            nx, ny = -dy[0] * math.cos(tilt) - dx[0] * math.sin(tilt), dx[0] * math.cos(tilt) - dy[0] * math.sin(tilt)
            lo, hi = -rng.uniform(19, 26), rng.uniform(19, 26)
            if rng.random() < 0.12:
                lo *= 1.7
            if rng.random() < 0.12:
                hi *= 1.7
            t = np.arange(lo, hi, 3.0)
            edge = np.clip(1.0 - (np.abs(t) - 18.0) / 16.0, 0.15, 1.0)
            tint = main if rng.random() < 0.7 else (other if rng.random() < 0.6 else COOL)
            loud = rng.lognormal(-0.2, 0.55)
            put(x[0] + nx * t, y[0] + ny * t, tint, 0.85 * loud * edge * rng.lognormal(-0.2, 0.8, len(t)))
            fine = np.arange(lo, hi, 0.9)
            put(x[0] + nx * fine, y[0] + ny * fine, tint, 0.22 * loud * np.clip(1.0 - (np.abs(fine) - 18.0) / 16.0, 0.1, 1.0), 0.15)
            at += rng.uniform(6.5, 10.5)
        # roads that leave and fray into the suburbs, with small quarters along them
        for _ in range(int(s[-1] / 46)):
            x, y, dx, dy = along(q, s, np.array([rng.uniform(8, s[-1] - 8)]))
            side = rng.choice((-1.0, 1.0))
            ang = math.atan2(dx[0] * side, -dy[0] * side) + rng.normal(0, 0.55)
            px, py = x[0] + math.cos(ang) * 17, y[0] + math.sin(ang) * 17
            for i in range(int(rng.integers(10, 30))):
                ang += rng.normal(0, 0.16)
                px, py = px + math.cos(ang) * 2.2, py + math.sin(ang) * 2.2
                fade = math.exp(-i / 9.0)
                lamps.add(px, py, main, 0.20 * fade * rng.lognormal(0, 0.8))
                if i % 4 == 0:
                    t = np.arange(-rng.uniform(3, 11), rng.uniform(3, 11), 3.0)
                    put(px - math.sin(ang) * t, py + math.cos(ang) * t, WARM, 0.16 * fade * rng.lognormal(-0.2, 0.8, len(t)))
    # roofs: thick under the streets, ragged past them
    n = 24000
    x, y = left + rng.uniform(0, CELL_W, n), top + rng.uniform(0, CELL_H, n)
    d = dist(x, y)
    clump = fbm(warp, x / 13.0, y / 13.0)
    ok = (rng.random(n) < np.where(d < 18, 0.8, np.exp(-(d - 18) / 7.0) * 0.8)) & (clump > 0.40)
    m = int(ok.sum())
    tint = np.array((SODIUM, WARM, COOL))[rng.choice(3, m, p=(0.45, 0.40, 0.15))]
    lamps.add(x[ok], y[ok], tint, 0.17 * rng.lognormal(-0.1, 1.0, m))
    # junctions, yards, a sign or two: a few very bright
    for _ in range(int(total / 30)):
        q, s = lines[rng.integers(len(lines))]
        x, y, dx, dy = along(q, s, np.array([rng.uniform(0, s[-1])]))
        o = (-15.0, 14.0, -1.0)[rng.integers(3)]
        tint = (COOL, WARM, SODIUM)[rng.choice(3, p=(0.4, 0.4, 0.2))]
        lamps.add(x - dy * o, y + dx * o, tint, min(2.4 * (1 + rng.pareto(1.6)), 12.0))
        m = int(rng.integers(2, 6))
        lamps.add(x - dy * o + rng.normal(0, 2.4, m), y + dx * o + rng.normal(0, 1.7, m), tint, 0.4 * rng.lognormal(0, 0.6, m))
    u, v, c, e, _ = lamps.all()
    light = lens(splat(u, v, c, e, CELL_W, CELL_H, left, top), 0.11)
    # the edges of the cell give nothing, so no square is ever seen
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W]
    ex = np.clip(np.minimum(xx, CELL_W - 1 - xx) / 22.0, 0, 1)
    ey = np.clip(np.minimum(yy, CELL_H - 1 - yy) / 22.0, 0, 1)
    light *= (ex * ex * (3 - 2 * ex) * ey * ey * (3 - 2 * ey))[..., None]
    # blocks, and how far along the roads each lies
    pts, lens_at, so_far = [], [], 0.0
    for q, s in lines:
        pts.append(q)
        lens_at.append(so_far + s)
        so_far += s[-1]
    pts, lens_at = np.vstack(pts), np.concatenate(lens_at) / total
    seeds = np.array([(left + i * 24 + rng.uniform(0, 20), top + j * 20 + rng.uniform(0, 16))
                      for j in range(CELL_H // 20 + 1) for i in range(CELL_W // 24 + 1)])
    order = np.array([lens_at[np.argmin(((pts - p) ** 2).sum(1))] for p in seeds]) * 0.86 + rng.random(len(seeds)) * 0.14
    warp = Noise(9)
    px = left + xx + (warp(xx / 9.0, yy / 9.0) - 0.5) * 9.0
    py = top + yy + (warp(xx / 9.0 + 40, yy / 9.0) - 0.5) * 9.0
    best = np.full(xx.shape, 1e12)
    block = np.zeros(xx.shape)
    for (sx, sy), o in zip(seeds, order):
        dd = (px - sx) ** 2 + (py - sy) ** 2
        closer = dd < best
        best = np.where(closer, dd, best)
        block = np.where(closer, o, block)
    return light, block


def dense(pts, step=6.0):
    """Straight roads stay straight through the spline: points all along them."""
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(int(math.dist(a, b) / step), 1)
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    return out + [pts[-1]]


def roads():
    """The agents' roads and the beacon, for the shader."""
    out = []
    for road in CONVOYS:
        q, s = spline(road, 2.0)
        at = np.linspace(0, s[-1], 24)
        out.append({'points': [[float(np.interp(a, s, q[:, 0])), float(np.interp(a, s, q[:, 1]))] for a in at], 'length': float(s[-1])})
    return {'roads': out, 'beacon': BEACON}


if __name__ == '__main__':
    bake = Path(sys.argv[1])
    bake.mkdir(parents=True, exist_ok=True)
    light, suburb, wet = ground_light(land())
    np.save(bake / 'ground.npy', light.astype(np.float32))
    np.save(bake / 'aux.npy', np.stack([suburb, tone(wet)], -1).astype(np.float32))
    np.save(bake / 'wet.npy', wet)
    (bake / 'roads.json').write_text(json.dumps(roads()))
    only = sys.argv[2:]
    figs = np.zeros((4, 10, CELL_H, CELL_W, 4), np.float32)
    for p in range(4):
        for d in range(10):
            if only and f'{p}{d}' not in only:
                continue
            light, block = figure(p, d)
            figs[p, d, ..., :3], figs[p, d, ..., 3] = light, block
    np.save(bake / 'digits.npy', figs)
    print('land made')
