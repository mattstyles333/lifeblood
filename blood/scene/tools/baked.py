"""The packed form of a stage's baked picture, which host/baked.c reads: each byte less the one four before it in its
row, all of it one zlib stream. A theme's own packer lays out its texture and calls `pack`."""
import zlib

import numpy as np


def pack(tex, path, step=1):
    """`tex` is height x width x 4 bytes; colour is rounded to multiples of `step`, which packs far smaller where a
    bake is grainy. Returns the packed size."""
    assert tex.dtype == np.uint8 and tex.ndim == 3 and tex.shape[2] == 4
    if step > 1:
        tex = tex.copy()
        tex[..., :3] = np.minimum((tex[..., :3].astype(np.uint16) + step // 2) // step * step, 255)
    delta = tex.copy()
    delta[:, 1:] -= tex[:, :-1]
    path.write_bytes(zlib.compress(delta.tobytes(), 9))
    return path.stat().st_size
