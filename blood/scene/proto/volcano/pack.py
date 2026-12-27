"""Packs the path-traced crust and the baked figures into host/volcano_art.bin, in Clockwork's format
(tools/clockwork_pack.py): each byte less the one four before it in its row, then zlib.

    python3 -P pack.py RENDER_DIR|OLD_ART.bin FIGURES.npz OUT.bin

The atlas, 1080 x 4080: rows 0..1599 the picture (red night, green blue hour, blue height); rows 1600..2399 at the left
the light of the four figures (RGBA), at the right the colon's (red) and the eleven flows (green, blue; 120 x 140 each,
four a row); from row 2400 the eleven cells of figures.py, 360 x 420, three a row.
"""
import os
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from figures import CH, CW, FH, FW  # noqa: E402

W, H = 1080, 4080


def grey(name, size):
    a = Image.open(os.path.join(sys.argv[1], name + '.png')).convert('L')
    assert a.size == size, (name, a.size)
    return np.asarray(a).copy()


def main():
    atlas = np.zeros((H, W, 4), np.uint8)
    source, figures = sys.argv[1], sys.argv[2]
    if source.endswith('.bin'):
        # The crust and its light from an art already packed: rows 0..2399.
        with open(source, 'rb') as f:
            rows = np.frombuffer(zlib.decompress(f.read()), np.uint8).reshape(-1, W, 4)
        old = np.cumsum(rows, axis=1, dtype=np.uint8)
        atlas[:2400] = old[:2400]
        atlas[1600:2400, 540:, 1:] = 0
    else:
        full = (W, 1600)
        atlas[:1600, :, 0] = grey('night', full)
        atlas[:1600, :, 1] = grey('day', full)
        atlas[:1600, :, 2] = grey('height', full)
        half = (W // 2, 800)
        for i in range(4):
            atlas[1600:2400, :540, i] = grey(f'light{i}', half)
        atlas[1600:2400, 540:, 0] = grey('light4', half)
    z = np.load(figures)
    for n in range(11):
        if f'cell{n}' not in z.files:
            continue
        cy, cx = 2400 + CH * (n // 3), CW * (n % 3)
        c = z[f'cell{n}'].copy()
        a = c[..., 3].copy()
        # Far from the opening there is nothing; the rest is rounded to what the eye can tell, which packs.
        c &= np.array([0xfc, 0xf8, 0xf8, 0xfe], np.uint8)
        c[a < 3, :3] = 0
        atlas[cy:cy + CH, cx:cx + CW] = c
        fy, fx = 1600 + FH * (n // 4), 540 + FW * (n % 4)
        atlas[fy:fy + FH, fx:fx + FW, 1:3] = z[f'flow{n}'] & 0xfc
    # The lowest bits are noise the deflate cannot use.
    atlas[:1600] &= 0xfc
    atlas[:1600] |= 2
    atlas[1600:2400, :540] &= 0xfc
    atlas[1600:2400, :, 0] &= 0xfc
    atlas[..., 3][:1600] = 255
    delta = atlas.copy()
    delta[:, 1:] -= atlas[:, :-1]
    with open(sys.argv[3], 'wb') as f:
        f.write(zlib.compress(delta.tobytes(), 9))
    print(os.path.getsize(sys.argv[3]))


if __name__ == '__main__':
    main()
