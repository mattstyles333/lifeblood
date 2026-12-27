#!/usr/bin/env python3
"""Renders the drawer's plates and packs them for the phone.

    drawer_plates.py [THEME...] [--samples N] [--keep DIR] [--only-pack]

Writes next/src/main/assets/arcs/<theme>.webp (the tiles) and <theme>.txt (where each lies). Needs Blender 5.3
($BLENDER) and Pillow. One render at a time, at 16 threads, niced."""
import argparse
import math
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from drawer_plates_themes import THEMES, SPOTS, RADII, LEFT, TOP, RIGHT  # noqa: E402

REPO = HERE.parents[2]
ASSETS = REPO / "next/src/main/assets/arcs"
BLENDER = os.environ.get("BLENDER", str(pathlib.Path.home() / ".local/opt/blender-5.3/blender"))
# Pixels a point of the picture, at the wheel's full size.
SCALE = float(os.environ.get("PLATES_SCALE", 1.75))
# A tile is a row this high, in pixels, and no wider than the host's limit for one image.
ROW, WIDEST = 80, 480
# How far a plate reaches under the one above it, so that no gap shows while the plates come up one by one.
SKIRT = 18
ATLAS = 1024
GLEAM = 4


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def mask(size):
    """Two maps over the picture: how lit each pixel stays, and how solid. The rims that would run into the words at the
    foot go out in the dark, and the left edge, seen only past 440 points of width, fades away."""
    from PIL import Image
    w, h = size
    lit, solid = Image.new("L", size, 255), Image.new("L", size, 255)
    lp, sp = lit.load(), solid.load()
    for y in range(h):
        up = TOP - (y + 0.5) / SCALE
        for x in range(w):
            left = LEFT - (x + 0.5) / SCALE
            # How far into the corner of the words, along a line that cuts it at a slant.
            dark = smooth((left - 158) / 130) * smooth((232 - up) / 120)
            if dark > 0:
                lp[x, y] = round(255 * (1 - dark))
            a = smooth((LEFT - left) / 30)
            if a < 1:
                sp[x, y] = round(255 * a)
    return lit, solid


def annulus(size, inner):
    """1 outward of `inner` points from the centre."""
    from PIL import Image
    w, h = size
    out = Image.new("L", size, 255)
    if inner <= 0:
        return out
    px = out.load()
    for y in range(h):
        up = TOP - (y + 0.5) / SCALE
        for x in range(w):
            left = LEFT - (x + 0.5) / SCALE
            r = math.hypot(left, up)
            if r < inner + 1:
                px[x, y] = round(255 * max(0.0, min(1.0, r - inner)))
    return out


def finish(im, k, how):
    """The plates' blacks and broken gleams: see `SPOTS` in the themes."""
    import numpy as np
    from PIL import Image
    px = np.asarray(im, dtype=np.float32)
    h, w, _ = px.shape
    left, up = np.meshgrid(LEFT - (np.arange(w) + 0.5) / SCALE, TOP - (np.arange(h) + 0.5) / SCALE)
    angle = np.degrees(np.arctan2(up, left))
    inside = RADII[k] - np.hypot(left, up)
    spot = np.full_like(inside, how["dim"])
    for at, wide, power in SPOTS[k]:
        spot += power * np.exp(-(((angle - at) / wide) ** 2))
    # Red is the light's own colour and stays, wetter where a gleam crosses it.
    red = np.clip((px[..., 0] - 1.8 * px[..., 1] - 30) / 60, 0, 1)
    rim = spot * (1 - red) + (0.45 + 0.5 * spot) * red
    face = np.full_like(inside, how["face"] if k else how["hub"])
    if how["face"] < 1:
        face += 0.30 * np.exp(-(((inside - how["band"] - 7) / 6.0) ** 2)) * np.minimum(spot, 1)
    face += how["lamp"] * np.exp(-(((angle - 42) / 24) ** 2)) * np.exp(-((inside / 70) ** 2))
    edge = np.clip((how["band"] + 3 - inside) / 5, 0, 1)
    out = px * (edge * rim + (1 - edge) * face)[..., None]
    if how["face"] < 1:
        out -= 1.0
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def layers_of(work):
    from PIL import Image, ImageChops
    first = Image.open(work / "layer0.png")
    lit, solid = mask(first.size)
    out = []
    for k in range(4):
        im = Image.open(work / f"layer{k}.png").convert("RGBA")
        r, g, b, a = im.split()
        how = THEMES[work.name]["finish"]
        r, g, b = finish(Image.merge("RGB", (r, g, b)), k, how).split()
        a = ImageChops.multiply(ImageChops.multiply(a, solid), annulus(im.size, RADII[k - 1] - SKIRT if k else 0))
        r, g, b = (ImageChops.multiply(c, lit) for c in (r, g, b))
        out.append(Image.merge("RGBA", (r, g, b, a)))
    return out


