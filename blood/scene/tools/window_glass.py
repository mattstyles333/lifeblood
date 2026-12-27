"""The water on Window's pane, all of it our own: the field of condensation droplets, the ten figures a finger wipes into
it, and the beads of water pushed to their edges. Used by tools/window_pack.py; needs NumPy only. Lengths are pixels of a
1080 x 2340 window."""
import numpy as np

CELL_W, CELL_H = 280, 460          # one figure's cell
BODY_W, BODY_H = 148.0, 350.0      # the finger's path inside it
FINGER = 27.0                      # half the width of a wiped stroke
BEAD_PAD = 34


def value_noise(rng, w, h, sx, sy):
    """Smooth noise 0..1, features about sx by sy."""
    gw, gh = int(w / sx) + 3, int(h / sy) + 3
    g = rng.random((gh, gw)).astype(np.float32)
    x, y = np.arange(w) / sx, np.arange(h) / sy
    ix, iy = x.astype(int), y.astype(int)
    fx, fy = (x - ix).astype(np.float32), (y - iy).astype(np.float32)
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = g[iy][:, ix] * (1 - fx) + g[iy][:, ix + 1] * fx
    b = g[iy + 1][:, ix] * (1 - fx) + g[iy + 1][:, ix + 1] * fx
    return a * (1 - fy[:, None]) + b * fy[:, None]


