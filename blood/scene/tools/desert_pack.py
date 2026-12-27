"""Packs Desert's bakes into the one picture host/baked.c reads (shaders/desert_0.frag says the same layout).

    python3 -P tools/desert_pack.py BAKE OUT.bin

2160 x 2640. (0, 0) the dune 1080 x 1320: red low sun from the left, green from the right, blue moon, alpha open sky
all round. (1080, 0): red where there is ground, green how far it is. (0, 1320): the stones, 270 x 420 each, four to a
row, 0..9 then the colon's two: red sun from the left, green from the right, blue open sky, alpha where stone is.
Lights are square roots, to keep the dim end."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import BOTH, pack
import desert_scene as S

bake, out = Path(sys.argv[1]), Path(sys.argv[2])
HIGH = S.BOTTOM - S.TOP
# the brightest each light is kept at
DUNE_MOST, STONE_MOST = 0.5, 1.2


def load(name):
    p = bake / f'{name}.npy'
    return np.load(p) if p.exists() else None


def byte(x, most, step=1):
    b = np.clip(np.sqrt(np.clip(x / most, 0, 1)) * 255 + 0.5, 0, 255).astype(np.uint8)
    return b - b % step


def light(a, most, step=1):
    """The red of a render, its colour as if opaque."""
    return byte(a[..., 0] / np.maximum(a[..., 3], 1e-3), most, step)


tex = np.zeros((2640, 2160, 4), np.uint8)
dune = tex[:HIGH, :S.W]
for i, name in enumerate(('evening', 'morning', 'moon', 'ambient')):
    a = load(f'dune_{name}')
    if a is None:
        a = load('dune_evening')
    dune[..., i] = light(a, DUNE_MOST, 2)
cover = load('dune_evening')[..., 3]
tex[:HIGH, S.W:, 0] = np.clip(cover * 255 + 0.5, 0, 255)
tex[:HIGH, S.W:, 1] = byte(load('dune_depth')[..., 0] / np.maximum(load('dune_depth')[..., 3], 1e-3), 1.0, 4)
for n, name in enumerate('0123456789ab'):
    x, y = (n % 4) * S.SPRITE_W, HIGH + (n // 4) * S.SPRITE_H
    cell = tex[y:y + S.SPRITE_H, x:x + S.SPRITE_W]
    west = load(f'stone_{name}_evening')
    if west is None:
        continue
    east, sky = load(f'stone_{name}_morning'), load(f'stone_{name}_ambient')
    for i, a in enumerate((west, west if east is None else east, west if sky is None else sky)):
        lum = a[..., :3] @ np.array((0.3, 0.55, 0.15)) / np.maximum(a[..., 3], 1e-3)
        cell[..., i] = byte(np.where(a[..., 3] > 0.004, lum, 0), STONE_MOST, 4 if i == 2 else 2)
    cell[..., 3] = np.clip(west[..., 3] * 255 + 0.5, 0, 255)
print('packed', pack([(BOTH, 0, tex)], out), 'bytes')