def gleam(colour):
    """A soft spot of light: several in a row along a rim make the gleam that runs when the wheel turns."""
    from PIL import Image
    n = 40
    im = Image.new("RGBA", (n, n), (*colour, 0))
    px = im.load()
    for y in range(n):
        for x in range(n):
            d = math.hypot(x + 0.5 - n / 2, y + 0.5 - n / 2) / (n / 2)
            a = 0.45 * math.exp(-(d * 2.6) ** 2) + 0.20 * math.exp(-(d * 1.7) ** 2)
            px[x, y] = (*colour, round(255 * a * smooth((1 - d) * 3)))
    return im


def tiles(layer):
    """(x, y, w, h) boxes that hold everything of `layer` that shows: one or two a row."""
    alpha = layer.getchannel("A").point(lambda v: 255 if v > 2 else 0)
    w, h = layer.size
    found = []
    for top in range(0, h, ROW):
        # A pixel over, so that no hairline opens between rows where the phone places them between its own pixels.
        bottom = min(h, top + ROW + 1)
        box = alpha.crop((0, top, w, bottom)).getbbox()
        if not box:
            continue
        x0, y0, x1, y1 = box
        parts = max(1, math.ceil((x1 - x0) / WIDEST))
        step = math.ceil((x1 - x0) / parts)
        for i in range(parts):
            left = x0 + i * step
            found.append((left, top + y0, min(x1, left + step + 1) - left, y1 - y0))
    return found


def pack(theme, work):
    from PIL import Image
    pieces = []
    for k, layer in enumerate(layers_of(work)):
        for x, y, w, h in tiles(layer):
            pieces.append((k, x, y, layer.crop((x, y, x + w, y + h))))
    pieces.append((GLEAM, 0, 0, gleam(THEMES[theme]["gleam"])))
    # Shelves, the tallest first; one pixel round each piece repeats its edge, so no neighbour bleeds into it.
    order = sorted(range(len(pieces)), key=lambda i: -pieces[i][3].height)
    at, x, y, shelf = {}, 0, 0, 0
    for i in order:
        w, h = pieces[i][3].size
        if x + w + 2 > ATLAS:
            x, y, shelf = 0, y + shelf, 0
        at[i] = (x + 1, y + 1)
        x += w + 2
        shelf = max(shelf, h + 2)
    atlas = Image.new("RGBA", (ATLAS, y + shelf), (0, 0, 0, 0))
    lines = []
    for i, (k, tx, ty, im) in enumerate(pieces):
        ax, ay = at[i]
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)):
            atlas.paste(im, (ax + dx, ay + dy))
        lines.append(f"{k} {ax} {ay} {im.width} {im.height} {tx} {ty}")
    ASSETS.mkdir(parents=True, exist_ok=True)
    out = ASSETS / f"{theme}.webp"
    for quality in (86, 80, 72, 64):
        atlas.save(out, "WEBP", quality=quality, alpha_quality=90, method=6)
        if out.stat().st_size <= 250_000:
            break
    (ASSETS / f"{theme}.txt").write_text("\n".join(lines) + "\n")
    held = sum(p[3].width * p[3].height * 4 for p in pieces)
    print(f"{theme}: {len(pieces)} tiles, {out.stat().st_size / 1000:.0f} kB at q{quality}, {held / 1e6:.2f} MB of pixels")


def render(theme, work, samples, only):
    cmd = ["nice", "-n", "10", BLENDER, "-b", "-t", "16", "--factory-startup", "-P", str(HERE / "drawer_plates_scene.py"),
           "--", theme, str(work), str(SCALE), str(samples), *map(str, only)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or "Traceback" in r.stdout + r.stderr:
        sys.exit((r.stdout + r.stderr)[-5000:])


def preview(work, out):
    """The four layers over one another on black, as the phone shows them at rest."""
    from PIL import Image
    stack = layers_of(work)
    canvas = Image.new("RGBA", stack[0].size, (0, 0, 0, 255))
    for layer in reversed(stack):
        canvas.alpha_composite(layer)
    canvas.convert("RGB").save(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("themes", nargs="*", default=list(THEMES))
    p.add_argument("--samples", type=int, default=96)
    p.add_argument("--keep", help="a folder for the renders, kept, with a preview of each theme")
    p.add_argument("--only-pack", action="store_true", help="pack what --keep already holds")
    p.add_argument("--layers", type=int, nargs="*", default=[])
    o = p.parse_args()
    for theme in o.themes or list(THEMES):
        work = pathlib.Path(o.keep) / theme if o.keep else pathlib.Path(tempfile.mkdtemp(prefix="plates-")) / theme
        work.mkdir(parents=True, exist_ok=True)
        try:
            if not o.only_pack:
                render(theme, work, o.samples, o.layers)
            pack(theme, work)
            if o.keep:
                preview(work, work.parent / f"{theme}-preview.png")
        finally:
            if not o.keep:
                shutil.rmtree(work.parent)


if __name__ == "__main__":
    main()
