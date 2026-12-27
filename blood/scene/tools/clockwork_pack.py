"""Packs what clockwork_bake.py wrote into the one texture and deflates it into host/clockwork_art.bin.

    python3 -P clockwork_pack.py BAKE_DIR CUTS_DIR

A mode that was not baked stays black. The packed form is tools/baked.py's.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import BOTH, DARK, DAY, pack  # noqa: E402
from clockwork_train import *  # noqa: E402,F403

bake = Path(sys.argv[1])


def read(name, h, w):
    path = bake / f'{name}.rgba'
    if not path.exists():
        sys.exit(f'missing {path.name}')
    return np.fromfile(path, np.uint8).reshape(h, w, 4)


strips = []
for which, mode in ((DARK, 'dark'), (DAY, 'day')):
    band = np.zeros((BAND, TEX_W, 4), np.uint8)
    for name, (x, top, h) in STILLS.items():
        band[:h, x:x + ART_W] = read(f'{name}_{mode}', ART_H, ART_W)[top:top + h]
    strips.append((which, 0, band))
movers = np.zeros((CUT_TOP - BAND, TEX_W, 4), np.uint8)
for name, (x, y) in MOVERS.items():
    movers[y - BAND:y - BAND + SPRITE[name], x:x + 2 * SPRITE[name]] = read(name, SPRITE[name], 2 * SPRITE[name])
strips.append((BOTH, BAND, movers))


def edge(path):
    """One cut's edge as the shader reads it: red its light, green the second lamp's, blue how warm it is (all as laid
    over black), alpha what it covers: the metal, and the shadow it leaves below."""
    a = np.load(path)
    rgb, cover, shade, gleam = a[..., :3], a[..., 3], a[..., 4], a[..., 5]
    luma = rgb @ np.array([0.3, 0.55, 0.15], np.float32)
    plain = rgb / np.maximum(cover, 1e-3)[..., None]
    warm = np.clip((plain[..., 0] - plain[..., 2]) / np.maximum(plain[..., 0], 0.02), 0, 1)
    warm = (warm + np.roll(warm, 2, 0) + np.roll(warm, -2, 0) + np.roll(warm, 2, 1) + np.roll(warm, -2, 1)) / 5
    hard = np.clip(shade * 0.92, 0, 1) * (1 - cover)
    out = np.dstack([luma, gleam, np.where(cover > 0.02, np.round(warm * 12) / 12, 0),
                     cover + np.where(hard < 0.03, 0, np.round(hard * 40) / 40)])
    return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)


cuts = np.zeros((CUT_H, TEX_W, 4), np.uint8)
for n in range(CUTS):
    cuts[:, n * CUT_W:(n + 1) * CUT_W] = edge(Path(sys.argv[2]) / f'cut{n}.npy')
strips.append((BOTH, CUT_TOP, cuts))

out = Path(__file__).resolve().parent.parent / 'host' / 'clockwork_art.bin'
print(out, pack(strips, out, step=3))
