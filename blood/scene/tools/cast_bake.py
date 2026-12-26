#!/usr/bin/env python3
"""tools/cast_bake.py FONT.ttf [--preview]

Renders Cast time's glass once, from the font's outlines, with cast_bake.c. Needs Pillow, NumPy and a C compiler
($BLOOD_CC or clang). Scratch goes to $CAST_TMP (/tmp/opencode/castbake). --preview stops after the pictures of the
digits (preview.png there) without touching the sources.
Writes cast_data.blood. --repack packs the last trace again.
"""
import os
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import digits  # noqa: E402

HERE = Path(__file__).resolve().parent
TMP = Path(os.environ.get("CAST_TMP", "/tmp/opencode/castbake"))
CW, CH, FINE, G, FAT = digits.CELL_W, digits.CELL_H, digits.FINE, 4, 3.5
TRACE_W, SAMPLES = 448, 6
CLOSE = 8.0
LIGHT_MAX = 4.0


def glyphs(path):
    """The ten glyphs as black and white pictures of 2 G pixels a texel, laid out as digits.py lays them out."""
    fine = 2 * G
    w, h = CW * fine, CH * fine
    probe = digits.font_at(path, 1000, {})
    boxes = [probe.getbbox(str(d), anchor="ls") for d in range(10)]
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    wide = max(b[2] - b[0] for b in boxes)
    size = int(1000 * min((w - 2 * digits.MARGIN * fine) / wide, (h - 2 * digits.MARGIN * fine) / (bottom - top)))
    font = digits.font_at(path, size, {})
    baseline = (h - (bottom - top) * size / 1000) / 2 - top * size / 1000
    out = []
    for d in range(10):
        glyph = Image.new("L", (w, h))
        box = font.getbbox(str(d), anchor="ls")
        ImageDraw.Draw(glyph).text(((w - box[2] + box[0]) / 2 - box[0], baseline), str(d), 255, font, anchor="ls")
        out.append(np.asarray(glyph) >= 128)
    return np.stack(out).astype(np.uint8)


def main():
    if "--repack" in sys.argv:
        pack(np.load(TMP / "data.npy"))
        return
    path = sys.argv[1]
    TMP.mkdir(parents=True, exist_ok=True)
    cache = TMP / "glyphs.bin"
    glyphs(path).tofile(cache)
    exe = TMP / "cast_bake"
    subprocess.run([os.environ.get("BLOOD_CC", "clang"), "-O3", "-march=native", "-ffast-math", "-pthread",
                    str(HERE / "cast_bake.c"), "-o", str(exe), "-lm"], check=True)
    traced = TMP / "traced.bin"
    subprocess.run(["nice", str(exe), str(cache), str(traced), str(TRACE_W), str(SAMPLES)], check=True)
    th = TRACE_W * CH // CW
    data = np.fromfile(traced, np.float32).reshape(11, th, TRACE_W, 8)
    np.save(TMP / "data.npy", data)
    preview(data)
    if "--preview" not in sys.argv:
        pack(data)


def preview(data):
    """The shapes on a dim wall with a light patch, empty, in the two lights."""
    sheet = []
    for s in range(11):
        d = data[s]
        h, w = d.shape[:2]
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        x2 = x + d[..., 4] * w / CW
        y2 = y - d[..., 5] * w / CW
        wall = 0.004 + 0.12 * np.exp(-((x2 / w) ** 2 + (y2 / h) ** 2) * 3)
        light = 0.5 * (d[..., 0] + d[..., 1]) * 0.9 + 0.5 * (d[..., 2] + d[..., 3]) * 0.9
        c = wall * d[..., 7] + light
        c = c / (1 + 0.25 * c)
        sheet.append((np.clip(c, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    top = np.concatenate(sheet[:6], axis=1)
    bottom = np.concatenate(sheet[6:] + [np.zeros_like(sheet[0])], axis=1)
    Image.fromarray(np.concatenate([top, bottom])).save(TMP / "preview.png")


def planes(data):
    """The bytes the scene reads: the lights (11 shapes of 448 x 560 x 4) and the fields (224 x 280 x 4)."""
    soft = data[..., :4].copy()
    # A lone bright or dark texel is the trace's noise, seen as speckle on the glass's edges: the middle of nine.
    near = [np.roll(soft, (j, i), (1, 2)) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    soft = np.median(np.stack(near), axis=0)
    # The finest lines alias on a phone's pixels: one pass of a 1 2 1 blur each way takes the stitching off them.
    for axis in (1, 2):
        soft = (np.roll(soft, 1, axis) + 2 * soft + np.roll(soft, -1, axis)) / 4
    lights = np.clip(np.sqrt(np.clip(soft / LIGHT_MAX, 0, 1)) * 255, 0, 255)
    # Coarser steps in the dark, where the eye can't tell and the packing gains.
    lights = (np.round(lights / 4) * 4).clip(0, 255).astype(np.uint8)
    lights[lights <= 8] = 0
    through = data[..., 7]
    sure = np.clip(through * 2, 0, 1)

    def half(a):
        return a.reshape(11, a.shape[1] // 2, 2, a.shape[2] // 2, 2).mean(axis=(2, 4))

    weight = half(sure) + 1e-6
    ox, oy = half(data[..., 4] * sure) / weight, half(data[..., 5] * sure) / weight
    ox, oy = ox * np.clip(weight * 2, 0, 1), oy * np.clip(weight * 2, 0, 1)
    fields = np.stack([
        np.clip(np.round(ox * 2) * 2 + 128, 0, 255),
        np.clip(np.round(oy * 2) * 2 + 128, 0, 255),
        np.clip(np.round(half(data[..., 6]) * 8) * 2, 0, 255),
        np.clip(np.round(half(through) * 63) * 4, 0, 255),
    ], axis=-1).astype(np.uint8)
    return lights, fields


def pack(data):
    """cast_data.blood: each channel as a plane of its own, every byte less the one to its left, deflated."""
    lights, fields = planes(data)
    raw = bytearray()
    for block in (lights, fields):
        for c in range(4):
            plane = block[..., c].reshape(-1, block.shape[2])
            raw += np.diff(plane, axis=1, prepend=np.uint8(0)).astype(np.uint8).tobytes()
    squeeze = zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    packed = squeeze.compress(bytes(raw)) + squeeze.flush()
    padded = packed + b"\0" * (-len(packed) % 8)
    words = np.frombuffer(padded, "<u8")
    lines = [
        "/// Cast time's glass, rendered once by `tools/cast_bake.py`. Do not edit.",
        "namespace scene",
        "",
        "/// Bytes of the deflated stream, and of what comes out of it.",
        f"const CAST_PACKED: u64 = {len(packed)}",
        f"const CAST_RAW: u64 = {len(raw)}",
        "",
        f"priv const CAST_DATA: [u64; {len(words)}] = [",
    ]
    lines += ["    " + " ".join(f"{w}," for w in words[i:i + 6].tolist()) for i in range(0, len(words), 6)]
    lines += ["]", "", "fn cast_word(i: u64) -> u64 { CAST_DATA[i] }", ""]
    (HERE.parent / "cast_data.blood").write_text("\n".join(lines))
    print(f"packed {len(packed)} of {len(raw)} bytes")


if __name__ == "__main__":
    main()
