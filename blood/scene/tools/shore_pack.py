"""Packs the Shore's picture into host/shore_art.bin, and writes shaders/shore_atlas.glsl with where things lie.

    python3 -P tools/shore_pack.py BAKE SRC host/shore_art.bin

BAKE is shore_scene.py's output. SRC holds Poly Haven's `kloofendal_38d_partly_cloudy_puresky.npy` (the 4k HDRI as a
float array, top row first). The moon is host/art/moon.jpg (NASA LRO). The foam's net and the water's slopes are worked
out here; both tiles wrap."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baked  # noqa: E402
import shore_strokes as S  # noqa: E402

BAKE, SRC, OUT = (Path(p) for p in sys.argv[1:4])
HERE = Path(__file__).resolve().parent.parent
WIDE, TALL = 2160, 5060
SAND_TOP, ROCK_ROWS, SKY_ROWS = 560, 660, 400
MOON = 76
FIGS, LIGHTS = 2120, 4220
LOW = (162, 210)          # a figure's light, at three fifths: its grain comes back from the beach's
tex = np.zeros((TALL, WIDE, 4), np.uint8)


def load(name):
    return np.load(BAKE / f'{name}.npy').astype(np.float32)


def root(v, top):
    return np.round(np.sqrt(np.clip(v / top, 0, 1)) * 255).astype(np.uint8)


def byte(v):
    return np.round(np.clip(v, 0, 1) * 255).astype(np.uint8)


def light(a):
    """Moon and sky radiance, straight from premultiplied."""
    cover = np.maximum(a[..., 3], 1e-4)
    return a[..., 0] / cover, a[..., 1] / cover


def soften(a):
    """The sky's share is all noise past a pixel or two, and noise packs badly."""
    for axis in (0, 1):
        a = (np.roll(a, 1, axis) + 2 * a + np.roll(a, -1, axis)) / 4
    return a


# ---- the beach
sand = load('sand')[SAND_TOP:]
moon, sky = light(sand)
n = tex[0:S.H - SAND_TOP, 0:S.W]
n[..., 0], n[..., 1], n[..., 3] = root(moon, 1.0), root(soften(sky), 0.25), byte(sand[..., 3])

# ---- the rocks and the headland
rock = load('rocks')[:ROCK_ROWS]
moon, sky = light(rock)
n = tex[0:ROCK_ROWS, S.W:]
cover = rock[..., 3]
n[..., 0], n[..., 1], n[..., 3] = root(moon, 1.0), root(sky, 0.25), byte(cover)
# each rock's likeness in the water under its own foot
for col in range(S.W):
    base, gone = -1, 0
    for row in range(int(S.HORIZON) + 3, ROCK_ROWS):
        if cover[row, col] > 0.5:
            base, gone = row, 0
        elif base >= 0:
            gone = row - base
            if gone < 70 and 2 * base - row >= 0:
                n[row, col, 2] = byte(cover[2 * base - row, col] * np.exp(-gone / 45))

# ---- the sky's clouds: the broken altocumulus round the HDRI's bright disc, laid round our moon
hdr = np.load(SRC / 'kloofendal_38d_partly_cloudy_puresky.npy').astype(np.float32)
lum = hdr @ np.array([0.21, 0.72, 0.07], np.float32)
white = np.clip((hdr[..., 0] / np.maximum(hdr[..., 2], 1e-4) - 0.50) / 0.34, 0, 1)
sun_y, sun_x = 593, 2456
STEP = 1.05
yy, xx = np.mgrid[0:SKY_ROWS, 0:S.W].astype(np.float32)
hx = sun_x + (xx - 893) * STEP
hy = np.clip(sun_y + (yy - 150) * STEP * 1.3, 0, hdr.shape[0] - 2)


def sample(a, x, y):
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - ix, y - iy
    ix %= a.shape[1]
    jx = (ix + 1) % a.shape[1]
    return (a[iy, ix] * (1 - fx) * (1 - fy) + a[iy, jx] * fx * (1 - fy)
            + a[iy + 1, ix] * (1 - fx) * fy + a[iy + 1, jx] * fx * fy)


cloud = sample(white, hx, hy)
bright = sample(lum, hx, hy)


def blur(a, r):
    for axis in (0, 1):
        c = np.cumsum(np.pad(a, [(r + 1, r) if k == axis else (0, 0) for k in (0, 1)], mode='edge'), axis=axis, dtype=np.float64)
        a = ((np.take(c, range(2 * r + 1, c.shape[axis]), axis) - np.take(c, range(0, c.shape[axis] - 2 * r - 1), axis))
             / (2 * r + 1)).astype(np.float32)
    return a


