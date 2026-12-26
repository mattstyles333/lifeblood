"""Packs the baked crust into host/volcano_art.bin, in Clockwork's format (tools/clockwork_pack.py): each byte less the
one four before it in its row, then zlib.

    python3 -P pack.py crust.rgba OUT.bin
"""
import sys
import zlib

import numpy as np

tex = np.fromfile(sys.argv[1], np.uint8).reshape(2400, 1080, 4).copy()
# The lowest bit of each map is noise the deflate cannot use.
tex[:1600] &= 0xfc
tex[:1600] |= 2
delta = tex.copy()
delta[:, 1:] -= tex[:, :-1]
open(sys.argv[2], 'wb').write(zlib.compress(delta.tobytes(), 9))
print(len(open(sys.argv[2], 'rb').read()))
