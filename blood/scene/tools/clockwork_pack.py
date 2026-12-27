"""Packs what clockwork_bake.py wrote into the one texture and deflates it into host/clockwork_art.bin.

    python3 -P clockwork_pack.py BAKE_DIR

A mode that was not baked stays black. The packed form is tools/baked.py's.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import pack  # noqa: E402
from clockwork_train import *  # noqa: E402,F403

bake = Path(sys.argv[1])
tex = np.zeros((TEX_H, TEX_W, 4), np.uint8)


def put(name, x, y, w, h):
    path = bake / f'{name}.rgba'
    if not path.exists():
        print('missing', path.name)
        return
    tex[y:y + h, x:x + w] = np.fromfile(path, np.uint8).reshape(h, w, 4)


for i, mode in enumerate(('dark', 'day')):
    for name, (x, top, h) in STILLS.items():
        path = bake / f'{name}_{mode}.rgba'
        if not path.exists():
            print('missing', path.name)
            continue
        tex[i * BAND:i * BAND + h, x:x + ART_W] = np.fromfile(path, np.uint8).reshape(ART_H, ART_W, 4)[top:top + h]
for name, (x, y) in MOVERS.items():
    put(name, x, y, 2 * SPRITE[name], SPRITE[name])

out = Path(__file__).resolve().parent.parent / 'host' / 'clockwork_art.bin'
print(out, pack(tex, out, step=3))
