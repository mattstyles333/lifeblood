"""The Shore's figures: our own finger-drawn strokes on the sand, and where they lie. No font.

A figure is a set of polylines in a box u -1..1 (left to right) by v 0..1 (top to foot), laid out on the screen so that
it reads upright and even from the camera, then carried down onto the sand. The ground is metres: x right,
y away from the camera. The camera stands `EYE` over the sand, level, with `FOCAL` px and the horizon on `HORIZON`."""
import numpy as np

W, H = 1080, 1560          # the art the camera sees, design px (the screen is 1080 x 2340)
FOCAL, HORIZON, EYE = 1500.0, 380.0, 1.5
TOP, FOOT = 900.0, 1168.0  # the art rows of a figure's top and foot strokes
HALF = 72.0                # half the width between a figure's outer strokes, px
CENTRE = 0.0               # the clock's middle from the screen's
PLACES = (-376.0, -158.0, 158.0, 376.0)   # px from the clock's middle
DOTS = (986.0, 1094.0)     # the colon's two
STROKE = 27.0              # half the pressed channel, px
FAR, NEAR = FOCAL * EYE / (TOP - STROKE - HORIZON), FOCAL * EYE / (FOOT + STROKE - HORIZON)
RX = 0.041                 # the channel's edge, in the metres `distance` answers
LIP = 0.030                # the rim outside the channel, in x metres
LOW = 0.017                # the water lies this far under the sand
SPRITE = (264, 380)        # one figure's picture, design px
FOAM_REST = 5.35           # metres: where the wash's edge rests (shore_0.frag's REST), the foam's front in its bake
FOAM_ROWS = (600, 850)     # the art rows the foam's bake covers


def arc(cu, cv, ru, rv, a, b, n=28):
    """From angle a to b in degrees; 0 is right, 90 is towards the viewer."""
    t = np.radians(np.linspace(a, b, n))
    return list(zip(cu + ru * np.cos(t), cv + rv * np.sin(t)))


def digit(d):
    if d == 0:
        return [arc(0, .5, 1, .5, 0, 360, 56)]
    if d == 1:
        return [[(-.62, .22), (.18, 0), (.18, 1)]]
    if d == 2:
        return [arc(0, .27, .94, .27, 180, 385) + [(-.96, 1), (1, 1)]]
    if d == 3:
        return [arc(-.04, .245, .9, .245, 195, 450), arc(-.02, .745, .98, .255, 270, 525)]
    if d == 4:
        return [[(.45, 1), (.45, 0), (-1, .70), (1, .70)]]
    if d == 5:
        return [[(.85, 0), (-.74, 0), (-.86, .47)] + arc(-.04, .68, 1, .32, 216, 510)]
    if d == 6:
        return [[(.66, .02), (.12, .07), (-.45, .22), (-.82, .42), (-.97, .66)], arc(0, .69, .98, .31, 0, 360, 44)]
    if d == 7:
        return [[(-.96, 0), (.96, 0), (-.22, 1)]]
    if d == 8:
        return [arc(0, .23, .84, .23, 0, 360, 40), arc(0, .73, 1, .27, 0, 360, 44)]
    if d == 9:
        return [[(1 - x - 1, 1 - y) for x, y in s] for s in digit(6)]
    raise ValueError(d)


def strokes(place, d):
    """In screen px. Corners are rounded as a finger leaves them, and the line is never quite ruled."""
    cx, out = W / 2 + CENTRE + PLACES[place], []
    for k, s in enumerate(digit(d)):
        p = np.array(s, np.float64) * (HALF, FOOT - TOP) + (cx, TOP)
        run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        t = np.linspace(0, run[-1], int(run[-1] / 3.0) + 2)
        q = np.stack([np.interp(t, run, p[:, i]) for i in (0, 1)], 1)
        closed = np.hypot(*(p[0] - p[-1])) < 1.0
        g = np.exp(-0.5 * (np.arange(-12, 13) / 5.0) ** 2)
        g /= g.sum()
        if closed:
            q = np.concatenate([q[-13:-1], q, q[1:13]])
        else:
            q = np.concatenate([2 * q[0] - q[12:0:-1], q, 2 * q[-1] - q[-2:-14:-1]])
        q = np.stack([np.convolve(q[:, i], g, 'valid') for i in (0, 1)], 1)
        q[:, 0] += 1.6 * np.sin(t * 0.031 + d * 1.7 + place + k * 2.0) + 0.7 * np.sin(t * 0.085 + d)
        q[:, 1] += 1.3 * np.sin(t * 0.043 + d * 0.9 + place * 2.3 + k)
        if closed:
            q[-1] = q[0]
        out.append([(float(x), float(y)) for x, y in q])
    return out


def dots():
    return [[(W / 2 + CENTRE, y), (W / 2 + CENTRE + 0.3, y)] for y in DOTS]


