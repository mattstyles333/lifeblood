"""What the candles' modeller and packer share. World units are art pixels at the tray's middle: x across, y away, z up.
The art is a 1080 x 2340 window, rows down; a long lens looks down on the tray by ELEV."""
import math

ELEV = math.radians(45.0)
FAR = 5000.0
CX, CY = 540.0, 690.0          # where the tray's middle shows
TRAY_R = 600.0
RIM_H = 72.0

PLACES = [150.0, 366.0, 714.0, 930.0]   # the four digits' middles across, at the tray's middle
COLON_X = 540.0
# A figure is candles set along strokes: half its width and half its length on the floor as the screen shows them
# (art px), and how far apart two candles of a stroke stand there.
HALF_W, HALF_H = 70.0, 185.0
PITCH = 31.0
MOST = 40                      # candles a figure may have; the shader draws this many

# A sprite: a digit's cell of the art, about its place's middle.
CELL_W, CELL_H = 300, 540
CELL_TOP = 400                 # its first art row
CELL_COLS = 8
BG_H = 1300                    # the tray is baked for art rows 0..BG_H


def jitter(k):
    """A steady pseudo-random 0..1 for the number k."""
    s = math.sin(k * 127.1 + 311.7) * 43758.5453
    return s - math.floor(s)


# ---- the strokes, in screen px about the figure's middle, y down ----

def line(x0, y0, x1, y1):
    return [(x0 + (x1 - x0) * i / 40, y0 + (y1 - y0) * i / 40) for i in range(41)]


def arc(cx, cy, rx, ry, a0, a1):
    """Part of an ellipse; degrees, 0 right, 90 down, 270 up."""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / 90)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / 90))) for i in range(91)]


def curve(a, b, c, d):
    out = []
    for i in range(61):
        t = i / 60
        k = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
        out.append(tuple(sum(k[j] * p[n] for j, p in enumerate((a, b, c, d))) for n in (0, 1)))
    return out


def rrect(x0, y0, x1, y1, r):
    """A rounded box, from the middle of its top, round with the clock."""
    m = (x0 + x1) / 2
    return (line(m, y0, x1 - r, y0) + arc(x1 - r, y0 + r, r, r, 270, 360) + line(x1, y0 + r, x1, y1 - r)
            + arc(x1 - r, y1 - r, r, r, 0, 90) + line(x1 - r, y1, x0 + r, y1) + arc(x0 + r, y1 - r, r, r, 90, 180)
            + line(x0, y1 - r, x0, y0 + r) + arc(x0 + r, y0 + r, r, r, 180, 270) + line(x0 + r, y0, m, y0))


SIX = [curve((56, -174), (-18, -200), (-68, -96), (-68, 82)), arc(0, 87, 68, 98, 180, 540)]

STROKES = [
    [rrect(-68, -185, 68, 185, 62)],
    [line(-50, -122, 20, -185) + line(20, -185, 20, 185)],
    [arc(0, -117, 66, 68, 180, 360) + curve((66, -117), (66, -30), (-66, 80), (-68, 185)) + line(-68, 185, 70, 185)],
    [arc(-4, -97, 68, 88, 208, 450), arc(-4, 90, 72, 95, 270, 512), line(-4, -7, -36, -7)],
    [line(34, -185, 34, 185), line(34, -185, -70, 68), line(-70, 68, 72, 68)],
    [line(62, -185, -56, -185) + line(-56, -185, -62, -24)
     + curve((-62, -24), (-24, -58), (68, -46), (68, 76)) + curve((68, 76), (68, 210), (-28, 205), (-66, 154))],
    SIX,
    [line(-70, -185, 70, -185), curve((70, -185), (20, -60), (-8, 30), (-14, 185))],
    [rrect(-60, -185, 60, -4, 58), rrect(-70, -4, 70, 185, 66)],
    [[(-x, -y) for x, y in s] for s in SIX],
]


def along(stroke):
    """Points PITCH apart or so along a stroke, its ends included."""
    run = [0.0]
    for (ax, ay), (bx, by) in zip(stroke, stroke[1:]):
        run.append(run[-1] + math.hypot(bx - ax, (by - ay) * 0.82))
    n = max(int(round(run[-1] / PITCH)), 1)
    out, k = [], 0
    for i in range(n + 1):
        want = run[-1] * i / n
        while k < len(run) - 2 and run[k + 1] < want:
            k += 1
        t = (want - run[k]) / max(run[k + 1] - run[k], 1e-9)
        (ax, ay), (bx, by) = stroke[k], stroke[k + 1]
        out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
    return out


def figure(d):
    """The candles of digit d, back to front: x across and y away from the place's middle (world), height, radius,
    lean x and y at the top, which flicker group, and whether its flame is mirrored (nothing stands before it)."""
    spots = []
    for stroke in STROKES[d]:
        for x, y in along(stroke):
            if all(math.hypot(x - a, (y - b) * 0.82) > 0.74 * PITCH for a, b in spots):
                spots.append((x, y))
    out = []
    for i, (x, y) in enumerate(spots):
        k = d * 101 + i * 7
        sx = x + 5.0 * (jitter(k + 1) - 0.5)
        sy = y + 5.0 * (jitter(k + 2) - 0.5)
        tall = jitter(k + 3)
        h = 22.0 + 44.0 * tall
        rad = 9.6 + 3.8 * jitter(k + 4) ** 1.5
        lx = 12.0 * (jitter(k + 5) - 0.5) * (1.0 if jitter(k + 9) < 0.8 else 1.8)
        ly = 5.0 * (jitter(k + 6) - 0.5)
        out.append([sx, -sy / math.sin(ELEV), h, rad, lx, ly, i % 3, True])
    for c in out:
        c[7] = not any(abs(o[0] - c[0]) < 24.0 and 8.0 < (c[1] - o[1]) * math.sin(ELEV) < 80.0 for o in out)
    out.sort(key=lambda c: -c[1])
    assert len(out) <= MOST, (d, len(out))
    return out


# The colon's two pairs, world (x, y).
COLON = [(COLON_X - 15, 104.0), (COLON_X + 15, 104.0), (COLON_X - 15, -96.0), (COLON_X + 15, -96.0)]
# The colon's candles are the battery, baked at four heights: a stump, then ever taller.
COLON_H = (10.0, 34.0, 62.0, 94.0)


def colon_high(k, i):
    """The height of the colon's candle i in bake k of 0..3."""
    return COLON_H[k] * (1.0, 1.09, 0.95, 1.03)[i]


# The glass cups of working agents, on the far side of the tray, and the red one for an ask, near the front.
AGENTS = [(540.0 + dx, y) for dx, y in ((0.0, 462.0), (-112.0, 450.0), (112.0, 450.0), (-224.0, 428.0), (224.0, 428.0))]
ASK = (540.0, -404.0)
SMALL_W, SMALL_H = 180, 260
SMALL_UP = 170                 # rows of a small cell above its foot


def screen(x, y, z):
    """World point to art pixel (x with 540 the middle, row) and the scale there."""
    rx = x - 540.0
    depth = FAR + y * math.cos(ELEV) - z * math.sin(ELEV)
    v = y * math.sin(ELEV) + z * math.cos(ELEV)
    s = FAR / depth
    return CX + rx * s, CY - v * s, s
