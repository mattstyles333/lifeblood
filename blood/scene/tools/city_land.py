"""City's land by night, from NASA astronaut photographs of real cities (docs/sources.md), seen from an aeroplane.

    python3 -P tools/city_land.py BAKE [--sources DIR] [PLACE_FIGURE ...]

Places are art px of a 1080 x 2340 window, y down. The land is one photograph laid on a ground plane under a camera
whose horizon stands 260 px above the window, so what is higher is further, smaller and hazier; a second lies beyond
its sea, and a highway from a third crosses the water. The figures are the streets of a fourth, a bright avenue with
its cross streets bent along each stroke. The pictures are fetched into DIR (BAKE/sources) if missing and must match
their pinned hashes. Writes into BAKE: `ground.npy` (linear light, the canvas), `aux.npy` (how much of a place is
outer suburb, the land's tone for the blue hour), `wet.npy`, `digits.npy` (each figure in each place, light and the
order its blocks switch in), and `roads.json`."""
import hashlib
import json
import math
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

# The canvas: art px -60..1140 across, -40..1160 down.
LEFT, TOP, W, H = -60, -40, 1200, 1200
# Figures: each place's middle, their middle down, their size, and the cell each is baked in.
PLACES = [130.0, 338.0, 736.0, 950.0]
MID_V, DIGIT_W, DIGIT_H = 568.0, 144.0, 290.0
CELL_W, CELL_H = 250, 380
COLON = [(540.0, 514.0), (536.0, 633.0)]
HORIZON, FOCAL = -260.0, 1380.0
HEIGHT = MID_V - HORIZON  # of the eye over the ground; one unit of ground is one px across at the figures
# The window's lower edge, art px: tools/city_scene.py sweeps the frame along it, tools/city_pack.py covers below it.
RIM = [(-160, 850), (-40, 990), (110, 1072), (300, 1112), (520, 1110), (720, 1072), (880, 996), (1010, 890), (1130, 752), (1230, 600)]

SOURCES = {
    # name: (NASA id, sha256 of images-assets.nasa.gov/image/ID/ID~orig.jpg)
    'baku': ('iss069e091732', 'caf7c46ffe1e8d33c6acc5fdc8e0c2acacae689155dc6ee1388f4042a1d6c465'),
    'istanbul': ('iss032e017547', 'eadef96142259cbab838a8d0e0f9e695ec58620bba02f604e9eb00da06b0cb01'),
    'dubai': ('iss030e099324', '626092147934639ee92711fcea47b2e1e0c3c71143bbadcd55cc44a68f66e301'),
}

# Baku, turned half round: its bay lies beyond its streets. Photo px per ground unit, and the turned photo's px that
# stands at screen (540, ANCHOR_V).
BAKU_S, ANCHOR, ANCHOR_V = 1.7, (3300.0, 1700.0), 330.0

# Dubai's highway, photo px: the bridge over the sea.
HIGHWAY = [(900 + x * 1.864, 850 + y * 1.864) for x, y in (
    (655, 141), (700, 120), (760, 112), (820, 106), (900, 105), (970, 104), (1100, 106), (1200, 104), (1300, 103), (1360, 93))]


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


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


def resample(q, s, at):
    """Places and unit directions at lengths `at`; past the ends the line runs on straight."""
    def place(a):
        x, y = np.interp(a, s, q[:, 0]), np.interp(a, s, q[:, 1])
        for end, other, past in ((0, 12, np.minimum(a, 0)), (-1, -13, np.maximum(a - s[-1], 0))):
            d = (q[end] - q[other]) if end == -1 else (q[other] - q[end])
            d = d / max(np.linalg.norm(d), 1e-6)
            x, y = x + past * d[0], y + past * d[1]
        return x, y
    x, y = place(at)
    ax, ay = place(at + 9.0)
    bx, by = place(at - 9.0)
    dx, dy = ax - bx, ay - by
    n = np.maximum(np.hypot(dx, dy), 1e-6)
    return x, y, dx / n, dy / n


# ---- the photographs ----

def fetch(folder, name):
    ident, digest = SOURCES[name]
    path = folder / f'{ident}.jpg'
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f'https://images-assets.nasa.gov/image/{ident}/{ident}~orig.jpg', path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        sys.exit(f'{path}: not the picture this was made from')
    return path


