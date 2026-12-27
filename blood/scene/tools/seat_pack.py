#!/usr/bin/env python3
"""tools/seat_pack.py RENDERS: packs what `seat_scene.py` rendered, and the drum numerals, into
host/voyage_seat_art.bin, a texture of 1880 x 3032 that `shaders/voyage_3.frag` reads:

    0,0        cockpit, 1140 x 2340: light of the three suns, alpha
    1140,0     cockpit, at half size: light of the world, of the lamps, how warm the material is, what is drawn over
               the pilot
    1140,1170  counter, at half size: world, lamps, warmth
    0,2340     counter, 1060 x 400: the one sun, alpha
    0,2740     the ten numerals, 188 x 292 each, in red

Light is kept as sqrt(linear * alpha / 2)."""
import math
import pathlib
import struct
import subprocess
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import baked  # noqa: E402
import seat_numerals  # noqa: E402

src = pathlib.Path(sys.argv[1]).resolve()
LUM = np.array([0.30, 0.56, 0.14], np.float32)


def load(name):
    f = src / f"{name}.png"
    w, h = struct.unpack(">II", f.read_bytes()[16:24])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "rawvideo", "-pix_fmt", "rgba64le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<u2").reshape(h, w, 4).astype(np.float32) / 65535


def byte(v):
    return (np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)


def layers(view, suns):
    ident = load(f"{view}_id")
    a = ident[..., 3]

    def light(group):
        return np.sqrt(np.clip((load(f"{view}_{group}")[..., :3] @ LUM) * a / 2, 0, 1))

    first = np.dstack([light(s) for s in suns] + [a])
    front = ident[..., 1] * (a > 0)
    second = np.dstack([light("world"), light("lamp"), ident[..., 0] * (a > 0), front])
    return byte(first), byte(second)


def half(v):
    return ((v[0::2, 0::2].astype(np.uint16) + v[1::2, 0::2] + v[0::2, 1::2] + v[1::2, 1::2] + 2) // 4).astype(np.uint8)


tex = np.zeros((3032, 1880, 4), np.uint8)
a, b = layers("main", ("sun0", "sun1", "sun2"))
tex[:2340, :1140], tex[:1170, 1140:1710] = a, half(b)
a, b = layers("counter", ("sun1", "sun1", "sun1"))
tex[2340:2740, :1060], tex[1170:1370, 1140:1670] = a, half(b)
for d in range(10):
    tex[2740:3032, d * 188:(d + 1) * 188, 0] = np.array(seat_numerals.drum(str(d)))
    tex[2740:3032, d * 188:(d + 1) * 188, 3] = 255

out = HERE.parent / "host" / "voyage_seat_art.bin"
print(out.name, baked.pack([(baked.BOTH, 0, tex)], out, step=3, rows=128), "bytes")

# Where the lamps' lenses come to lie in the picture, for the shader: the console leans 30 degrees towards the eye.
DIST, LEAN = 3.2, math.radians(30)
for x, y in [(492, 1455), (538, 1455), (584, 1455), (652, 1455)]:
    z = 0.035 + 0.018 + 0.028
    k = (DIST - z) / DIST
    px, py = (x - 570) / 1000 * k, (1170 - y) / 1000 * k
    k0 = (DIST - 0.035) / DIST
    hy, hz = (1170 - 1420) / 1000 * k0, 0.035
    dy, dz = py - hy, z - hz
    # turned about x so that what is below the hinge comes forward
    ny, nz = dy * math.cos(LEAN) + dz * math.sin(LEAN), -dy * math.sin(LEAN) + dz * math.cos(LEAN)
    py, z = hy + ny, hz + nz
    s = DIST / (DIST - z)
    print("lamp", round(570 + px * s * 1000), round(1170 - py * s * 1000))
