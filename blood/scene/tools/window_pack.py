#!/usr/bin/env python3
"""python3 -P tools/window_pack.py RENDERS

Packs Window's one texture into host/window_art.bin from tools/window_sill.py's and window_water.py's renders,
the street of tools/window_bokeh.py and the water of tools/window_glass.py, and writes where things are into shaders/window_art.glsl. NumPy only.

The texture, ART_W x ART_H:
- the figures and the colon, CELL cells eight to a row: cells 0..10 the wiped shape (distance to the edge, when the
  finger passed, what it left in its track), cells 11..21 their beads (normal x, y, cover, height / 6 px);
- the pane's condensation: normal x, y, cover, mist;
- then, once for the night and once for the day (baked.c loads one): the street's far and near layers as a lens sees them
  from the sill, the same street more and more out of focus for the drops and the mist, and the sill.
Linear light l is stored as (l / (1 + l)) ^ (1 / 2.2)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import baked
import window_bokeh
import window_glass as G

SCENE = Path(__file__).resolve().parent.parent
LEFT, TOP, WIDE, HIGH = -90, -90, 1260, 1350
SHARP_W, SHARP_H = 945, 1013
ART_W = 2240
DIGITS_H = 3 * G.CELL_H
PANE_W, PANE_H = 1080, 1200
STREET_Y = DIGITS_H + PANE_H
SILL_TOP, SILL_H = 1056, 224
SILL_Y = STREET_Y + SHARP_H
ART_H = SILL_Y + SILL_H
# where the blurred copies stand, right of the sharp layers
MID = (1890, 0, 315, 338)
SOFT = (1890, 340, 158, 169)
WIDE_MAP = (1890, 512, 79, 85)


def lens(a, r, gauss=False):
    """Blurs an HxWxC linear picture as a lens (a disc) or as scatter (a gaussian) would."""
    h, w = a.shape[:2]
    p = int(r * (2.5 if gauss else 1)) + 2
    a = np.pad(a, ((p, p), (p, p), (0, 0)), 'edge')
    hh, ww = a.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    yy, xx = np.minimum(yy, hh - yy), np.minimum(xx, ww - xx)
    k = np.exp(-(xx ** 2 + yy ** 2) / (2 * r * r)) if gauss else np.clip(r - np.hypot(xx, yy) + 0.5, 0, 1)
    k /= k.sum()
    f = np.fft.rfft2(k)
    out = np.stack([np.fft.irfft2(np.fft.rfft2(a[..., i]) * f, s=(hh, ww)) for i in range(a.shape[2])], -1)
    return out[p:-p, p:-p].clip(0).astype(np.float32)


def resize(a, w, h):
    """Area-average where shrinking, then bilinear to the exact size."""
    step = max(int(a.shape[1] / w), 1)
    if step > 1:
        cut = a[:a.shape[0] // step * step, :a.shape[1] // step * step]
        a = cut.reshape(cut.shape[0] // step, step, cut.shape[1] // step, step, -1).mean((1, 3))
    ih, iw = a.shape[:2]
    x = np.clip((np.arange(w) + 0.5) * iw / w - 0.5, 0, iw - 1.001)
    y = np.clip((np.arange(h) + 0.5) * ih / h - 0.5, 0, ih - 1.001)
    ix, iy = x.astype(int), y.astype(int)
    fx, fy = (x - ix)[None, :, None].astype(np.float32), (y - iy)[:, None, None].astype(np.float32)
    top = a[iy][:, ix] * (1 - fx) + a[iy][:, ix + 1] * fx
    low = a[iy + 1][:, ix] * (1 - fx) + a[iy + 1][:, ix + 1] * fx
    return top * (1 - fy) + low * fy


def stored(linear, rng):
    l = np.maximum(linear, 0)
    e = np.power(l / (1 + l), 1 / 2.2) * 255
    return np.clip(e + rng.random(e.shape[:2])[..., None] - 0.5, 0, 255).astype(np.uint8)


def unit(a):
    return np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)


def colon(water, sd, t, streak):
    """Two presses of a fingertip, one over the other, in a digit's cell."""
    h, w = G.CELL_H, G.CELL_W
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for cy, seed in ((h / 2 - 80, 1), (h / 2 + 86, 2)):
        rng = np.random.default_rng(seed)
        jx, jy = xx - w / 2 - rng.uniform(-3, 3), yy - cy
        d = 24 - np.hypot(jx, jy / 1.16) + (G.value_noise(np.random.default_rng(seed + 40), w, h, 7, 7) - .5) * 4.5
        sd = np.maximum(sd, d)
        for _ in range(30):
            a = rng.uniform(0, 6.28)
            low = max(np.sin(a), 0)
            r = rng.uniform(1.0, 3.0) + low * 2.5 * rng.random()
            if rng.random() < 0.4 + 0.5 * low:
                water.drop(rng, w / 2 + np.cos(a) * (25 + r * .5), cy + np.sin(a) * (29 + r * .5), r)
    return sd, t, streak