class Photo:
    """A photograph ready to be sampled: colour noise smoothed away, the sensor's floor taken to true black, and no
    red lamps (red belongs to the ask)."""

    def __init__(self, folder, name, floor):
        a = np.asarray(Image.open(fetch(folder, name)).convert('RGB'), np.float64) / 255
        lum = a @ np.array((0.3, 0.55, 0.15))
        chroma = a - lum[..., None]
        for k in range(3):
            chroma[..., k] = box(chroma[..., k], 2)
        soft = box(lum, 1)
        # grain is smoothed where it is dim, lamps stay as sharp as they were
        keep = smooth(0.05, 0.28, soft)
        lum = lum * keep + soft * (1 - keep)
        a = np.clip(lum[..., None] + chroma, 0, 1)
        a = np.clip((a - floor) / (1 - floor), 0, 1)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        g = np.maximum(g, 0.56 * r)
        a[..., 1] = g
        a[..., 2] = np.minimum(b, np.where(r > 1.5 * g, g, 1.0))
        self.a = a.astype(np.float32)
        self.soft = {}

    def sample(self, x, y, soften=0):
        """Bilinear; outside is black."""
        a = self.a
        if soften:
            if soften not in self.soft:
                self.soft[soften] = np.stack([np.maximum(box(box(self.a[..., k], soften), soften), 0) for k in range(3)], -1).astype(np.float32)
            a = self.soft[soften]
        h, w = a.shape[:2]
        inside = (x >= 0) & (x < w - 1) & (y >= 0) & (y < h - 1)
        x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
        i, j = x.astype(np.int64), y.astype(np.int64)
        fx, fy = (x - i)[..., None].astype(np.float32), (y - j)[..., None].astype(np.float32)
        out = ((a[j, i] * (1 - fx) + a[j, i + 1] * fx) * (1 - fy) + (a[j + 1, i] * (1 - fx) + a[j + 1, i + 1] * fx) * fy)
        return out * inside[..., None]


def box(img, r):
    """Mean over (2r+1) squared, edges held."""
    k = 2 * r + 1
    p = np.pad(img, r + 1, mode='edge')
    c = p.cumsum(0).cumsum(1)
    out = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return out[:img.shape[0], :img.shape[1]] / (k * k)


# ---- the land ----

def screen_of(xr, yr):
    """Where a px of the turned Baku picture stands on screen."""
    k0 = ANCHOR_V - HORIZON
    z0 = FOCAL * HEIGHT / k0
    z = z0 + (ANCHOR[1] - yr) / BAKU_S
    v = FOCAL * HEIGHT / z + HORIZON
    u = 540.0 + (xr - ANCHOR[0]) / BAKU_S * (v - HORIZON) / HEIGHT
    return u, v


def baku_screen(x, y):
    """The same for a px of the picture as taken, given at 1600 wide."""
    return screen_of(5568 - x * 3.48, 3712 - y * 3.48)


def layer(u, v, photos):
    """The land at art places (arrays): display colour."""
    k = np.maximum(v - HORIZON, 60.0)
    x, z = (u - 540.0) * HEIGHT / k, FOCAL * HEIGHT / k
    z0 = FOCAL * HEIGHT / (ANCHOR_V - HORIZON)
    xr, yr = ANCHOR[0] + x * BAKU_S, ANCHOR[1] - (z - z0) * BAKU_S
    near = photos['baku'].sample(5567 - xr, 3711 - yr, 1)
    # beyond the sea: another coast city, far off and so pressed flat
    fx, fy = 120 + (u + 60) * 3.4, 2560 + (v - 175) * 8.2
    far = photos['istanbul'].sample(fx, fy, 2) * 1.25
    edge = 150 + (fbm(Noise(5), u / 90.0, u * 0 + 1) - 0.5) * 50
    wfar = (1 - smooth(-18, 22, v - edge))[..., None]
    out = near * (1 - wfar) + far * wfar
    # below the figures, Istanbul's close amber streets take over, along a ragged line
    wlow = smooth(690.0, 800.0, v + (fbm(Noise(6), u / 70.0, v / 70.0) - 0.5) * 120.0)[..., None]
    z9 = FOCAL * HEIGHT / (900.0 - HORIZON)
    low = photos['istanbul'].sample(1330 + x * 1.25, 2050 - (z - z9) * 1.25, 0)
    return out * (1 - 0.7 * wlow) + np.maximum(out * 0.7, np.clip(low * 1.75, 0, 1)) * 0.7 * wlow