# the clouds' own relief, with the sun's glare divided out
relief = np.clip(bright / np.maximum(blur(bright, 28), 1e-3) - 0.72, 0, 0.8) / 0.8
sky_tex = tex[ROCK_ROWS:ROCK_ROWS + SKY_ROWS, S.W:]
sky_tex[..., 0], sky_tex[..., 1], sky_tex[..., 3] = byte(cloud), byte(relief), 255

# ---- the moon's face, from the LRO mosaic
face = np.asarray(Image.open(HERE / 'host/art/moon.jpg').convert('L'), np.float32) / 255
yy, xx = (np.mgrid[0:MOON, 0:MOON].astype(np.float32) + 0.5) / MOON * 2 - 1
xx, yy = xx * 1.06, yy * 1.06
r2 = xx * xx + yy * yy
zz = np.sqrt(np.clip(1 - r2, 0, 1))
lat, lon = np.arcsin(np.clip(-yy, -1, 1)), np.arctan2(xx, np.maximum(zz, 1e-4))
u = (lon / (2 * np.pi) + 0.5) * (face.shape[1] - 2)
v = (0.5 - lat / np.pi) * (face.shape[0] - 2)
disc = sample(face, u, v)
disc = np.clip((disc - 0.1) * 1.35 + 0.1, 0, 1) * (0.55 + 0.45 * zz ** 0.35)
edge = np.clip((1 - np.sqrt(r2)) * MOON / 2.12 + 0.5, 0, 1)
m = tex[1002:1002 + MOON, 2:2 + MOON]
m[..., 0], m[..., 3] = byte(disc * edge), byte(edge)

# ---- the foam's net and the water's slopes, two tiles of 1024
T, FT, WT = 1024, 768, 512
rng = np.random.default_rng(7)


def tile_noise(cell, seed):
    n = FT // cell
    g = np.random.default_rng(seed).random((n, n)).astype(np.float32)
    t = np.arange(FT, dtype=np.float32) / cell
    i = t.astype(int) % n
    f = t - np.floor(t)
    f = f * f * (3 - 2 * f)
    a = g[i][:, i] * (1 - f) + g[i][:, (i + 1) % n] * f
    b = g[(i + 1) % n][:, i] * (1 - f) + g[(i + 1) % n][:, (i + 1) % n] * f
    return a * (1 - f[:, None]) + b * f[:, None]


def worley(cell, seed, wx, wy):
    """Distance to the border between a point's two nearest seeds, and to the nearest, in cells; wraps."""
    n = FT // cell
    pts = np.random.default_rng(seed).random((n, n, 2)).astype(np.float32)
    yy, xx = np.mgrid[0:FT, 0:FT].astype(np.float32)
    x, y = (xx + wx) / cell, (yy + wy) / cell
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    one = np.full((FT, FT), 9, np.float32)
    two = one.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            p = pts[(iy + dy) % n, (ix + dx) % n]
            d = np.hypot(ix + dx + p[..., 0] - x, iy + dy + p[..., 1] - y).astype(np.float32)
            nearer = d < one
            two = np.where(nearer, one, np.minimum(two, d))
            one = np.minimum(one, d)
    return two - one, one


warp_x = (tile_noise(64, 1) - 0.5) * 46 + (tile_noise(16, 2) - 0.5) * 12
warp_y = (tile_noise(64, 3) - 0.5) * 46 + (tile_noise(16, 4) - 0.5) * 12
big, _ = worley(128, 5, warp_x, warp_y)
mid, _ = worley(32, 6, warp_x * 0.7, warp_y * 0.7)
small, _ = worley(16, 8, warp_x * 0.4, warp_y * 0.4)
# how far into a hole: 0 on a strand. Big holes, with finer nets in some of them and in the strands.
net = np.minimum(big * 1.05, mid * 1.5 + 0.55 * np.clip(tile_noise(64, 9) * 2 - 0.6, 0, 1))
net = np.minimum(net, small * 1.9 + 0.75 * np.clip(tile_noise(32, 10) * 2.4 - 0.8, 0, 1))
holes, near = worley(8, 11, warp_x * 0.2, warp_y * 0.2)
bubbles = np.clip(1.15 - holes * 3.2, 0, 1) * 0.6 + np.clip((near - 0.16) * 2.4, 0, 1) * 0.4
foam = tex[1080:1080 + FT, 0:FT]
foam[..., 0], foam[..., 1], foam[..., 2], foam[..., 3] = byte(net), byte(bubbles), byte(tile_noise(8, 12) * 0.5
                                                                                   + tile_noise(32, 13) * 0.5), 255

