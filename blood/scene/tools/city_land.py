"""City's land by night, made here: the coast, the streets and every lamp, seen from an aeroplane. No map data.

    python3 -P tools/city_land.py BAKE

Places are art px of a 1080 x 2340 window, y down. The ground is a plane under a camera whose horizon stands 900 px
above the window, so what is higher is further, smaller and closer together. Every lamp is a point of light; the lens
spreads it (a small core, a halo, the glow of the haze over thick places). Writes into BAKE: `ground.npy` (linear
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
HORIZON, FOCAL = -900.0, 1500.0
BEACON = (668.0, 232.0)
# The window's lower edge, art px: tools/city_scene.py sweeps the frame along it, tools/city_pack.py covers below it.
RIM = [(-160, 850), (-40, 990), (110, 1072), (300, 1112), (520, 1110), (720, 1072), (880, 996), (1010, 890), (1130, 752), (1230, 600)]

SODIUM = np.array((1.00, 0.47, 0.11))
WARM = np.array((1.00, 0.70, 0.40))
COOL = np.array((0.72, 0.84, 1.00))
GREEN = np.array((0.25, 1.00, 0.55))
BLUE = np.array((0.25, 0.45, 1.00))


def world(u, v):
    k = v - HORIZON
    return (u - 540.0) / k, FOCAL / k


def screen(x, z):
    return 540.0 + x * FOCAL / z, FOCAL / z + HORIZON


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
    """Lamps onto a linear buffer, each over the four pixels round it."""
    out = np.zeros((h, w, 3))
    x, y = u - left - 0.5, v - top - 0.5
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    a, b = x - i, y - j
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


def lens(points, far=0.17):
    """What the camera makes of the points: a soft core, a halo, and the glow of thick places in the haze."""
    return blur(points, 0.50) * 1.0 + blur(points, 1.9) * 0.14 + blur(points, 8.0) * (0.02 + far) + blur(points, 30.0) * far * 0.7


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
    return fbm(parks, x * 17.0, z * 17.0, 5) > 0.60


def band(u, v):
    """How much a place is the dim country behind the figures, 0..1, with a ragged edge."""
    n = (fbm(patch, u / 60.0, v / 60.0) - 0.5) * 80.0
    a = np.clip((v + n - 380.0) / 55.0, 0, 1) * np.clip((770.0 - v - n) / 70.0, 0, 1)
    return a


def figure_clear(u, v):
    """The colon's ground: nothing else built close to its two round places."""
    out = np.ones(np.shape(u), bool)
    for cu, cv in COLON:
        out &= np.hypot(u - cu, v - cv) > 40.0
    return out


def lay(lamps, u, v, colour, energy, rng, dim_band=0.84, allow_water=False, suburb=0.0):
    """Lamps that stand on land and give way to the figures' country and the frame's distance."""
    u, v = np.atleast_1d(u).astype(np.float64), np.atleast_1d(v).astype(np.float64)
    if len(u) == 0:
        return
    n = len(u)
    colour = np.broadcast_to(colour, (n, 3))
    energy = np.broadcast_to(energy, n).copy()
    keep = figure_clear(u, v)
    if not allow_water:
        keep &= ~water(u, v)
    b = band(u, v)
    keep &= rng.random(n) > b * 0.55
    energy *= (1.0 - dim_band * b) * np.clip(scale_at(v), 0.55, 1.35) ** 0.8
    lamps.add(u[keep], v[keep], colour[keep], energy[keep], suburb)


