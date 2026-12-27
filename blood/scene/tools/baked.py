"""The packed form of a stage's baked picture, which host/baked.c reads. The picture is cut into strips of whole rows,
each a lossless WebP picture of its own so that several threads can undo them, and each strip says which set it belongs
to: the dark one, the day one, or both. A theme's own packer lays out its texture and calls `pack`. The digits' atlases
are packed here too (`digits`).

    "OPW1", u32 count, then count times: u32 set (0 dark, 1 day, 2 both), first row, rows, bytes, crc32 of them; then
    the strips in order

Needs Pillow (with WebP) and NumPy."""
import io
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

DARK, DAY, BOTH = 0, 1, 2
MARK = b'OPW1'
# A picture as it is loaded is at least this many strips, and no strip is more than this many bytes unpacked: each
# thread holds one unpacked while it decodes.
STRIPS, STRIP_MOST, MOST = 8, 1_800_000, 64


def webp(part):
    """A strip as lossless WebP. `exact` keeps the colour under alpha 0, which holds data."""
    out = io.BytesIO()
    Image.fromarray(part).save(out, 'WEBP', lossless=True, exact=True, quality=100, method=6)
    data = out.getvalue()
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(data)).convert('RGBA')), part), 'WebP changed the picture'
    return data


def pack(strips, path, step=1, rows=None):
    """`strips` is a list of (set, first row in the texture, height x width x 4 bytes); colour is rounded to multiples
    of `step`, which packs far smaller where a bake is grainy. Returns the packed size. `rows` is no longer used."""
    height = {which: sum(t.shape[0] for w, _, t in strips if w == which) for which in (DARK, DAY, BOTH)}
    loaded = height[BOTH] + max(height[DARK], height[DAY])
    parts = []
    for which, top, tex in strips:
        assert tex.dtype == np.uint8 and tex.ndim == 3 and tex.shape[2] == 4
        if step > 1:
            tex = tex.copy()
            tex[..., :3] = np.minimum((tex[..., :3].astype(np.uint16) + step // 2) // step * step, 255)
        tall = max(1, min(-(-loaded // STRIPS), STRIP_MOST // (tex.shape[1] * 4)))
        count = -(-tex.shape[0] // tall)
        edges = [tex.shape[0] * i // count for i in range(count + 1)]
        parts += [(which, top + a, np.ascontiguousarray(tex[a:b])) for a, b in zip(edges, edges[1:])]
    assert len(parts) <= MOST
    with ThreadPoolExecutor(8) as pool:
        streams = list(pool.map(lambda p: webp(p[2]), parts))
    table = [struct.pack('<5I', which, top, part.shape[0], len(data), zlib.crc32(data))
             for (which, top, part), data in zip(parts, streams)]
    path.write_bytes(MARK + struct.pack('<I', len(table)) + b''.join(table) + b''.join(streams))
    return path.stat().st_size


def unpack(data):
    """The regions of a packed file of either form, as `pack` takes them: strips of one set that follow on are one."""
    webps = data[:4] == MARK
    start, entry = (8, 20) if webps else (4, 16)
    count, = struct.unpack_from('<I', data, start - 4)
    at = start + count * entry
    regions = []
    for i in range(count):
        which, top, rows, size = struct.unpack_from('<4I', data, start + i * entry)
        stream = data[at:at + size]
        assert len(stream) == size, 'the file is cut short'
        at += size
        if webps:
            assert zlib.crc32(stream) == struct.unpack_from('<I', data, start + i * entry + 16)[0], 'a strip is damaged'
            part = np.asarray(Image.open(io.BytesIO(stream)).convert('RGBA'))
        else:
            delta = np.frombuffer(zlib.decompress(stream), np.uint8).reshape(rows, -1, 4)
            part = np.cumsum(delta, axis=1, dtype=np.uint8)
        assert part.shape[0] == rows
        last = regions[-1] if regions else None
        if last and last[0] == which and last[1] + last[2].shape[0] == top and last[2].shape[1] == part.shape[1]:
            regions[-1] = (which, last[1], np.concatenate([last[2], part]))
        else:
            regions.append((which, top, part))
    return regions


def digits(path, kind, atlas, made_by):
    """Writes host/digits_<kind>.h: the atlas, each byte less its left and upper neighbours' difference, under zlib.
    host/stage.c undoes it when the theme is loaded."""
    assert atlas.dtype == np.uint8 and atlas.ndim == 2
    delta = atlas.copy()
    delta[:, 1:] -= atlas[:, :-1]
    delta[1:] -= delta[:-1].copy()
    flat = zlib.compress(delta.tobytes(), 9)
    name = kind.upper()
    lines = [f'// Made by {made_by}. Do not edit.', '#include <stdint.h>',
             f'#define DIGITS_{name}_W {atlas.shape[1]}', f'#define DIGITS_{name}_H {atlas.shape[0]}',
             f'static const uint8_t DIGITS_{name}_PACKED[] = {{']
    lines += [','.join(map(str, flat[i:i + 64])) + ',' for i in range(0, len(flat), 64)]
    path.write_text('\n'.join(lines + ['};']) + '\n')
