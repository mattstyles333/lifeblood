"""Packs the path-traced crust and the melt's skin into host/volcano_art.bin, in Clockwork's format
(tools/clockwork_pack.py): each byte less the one four before it in its row, then zlib.

    python3 -P pack.py RENDER_DIR OUT.bin

The atlas, 1080 x 2656: rows 0..1599 the picture (red night, green blue hour, blue height); rows 1600..2399 at the left
the light of the four figures (RGBA), at the right the colon's (red) and each figure's distance to its strokes (green);
rows 2400..2655 the skin over the melt, tiling along the flow (red how torn, green wrinkles, blue clumping).
"""
import os
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from crust import fbm, noise, smooth  # noqa: E402
from glyphs import DIGITS  # noqa: E402

W, H, SKIN = 1080, 2656, 256


def grey(name, size):
    a = Image.open(os.path.join(sys.argv[1], name + '.png')).convert('L')
    assert a.size == size, (name, a.size)
    return np.asarray(a).copy()


def skin():
    """The thin skin over the melt, as the flow has stretched and torn it: long narrow openings, crowded along the flow,
    and fine wrinkles lying across it. It tiles along the flow and across it."""
    r = np.random.default_rng(5)
    y, x = np.mgrid[0:SKIN, 0:W].astype(np.float32)

    def around(sx, sy, seed):
        # Noise that meets itself after one tile: two copies cross-faded.
        kx, ky = x / W, y / SKIN
        out = 0.0
        for ox, wx in ((0, 1 - kx), (W, kx)):
            for oy, wy in ((0, 1 - ky), (SKIN, ky)):
                out = out + wx * wy * fbm((x + ox) / sx, (y + oy) / sy, seed)
        return out

    wx = x + 26 * around(60, 30, 1) + 4 * around(11, 9, 2)
    wy = y + 10 * around(70, 26, 3) + 3 * around(10, 8, 4)
    torn = np.zeros((SKIN, W), np.float32)
    clump = np.clip(0.5 + 1.7 * around(150, 70, 6), 0, 1)

    def stamp(count, long, wide, strength):
        for _ in range(count):
            cx, cy = r.uniform(0, W), r.uniform(0, SKIN)
            if r.uniform() > 0.25 + clump[int(cy), int(cx)]:
                continue
            a, b = r.uniform(*long) / 2, r.uniform(*wide) / 2
            tilt = r.normal(0, 0.16)
            reach = int(a + 40)
            xs = np.arange(int(cx) - reach, int(cx) + reach) % W
            ys = np.arange(int(cy) - 30, int(cy) + 30) % SKIN
            win = np.ix_(ys, xs)
            dx = (wx[win] - cx + W / 2) % W - W / 2
            dy = (wy[win] - cy + SKIN / 2) % SKIN - SKIN / 2
            u = dx * np.cos(tilt) + dy * np.sin(tilt)
            v = dy * np.cos(tilt) - dx * np.sin(tilt)
            # Pointed at the trailing end, as a tear is.
            narrow = b * np.clip(1 - 0.6 * u / a, 0.35, 1.5)
            d = np.sqrt((u / a) ** 2 + (v / narrow) ** 2)
            torn[win] = np.maximum(torn[win], np.clip(1.35 - d, 0, 1) * r.uniform(*strength))

    stamp(60, (30, 66), (9, 15), (0.45, 0.75))
    stamp(1300, (10, 24), (5, 9), (0.55, 1.0))
    stamp(5600, (5, 11), (3, 5), (0.45, 0.95))
    torn = np.clip(torn + 0.45 * around(5, 3.5, 7) * (torn > 0.03) + 0.12 * around(30, 14, 8), 0, 1)
    # Wrinkles across the flow, bowed, broken into short runs.
    phase = (wx + 10 * around(30, 60, 9) + 0.004 * (wy % 64 - 32) ** 2) / 6.5 + 3 * around(40, 20, 10)
    f = phase - np.floor(phase)
    wrinkle = (1 - np.abs(2 * f - 1)) ** 2 * smooth(-0.12, 0.2, around(22, 40, 11))
    return np.stack([torn, wrinkle, clump], -1)


def main():
    atlas = np.zeros((H, W, 4), np.uint8)
    full = (W, 1600)
    atlas[:1600, :, 0] = grey('night', full)
    atlas[:1600, :, 1] = grey('day', full)
    atlas[:1600, :, 2] = grey('height', full)
    half = (W // 2, 800)
    for i in range(4):
        atlas[1600:2400, :540, i] = grey(f'light{i}', half)
    atlas[1600:2400, 540:, 0] = grey('light4', half)
    # Each figure's distance to its strokes, four cells by three of 135 x 200, a cell covering x -0.1..1.1 and
    # y -0.15..1.40 figure widths: (0.129 - distance) / 0.6 + 0.75.
    y, x = np.mgrid[0:200, 0:135] + 0.5
    at = np.stack([x / 135 * 1.2 - 0.1, y / 200 * 1.55 - 0.15], -1)
    for n, strokes in enumerate(DIGITS):
        best = np.full(x.shape, 9.0)
        for line in strokes:
            for a, b in zip(line, line[1:]):
                a, ab = np.array(a), np.subtract(b, a)
                q = at - a
                off = q - ab * np.clip(q @ ab / (ab @ ab), 0, 1)[..., None]
                d = 0.45 * np.linalg.norm(off, axis=-1) + 0.55 * np.abs(off).max(-1)
                best = np.minimum(best, d)
        cy, cx = 1600 + 200 * (n // 4), 540 + 135 * (n % 4)
        atlas[cy:cy + 200, cx:cx + 135, 1] = np.clip(((0.129 - best) / 0.6 + 0.75) * 255 + 0.5, 0, 255)
    atlas[2400:, :, :3] = np.clip(skin() * 255 + 0.5, 0, 255)
    # The lowest bits are noise the deflate cannot use.
    atlas[:2400] &= 0xfc
    atlas[:2400] |= 2
    atlas[..., 3][:1600] = 255
    delta = atlas.copy()
    delta[:, 1:] -= atlas[:, :-1]
    with open(sys.argv[2], 'wb') as f:
        f.write(zlib.compress(delta.tobytes(), 9))
    print(os.path.getsize(sys.argv[2]))


if __name__ == '__main__':
    main()
