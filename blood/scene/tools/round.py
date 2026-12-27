#!/usr/bin/env python3
"""tools/round.py host/<kind>_art.bin [dark|day]

Rounds each byte of a packed picture by at most 2 towards what its neighbours predict, so that it packs smaller, and
writes it in place. It is lossy and some pictures hold data that must stay exact (Inside's and Window's do; Candles'
shows it): keep the result only if stills before and after, dark, light and in a minute change, differ by at most 4 of
255 and by 0.5 in the mean. With `dark` or `day`, only that mode's own set and only its r, g, b are rounded (Window: its
night). Run it once, on a fresh pack. Needs a C compiler, Pillow (with WebP) and NumPy."""
import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import baked  # noqa: E402

C = r'''
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
void round_bytes(uint8_t *t, int h, int w, int channels) {
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < channels; c++) {
        uint8_t *p = t + ((size_t)y * w + x) * 4 + c;
        const int v = *p;
        if (v == 0 || v == 255) continue;
        const int l = x ? p[-4] : -99, u = y ? p[-(long)w * 4] : -99;
        const int g = x && y ? l + u - p[-(long)w * 4 - 4] : -99;
        if (g >= 0 && g <= 255 && abs(v - g) <= 2) *p = g;
        else if (abs(v - l) <= 2) *p = l;
        else if (abs(v - u) <= 2) *p = u;
        else { const int r = (v + 2) / 5 * 5; *p = r > 255 ? 255 : r; }
    }
}
'''

names = {'dark': baked.DARK, 'day': baked.DAY}
if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in names):
    sys.exit(__doc__)
with tempfile.TemporaryDirectory() as made:
    lib = Path(made) / 'round.so'
    subprocess.run([os.environ.get('CC', 'cc'), '-O2', '-shared', '-fPIC', '-xc', '-', '-o', str(lib)],
                   input=C, text=True, check=True)
    round_bytes = ctypes.CDLL(str(lib)).round_bytes
    path = Path(sys.argv[1])
    only = names[sys.argv[2]] if len(sys.argv) == 3 else None
    before = path.stat().st_size
    regions = []
    for which, top, tex in baked.unpack(path.read_bytes()):
        tex = np.array(tex, order='C')
        if only is None or which == only:
            round_bytes(tex.ctypes.data_as(ctypes.c_void_p), tex.shape[0], tex.shape[1], 4 if only is None else 3)
        regions.append((which, top, tex))
    print(path.name, before, '->', baked.pack(regions, path), 'bytes')
