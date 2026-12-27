#!/usr/bin/env python3
"""tools/repack.py host/<kind>_art.bin...

Writes packed pictures of the older form again in the form tools/baked.py writes now, in place, and checks that every
pixel is as it was before the old file is replaced. A file already in that form is left alone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import baked  # noqa: E402


def repack(path):
    data = path.read_bytes()
    if data[:4] == baked.MARK:
        print(path.name, 'already packed')
        return
    before = baked.unpack(data)
    new = path.with_name(path.name + '.new')
    size = baked.pack(before, new)
    after = baked.unpack(new.read_bytes())
    same = len(before) == len(after) and all(
        a[:2] == b[:2] and np.array_equal(a[2], b[2]) for a, b in zip(before, after))
    if not same:
        new.unlink()
        sys.exit(f'{path.name}: the new packing differs from the old; left as it was')
    new.replace(path)
    print(path.name, len(data), '->', size, 'bytes, every pixel the same')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for name in sys.argv[1:]:
        repack(Path(name))