# slopes of a wrapping sea: a sum of waves, most of them running towards the shore
ky, kx = np.meshgrid(np.fft.fftfreq(WT) * WT, np.fft.fftfreq(WT) * WT, indexing='ij')
k = np.hypot(kx, ky)
amp = np.where((k > 2) & (k < 200), np.maximum(k, 1) ** -1.9, 0) * (0.35 + 0.65 * (ky / np.maximum(k, 1)) ** 2)
spec = amp * (rng.normal(size=(WT, WT)) + 1j * rng.normal(size=(WT, WT)))
slope_x = np.real(np.fft.ifft2(spec * 1j * kx))
slope_y = np.real(np.fft.ifft2(spec * 1j * ky))
scale = 0.25 / np.sqrt(np.mean(slope_x ** 2 + slope_y ** 2))
height = np.real(np.fft.ifft2(spec))
height = 0.5 + 0.22 * height / height.std()
w = tex[1080:1080 + WT, 1040:1040 + WT]
w[..., 0], w[..., 1] = byte(0.5 + slope_x * scale * 0.7), byte(0.5 + slope_y * scale * 0.7)
w[..., 2], w[..., 3] = byte(height), 255

# ---- the figures: each only as far as its own channel and rim, so that neighbours never cover each other
sw, sh = S.SPRITE
have = []
for slot in range(5):
    x0, y0 = S.box(slot)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    gy = (S.EYE * S.FOCAL / (yy + y0 + 0.5 - S.HORIZON)).astype(np.float32)
    gx = ((xx + x0 + 0.5 - S.W / 2) / S.FOCAL * gy).astype(np.float32)
    for d in ([10] if slot == 4 else range(10)):
        path = BAKE / f'fig{slot}_{d}.npy'
        if not path.exists():
            continue
        lines = S.dots() if d == 10 else S.strokes(slot, d)
        far = S.distance(lines, gx, gy, d == 10) - S.RX
        alpha = 1 - S.smooth(0.030, 0.065, far)
        a = load(f'fig{slot}_{d}')
        moon, sky = light(a)
        water = np.load(BAKE / f'water{slot}_{d}.npy').astype(np.float32)
        at = 40 if slot == 4 else slot * 10 + d
        n = tex[FIGS + at // 8 * sh:FIGS + at // 8 * sh + sh, at % 8 * sw:at % 8 * sw + sw]
        n[..., 2], n[..., 3] = byte(water), byte(alpha)
        keep = alpha > 0

        def small(v):
            return np.asarray(Image.fromarray(np.where(keep, v, 0).astype(np.float32)).resize(LOW, Image.BOX))

        share = np.maximum(small(np.ones_like(moon)), 1e-3)
        top, left = LIGHTS + at // 13 * LOW[1], at % 13 * LOW[0]
        n = tex[top:top + LOW[1], left:left + LOW[0]]
        n[..., 0], n[..., 1] = root(small(moon) / share, 1.0), root(soften(small(sky) / share), 0.25)
        have.append((slot, d))

size = baked.pack([(baked.BOTH, 0, tex)], OUT, step=7)
boxes = ', '.join(f'vec2({x}.0, {y}.0)' for x, y in (S.box(i) for i in range(5)))
(HERE / 'shaders/shore_atlas.glsl').write_text(f"""// Written by tools/shore_pack.py: where things lie in host/shore_art.bin.
const vec2 ATLAS = vec2({WIDE}.0, {TALL}.0);
const float SAND_TOP = {SAND_TOP}.0, ART_ROWS = {S.H}.0, ROCK_ROWS = {ROCK_ROWS}.0, SKY_ROWS = {SKY_ROWS}.0;
const vec2 ROCK_AT = vec2({S.W}.0, 0.0), SKY_AT = vec2({S.W}.0, {ROCK_ROWS}.0);
const vec4 MOON_AT = vec4(2.0, 1002.0, {MOON}.0, {MOON}.0);
const vec2 FOAM_AT = vec2(0.0, 1080.0), WAVE_AT = vec2(1040.0, 1080.0);
const float FOAM_TILE = {FT}.0, WAVE_TILE = {WT}.0, FIGS = {FIGS}.0, LIGHTS = {LIGHTS}.0;
const vec2 LOW = vec2({LOW[0]}.0, {LOW[1]}.0);
const vec2 SPRITE = vec2({sw}.0, {sh}.0);
const vec2 BOXES[5] = vec2[]({boxes});
const float FOCAL = {S.FOCAL}, HORIZON = {S.HORIZON}, EYE = {S.EYE};
""")
print(f'{len(have)} figures, {size / 1e6:.2f} MB')