class Water:
    """Drops laid on a w x h field: each pixel knows where it is on its drop, (nx, ny) in -1..1, and how much of it the
    drop covers. A later drop lies over an earlier one and may dry a ring round itself, as coalescence does."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.n = np.zeros((h, w, 2), np.float32)
        self.cover = np.zeros((h, w), np.float32)

    def drop(self, rng, x, y, r, tall=1.0, dry=0.0, strength=1.0):
        reach = int(r * max(tall, 1.0) * max(dry, 1.3)) + 3
        x0, x1 = max(int(x) - reach, 0), min(int(x) + reach + 1, self.w)
        y0, y1 = max(int(y) - reach, 0), min(int(y) + reach + 1, self.h)
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        u, v = (xx - x) / r, (yy - y) / (r * tall)
        # no two are round alike: the outline wobbles, and a heavy drop sags
        ang = np.arctan2(v, u)
        a, b, c = rng.uniform(0, 6.28, 3)
        rough = 0.16 if r > 3 else 0.09
        edge = 1.0 + rough * (np.sin(2 * ang + a) * 0.5 + np.sin(3 * ang + b) * 0.35 + np.sin(5 * ang + c) * 0.15)
        v2 = v - 0.12 * (tall - 1.0) * (1 - u * u).clip(0)
        d = np.hypot(u, v2) / edge
        cov = np.clip((1.0 - d) * r + 0.5, 0, 1) * strength
        if dry > 0:
            gone = np.clip((dry - d) * r + 0.5, 0, 1)
            self.cover[y0:y1, x0:x1] *= 1 - gone * (1 - cov)
        m = cov > 0.02
        sub = self.n[y0:y1, x0:x1]
        sub[..., 0][m] = np.clip(u / edge, -1, 1)[m]
        sub[..., 1][m] = np.clip(v2 / edge, -1, 1)[m]
        self.cover[y0:y1, x0:x1] = np.maximum(self.cover[y0:y1, x0:x1], cov)


def condensation(w, h, seed=3):
    """The fogged pane: (water, fog) where fog is 1 for a misted pane and less where water has run and cleared it."""
    rng = np.random.default_rng(seed)
    water = Water(w, h)
    patch = value_noise(rng, w, h, 130, 170)

    def scatter(count, lo, hi, power, dry=0.0, strength=1.0, tall=1.0):
        xs, ys = rng.uniform(0, w, count), rng.uniform(0, h, count)
        rs = lo + (hi - lo) * rng.random(count) ** power
        keep = rng.random(count)
        for x, y, r, k in zip(xs, ys, rs, keep):
            p = patch[min(int(y), h - 1), min(int(x), w - 1)]
            if k > 0.35 + p * 1.1:
                continue
            water.drop(rng, x, y, r, tall=1.0 + (tall - 1.0) * rng.random(), dry=dry, strength=strength)

    area = w * h / (1080 * 1200)
    scatter(int(70000 * area), 0.7, 1.7, 1.5, strength=0.8)
    scatter(int(9000 * area), 1.4, 3.2, 2.0, dry=1.35)
    scatter(int(1300 * area), 2.6, 6.0, 2.4, dry=1.55, tall=1.25)
    scatter(int(90 * area), 5.0, 10.5, 2.0, dry=1.8, tall=1.45)

    # where water has already run: narrow wandering tracks, clear, with beads left along them
    fog = np.ones((h, w), np.float32)
    for _ in range(int(15 * area)):
        x = rng.uniform(0, w)
        y = rng.uniform(-100, h * 0.8)
        length = rng.uniform(90, 620)
        half = rng.uniform(2.2, 6.0)
        age = rng.uniform(0.25, 0.85)
        drift = 0.0
        steps = int(length / 3)
        for i in range(steps):
            drift = drift * 0.9 + rng.normal(0, 0.42)
            x += drift * 0.8
            y += 3.0
            if not (0 <= y < h):
                continue
            r = half * (0.75 + 0.25 * np.sin(i * 0.21) + 0.2 * rng.random())
            x0, x1 = max(int(x - r - 2), 0), min(int(x + r + 3), w)
            y0, y1 = max(int(y - 3), 0), min(int(y + 4), h)
            if x0 >= x1:
                continue
            xx = np.arange(x0, x1, dtype=np.float32)
            gone = np.clip(r - np.abs(xx - x) + 0.5, 0, 1) * age * min(1.0, i / 12.0)
            fog[y0:y1, x0:x1] = np.minimum(fog[y0:y1, x0:x1], 1 - gone)
            water.cover[y0:y1, x0:x1] *= 1 - gone
            if rng.random() < 0.09:
                water.drop(rng, x + rng.uniform(-r, r), y, rng.uniform(1.2, 3.4), tall=1.3)
        if 0 <= y < h:
            water.drop(rng, x, y, half * 1.25, tall=1.35, dry=1.3)
    return water, fog


# ---- the figures, as a finger writes them: our own paths, x 0..1 across and y 0..1 down, in handwriting order. A None
# inside a stroke marks a corner; strokes are separate touches.

GLYPHS = {
    0: [[(.57, .00), (.24, .06), (.05, .30), (.01, .58), (.12, .86), (.42, 1.0), (.76, .94), (.95, .70), (.99, .40),
         (.88, .12), (.63, .00), (.52, .00)]],
    1: [[(.20, .22), (.42, .12), (.62, .00), None, (.61, .30), (.58, .66), (.57, 1.0)]],
    2: [[(.06, .21), (.24, .03), (.56, -.01), (.86, .08), (.95, .29), (.82, .49), (.52, .70), (.22, .87), (.04, 1.0), None,
         (.36, .97), (.68, .99), (1.0, .97)]],
    3: [[(.07, .09), (.34, .00), (.70, .01), (.90, .16), (.83, .36), (.62, .46), (.38, .49), None, (.66, .50), (.90, .61),
         (.97, .80), (.80, .96), (.48, 1.0), (.20, .97), (.02, .87)]],
    4: [[(.72, .02), (.50, .24), (.24, .50), (-.04, .73), None, (.34, .72), (.70, .73), (1.06, .71)],
        [(.76, .00), (.76, .36), (.75, .68), (.73, 1.0)]],
    5: [[(.18, .03), (.14, .24), (.10, .47), None, (.32, .39), (.62, .39), (.88, .51), (.97, .71), (.86, .91), (.56, 1.0),
         (.26, .98), (.03, .88)],
        [(.18, .03), (.50, .02), (.90, .00)]],
    6: [[(.80, .00), (.50, .12), (.25, .32), (.08, .56), (.05, .78), (.20, .96), (.50, 1.0), (.82, .92), (.96, .72),
         (.85, .54), (.60, .46), (.32, .51), (.11, .67)]],
    7: [[(.02, .03), (.34, .01), (.66, .02), (.98, .00), None, (.78, .28), (.60, .52), (.47, .76), (.39, 1.0)]],
    8: [[(.55, .47), (.22, .38), (.11, .21), (.25, .04), (.54, -.01), (.80, .06), (.89, .23), (.76, .39), (.45, .49),
         (.14, .60), (.04, .79), (.18, .96), (.50, 1.01), (.83, .95), (.97, .77), (.86, .60), (.55, .47), (.44, .44)]],
    9: [[(.93, .25), (.76, .46), (.46, .54), (.18, .48), (.05, .29), (.16, .08), (.45, -.01), (.76, .04), (.93, .22),
         (.95, .44), (.86, .69), (.64, .91), (.28, 1.0)]],
}


def spline(points, step=1.6):
    """A Catmull-Rom curve through the points, sampled evenly."""
    p = np.array(points, float)
    if len(p) == 2:
        p = np.array([p[0], (p[0] + p[1]) / 2, p[1]])
    ext = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(ext) - 2):
        a, b, c, d = ext[i - 1:i + 3]
        for t in np.linspace(0, 1, 60, endpoint=False):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(p[-1])
    out = np.array(out)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))])
    at = np.linspace(0, s[-1], max(int(s[-1] / step), 2))
    return np.stack([np.interp(at, s, out[:, 0]), np.interp(at, s, out[:, 1])], 1)


def path_of(n, rng):
    """The finger's way for figure n in cell pixels: points, each one's place in the writing 0..1, its half width."""
    pts, order, half = [], [], []
    ox, oy = (CELL_W - BODY_W) / 2, (CELL_H - BODY_H) / 2 - 14
    lengths, strokes = [], []
    for stroke in GLYPHS[n]:
        pieces, piece = [], []
        for q in stroke:
            if q is None:
                pieces.append(piece)
                piece = [piece[-1]]
            else:
                piece.append((ox + q[0] * BODY_W + rng.uniform(-2.5, 2.5), oy + q[1] * BODY_H + rng.uniform(-2.5, 2.5)))
        pieces.append(piece)
        line = np.vstack([spline(x) for x in pieces])
        strokes.append(line)
        lengths.append(len(line))
    total, done = sum(lengths), 0
    for line in strokes:
        m = len(line)
        s = np.arange(m) * 1.6
        # the finger lands flat, eases off a little on the way and lifts at the end
        r = FINGER * (1.0 + 0.10 * np.exp(-s / 22.0) - 0.10 * np.clip((s - s[-1] + 50) / 50, 0, 1)
                      + 0.055 * np.sin(s / 71.0 + rng.uniform(0, 6)) + 0.035 * np.sin(s / 23.0 + rng.uniform(0, 6)))
        pts.append(line)
        order.append((done + np.arange(m)) / total)
        half.append(r)
        done += m
    return np.vstack(pts), np.concatenate(order), np.concatenate(half)


def figure(n, variant=0):
    """(sd, order, streak, water): sd is positive inside the wiped stroke, in pixels; order is when the finger passed;
    streak is what it left in its track, 0..1; water holds the beads."""
    rng = np.random.default_rng(1000 + n * 7 + variant)
    pts, order, half = path_of(n, rng)
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W].astype(np.float32)
    flat = np.stack([xx.ravel(), yy.ravel()], 1)
    best = np.full(len(flat), 1e9, np.float32)
    which = np.zeros(len(flat), np.int32)
    p32, r32 = pts.astype(np.float32), half.astype(np.float32)
    for a in range(0, len(pts), 64):
        d = np.hypot(flat[:, 0, None] - p32[None, a:a + 64, 0], flat[:, 1, None] - p32[None, a:a + 64, 1]) - r32[None, a:a + 64]
        k = d.argmin(1)
        v = d[np.arange(len(flat)), k]
        m = v < best
        best[m] = v[m]
        which[m] = k[m] + a
    sd = -best.reshape(CELL_H, CELL_W)
    # the edge is not a drawn line: the water gives way unevenly
    sd += (value_noise(rng, CELL_W, CELL_H, 7, 7) - 0.5) * 4.2 + (value_noise(rng, CELL_W, CELL_H, 2.6, 2.6) - 0.5) * 2.0
    which = which.reshape(CELL_H, CELL_W)
    t = order[which].astype(np.float32)
    # streaks run along the stroke: noise in (distance along, offset across)
    tangent = np.gradient(pts, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-6)
    rel = np.stack([xx - pts[which, 0], yy - pts[which, 1]], -1)
    across = tangent[which, 0] * rel[..., 1] - tangent[which, 1] * rel[..., 0]
    along = (which * 1.6 + rel[..., 0] * tangent[which, 0] + rel[..., 1] * tangent[which, 1])
    table = value_noise(rng, 1024, 96, 60, 2.2)
    fine = value_noise(rng, 1024, 96, 23, 1.1)
    # a fingertip is soft: its tracks wander a little as it goes
    across = across + (value_noise(rng, CELL_W, CELL_H, 34, 34) - 0.5) * 9.0
    ai = np.clip((across + 48).astype(int), 0, 95)
    li = np.clip(along.astype(int), 0, 1023)
    streak = np.clip(0.5 + (table[ai, li] - 0.5) * 1.5 + (fine[ai, li] - 0.5) * 0.55, 0, 1)

    # beads: water the finger pushed aside stands along the edge, broken, heavier where the edge faces down
    water = Water(CELL_W, CELL_H)
    gx = np.gradient(sd, axis=1)
    gy = np.gradient(sd, axis=0)
    ring = np.argwhere(np.abs(sd) < 0.9)
    rng.shuffle(ring)
    broken = value_noise(rng, CELL_W, CELL_H, 30, 30)
    heavy = value_noise(rng, CELL_W, CELL_H, 22, 22)
    taken = []
    for y, x in ring:
        g = np.hypot(gx[y, x], gy[y, x]) + 1e-6
        out = np.array([-gx[y, x], -gy[y, x]]) / g   # pointing out of the stroke
        low = max(out[1], 0.0)
        if broken[y, x] < 0.52 - 0.34 * low:
            continue
        # beads gather: fat in one place, a mere wet line in the next
        swell = 0.35 + 1.7 * np.clip((heavy[y, x] - 0.3) * 2.0, 0, 1)
        r = (1.0 + 3.4 * rng.random() ** 2.2 + low * 4.2 * rng.random() ** 1.4) * swell
        if rng.random() > 0.7 + 0.3 * low:
            continue
        stray = rng.uniform(0.3, 1.0)
        cx, cy = x + out[0] * r * stray, y + out[1] * r * stray
        if any((cx - a) ** 2 + (cy - b) ** 2 < (0.9 * (r + c)) ** 2 for a, b, c in taken):
            continue
        taken.append((cx, cy, r))
        water.drop(rng, cx, cy, r, tall=1.0 + 0.3 * low * rng.random(), dry=1.25)
    # where the finger stopped, what it pushed stands thickest
    ends = np.cumsum([0] + [1 for _ in pts[1:]])[-1]
    stops = [i for i in range(len(pts) - 1) if np.hypot(*(pts[i + 1] - pts[i])) > 6.0] + [int(ends)]
    for i in stops:
        way = pts[i] - pts[max(i - 8, 0)]
        way = way / (np.linalg.norm(way) + 1e-6)
        for turn in (-0.8, 0.05, 0.85):
            a = np.arctan2(way[1], way[0]) + turn + rng.uniform(-0.2, 0.2)
            r = rng.uniform(3.6, 6.8) * (1.2 if np.sin(a) > 0.3 else 0.8)
            cx, cy = pts[i] + np.array([np.cos(a), np.sin(a)]) * (half[i] + r * 0.35)
            if 0 <= int(cy) < CELL_H and 0 <= int(cx) < CELL_W and sd[int(cy), int(cx)] < 3:
                taken.append((cx, cy, r))
                water.drop(rng, cx, cy, r, tall=1.0 + 0.3 * rng.random(), dry=1.2)
    # the heaviest hang from the lowest beads, and three or four have started to run
    lows = sorted((b for b in taken if b[2] > 3.0), key=lambda b: -b[1])
    hung = []
    for x, y, r in lows:
        if len(hung) == 5 or any(abs(x - a) < 34 for a in hung):
            continue
        hung.append(x)
        big = rng.uniform(6.5, 9.0) if len(hung) < 5 else 5.5
        run = rng.uniform(28, 92) if len(hung) < 5 else 0
        x2 = x
        if run:
            drift = 0.0
            for i in range(int(run / 2)):
                drift = drift * 0.85 + rng.normal(0, 0.28)
                x2 += drift * 0.6
                yi, w2 = int(y + 3 + i * 2), 2.4 + rng.random()
                if 2 <= yi < CELL_H - 2:
                    a0, a1 = int(x2 - w2), int(x2 + w2) + 1
                    sd[yi:yi + 2, a0:a1] = np.maximum(sd[yi:yi + 2, a0:a1], w2 - np.abs(np.arange(a0, a1) - x2))
                    streak[yi:yi + 2, a0:a1] = 0.35
                    t[yi:yi + 2, a0:a1] = t[min(int(y), CELL_H - 1), min(int(x), CELL_W - 1)]
                    if rng.random() < 0.1:
                        water.drop(rng, x2 + rng.uniform(-3, 3), yi, rng.uniform(1.0, 2.4), tall=1.3)
        water.drop(rng, x2, min(y + run + big * 0.7, CELL_H - big - 2), big, tall=1.4, dry=1.25)
    # a few specks the finger missed
    for _ in range(46):
        x, y = rng.integers(0, CELL_W), rng.integers(0, CELL_H)
        if sd[y, x] > 3:
            water.drop(rng, x, y, rng.uniform(0.8, 2.3))
    return sd, t, streak, water
