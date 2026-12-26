"""Packs what clockwork_bake.py wrote into the one texture and deflates it into host/clockwork_art.bin.

    python3 -P clockwork_pack.py BAKE_DIR

A mode that was not baked stays black. The bytes are delta-coded along each row (host/stage.c undoes it) and then
zlib-compressed.
"""
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
    for name, (x, y) in STILLS.items():
        put(f'{name}_{mode}', x, y + i * ART_H, ART_W, ART_H)
for name, (x, y) in MOVERS.items():
    put(name, x, y, 2 * SPRITE[name], SPRITE[name])

delta = tex.copy()
delta[:, 1:] -= tex[:, :-1]
out = Path(__file__).resolve().parent.parent / 'host' / 'clockwork_art.bin'
out.write_bytes(zlib.compress(delta.tobytes(), 9))
print(out, out.stat().st_size)