def distance(lines, x, y, dot=False):
    """From ground points to the strokes as the camera sees them: RX on the channel's edge, growing with the px past it
    at the rate of a metre across at that depth."""
    sx = (W / 2 + FOCAL * x / y).astype(np.float32)
    sy = (HORIZON + FOCAL * EYE / y).astype(np.float32)
    pad = 90.0
    xs, ys = [p[0] for s in lines for p in s], [p[1] for s in lines for p in s]
    near = (sx > min(xs) - pad) & (sx < max(xs) + pad) & (sy > min(ys) - pad) & (sy < max(ys) + pad)
    px, py = sx[near], sy[near]
    best = np.full(px.shape, pad, np.float32)
    for s in lines:
        for (ax, ay), (bx, by) in zip(s[:-1], s[1:]):
            ex, ey = bx - ax, by - ay
            t = np.clip(((px - ax) * ex + (py - ay) * ey) / max(ex * ex + ey * ey, 1e-12), 0, 1)
            np.minimum(best, np.hypot(px - ax - t * ex, py - ay - t * ey), out=best)
    out = np.full(x.shape, 9.0, np.float32)
    out[near] = (best - (STROKE + (3.0 if dot else 0.0))) * y[near] / FOCAL + RX
    return out


def value_noise(x, y, cell, seed=0):
    ix, iy = np.floor(x / cell).astype(np.int64), np.floor(y / cell).astype(np.int64)
    fx, fy = x / cell - ix, y / cell - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def h(i, j):
        v = (i * 374761393 + j * 668265263 + seed * 2147483647) & 0xffffffff
        v = ((v ^ (v >> 13)) * 1274126177) & 0xffffffff
        return ((v ^ (v >> 16)) & 0xffff).astype(np.float32) / 65535.0

    top = h(ix, iy) * (1 - fx) + h(ix + 1, iy) * fx
    low = h(ix, iy + 1) * (1 - fx) + h(ix + 1, iy + 1) * fx
    return top * (1 - fy) + low * fy


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sand(x, y):
    """The bare beach's height: long low swells, the last wash's soft ridges, and grain."""
    z = 0.016 * (value_noise(x, y, 0.55, 1) - 0.5) + 0.006 * (value_noise(x, y * 1.6, 0.13, 2) - 0.5)
    z += 0.0030 * (value_noise(x, y, 0.035, 3) - 0.5) + 0.0014 * (value_noise(x, y, 0.011, 4) - 0.5)
    z += 0.0009 * (value_noise(x, y, 0.0045, 5) - 0.5)
    # ripple marks left by the last water: crosswise ridges that wander, fork and die out in patches
    bend = y + 0.22 * value_noise(x, y, 0.21, 21) + 0.09 * value_noise(x, y, 0.07, 22)
    patch = smooth(0.35, 0.8, value_noise(x, y * 1.4, 0.45, 23))
    z += 0.0052 * patch * (1 - np.abs(np.sin(bend * np.pi / 0.105))) ** 1.5
    return z.astype(np.float32)


def heaped(x, y):
    """How much sand the finger pushed up here, 0..1: heaps, bare stretches and slumps."""
    return smooth(0.25, 0.75, 0.65 * value_noise(x, y, 0.075, 31) + 0.35 * value_noise(x, y, 0.028, 32))


def carved(base, x, y, d):
    """The sand with a channel pressed in it: flat damp floor, a sloping wall, a low soft rim pushed up beside it."""
    crumb = value_noise(x, y, 0.016, 7) - 0.5
    edge = d - RX + 0.0035 * crumb + 0.002 * (value_noise(x, y, 0.006, 8) - 0.5)
    wall = smooth(-0.011, 0.008, edge)
    floor = -0.031 + 0.0015 * (value_noise(x, y, 0.01, 9) - 0.5)
    heap = heaped(x, y)
    lip = np.exp(-((edge - 0.022) / (LIP * 0.72)) ** 2) * (0.010 + 0.030 * heap + 0.010 * crumb)
    clod = np.maximum(value_noise(x, y, 0.019, 13) - 0.55, 0)
    lip += np.exp(-((edge - 0.022) / 0.018) ** 2) * clod * 0.040 * heap
    return (floor * (1 - wall) + (base * smooth(0.0, 0.05, edge) + lip) * wall).astype(np.float32)


def screen(x, y, z):
    return W / 2 + FOCAL * x / y, HORIZON - FOCAL * (z - EYE) / y


def box(place):
    """The sprite's top left on the art, for a figure's place or 4, the colon."""
    sx = W / 2 + CENTRE + (0.0 if place == 4 else PLACES[place])
    sy = (TOP + FOOT) / 2
    return int(round(sx - SPRITE[0] / 2)), int(round(sy - SPRITE[1] / 2))


def rows_to_y(row):
    return FOCAL * EYE / (row - HORIZON)


def water(lines, place, dot=False, over=3):
    """The coverage of standing water in the sprite: a ray per sample, stopped by the near rim or landing on the
    water inside the channel."""
    x0, y0 = box(place)
    w, h = SPRITE
    sx = x0 + (np.arange(w * over) + 0.5) / over
    sy = y0 + (np.arange(h * over) + 0.5) / over
    sx, sy = np.meshgrid(sx.astype(np.float32), sy.astype(np.float32))
    slope = (sy - HORIZON) / FOCAL  # drop per metre away
    across = (sx - W / 2) / FOCAL
    yw = (EYE + LOW) / slope
    hit = distance(lines, across * yw, yw, dot) < RX - 0.001
    for z in np.linspace(0.018, -LOW + 0.002, 14):
        yy = (EYE - z) / slope
        xx = across * yy
        d = distance(lines, xx, yy, dot)
        hit &= carved(sand(xx, yy), xx, yy, d) < z
    return hit.reshape(h, over, w, over).mean(axis=(1, 3)).astype(np.float32)

