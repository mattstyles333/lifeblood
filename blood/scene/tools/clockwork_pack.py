"""Packs what clockwork_bake.py wrote into the one texture and deflates it into host/clockwork_art.bin.

    python3 -P clockwork_pack.py BAKE_DIR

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
movers = np.zeros((TEX_H - BAND, TEX_W, 4), np.uint8)
for name, (x, y) in MOVERS.items():
    movers[y - BAND:y - BAND + SPRITE[name], x:x + 2 * SPRITE[name]] = read(name, SPRITE[name], 2 * SPRITE[name])
strips.append((BOTH, BAND, movers))

out = Path(__file__).resolve().parent.parent / 'host' / 'clockwork_art.bin'
print(out, pack(strips, out, step=3))