def figures(tex, renders):
    for n in range(11):
        if n < 10:
            sd, t, streak = G.figure(n)
            w = np.load(renders / f'water{n}.npz')
            nx, ny, cover, height = w['nx'], w['ny'], w['cover'], w['height']
            # a run is a clear wet track down the glass, written when the finger passed its top
            for x, y, half, top, at in w['runs']:
                y0, a0, a1 = int(y), int(x - half) - 1, int(x + half) + 2
                if 0 <= y0 < G.CELL_H - 2:
                    across = half - np.abs(np.arange(a0, a1) - x)
                    sd[y0:y0 + 2, a0:a1] = np.maximum(sd[y0:y0 + 2, a0:a1], across)
                    streak[y0:y0 + 2, a0:a1] = 0.5
                    t[y0:y0 + 2, a0:a1] = t[int(top), int(at)]
        else:
            water = G.Water(G.CELL_W, G.CELL_H)
            sd = np.full((G.CELL_H, G.CELL_W), -99.0, np.float32)
            t, streak = np.zeros_like(sd), np.full_like(sd, 0.5)
            sd, t, streak = colon(water, sd, t, streak)
            nx, ny, cover = water.n[..., 0], water.n[..., 1], water.cover
            height = np.where(cover > 0, 1.5, 0)
        shape = np.stack([sd / 32 + 0.5, t, np.where(sd > -4, streak, 0.5), np.ones_like(sd)], -1)
        on = cover > 0.02
        beads = np.stack([np.where(on, nx * 0.5 + 0.5, 0.5), np.where(on, ny * 0.5 + 0.5, 0.5),
                          np.where(on, cover, 0), np.clip(height / 6, 0, 1)], -1)
        for cell, img in ((n, shape), (11 + n, beads)):
            y, x = cell // 8 * G.CELL_H, cell % 8 * G.CELL_W
            tex[y:y + G.CELL_H, x:x + G.CELL_W] = unit(img)


def pane(tex):
    water, fog = G.condensation(PANE_W, PANE_H)
    on = water.cover > 0.02
    img = np.stack([np.where(on, water.n[..., 0] * 0.5 + 0.5, 0.5), np.where(on, water.n[..., 1] * 0.5 + 0.5, 0.5),
                    np.where(on, water.cover, 0), fog], -1)
    tex[DIGITS_H:DIGITS_H + PANE_H, :PANE_W] = unit(img)


def street(tex, renders, sky):
    rng = np.random.default_rng(2)
    far, near = window_bokeh.street(sky, LEFT, TOP, WIDE, HIGH, WIDE // 2, HIGH // 2)
    both = near[..., :3] + far * (1 - near[..., 3:4])
    sharp_far = resize(lens(far, 1.6, False) if sky == 'night' else lens(far, 16, True), SHARP_W, SHARP_H)
    sharp_near = resize(near, SHARP_W, SHARP_H)
    top = STREET_Y
    tex[top:top + SHARP_H, :SHARP_W] = np.dstack([stored(sharp_far, rng), np.full((SHARP_H, SHARP_W), 255, np.uint8)])
    alpha = sharp_near[..., 3:4].clip(0, 1)
    colour = sharp_near[..., :3] / np.maximum(alpha, 1e-3)
    tex[top:top + SHARP_H, SHARP_W:2 * SHARP_W] = np.dstack([stored(colour * (alpha > 0.004), rng), unit(alpha)])
    for (x, y, w, h), img in ((MID, lens(both, 5)), (SOFT, lens(both, 19, True)), (WIDE_MAP, lens(both, 65, True))):
        small = resize(img, w, h)
        tex[top + y:top + y + h, x:x + w] = np.dstack([stored(small, rng), np.full((h, w), 255, np.uint8)])
    sill = np.load(renders / f'{sky}_sill.npy')[:, -LEFT:-LEFT + PANE_W]
    alpha = sill[..., 3:4].clip(0, 1)
    tex[SILL_Y:SILL_Y + SILL_H, :PANE_W] = np.dstack([stored(sill[..., :3] / np.maximum(alpha, 1e-3), rng), unit(alpha[..., 0])])


def main():
    renders = Path(sys.argv[1])
    sheets = []
    for sky in ('night', 'day'):
        tex = np.zeros((ART_H, ART_W, 4), np.uint8)
        if sky == 'night':
            figures(tex, renders)
            pane(tex)
        street(tex, renders, sky)
        sheets.append(tex)
    night, day = sheets
    size = baked.pack([(baked.BOTH, 0, night[:STREET_Y]), (baked.DARK, STREET_Y, night[STREET_Y:]),
                       (baked.DAY, STREET_Y, day[STREET_Y:])], SCENE / 'host' / 'window_art.bin', step=3)
    (SCENE / 'shaders' / 'window_art.glsl').write_text(f"""// Written by tools/window_pack.py: where things are in Window's texture.
const vec2 ART = vec2({ART_W}.0, {ART_H}.0);
const vec2 CELL_PX = vec2({G.CELL_W}.0, {G.CELL_H}.0);
const float PANE_Y = {DIGITS_H}.0, STREET_Y = {STREET_Y}.0, SILL_Y = {SILL_Y}.0;
const vec2 PANE = vec2({PANE_W}.0, {PANE_H}.0), SHARP = vec2({SHARP_W}.0, {SHARP_H}.0);
const vec4 MID = vec4({MID[0]}.0, {MID[1]}.0, {MID[2]}.0, {MID[3]}.0);
const vec4 SOFT = vec4({SOFT[0]}.0, {SOFT[1]}.0, {SOFT[2]}.0, {SOFT[3]}.0);
const vec4 WIDE = vec4({WIDE_MAP[0]}.0, {WIDE_MAP[1]}.0, {WIDE_MAP[2]}.0, {WIDE_MAP[3]}.0);
const vec2 STREET_FROM = vec2({LEFT}.0, {TOP}.0), STREET_SIZE = vec2({WIDE}.0, {HIGH}.0);
const float SILL_TOP = {SILL_TOP}.0, SILL_H = {SILL_H}.0;
""")
    print(f'window_art.bin {size / 1e6:.2f} MB, texture {ART_W}x{ART_H}')


if __name__ == '__main__':
    main()
