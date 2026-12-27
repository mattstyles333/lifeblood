"""The packed form of a stage's baked picture, which host/baked.c reads. The picture is cut into strips of whole rows,
each a zlib stream of its own so that several threads can undo them, and each strip says which set it belongs to: the
dark one, the day one, or both. In a strip each byte is less the one four before it in its row. A theme's own packer
lays out its texture and calls `pack`.

    u32 count, then count times: u32 set (0 dark, 1 day, 2 both), first row, rows, bytes; then the streams in order"""
import struct
import zlib

import numpy as np

DARK, DAY, BOTH = 0, 1, 2


def pack(strips, path, step=1, rows=160):
    """`strips` is a list of (set, first row in the texture, height x width x 4 bytes); colour is rounded to multiples
    of `step`, which packs far smaller where a bake is grainy. Returns the packed size."""
    table, streams = [], []
    for which, top, tex in strips:
        assert tex.dtype == np.uint8 and tex.ndim == 3 and tex.shape[2] == 4
        if step > 1:
            tex = tex.copy()
            tex[..., :3] = np.minimum((tex[..., :3].astype(np.uint16) + step // 2) // step * step, 255)
        for at in range(0, tex.shape[0], rows):
            part = tex[at:at + rows]
            delta = part.copy()
            delta[:, 1:] -= part[:, :-1]
            streams.append(zlib.compress(delta.tobytes(), 9))
            table.append(struct.pack('<4I', which, top + at, part.shape[0], len(streams[-1])))
    path.write_bytes(struct.pack('<I', len(table)) + b''.join(table) + b''.join(streams))
    return path.stat().st_size
