"""One figure of melt.py laid over the baked crust at the place it takes on a 1080 x 2340 phone, for judging it before
it is packed and wired in.

    python3 -P still.py MELT_DIR BAKE_DIR FIGURE SLOT OUT.png

MELT_DIR: what melt.py wrote. BAKE_DIR: proof.sh's bake folder (night.png, light0..3.png).
"""
import os
import sys

import numpy as np
from PIL import Image

melt, bake, n, slot, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
SIZE = (360, 420)


def load(path, size):
    return np.asarray(Image.open(path).convert('RGB').resize(size, Image.LANCZOS), np.float32) / 255


def plane(path):
    a = np.asarray(Image.open(path), np.float32)
    a = a[..., 0] if a.ndim == 3 else a
    return a / (65535 if a.max() > 256 else 255)


emit = load(os.path.join(melt, f'e{n}.png'), SIZE)
sky = load(os.path.join(melt, f's{n}.png'), SIZE) * np.array([0.85, 1.0, 1.3])
cover = np.asarray(Image.fromarray(np.load(os.path.join(melt, f'a{n}.npy'))).resize(SIZE, Image.LANCZOS),
                   np.float32)[..., None] / 255
figure = np.clip(emit ** 2.2 + sky ** 2.2, 0, 1) ** (1 / 2.2)

wide = 1080 * 0.93 / 3.5
left, top = 540 - 1.855 * wide, (0.25 + 0.135 / 2) * 2340 - wide * 1.25 / 2
x = int(left + wide * (0.78 * slot + (0.40 if slot > 1 else 0.0)) - 0.125 * wide)
y = int(top - 0.10 * wide)
rows, cols = slice(y, y + SIZE[1]), slice(x, x + SIZE[0])
crust = plane(os.path.join(bake, 'night.png'))[rows, cols][..., None] * np.array([0.82, 0.98, 1.3])
light = np.asarray(Image.open(os.path.join(bake, f'light{slot}.png')).resize((1080, 1600)))
light = (light[rows, cols].reshape(SIZE[1], SIZE[0], -1)[..., 0]
                  / (65535 if light.max() > 256 else 255)) ** 1.6
lit = np.clip(crust ** 2.2 + light[..., None] * np.array([1, 0.34, 0.04]) * 0.5, 0, 1) ** (1 / 2.2)
Image.fromarray((np.clip(lit * (1 - cover) + figure * cover, 0, 1) * 255).astype(np.uint8)).save(out)