def bridge_line():
    """Over the water, from the right edge to the far shore."""
    return spline([(1160, 268), (1010, 238), (880, 214), (760, 184), (660, 150), (590, 128)])


def strip(photo, x, y, avenue, start, scale):
    """A road of a photograph laid along a line given by art places: `along` (x) and `across` (y)."""
    q, s = spline(avenue, 4.0)
    px, py, dx, dy = resample(q, s, start + x / scale)
    o = y / scale
    return photo.sample(px - dy * o, py + dx * o)


def near_line(u, v, q):
    """For each place: length along a 1 px sampled line to its nearest point, and the signed distance off it."""
    best = np.full(u.shape, 1e18)
    index = np.zeros(u.shape, np.int64)
    for i in range(len(q)):
        d = (u - q[i, 0]) ** 2 + (v - q[i, 1]) ** 2
        closer = d < best
        best = np.where(closer, d, best)
        index = np.where(closer, i, index)
    j = np.clip(index, 2, len(q) - 3)
    dx, dy = q[j + 2, 0] - q[j - 2, 0], q[j + 2, 1] - q[j - 2, 1]
    n = np.maximum(np.hypot(dx, dy), 1e-6)
    dx, dy = dx / n, dy / n
    ox, oy = u - q[index, 0], v - q[index, 1]
    over = ox * dx + oy * dy
    across = ox * -dy + oy * dx
    step = 1.0
    along = index * step + np.where((index == 0) | (index == len(q) - 1), over, 0.0)
    return along, across, np.sqrt(best)


def to_light(d):
    """Display colour to the linear light the shader shows as that colour."""
    return -np.log(1 - np.clip(d, 0, 0.985) ** 1.4) / 2.6


def halo(light, much=1.0):
    """Only the brightest cores glow, a little."""
    hot = np.maximum(light - 0.55, 0.0)
    return light + (blur(hot, 1.8) * 0.40 + blur(hot, 6.0) * 0.20) * much


