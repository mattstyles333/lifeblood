#!/usr/bin/env python3
"""tools/digits.py FONT.ttf KIND [axis=value ...]

Turns the digits 0-9 of an OFL font into one signed distance field, ten cells in a row, and writes it to
host/digits_<kind>.h. 0.5 is the edge, above it is inside, and the ends of the range are SPREAD texels from the edge
(as `shaders/stage.glsl` has it). Needs Pillow and NumPy. Example:

    tools/digits.py bricolage.ttf strand wght=700 opsz=96 wdth=85
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CELL_W, CELL_H, SPREAD, FINE, MARGIN = 128, 160, 16, 4, 12


def font_at(path, size, axes):
    font = ImageFont.truetype(path, size)
    if axes:
        order = [a["name"] for a in font.get_variation_axes()]
        names = {b"Weight": "wght", b"Width": "wdth", b"Optical Size": "opsz", b"Optical size": "opsz"}
        values = [axes.get(names.get(a["name"], ""), a["default"]) for a in font.get_variation_axes()]
        assert order
        font.set_variation_by_axes(values)
    return font


def nearest(inside):
    """Distance in fine pixels to the nearest pixel of `inside`, as far as the spread reaches."""
    reach = SPREAD * FINE + FINE
    far = float(reach * reach * 2)
    column = np.where(inside, 0.0, far)
    for d in range(1, reach + 1):
        for shift in (d, -d):
            moved = np.roll(inside, shift, axis=0)
            moved[slice(0, d) if shift > 0 else slice(-d, None), :] = False
            column = np.where(moved, np.minimum(column, d * d), column)
    best = column.copy()
    for d in range(1, reach + 1):
        for shift in (d, -d):
            moved = np.roll(column, shift, axis=1)
            moved[:, slice(0, d) if shift > 0 else slice(-d, None)] = far
            best = np.minimum(best, moved + d * d)
    return np.sqrt(best)


def main():
    path, kind = sys.argv[1], sys.argv[2]
    axes = {k: float(v) for k, v in (a.split("=") for a in sys.argv[3:])}
    w, h = CELL_W * FINE, CELL_H * FINE
    # One size and one baseline for all ten: as big as the widest and tallest of them allows.
    probe = font_at(path, 1000, axes)
    boxes = [probe.getbbox(str(d), anchor="ls") for d in range(10)]
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    wide = max(b[2] - b[0] for b in boxes)
    room_w, room_h = w - 2 * MARGIN * FINE, h - 2 * MARGIN * FINE
    size = int(1000 * min(room_w / wide, room_h / (bottom - top)))
    font = font_at(path, size, axes)
    baseline = (h - (bottom - top) * size / 1000) / 2 - top * size / 1000
    cells = []
    for d in range(10):
        glyph = Image.new("L", (w, h))
        box = font.getbbox(str(d), anchor="ls")
        ImageDraw.Draw(glyph).text(((w - box[2] + box[0]) / 2 - box[0], baseline), str(d), 255, font, anchor="ls")
        inside = np.asarray(glyph) >= 128
        signed = (nearest(~inside) - nearest(inside)) / FINE
        small = signed.reshape(CELL_H, FINE, CELL_W, FINE).mean(axis=(1, 3))
        cells.append(np.clip(np.round((small / SPREAD * 0.5 + 0.5) * 255), 0, 255).astype(np.uint8))
    atlas = np.concatenate(cells, axis=1)
    name = kind.upper()
    lines = ["// Made by tools/digits.py from an OFL font (licences in assets). Do not edit.", "#include <stdint.h>",
             f"#define DIGITS_{name}_W {atlas.shape[1]}", f"#define DIGITS_{name}_H {atlas.shape[0]}",
             f"static const uint8_t DIGITS_{name}[] = {{"]
    flat = atlas.ravel()
    lines += [",".join(map(str, flat[i:i + 64].tolist())) + "," for i in range(0, flat.size, 64)]
    lines.append("};")
    out = Path(__file__).resolve().parent.parent / "host" / f"digits_{kind}.h"
    out.write_text("\n".join(lines) + "\n")
    Image.fromarray(atlas).save(f"/tmp/opencode/digits_{kind}.png")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
