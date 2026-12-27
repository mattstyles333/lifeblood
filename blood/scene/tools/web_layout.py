"""Where everything in Dew web is, in art pixels: 1080 across, y down, the grass ends by 1345. The Blender model
(web_grass.py) and the packer (web_pack.py) both read it, so drops sit on the stalks that were rendered."""
import math
import random

import numpy as np

WIDE, FOOT = 1080, 1360
HUB = (742.0, 168.0)
# The figures' cells: left edge, then one size for all.
CELL_X = (80.0, 286.0, 634.0, 840.0)
CELL_W, CELL_H, CELL_TOP = 160.0, 322.0, 448.0
COLON = (540.0, (548.0, 672.0))
# The stalk Bloody stands on, left to right: (x, y, radius).
BRANCH = [(150, 1350, 2.0), (300, 1268, 4.0), (470, 1205, 5.5), (660, 1150, 7.0), (850, 1114, 8.0), (990, 1102, 8.5),
          (1140, 1094, 9.0)]
# Dry stalks standing left: each a run of (x, y, radius) and its distance behind the web in scene units (0 sharp).
STALKS = [
    ([(-30, 1080, 6.0), (8, 700, 5.0), (44, 400, 4.0), (60, 170, 3.0), (48, -20, 2.0)], 0.0),
    ([(2, 690, 3.0), (66, 330, 2.6), (138, 160, 2.0), (214, 66, 1.4), (300, 34, 0.9)], 0.0),
    ([(120, 1420, 5.0), (70, 1180, 3.6), (38, 1010, 2.8), (52, 900, 2.0)], 0.0),
    ([(330, 1440, 6.0), (200, 1130, 4.0), (70, 960, 3.0), (-30, 915, 2.0)], 0.45),
    ([(560, 1420, 5.0), (250, 1270, 3.0), (210, 1190, 2.0), (262, 1135, 1.2)], 0.9),
    ([(690, 1450, 5.0), (800, 1330, 3.2), (930, 1262, 2.2), (1030, 1275, 1.2)], 1.1),
]
# Seed heads: where on a stalk (index, 0..1 along), how many spikelets, their length.
HEADS = [(1, 0.62, 1.0, 16, 44.0), (0, 0.72, 0.98, 7, 34.0), (2, 0.55, 1.0, 9, 40.0), (3, 0.7, 1.0, 8, 34.0)]


def catmull(points, n=24):
    """A smooth run through `points` (each a tuple of any size), `n` steps a span."""
    p = np.array(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                              + (3 * b - 3 * c + d - a) * t * t * t))
    out.append(p[-2])
    return np.array(out)


def along(run, share):
    """The point `share` 0..1 of the way along a run, and the direction there."""
    xy = run[:, :2]
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    s = share * d[-1]
    i = int(min(max(np.searchsorted(d, s) - 1, 0), len(run) - 2))
    k = (s - d[i]) / max(d[i + 1] - d[i], 1e-6)
    t = xy[i + 1] - xy[i]
    return run[i] * (1 - k) + run[i + 1] * k, t / max(np.linalg.norm(t), 1e-6)


# ---- figures -------------------------------------------------------------------------------------------------------
# Strokes in a cell 100 wide, 188 tall, y down. Each stroke is a run of control points; `L` straight, `C` smooth.

