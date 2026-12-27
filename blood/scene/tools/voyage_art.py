#!/usr/bin/env python3
"""Makes Voyage's maps in host/art/ from NASA public-domain pictures: voyage_art.py <folder of sources>.

The sources and where they come from are listed in ../README.md (Voyage). The folder holds jupiter.jpg (PIA07782),
rings.jpg (PIA08389), earth.jpg (Blue Marble Next Generation, December), clouds.jpg (Blue Marble clouds), dem.tif (the
LOLA height map's preview), and mars/<row>_<col>.jpg and moon/<row>_<col>.jpg (level 3 tiles of NASA Trek). Needs
numpy and Pillow. rock.jpg and rock_a.jpg are made by voyage_rock.py.
"""
import pathlib, sys

import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None
OUT = pathlib.Path(__file__).resolve().parent.parent / "host/art"
BIG = (1536, 768)


def arr(im):
    return np.asarray(im.convert("RGB"), np.float32) / 255.0


def img(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255.0 + 0.5).astype(np.uint8))


def lum(a):
    return a[..., 0] * 0.30 + a[..., 1] * 0.56 + a[..., 2] * 0.14


def save(a, name, q, **kw):
    img(a).save(OUT / name, quality=q, optimize=True, **kw)
    print(name, (OUT / name).stat().st_size)


def stitch(folder):
    sheet = Image.new("RGB", (4096, 2048))
    for r in range(8):
        for c in range(16):
            sheet.paste(Image.open(folder / f"{r}_{c}.jpg").convert("RGB"), (c * 256, r * 256))
    return sheet


def crisp(im, size, amount=90):
    return im.resize(size, Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.4, amount, 1))


def saturate(a, k):
    g = lum(a)[..., None]
    return g + (a - g) * k


def giant(src):
    a = arr(crisp(Image.open(src / "jupiter.jpg"), BIG, 110))
    h = a.shape[0]
    # Cassini saw no poles: the flat grey caps take the last real latitudes, mirrored.
    for first, last in [(int(h * 0.945), h), (0, int(h * 0.035))]:
        edge = first - 1 if first else last
        for y in range(first, last):
            a[y] = a[2 * edge - y]
    # The camera's colours are pale: cream zones, warm brown and rust belts.
    a = saturate(a, 1.55)
    y = lum(a)
    warm = np.stack([y * 1.10 + 0.015, y * 0.97, y * 0.80 - 0.012], -1)
    a = a * 0.55 + warm * 0.45
    a = saturate(a, 1.18)
    a = (a - 0.56) * 1.45 + 0.54
    # White zones a little whiter, belts deeper.
    y = lum(a)[..., None]
    a = a + np.clip(y - 0.62, 0, 1) * 0.35 - np.clip(0.48 - y, 0, 1) * 0.10 * np.array([0.4, 1.0, 1.3], np.float32)
    save(a, "giant.jpg", 88)


def rust(src):
    m = stitch(src / "mars")
    a = arr(crisp(m, BIG, 120))
    a = saturate(a, 1.12)
    a = (a - lum(a).mean()) * 1.30 + lum(a).mean()
    a *= np.array([1.05, 0.93, 0.86], np.float32)
    save(a, "rust.jpg", 76)
    save(arr(img(a).resize((256, 128), Image.LANCZOS)), "rust_small.jpg", 85)


def ocean(src):
    e = arr(crisp(Image.open(src / "earth.jpg"), BIG, 60))
    c = arr(Image.open(src / "clouds.jpg").convert("RGB").resize(BIG, Image.BICUBIC))[..., :1]
    cl = np.clip((c - 0.03) * 1.18, 0, 1) ** 1.1
    # The clouds' own shadows on the sea and land, a little off to one side.
    shadow = np.roll(cl, (7, 9), (0, 1))
    e = saturate(e, 1.1) * (1.0 - 0.45 * shadow * (1.0 - cl))
    white = np.array([0.93, 0.94, 0.95], np.float32)
    # Fine grain in the cloud so that it has tops and hollows.
    relief = np.clip((c - np.roll(c, (3, 3), (0, 1))) * 1.6, -0.14, 0.14)
    a = e * (1.0 - cl) + (white + relief) * cl
    save(a, "ocean.jpg", 80)
    save(arr(img(a).resize((256, 128), Image.LANCZOS)), "ocean_small.jpg", 85)


def moon(src):
    base = stitch(src / "moon").convert("L")
    dem = Image.open(src / "dem.tif").convert("L")
    # The big one is tone alone: its fine slopes the shader takes from the tone, its broad ones from the small one.
    for size, name in [(BIG, "moon.jpg"), ((1024, 512), "moon_small.jpg")]:
        tone = np.asarray(base.resize(size, Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.2, 80, 2)), np.float32) / 255
        if name == "moon.jpg":
            Image.fromarray((np.clip(tone, 0, 1) * 255 + 0.5).astype(np.uint8)).save(OUT / name, quality=76, optimize=True)
            print(name, (OUT / name).stat().st_size)
            continue
        high = np.asarray(dem.resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(size[0] / 2200)), np.float32)
        # Small craters have no height in the map: their bright rims and dark floors stand for it.
        soft = base.resize(size, Image.LANCZOS)
        fine = np.asarray(soft.filter(ImageFilter.GaussianBlur(1.0)), np.float32) \
            - np.asarray(soft.filter(ImageFilter.GaussianBlur(size[0] / 320)), np.float32)
        high = high * (size[0] / 2560) * 0.55 + fine * 0.055
        dx = (np.roll(high, -1, 1) - np.roll(high, 1, 1)) * 0.5
        dy = (np.roll(high, 1, 0) - np.roll(high, -1, 0)) * 0.5
        save(np.stack([tone, 0.5 + dx * 0.34, 0.5 + dy * 0.34], -1), name, 68, subsampling=0)


def ring(src):
    im = Image.open(src / "rings.jpg").convert("RGB")
    w, h = im.size
    # From the inner C ring to just past the F ring: 1.25 to 2.35 radii of the planet.
    strip = im.crop((int(w * 0.035), int(h * 0.45), int(w * 0.972), int(h * 0.55))).resize((1024, 16), Image.BOX)
    a = arr(strip)
    a = np.repeat(a.mean(0, keepdims=True), 16, 0)
    save(a, "ring.jpg", 95, subsampling=0)


if __name__ == "__main__":
    src = pathlib.Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for make in [giant, rust, ocean, moon, ring]:
        make(src)
