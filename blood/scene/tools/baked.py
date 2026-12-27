"""The packed form of a stage's baked picture, which host/baked.c reads: each byte less the one four before it in its
row, all of it one zlib stream. A theme's own packer lays out its texture and calls `pack`."""
import zlib

import numpy as np


def pack(tex, path):
    """`tex` is height x width x 4 bytes. Returns the packed size."""
    assert tex.dtype == np.uint8 and tex.ndim == 3 and tex.shape[2] == 4
    delta = tex.copy()
    delta[:, 1:] -= tex[:, :-1]
    path.write_bytes(zlib.compress(delta.tobytes(), 9))
    return path.stat().st_size