def _oval(cx, cy, rx, ry, a0=0.0, a1=360.0, n=16):
    return [(cx + rx * math.sin(math.radians(a0 + (a1 - a0) * i / n)),
             cy - ry * math.cos(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


FIGURES = {
    0: [('C', _oval(50, 94, 42, 88))],
    1: [('L', [(20, 40), (58, 8)]), ('L', [(58, 8), (58, 182)]), ('L', [(24, 182), (92, 182)])],
    2: [('C', [(12, 44), (24, 16), (52, 7), (80, 18), (88, 48), (76, 80), (48, 116), (12, 180)]),
        ('L', [(12, 180), (90, 180)])],
    3: [('C', [(14, 30), (34, 9), (60, 8), (82, 26), (82, 58), (64, 80), (40, 90)]),
        ('C', [(40, 90), (68, 96), (88, 118), (88, 150), (70, 174), (42, 182), (12, 166)])],
    4: [('L', [(68, 6), (6, 130)]), ('L', [(6, 130), (96, 130)]), ('L', [(68, 6), (68, 182)])],
    5: [('L', [(82, 8), (22, 8)]), ('L', [(22, 8), (15, 90)]),
        ('C', [(15, 90), (44, 76), (72, 82), (89, 108), (90, 140), (74, 170), (46, 182), (12, 170)])],
    6: [('C', [(78, 12), (50, 22), (27, 52), (14, 94), (13, 132), (24, 166), (50, 182), (76, 172), (89, 142),
              (82, 108), (56, 92), (30, 100), (15, 124)])],
    7: [('L', [(10, 8), (90, 8)]), ('C', [(90, 8), (64, 60), (48, 116), (40, 182)])],
    8: [('C', _oval(50, 49, 32, 42)), ('C', _oval(50, 136, 40, 46))],
    9: [('C', [(22, 176), (50, 166), (73, 136), (86, 94), (87, 56), (76, 22), (50, 6), (24, 16), (11, 46),
              (18, 80), (44, 96), (70, 88), (85, 64)])],
}


def figure_runs(digit):
    """Each stroke of a figure as a polyline in art pixels, in the first cell (add CELL_X[i])."""
    out = []
    for kind, pts in FIGURES[digit]:
        run = catmull(pts, 16) if kind == 'C' and len(pts) > 2 else np.array(pts, float)
        out.append(np.c_[run[:, 0] / 100.0 * CELL_W, CELL_TOP + (run[:, 1] - 2.0) / 186.0 * CELL_H])
    return out


def _resample(run, step=2.0):
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))]
    s = np.linspace(0, d[-1], max(int(d[-1] / step), 2))
    return np.c_[np.interp(s, d, run[:, 0]), np.interp(s, d, run[:, 1])]


def figure_drops(digit):
    """Each stroke as a chain of drops on one thread, as dew gathers: a large one, then a few small ones before the
    next, a little to one side or the other; here and there two run together or one hangs heavy. (big, small), each
    (x, y, radius, thread angle). The stroke comes out about a ninth of the height."""
    rng = random.Random(100 + digit)
    runs = [_resample(r, 1.0) for r in figure_runs(digit)]
    big, small = [], []

    def clear(p, r, share):
        return all(math.hypot(p[0] - q[0], p[1] - q[1]) > share * (r + q[2]) for q in big)

    def tangent(run, i):
        t = run[min(i + 6, len(run) - 1)] - run[max(i - 6, 0)]
        return math.atan2(t[1], t[0])

    def beside(run, i, off):
        a = tangent(run, i)
        return run[i] + np.array([-math.sin(a), math.cos(a)]) * off, a

    def put(run, i, r, off=0.0):
        p, a = beside(run, i, off)
        (big if r >= 12.0 else small).append((p[0], p[1], r, a))

    # first the ends and corners of the strokes, so every figure keeps its shape
    for run in runs:
        closed = np.linalg.norm(run[0] - run[-1]) < 3
        for i in ([] if closed else [0, len(run) - 1]):
            r = rng.uniform(19.0, 23.0)
            if clear(run[i], r, 0.6):
                put(run, i, r)
    for run in runs:
        d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))]
        s, last, between = 0.0, 0.0, 0
        while s <= d[-1]:
            if between > 0:
                r = rng.uniform(11.5, 16.5)
            else:
                r = rng.choice([20.0, 22.0, 24.0, 25.0])
            at = s + (last + r) * 0.82 if last else 0.0
            if at > d[-1]:
                break
            i = min(int(np.searchsorted(d, at)), len(run) - 1)
            if not clear(run[i], r, 0.62):
                s, last = at + 2.0, 0.01
                continue
            off = rng.uniform(-0.22, 0.22) * r if r >= 12.0 else rng.uniform(-3.5, 3.5)
            put(run, i, r, off)
            s, last = at, r
            if between > 0:
                between -= 1
            else:
                between = rng.choice([1, 1, 2, 2, 3])
                what = rng.random()
                if what < 0.14:  # one about to take another in
                    k = min(i + int(r * 0.8), len(run) - 1)
                    p, a = beside(run, k, rng.choice([-1, 1]) * 4.0)
                    big.append((p[0], p[1], r * 0.62, a))
                elif what < 0.30 and abs(math.cos(tangent(run, i))) > 0.6:  # heavy, hanging under a level thread
                    big.pop()
                    big.append((run[i][0], run[i][1] + r * 0.34, r * 1.06, 1.5708))
    # the finest dew between and beside them
    for run in runs:
        for i in range(0, len(run), 5):
            a = tangent(run, i)
            off = rng.choice([-1, 1]) * rng.uniform(1.0, 13.0)
            p = run[i] + np.array([-math.sin(a), math.cos(a)]) * off
            near = min((math.hypot(p[0] - q[0], p[1] - q[1]) - q[2] for q in big + small), default=99.0)
            r = min(near + 2.0, rng.uniform(4.6, 8.0))
            if r > 4.5 and near > -1.0:
                small.append((p[0], p[1], r, a))
    return big, small


