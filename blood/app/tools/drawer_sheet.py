#!/usr/bin/env python3
"""The drawer on the desk with its plates and made-up app icons, as the phone draws it.

    drawer_sheet.py THEME OUT.png [page_sheet.py options...]

The icons are simple drawings made here for the pictures; none ships."""
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE.parents[2] / "next/src/main/assets/arcs"

APPS = [("Phone", "1d7a34", "phone"), ("Messages", "1c4f9c", "bubble"), ("Mail", "a51e22", "mail"),
        ("Music", "a8175a", "note"), ("Calendar", "a3201c", "grid"), ("Maps", "8e1b1f", "pin"), ("Camera", "3a3836", "camera"),
        ("Books", "4c1762", "book"), ("Shop", "9a4a12", "cart"), ("Garden", "33701c", "leaf"), ("Weather", "a86c10", "sun"),
        ("Compass", "123c86", "needle")]


def icon(colour, glyph, n=144):
    s = 4
    im = Image.new("RGBA", (n * s, n * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    base = tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))
    ramp = Image.new("RGBA", (1, n * s))
    for y in range(n * s):
        f = 1.35 - 0.75 * y / (n * s)
        ramp.putpixel((0, y), (*[min(255, round(c * f)) for c in base], 255))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([2 * s, 2 * s, (n - 2) * s, (n - 2) * s], 34 * s, fill=255)
    im.paste(ramp.resize(im.size), (0, 0), mask)
    d.rounded_rectangle([4 * s, 4 * s, (n - 4) * s, (n - 4) * s], 32 * s, outline=(255, 255, 255, 70), width=2 * s)
    w = (245, 240, 232, 255)
    def p(*v):
        return [x * s for x in v]
    if glyph == "phone":
        d.line(p(48, 42, 52, 70, 76, 96, 104, 100), fill=w, width=17 * s, joint="curve")
    elif glyph == "bubble":
        d.ellipse(p(32, 36, 112, 100), fill=w)
        d.polygon(p(44, 86, 38, 112, 68, 96), fill=w)
        for x in (54, 72, 90):
            d.ellipse(p(x - 6, 62, x + 6, 74), fill=(*base, 255))
    elif glyph == "mail":
        d.rounded_rectangle(p(34, 46, 110, 100), 8 * s, outline=w, width=7 * s)
        d.line(p(38, 52, 72, 78, 106, 52), fill=w, width=7 * s)
    elif glyph == "note":
        d.ellipse(p(38, 88, 66, 110), fill=w)
        d.ellipse(p(80, 80, 108, 102), fill=w)
        d.line(p(62, 98, 62, 46, 104, 36, 104, 90), fill=w, width=8 * s)
    elif glyph == "grid":
        d.rounded_rectangle(p(36, 42, 108, 108), 10 * s, outline=w, width=7 * s)
        d.line(p(36, 60, 108, 60), fill=w, width=7 * s)
        for x in (54, 72, 90):
            for y in (76, 92):
                d.rectangle(p(x - 4, y - 4, x + 4, y + 4), fill=w)
    elif glyph == "pin":
        d.ellipse(p(44, 32, 100, 88), fill=w)
        d.polygon(p(49, 74, 72, 114, 95, 74), fill=w)
        d.ellipse(p(61, 49, 83, 71), fill=(*base, 255))
    elif glyph == "camera":
        d.rounded_rectangle(p(32, 52, 112, 104), 10 * s, fill=w)
        d.polygon(p(52, 54, 60, 40, 86, 40, 94, 54), fill=w)
        d.ellipse(p(54, 60, 90, 96), fill=(*base, 255))
        d.ellipse(p(62, 68, 82, 88), fill=w)
    elif glyph == "book":
        d.line(p(72, 52, 54, 42, 34, 46, 34, 98, 54, 94, 72, 104, 90, 94, 110, 98, 110, 46, 90, 42, 72, 52, 72, 104), fill=w, width=6 * s)
    elif glyph == "cart":
        d.line(p(30, 40, 44, 42, 54, 84, 100, 84), fill=w, width=7 * s)
        d.polygon(p(48, 52, 112, 52, 102, 76, 54, 76), fill=w)
        for x in (60, 92):
            d.ellipse(p(x - 7, 94, x + 7, 108), fill=w)
    elif glyph == "leaf":
        d.chord(p(30, 30, 118, 118), 110, 340, fill=w)
        d.line(p(36, 110, 90, 56), fill=(*base, 255), width=5 * s)
    elif glyph == "sun":
        d.ellipse(p(52, 52, 92, 92), fill=(255, 224, 80, 255))
        for dx, dy in ((0, -1), (.7, -.7), (1, 0), (.7, .7), (0, 1), (-.7, .7), (-1, 0), (-.7, -.7)):
            d.line(p(72 + 29 * dx, 72 + 29 * dy, 72 + 42 * dx, 72 + 42 * dy), fill=(255, 224, 80, 255), width=7 * s)
    else:
        d.polygon(p(104, 40, 84, 84, 62, 62), fill=(150, 214, 255, 255))
        d.polygon(p(40, 104, 62, 62, 84, 84), fill=w)
    return im.resize((n, n), Image.LANCZOS)


def batch(path, pictures):
    out = struct.pack("<I", len(pictures))
    for ident, im in pictures:
        out += struct.pack("<IHH", ident, *im.size) + im.tobytes()
    pathlib.Path(path).write_bytes(out)


def main():
    theme, out, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    with tempfile.TemporaryDirectory(prefix="drawer-", dir="/tmp/opencode") as tmp:
        work = pathlib.Path(tmp)
        batch(work / "icons", [(i + 1, icon(c, g)) for i, (_, c, g) in enumerate(APPS)])
        apps = [{"key": n.lower(), "label": n, "icon": i + 1} for i, (n, _, _) in enumerate(APPS)]
        # A second page, so that the wheel has somewhere to turn.
        more = ["Notes", "Clock", "Files", "Radio", "Wallet", "Tasks", "Photos", "Recipes", "Trains", "Tides", "Stars", "Words"]
        if os.environ.get("DESK_TURN"):
            apps += [{"key": n.lower(), "label": n, "icon": i + 1} for i, n in enumerate(more)]
        (work / "apps.json").write_text(json.dumps({"apps": apps}))
        env = dict(os.environ, DESK_ICONS=str(work / "icons"))
        if (ASSETS / f"{theme}.webp").exists():
            atlas = Image.open(ASSETS / f"{theme}.webp").convert("RGBA")
            tiles = []
            for line in (ASSETS / f"{theme}.txt").read_text().split("\n"):
                if line:
                    plate, ax, ay, w, h, tx, ty = map(int, line.split())
                    tiles.append((1 + (plate << 20 | ty << 10 | tx), atlas.crop((ax, ay, ax + w, ay + h))))
            batch(work / "plates", tiles)
            env["DESK_PLATES"] = str(work / "plates")
        subprocess.run([HERE / "page_sheet.sh", theme, "apps", "--slice", f"apps={work / 'apps.json'}", "-o", out, *rest], env=env, check=True)


if __name__ == "__main__":
    main()
