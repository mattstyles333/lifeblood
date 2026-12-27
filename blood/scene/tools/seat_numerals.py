"""The drums' ten numerals, drawn here stroke by stroke in the manner of engraved instrument figures (no font), with
the wear of paint that has rolled past a felt for years."""
import math

import numpy as np
from PIL import Image, ImageDraw

W, H = 188, 292          # a drum window, art pixels
BOX = (118, 214)         # a numeral's width and height in it, stroke middles
STROKE = 34
SS = 4


def arc(cx, cy, rx, ry, a0, a1, n=48):
    """Degrees, clockwise on the screen from twelve o'clock."""
    return [(cx + rx * math.sin(math.radians(a0 + (a1 - a0) * i / n)), cy - ry * math.cos(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


# Strokes on a grid 100 wide and 180 tall, y down.
FIGURES = {
    "0": [arc(50, 50, 50, 50, -90, 90) + arc(50, 130, 50, 50, 90, 270) + [(0, 50)]],
    "1": [[(18, 36), (62, 0), (62, 180)]],
    "2": [arc(50, 48, 49, 48, -82, 118) + [(30, 122), (2, 180), (100, 180)]],
    "3": [arc(48, 45, 46, 45, -70, 180), arc(48, 135, 51, 45, 0, 250)],
    "4": [[(76, 180), (76, 0), (0, 128), (104, 128)]],
    "5": [[(90, 0), (12, 0), (6, 82)] + arc(48, 122, 51, 58, -48, 232)],
    "6": [[(78, 2), (44, 22), (18, 58), (4, 98), (0, 126)], arc(50, 128, 50, 52, -90, 270)],
    "7": [[(0, 0), (100, 0), (62, 80), (40, 180)]],
    "8": [arc(50, 44, 41, 44, 0, 360), arc(50, 134, 50, 46, 0, 360)],
    "9": [arc(50, 52, 50, 52, -90, 270), [(100, 54), (96, 82), (82, 122), (56, 158), (22, 178)]],
}


def drum(figure):
    """The figure alone, white on black, `W` x `H`."""
    im = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(im)
    ox, oy = (W - BOX[0]) / 2, (H - BOX[1]) / 2
    for stroke in FIGURES[figure]:
        pts = [((ox + x * BOX[0] / 100) * SS, (oy + y * BOX[1] / 180) * SS) for x, y in stroke]
        r = STROKE * SS / 2
        for a, b in zip(pts, pts[1:]):
            d.line([a, b], fill=255, width=STROKE * SS)
        for x, y in pts:
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    a = np.array(im.resize((W, H), Image.LANCZOS), np.float32) / 255
    # Wear: the paint is thinner in places and pitted, the same for the same figure.
    rng = np.random.default_rng(int(figure) + 11)
    soft = np.array(Image.fromarray((rng.random((H // 9, W // 9)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC),
                    np.float32) / 255
    # A few chips, each where and as big as chance has it: nothing of a grid.
    pits = Image.new("L", (W * SS, H * SS), 0)
    dot = ImageDraw.Draw(pits)
    for x, y, rx, ry in zip(*(rng.random(34) * n for n in (W * SS, H * SS, 1.0, 1.0))):
        big = SS * (0.5 + 2.6 * rx * rx)
        dot.ellipse([x - big, y - big * (0.5 + ry), x + big, y + big * (0.5 + ry)], fill=255)
    pits = np.array(pits.resize((W, H), Image.LANCZOS), np.float32) / 255
    a *= 0.84 + 0.16 * soft
    a *= 1 - 0.26 * np.clip(pits, 0, 1)
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))