# ---- the web -------------------------------------------------------------------------------------------------------

def web(seed=7):
    """The orb web: threads as (points, width, light, group) and its small drops (x, y, r, angle, rank, blur).
    `rank` 0..1 orders the drops by how far out the spiral they are: a low battery leaves the outer ones dry."""
    rng = random.Random(seed)
    hx, hy = HUB
    threads, drops = [], []
    angles = []
    a = 0.07
    while a < 2 * math.pi - 0.12:
        angles.append(a)
        a += rng.uniform(0.17, 0.66)
    # where each radius ends: on an uneven frame
    frame = [(-90, -60), (330, -190), (900, -150), (1190, 130), (1150, 760), (1000, 990), (640, 1215), (180, 1010),
             (-120, 620)]

    def reach(angle):
        dx, dy = math.cos(angle), math.sin(angle)
        best = 2000.0
        for i in range(len(frame)):
            ax, ay = frame[i]
            bx, by = frame[(i + 1) % len(frame)]
            ex, ey = bx - ax, by - ay
            den = dx * ey - dy * ex
            if abs(den) < 1e-6:
                continue
            t = ((ax - hx) * ey - (ay - hy) * ex) / den
            u = ((ax - hx) * dy - (ay - hy) * dx) / den
            if t > 0 and -0.001 <= u <= 1.001:
                best = min(best, t)
        return best

    ends = [reach(a) for a in angles]

    def radial(i, rad):
        a = angles[i % len(angles)]
        bend = math.sin(rad / max(ends[i % len(angles)], 1) * math.pi) * (10.0 * math.cos(a))
        return (hx + math.cos(a) * rad, hy + math.sin(a) * rad + max(bend, -bend) * 0.8)

    def chain(a, b, sag, n):
        out = []
        for k in range(n + 1):
            t = k / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t + sag * 4 * t * (1 - t)))
        return out

    def bead(points, spacing, size, rank, chance=1.0, blur=0.0):
        run = np.array(points, float)
        d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(run, axis=0), axis=1))]
        s = rng.uniform(0, spacing * 2)
        while s < d[-1]:
            x, y = np.interp(s, d, run[:, 0]), np.interp(s, d, run[:, 1])
            i = min(int(np.searchsorted(d, s)), len(run) - 1)
            t = run[i] - run[max(i - 1, 0)]
            r = size * rng.choice([0.5, 0.7, 0.9, 1.1, 1.35, 1.7])
            if rng.random() < 0.045:
                r = size * rng.uniform(2.1, 3.0)
            if rng.random() < chance * 0.62 and -10 < x < 1090 and -10 < y < 1220:
                drops.append((x, y, r, math.atan2(t[1], t[0]), rank, blur))
            s += spacing * rng.choice([0.6, 0.9, 1.3, 2.0, 3.2])
            if rng.random() < 0.5:
                mid = s - spacing * 0.5
                if mid < d[-1] and rng.random() < chance * 0.3 and blur == 0:
                    mx, my = np.interp(mid, d, run[:, 0]), np.interp(mid, d, run[:, 1])
                    if -10 < mx < 1090 and -10 < my < 1220:
                        drops.append((mx, my, size * 0.42, 0.0, rank, 0.0))

    for i in range(len(angles)):
        pts = [radial(i, ends[i] * k / 22) for k in range(23)]
        threads.append((pts, rng.uniform(1.0, 1.4), rng.uniform(0.55, 1.0), i % 16))
        if rng.random() < 0.3:
            bead(pts[2:], rng.uniform(44, 70), 2.2, rng.random())
    for i in range(len(frame)):
        a, b = frame[i], frame[(i + 1) % len(frame)]
        pts = chain(a, b, 16, 14)
        threads.append((pts, 1.5, 0.7, 16))
        bead(pts, 38, 2.6, 0.9)
    # the tight hub rings, then the spiral outwards
    rad = 30.0
    for ring in range(3):
        for i in range(len(angles)):
            p = chain(radial(i, rad + rng.uniform(-3, 3)), radial(i + 1, rad + rng.uniform(-3, 3)), 1.0, 2)
            threads.append((p, 0.9, 0.55, 16))
            if rng.random() < 0.4:
                bead(p, 16, 1.4, 0.0)
        rad += 13
    torn = [(2, 4, 190, 330), (11, 13, 300, 470), (7, 8, 120, 230)]
    rad, turn = 96.0, 0
    n = len(angles)
    here = [rad + rng.uniform(-6, 6) for _ in range(n + 1)]
    while rad < 1000:
        step = (44.0 + rad * 0.040) * rng.uniform(0.75, 1.3)
        after = [h + step + rng.uniform(-13, 13) for h in here]
        after[n] = after[0] + step / 1.0
        rank = min(rad / 900.0, 1.0)
        for i in range(n):
            r0, r1 = here[i], here[i] + (after[i] - here[i]) / n * 0.0
            r1 = here[(i + 1) % n] + step * (1.0 / n)
            if r0 > ends[i] - 8 or r1 > ends[(i + 1) % n] - 8:
                continue
            if any(lo <= i <= hi and a0 < r0 < a1 for lo, hi, a0, a1 in torn):
                if rng.random() < 0.3:
                    # a torn end hanging from its radius
                    p0 = radial(i, r0)
                    pts = [(p0[0] + 26 * (k / 6) ** 2, p0[1] + 44 * (k / 6)) for k in range(7)]
                    threads.append((pts, 0.9, 0.6, 16))
                    bead(pts, 15, 1.8, rank)
                continue
            p0, p1 = radial(i, r0), radial(i + 1, r1)
            span = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            level = abs(p1[0] - p0[0]) / max(span, 1)
            sag = min(span * span * 0.00075, 22.0) * (0.25 + 0.75 * level) * rng.uniform(0.5, 1.5)
            if rng.random() < 0.035:
                sag = sag * 3.0 + 16.0  # a slack one
            pts = chain(p0, p1, sag, 6)
            threads.append((pts, 0.9, rng.uniform(0.35, 1.0), 16))
            bead(pts, rng.uniform(21, 40), rng.uniform(1.7, 2.8), rank, 0.88)
        here = [h + step + rng.uniform(-12, 12) for h in here]
        rad += step
        turn += 1
    # dew far behind, out of focus: a few loose clumps
    for _ in range(11):
        x0, y0 = rng.uniform(0, 1080), rng.uniform(-20, 900)
        for _ in range(rng.randrange(2, 9)):
            drops.append((x0 + rng.gauss(0, 60), y0 + rng.gauss(0, 34), rng.uniform(2.0, 4.2), 0.0, rng.random(),
                          rng.uniform(5.0, 13.0)))
    return threads, drops