def ground(photos):
    ss = 3
    yy, xx = np.mgrid[0:H * ss, 0:W * ss]
    out = np.zeros((H, W, 3))
    for part in range(0, H * ss, 600):
        u = LEFT + (xx[part:part + 600] + 0.5) / ss
        v = TOP + (yy[part:part + 600] + 0.5) / ss
        c = layer(u, v, photos)
        h = c.shape[0] // ss
        out[part // ss:part // ss + h] = c.reshape(h, ss, W, ss, 3).mean((1, 3))
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx + LEFT + 0.5, yy + TOP + 0.5
    # contrast as a photograph printed for a dark room: dim speckle down, lamps up
    out = np.clip(out ** 1.12 * 1.22, 0, 1)
    # further is hazier and fainter
    hazy = smooth(420.0, -20.0, v)[..., None]
    out = out * (1 - 0.6 * hazy) + blur(out, 1.2) * 0.6 * hazy
    out = out * (1 - 0.30 * hazy)
    # the figures' own ground and the insides of the counters are kept quiet
    quiet = np.zeros_like(u)
    for pu in PLACES:
        d = np.hypot(np.maximum(np.abs(u - pu) - 92.0, 0), np.maximum(np.abs(v - MID_V) - 156.0, 0))
        quiet = np.maximum(quiet, 1 - smooth(8.0, 62.0, d))
    for cu, cv in COLON:
        quiet = np.maximum(quiet, 1 - smooth(30.0, 66.0, np.hypot(u - cu, v - cv)))
    band = smooth(350.0, 440.0, v) * (1 - smooth(700.0, 790.0, v))
    quiet = np.maximum(quiet, band * 0.7)
    out = out * (1 - 0.78 * quiet)[..., None]
    rim = np.interp(u, [p[0] for p in RIM], [p[1] for p in RIM]) - v
    near = smooth(690.0, 800.0, v)
    out = out * (1 - near * (1 - (0.55 * (0.10 + 0.90 * smooth(10.0, 300.0, rim)))))[..., None]

    # the bridge: Dubai's highway laid over the sea
    q, s = bridge_line()
    box_ = (slice(int(100 - TOP), int(300 - TOP)), slice(int(560 - LEFT), W))
    along, across, dist = near_line(u[box_], v[box_], q)
    size = np.clip((v[box_] - HORIZON) / 560.0, 0.6, 1.0)
    road = strip(photos['dubai'], along, across / size, HIGHWAY, 250.0, 0.30)
    mask = (1 - smooth(2.5, 7.5, dist / size))[..., None]
    deck = road * mask * 1.25 * (v[box_][..., None] > 100)
    out[box_] = np.maximum(out[box_], deck)
    # its piers' lamps standing in the water under it, drawn out by the swell
    for d in range(3, 26):
        out[box_][d:] += deck[:-d] * 0.012 * math.exp(-d / 9.0)
    return np.clip(out, 0, 1)


def water(light):
    """Where the sea is: below the far coast, above the near one, and nothing built for a long way round."""
    yy, xx = np.mgrid[0:H, 0:W]
    v = yy + TOP + 0.5
    built = blur(light.sum(-1) / 3, 14.0)
    return (built < 0.012) & (v > 90) & (v < 480)


def tone(light, wet):
    """The land as the blue hour shows it: water darkest, open ground, the built places a little paler."""
    built = blur(light.sum(-1) / 3, 9.0)
    out = 0.28 + 0.6 * np.clip(built / 0.08, 0, 1) ** 0.7 + 0.12 * (fbm(Noise(61), *np.meshgrid(np.arange(W) / 40.0, np.arange(H) / 14.0)) - 0.5)
    return np.clip(np.where(wet, 0.14, out), 0, 1)


# ---- the figures ----

def arc(cx, cy, rx, ry, a0, a1, n=20):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def strokes(d):
    """Figure `d` as roads in a box 100 x 200."""
    if d == 0:
        return [arc(50, 56, 48, 56, 180, 360) + arc(50, 144, 48, 56, 0, 180) + [(2, 56)]]
    if d == 1:
        return [[(26, 32), (62, 0)], [(62, 0), (62, 200)]]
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


def dense(pts, step=6.0):
    """Straight roads stay straight through the spline: points all along them."""
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(int(math.dist(a, b) / step), 1)
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    return out + [pts[-1]]


# Photo px of Istanbul per art px in the figures and the colon, and half a stroke's width, art px.
TEXTURE, HALF = 1.05, 27.0


def quarters(photo):
    """Stretches of Istanbul built up all over, best first: (x, y, angle). No water, no park, no empty hill."""
    lum = photo.a @ np.array((0.3, 0.55, 0.15), np.float32)
    photo.even = blur(lum.astype(np.float64), 9.0).astype(np.float32)
    built = (blur(lum.astype(np.float64), 22.0) > 0.07).astype(np.float64)
    h, w = lum.shape
    rng = np.random.default_rng(12)
    u, v = np.meshgrid(np.linspace(-105, 105, 9), np.linspace(-170, 170, 13))
    found = []
    for x, y, a in zip(rng.uniform(250, w - 250, 40000), rng.uniform(250, h - 250, 40000), rng.uniform(-math.pi, math.pi, 40000)):
        if built[int(y), int(x)] < 1:
            continue
        px = x + (u * math.cos(a) - v * math.sin(a)) * TEXTURE
        py = y + (u * math.sin(a) + v * math.cos(a)) * TEXTURE
        found.append((built[np.clip(py, 0, h - 1).astype(int), np.clip(px, 0, w - 1).astype(int)].mean(), x, y, a))
    found.sort(reverse=True)
    out = []
    for score, x, y, a in found:
        if all(math.hypot(x - ox, y - oy) > 75 for ox, oy, _ in out):
            out.append((x, y, a))
        if len(out) == 60:
            break
    return out


def district(photo, x, y):
    """The town's own streets at photo places, printed up so that every part of it is as built as the next, blocks,
    streets and junctions kept: warm, with its white districts, never blue."""
    h, w = photo.even.shape
    c = photo.sample(x, y)
    local = photo.even[np.clip(y, 0, h - 1).astype(int), np.clip(x, 0, w - 1).astype(int)]
    lum = c @ np.array((0.3, 0.55, 0.15), np.float32)
    gain = np.clip(0.37 / np.maximum(local, 0.02), 1.4, 5.5)
    # blocks stay dark between their streets; the junctions, its brightest places, stand out
    new = np.clip(lum * gain, 0, 1.3) ** 1.3 * 1.1
    out = c * (new / np.maximum(lum, 1e-4))[..., None]
    out[..., 2] = np.minimum(out[..., 2], out[..., 1] * 0.86)
    return out * np.minimum(1.0, 0.91 / np.maximum(out.max(-1), 1e-4))[..., None]


def turned(at, u, v):
    """Photo places for art places (u, v) about a quarter."""
    x, y, a = at
    return x + (u * math.cos(a) - v * math.sin(a)) * TEXTURE, y + (u * math.sin(a) + v * math.cos(a)) * TEXTURE


def built_up(photo, first, u, v, ss):
    """A quarter's streets at art places (u, v); where it has a flat stretch (a park, a yard, bare brown ground),
    other quarters' streets take its place."""
    out, have = None, None
    for k in (0, 17, 31, 43):
        px, py = turned(photo.quarters[(first + k) % len(photo.quarters)], u, v)
        c = district(photo, px, py)
        lum = c[::ss, ::ss] @ np.array((0.3, 0.55, 0.15))
        lamps = blur(np.abs(lum - blur(lum, 2.5)), 7.0)
        here = np.repeat(np.repeat(smooth(0.045, 0.095, lamps), ss, 0), ss, 1)[..., None]
        if out is None:
            out, have = c, here
        else:
            add = here * (1 - have)
            out, have = out * (1 - add) + c * add, have + add
    return out


def figure(photos, place, d):
    """A district shaped as figure `d`: a stretch of Istanbul's densest streets, the stroke wide of them, its edge
    fraying street by street into the dark. Returns its light in its own cell and the order its blocks come on."""
    rng = np.random.default_rng(3000 + place * 10 + d)
    photo = photos['istanbul']
    cu, cv = PLACES[place], MID_V
    left, top = round(cu - CELL_W / 2), round(cv - CELL_H / 2)
    lines = []
    for line in strokes(d):
        pts = [(cu + (x / 100 - 0.5) * DIGIT_W, cv + (y / 200 - 0.5) * DIGIT_H) for x, y in line]
        lines.append(spline(pts if len(pts) > 3 else dense(pts), 1.0))
    total = sum(s[-1] for _, s in lines)
    ss = 2
    yy, xx = np.mgrid[0:CELL_H * ss, 0:CELL_W * ss]
    u, v = left + (xx + 0.5) / ss, top + (yy + 0.5) / ss
    dist = np.full(u.shape, 1e9)
    for q, s in lines:
        dist = np.minimum(dist, near_line(u, v, q)[2])
    warp = Noise(int(rng.integers(1 << 30)))
    ragged = (fbm(warp, u / 14.0, v / 14.0, 3) - 0.5) * 8.0
    first = (place * 13 + d * 3) % len(photo.quarters)
    town_ = built_up(photo, first, u - cu, v - cv, ss)
    lum = town_ @ np.array((0.3, 0.55, 0.15))
    # the edge thins: blocks go dark first, then only the streets and their lamps run on, fainter and fainter
    at = dist + ragged
    out_ = smooth(HALF - 12.0, HALF + 4.0, at)
    street = smooth(0.14, 0.52, lum)
    inner = (1 - 0.75 * out_) * (1 - out_ * (1 - street))
    fringe = street * (1 - smooth(HALF - 3.0, HALF + 9.0, at)) * 0.42
    out = town_ * np.maximum(inner * (1 - smooth(HALF + 1.0, HALF + 7.0, at)), fringe)[..., None]
    out = out.reshape(CELL_H, ss, CELL_W, ss, 3).mean((1, 3))
    light = halo(to_light(out), 0.4)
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


def town(photos, out, cu, cv, which, radius=27.0):
    """One dot of the colon: a round small town of the figures' own texture, put into the land (display colour)."""
    yy, xx = np.mgrid[-52:53, -52:53]
    u, v = cu + xx, cv + yy
    photo = photos['istanbul']
    c = district(photo, *turned(photo.quarters[which], xx, yy))
    d = np.hypot(xx, yy) + (fbm(Noise(which), u / 8.0, v / 8.0, 3) - 0.5) * 11
    lum = c @ np.array((0.3, 0.55, 0.15))
    mask = np.maximum(1 - smooth(radius - 5, radius + 4, d), smooth(0.22, 0.45, lum) * (1 - smooth(radius + 2, radius + 13, d)) * 0.7)
    lit = c * mask[..., None]
    j, i = int(cv - TOP) - 52, int(cu - LEFT) - 52
    out[j:j + 105, i:i + 105] = np.maximum(out[j:j + 105, i:i + 105], lit)


# ---- what moves ----

def roads():
    """The agents' roads, on the pictures' own highway, coast and bridge, and the beacon on Baku's pier."""
    # Only where they are seen: above and below the figures, never under them. One an agent, in this order.
    lines = [
        # the coast road of the bay, along the seafront (picture as taken, at 1600 wide)
        [baku_screen(*p) for p in ((330, 640), (400, 600), (450, 620), (475, 585), (540, 570), (640, 585), (720, 615), (790, 650), (850, 700), (885, 790))],
        # the near town's main avenue, under the figures (art px)
        [(14, 772), (100, 764), (160, 800), (228, 840), (320, 856), (420, 852), (500, 838), (566, 822), (622, 808)],
        # the bridge
        [(float(x), float(y)) for x, y in bridge_line()[0][::20] if x <= 1072],
        # the road round the near town's headland
        [(372, 748), (480, 762), (562, 768), (622, 776), (644, 808), (634, 846), (578, 862), (500, 868), (420, 886), (360, 904), (282, 924)],
        # the avenue across the far side of town
        [(34, 336), (110, 344), (198, 352), (300, 361), (420, 369), (520, 383), (600, 408), (680, 416)],
    ]
    out = []
    for road in lines:
        q, s = spline(road, 2.0)
        at = np.linspace(0, s[-1], 24)
        out.append({'points': [[float(np.interp(a, s, q[:, 0])), float(np.interp(a, s, q[:, 1]))] for a in at], 'length': float(s[-1])})
    return {'roads': out, 'beacon': baku_screen(500, 694)}


if __name__ == '__main__':
    args = sys.argv[1:]
    bake = Path(args.pop(0))
    bake.mkdir(parents=True, exist_ok=True)
    folder = bake / 'sources'
    if args[:1] == ['--sources']:
        folder = Path(args[1])
        args = args[2:]
    photos = {'baku': Photo(folder, 'baku', 0.035), 'istanbul': Photo(folder, 'istanbul', 0.035),
              'dubai': Photo(folder, 'dubai', 0.085)}
    shown = ground(photos)
    photos['istanbul'].quarters = quarters(photos['istanbul'])
    for (cu, cv), which in zip(COLON, (41, 47)):
        town(photos, shown, cu, cv, which)
    light = halo(to_light(shown))
    wet = water(light)
    yy, xx = np.mgrid[0:H, 0:W]
    away = np.hypot((xx + LEFT - 540.0) / 1.5, yy + TOP - MID_V)
    np.save(bake / 'ground.npy', light.astype(np.float32))
    np.save(bake / 'aux.npy', np.stack([smooth(300.0, 520.0, away), tone(light, wet)], -1).astype(np.float32))
    np.save(bake / 'wet.npy', wet)
    (bake / 'roads.json').write_text(json.dumps(roads()))
    figs = np.zeros((4, 10, CELL_H, CELL_W, 4), np.float32)
    old = bake / 'digits.npy'
    if args and old.exists():
        figs = np.load(old)
    for p in range(4):
        for d in range(10):
            if args and f'{p}{d}' not in args:
                continue
            light, block = figure(photos, p, d)
            figs[p, d, ..., :3], figs[p, d, ..., 3] = light, block
    np.save(old, figs)
    print('land made', 'beacon', roads()['beacon'])