def street(lamps, pts, gap, colour, energy, rng, jitter=0.5, drop=0.06, glow=0.16, **kw):
    q, s = spline(pts)
    if s[-1] < gap:
        return q, s
    v_mid = q[len(q) // 2, 1]
    step = gap * scale_at(v_mid) * 0.66
    at = np.cumsum(rng.gamma(5.0, step / 5.0, int(s[-1] / step * 1.4) + 2))
    at = at[at < s[-1]]
    x, y, _, _ = along(q, s, at)
    stretch = np.clip(2.6 * fbm(patch, at / 55.0, np.full(len(at), rng.random() * 90)) - 0.45, 0.12, 1.7)
    keep = rng.random(len(at)) > drop
    n = int(keep.sum())
    lay(lamps, x[keep] + rng.normal(0, jitter, n), y[keep] + rng.normal(0, jitter, n), colour,
        energy * stretch[keep] * rng.lognormal(-0.1, 0.55, n), rng, **kw)
    # the road itself, lit between its lamps
    at = np.arange(0.0, s[-1], 1.3)
    x, y, _, _ = along(q, s, at)
    stretch = np.clip(2.6 * fbm(patch, at / 40.0, np.full(len(at), 7.0)) - 0.55, 0.0, 1.5)
    lay(lamps, x, y, colour, energy * glow * stretch, rng, **kw)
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


def kind_of(rng, p=(0.46, 0.34, 0.20)):
    return (SODIUM, WARM, COOL)[rng.choice(3, p=p)]


def town(lamps, rng, u, v, r, energy, colour=None, grid=None, houses=1.0, suburb=0.0):
    """A district: a few through streets, side streets off them, a warped grid at its heart, roofs' own small lights."""
    colour = kind_of(rng) if colour is None else colour
    squash = 0.72
    turn = rng.uniform(0, math.pi)
    ca, sa = math.cos(turn), math.sin(turn)
    wx, wy = Noise(int(rng.integers(1 << 30))), Noise(int(rng.integers(1 << 30)))

    def place(a, b):
        uu = u + a * ca - b * sa + (fbm(wx, a / 40.0, b / 40.0) - 0.5) * r * 0.55
        vv = v + (a * sa + b * ca) * squash + (fbm(wy, a / 40.0, b / 40.0) - 0.5) * r * 0.45
        return uu, vv

    k = scale_at(v)
    grid = rng.random() < 0.72 if grid is None else grid
    if grid:
        gap = rng.uniform(8.0, 13.0) * k
        for axis in (0, 1):
            for line in np.arange(-r, r, gap * (1.0 if axis == 0 else 1.45)):
                half = math.sqrt(max(r * r - line * line, 0)) * rng.uniform(0.45, 1.15)
                lo, hi = -half * rng.uniform(0.4, 1.0), half * rng.uniform(0.4, 1.0)
                if hi - lo < 12 or rng.random() < 0.22:
                    continue
                t = np.arange(lo, hi, rng.uniform(2.9, 4.6) * k)
                a, b = (np.full(len(t), line), t) if axis == 0 else (t, np.full(len(t), line))
                uu, vv = place(a, b)
                main = rng.random() < 0.14
                n = len(uu)
                lay(lamps, uu + rng.normal(0, 0.45, n), vv + rng.normal(0, 0.45, n),
                    colour if rng.random() < 0.8 else kind_of(rng),
                    energy * (2.3 if main else 0.62) * rng.lognormal(-0.1, 0.6, n), rng, suburb=suburb)
                if main or rng.random() < 0.3:
                    fine = np.arange(lo, hi, 1.3)
                    a, b = (np.full(len(fine), line), fine) if axis == 0 else (fine, np.full(len(fine), line))
                    uu, vv = place(a, b)
                    lay(lamps, uu, vv, colour, energy * (0.30 if main else 0.10), rng, suburb=suburb)
    else:
        # streets that grow off one another and stop
        spine = wander(rng, place(-r, 0), place(r, rng.normal(0, r * 0.3)), 3, 0.3)
        q, s = street(lamps, spine, 6.0, colour, energy * 1.6, rng, suburb=suburb)
        for _ in range(int(r * 0.45)):
            x, y, dx, dy = along(q, s, rng.uniform(0, s[-1]))
            side = rng.choice((-1.0, 1.0))
            ang = math.atan2(dx * side, -dy * side) + rng.normal(0, 0.4)
            pts = [(x, y)]
            for _ in range(int(rng.integers(2, 5))):
                ang += rng.normal(0, 0.55)
                step = rng.uniform(7, 16) * k
                pts.append((pts[-1][0] + math.cos(ang) * step, pts[-1][1] + math.sin(ang) * step * squash))
            street(lamps, pts, 4.6, colour, energy * 0.6, rng, drop=0.12, glow=0.12, suburb=suburb)
    # roofs, yards, shop fronts
    n = int(r * r * 0.06 * houses)
    a, b = rng.normal(0, r * 0.45, n), rng.normal(0, r * 0.45, n)
    uu, vv = place(a, b)
    ok = ~park(uu, vv)
    n = int(ok.sum())
    tint = np.array((SODIUM, WARM, COOL))[rng.choice(3, n, p=(0.35, 0.40, 0.25))]
    lay(lamps, uu[ok], vv[ok], tint, energy * 0.20 * rng.lognormal(0, 0.8, n), rng, suburb=suburb)
    # a centre: a few lit yards and signs
    for _ in range(int(r / 22)):
        cu, cv = place(rng.normal(0, r * 0.3), rng.normal(0, r * 0.3))
        m = int(rng.integers(4, 14))
        tint = (COOL, COOL, WARM, GREEN, BLUE)[rng.choice(5, p=(0.4, 0.2, 0.24, 0.08, 0.08))]
        lay(lamps, cu + rng.normal(0, 3.0 * k, m), cv + rng.normal(0, 2.0 * k, m), tint, energy * rng.uniform(0.7, 2.2), rng, suburb=suburb)


def roundabout(lamps, rng, u, v, r, colour, energy, **kw):
    a = np.linspace(0, 2 * math.pi, int(r * 1.3), endpoint=False)
    lay(lamps, u + np.cos(a) * r, v + np.sin(a) * r * 0.62, colour, energy * rng.lognormal(0, 0.2, len(a)), rng, **kw)
    lay(lamps, u, v, COOL, energy * 2.0, rng, **kw)


# Roads the agents' convoys run along, where they can be seen: under the figures, and along the coast.
CONVOYS = [
    [(-70, 905), (150, 838), (330, 812), (520, 782), (700, 800), (860, 758), (1150, 650)],
    [(-70, 402), (150, 386), (330, 352), (470, 372), (640, 366), (790, 376), (960, 388), (1150, 392)],
    [(160, 1130), (250, 960), (370, 880), (430, 780), (500, 752), (640, 740), (770, 716), (1150, 742)],
    [(470, 160), (610, 222), (760, 284), (895, 350), (1010, 372), (1150, 360)],  # over the bridge
    [(1150, 935), (880, 880), (690, 905), (520, 862), (300, 930), (-70, 985)],
]
BRIDGE = CONVOYS[3]


def land():
    rng = np.random.default_rng(20261227)
    lamps = Lamps()

    # the great roads first: motorways in pairs of carriageways, then the country roads
    for i, road in enumerate(CONVOYS):
        if i == 3:
            continue
        e = (2.3, 1.5, 1.7, 0, 1.3)[i]
        street(lamps, road, 7.5, SODIUM if i != 2 else WARM, e, rng, jitter=0.35, drop=0.04, dim_band=0.55)
        if i == 0:
            street(lamps, [(x + 1, y + 6) for x, y in road], 9.0, SODIUM, e * 0.55, rng, jitter=0.35, dim_band=0.55)

    hubs = [(70, 210), (230, 300), (420, 335), (560, 345), (760, 410), (980, 470), (40, 420), (180, 780), (430, 868), (700, 845),
            (930, 800), (330, 1010), (620, 990), (840, 1040), (60, 930), (1040, 620), (250, 60), (120, 40)]
    for _ in range(30):
        i = int(rng.integers(len(hubs)))
        near = sorted(range(len(hubs)), key=lambda j: math.dist(hubs[i], hubs[j]))[1:5]
        j = near[int(rng.integers(len(near)))]
        street(lamps, wander(rng, hubs[i], hubs[j], 5, 0.22), rng.uniform(8, 14), kind_of(rng, (0.6, 0.25, 0.15)),
               rng.uniform(0.55, 1.3), rng, drop=0.14)

    for _ in range(26):
        a = (rng.uniform(-60, 1140), rng.uniform(385, 760))
        b = (a[0] + rng.normal(0, 190), a[1] + rng.normal(0, 90))
        street(lamps, wander(rng, a, b, 5, 0.45), rng.uniform(7, 12), kind_of(rng), rng.uniform(0.5, 1.1), rng, drop=0.2,
               glow=0.10, dim_band=0.62)

    # towns: round the hubs, and scattered where the land lets them
    for u, v in hubs:
        town(lamps, rng, u + rng.normal(0, 12), v + rng.normal(0, 10), rng.uniform(38, 74) * scale_at(v),
             rng.uniform(0.7, 1.35) * (0.8 if v > 850 else 1.0))
    made = 0
    while made < 150:
        u, v = rng.uniform(-60, 1140), rng.uniform(-30, 1140)
        if water(u, v) or park(u, v):
            continue
        made += 1
        outer = 1.0 if (v < 190 or v > 880 or abs(u - 540) > 440) else 0.5
        town(lamps, rng, u, v, rng.uniform(13, 38) * scale_at(v), rng.uniform(0.3, 0.9), suburb=outer, houses=0.8)
    # farms, lone lamps, lanes
    n = 5200
    u, v = rng.uniform(-60, 1140, n), rng.uniform(-40, 1160, n)
    ok = fbm(patch, u / 90.0, v / 70.0) > 0.47
    n = int(ok.sum())
    tint = np.array((SODIUM, WARM, COOL))[rng.choice(3, n, p=(0.45, 0.3, 0.25))]
    lay(lamps, u[ok], v[ok], tint, rng.lognormal(-1.3, 0.85, n), rng, dim_band=0.5, suburb=1.0)
    for _ in range(90):
        a = (rng.uniform(-60, 1140), rng.uniform(-30, 1140))
        b = (a[0] + rng.normal(0, 90), a[1] + rng.normal(0, 55))
        street(lamps, wander(rng, a, b, 3, 0.35), rng.uniform(7, 16), kind_of(rng), rng.uniform(0.16, 0.45), rng, drop=0.3,
               suburb=1.0)

    for u, v, r, c in ((318, 884, 11, WARM), (722, 934, 9, SODIUM), (884, 432, 8, SODIUM), (196, 342, 8, WARM)):
        roundabout(lamps, rng, u, v, r * scale_at(v), c, 1.6)

    # the far shore's city, small and thick, and the island
    for _ in range(46):
        u = rng.uniform(150, 1100)
        v = float(shore(FAR_SHORE, u)) - rng.uniform(4, 55)
        if v > -20:
            town(lamps, rng, u, v, rng.uniform(9, 30), rng.uniform(0.4, 1.1), suburb=0.6)
    street(lamps, [(u, float(shore(FAR_SHORE, u)) - 3) for u in range(200, 1141, 60)], 6.0, SODIUM, 1.2, rng, allow_water=True)
    town(lamps, rng, ISLAND[0], ISLAND[1], 36, 0.9, WARM)
    # quays along the near shore
    street(lamps, [(u, float(shore(NEAR_SHORE, u)) + 5) for u in range(-60, 1141, 34)], 6.5, SODIUM, 1.25, rng, drop=0.16)

    harbour(lamps, rng)
    bridge(lamps, rng)
    # ships lying off
    for u, v, n in ((250, 118, 9), (786, 205, 14), (1012, 290, 7), (505, 205, 5), (130, 62, 6)):
        t = np.linspace(-n, n, n)
        lamps.add(u + t, v + t * 0.16 + rng.normal(0, 0.5, n), WARM, rng.lognormal(-0.5, 0.5, n))
        lamps.add(u - n * 0.7, v - 3.0, COOL, 3.0)

    # the colon: two round quarters, each a ring road with spokes
    for cu, cv in COLON:
        for rr, e in ((28.0, 1.7), (17.0, 1.15), (7.0, 1.0)):
            a = np.arange(0, 2 * math.pi, 4.6 / rr) + rng.random()
            lamps.add(cu + np.cos(a) * rr + rng.normal(0, 0.6, len(a)), cv + np.sin(a) * rr * 0.92 + rng.normal(0, 0.6, len(a)),
                      SODIUM, e * rng.lognormal(0.2, 0.3, len(a)))
        for a in np.arange(0, 6.28, 0.82) + rng.random():
            t = np.arange(3, 37, 4.5)
            lamps.add(cu + math.cos(a) * t + rng.normal(0, 0.6, len(t)), cv + math.sin(a) * t * 0.92, WARM,
                      0.95 * rng.lognormal(0, 0.3, len(t)))
        n = 170
        rad, ang = np.abs(rng.normal(0, 17, n)), rng.uniform(0, 6.283, n)
        lamps.add(cu + rad * np.cos(ang), cv + rad * np.sin(ang), WARM, rng.lognormal(-1.1, 0.7, n))
        lamps.add(cu, cv, COOL, 7.0)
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
    fields = fbm(Noise(61), x * 30.0, z * 30.0, 5)
    hills = fbm(Noise(62), x * 8.0, z * 8.0, 6)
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
    # how far every place of the cell is from the figure's roads
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W]
    every = np.vstack([q for q, _ in lines])[::2]
    far = np.full(xx.shape, 1e9)
    for px, py in every:
        far = np.minimum(far, (xx + left - px) ** 2 + (yy + top - py) ** 2)
    far = np.sqrt(far)
    edge = Noise(int(rng.integers(1 << 30)))
    half = 19.0 + (fbm(edge, xx / 30.0, yy / 30.0) - 0.5) * 17.0 + (fbm(edge, xx / 8.0 + 9, yy / 8.0) - 0.5) * 9.0

    def depth(x, y):
        i = np.clip((x - left).astype(int), 0, CELL_W - 1)
        j = np.clip((y - top).astype(int), 0, CELL_H - 1)
        return far[j, i] - half[j, i]

    def keep_by(d):
        """All inside the district, few past its ragged edge."""
        return rng.random(len(d)) < np.where(d < 0, 1.0, np.exp(-d / 3.5) * 0.55)

    def put(x, y, colour, energy, jitter=0.45):
        n = len(x)
        lamps.add(x + rng.normal(0, jitter, n), y + rng.normal(0, jitter, n), colour, energy * rng.lognormal(-0.12, 0.55, n))

    warp = Noise(int(rng.integers(1 << 30)))
    turn0 = rng.uniform(-0.5, 0.5)
    # two grids that were laid out at different times, meeting at a crooked seam
    seam = Noise(int(rng.integers(1 << 30)))
    for part, turn in enumerate((turn0, turn0 + rng.uniform(0.35, 0.75))):
        ca, sa = math.cos(turn), math.sin(turn)
        for axis, gap in ((0, rng.uniform(8.0, 9.5)), (1, rng.uniform(10.0, 13.0))):
            line = -230.0 + rng.uniform(0, gap)
            while line < 230.0:
                main_street = rng.random() < 0.13
                t = np.arange(-230.0, 230.0, 3.0 if main_street else 3.7)
                a, b = (np.full(len(t), line), t) if axis == 0 else (t, np.full(len(t), line))
                x = cu + a * ca - b * sa + (fbm(warp, a / 50.0, b / 50.0) - 0.5) * 16
                y = cv + a * sa + b * ca + (fbm(warp, a / 50.0 + 7, b / 50.0) - 0.5) * 16
                mine = (fbm(seam, x / 60.0, y / 60.0) > 0.5) == bool(part)
                built = fbm(seam, x / 13.0 + 30, y / 13.0) > 0.30
                d = depth(x, y)
                ok = mine & (built | main_street) & keep_by(d) & (x > left) & (x < left + CELL_W) & (y > top) & (y < top + CELL_H)
                colour = main if rng.random() < 0.7 else (WARM if rng.random() < 0.6 else COOL)
                put(x[ok], y[ok], colour, 2.3 if main_street else 1.05)
                if main_street or rng.random() < 0.35:
                    fine = np.arange(-230.0, 230.0, 1.2)
                    a, b = (np.full(len(fine), line), fine) if axis == 0 else (fine, np.full(len(fine), line))
                    x = cu + a * ca - b * sa + (fbm(warp, a / 50.0, b / 50.0) - 0.5) * 16
                    y = cv + a * sa + b * ca + (fbm(warp, a / 50.0 + 7, b / 50.0) - 0.5) * 16
                    d = depth(x, y)
                    ok = ((fbm(seam, x / 60.0, y / 60.0) > 0.5) == bool(part)) & (d < 1.0) & (x > left) & (x < left + CELL_W)
                    put(x[ok], y[ok], colour, 0.26 if main_street else 0.11, 0.25)
                line += gap * rng.uniform(0.8, 1.25)
    # the old through road: here and there along each stroke, never the whole of it
    for q, s in lines:
        at = np.arange(0, s[-1], 4.0)
        x, y, dx, dy = along(q, s, at)
        o = (fbm(warp, at / 25.0, np.full(len(at), 3.0)) - 0.5) * 22
        ok = fbm(warp, at / 40.0, np.full(len(at), 9.0)) > 0.42
        put((x - dy * o)[ok], (y + dx * o)[ok], main, 3.4)
        for side in (-15.0, 15.0):
            fine = np.arange(0, s[-1], 3.4)
            x, y, dx, dy = along(q, s, fine)
            o = side + (fbm(warp, fine / 28.0, np.full(len(fine), side)) - 0.5) * 9
            ok = fbm(warp, fine / 34.0, np.full(len(fine), side + 40.0)) > 0.46
            put((x - dy * o)[ok], (y + dx * o)[ok], main if side < 0 else WARM, 2.0)
        # roads that leave the district and thin out into the country
        for _ in range(int(s[-1] / 55)):
            x, y, dx, dy = along(q, s, np.array([rng.uniform(8, s[-1] - 8)]))
            side = rng.choice((-1.0, 1.0))
            ang = math.atan2(dx[0] * side, -dy[0] * side) + rng.normal(0, 0.6)
            px, py = x[0] + math.cos(ang) * 20, y[0] + math.sin(ang) * 20
            for i in range(int(rng.integers(4, 12))):
                ang += rng.normal(0, 0.22)
                px, py = px + math.cos(ang) * 4.6, py + math.sin(ang) * 4.6
                lamps.add(px + rng.normal(0, 0.6), py + rng.normal(0, 0.6), main, 0.7 * math.exp(-i / 5.0) * rng.lognormal(0, 0.5))
    # roofs and yards, thick in the district and ragged past it
    n = 9000
    x, y = left + rng.uniform(0, CELL_W, n), top + rng.uniform(0, CELL_H, n)
    d = depth(x, y)
    ok = (rng.random(n) < np.where(d < -4, 1.0, np.exp(-(d + 4) / 5.0))) & (fbm(seam, x / 11.0, y / 11.0 + 50) > 0.33)
    m = int(ok.sum())
    tint = np.array((SODIUM, WARM, COOL))[rng.choice(3, m, p=(0.42, 0.40, 0.18))]
    lamps.add(x[ok], y[ok], tint, 0.34 * rng.lognormal(0, 0.8, m))
    # the district's own glow off its ground
    n = 2500
    x, y = left + rng.uniform(0, CELL_W, n), top + rng.uniform(0, CELL_H, n)
    ok = depth(x, y) < 0
    lamps.add(x[ok], y[ok], SODIUM, 0.42)
    # white yards, a sign or two
    for _ in range(int(total / 34)):
        q, s = lines[rng.integers(len(lines))]
        x, y, dx, dy = along(q, s, np.array([rng.uniform(0, s[-1])]))
        o = rng.uniform(-14, 14)
        m = int(rng.integers(2, 7))
        tint = (COOL, COOL, WARM, GREEN, BLUE)[rng.choice(5, p=(0.42, 0.2, 0.22, 0.08, 0.08))]
        lamps.add(x - dy * o + rng.normal(0, 2.4, m), y + dx * o + rng.normal(0, 1.7, m), tint, rng.uniform(1.2, 3.6))
    u, v, c, e, _ = lamps.all()
    light = lens(splat(u, v, c, e * 1.2, CELL_W, CELL_H, left, top), 0.05)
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
