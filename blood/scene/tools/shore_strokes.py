"""The Shore's figures: our own finger-drawn strokes on the sand, and where they lie. No font.

A figure is a set of polylines in a box u -1..1 (left to right) by v 0..1 (far to near). The ground is metres: x right,
y away from the camera. The camera stands `EYE` over the sand, level, with `FOCAL` px and the horizon on `HORIZON`."""
import math

import numpy as np

W, H = 1080, 1560          # the art the camera sees, design px (the screen is 1080 x 2340)
FOCAL, HORIZON, EYE = 1500.0, 380.0, 1.5
FAR, NEAR = 4.34, 2.87     # the ground rows of a figure's top and foot strokes
HALF = 0.170               # half the width between a figure's outer strokes
PLACES = (-0.80, -0.31, 0.31, 0.80)
DOTS = (3.30, 3.92)        # the colon's two, at x 0
RX, RY = 0.041, 0.092      # half the channel across and along the view: equal on the screen
LIP = 0.030                # the rim outside the channel, in x metres
LOW = 0.004                # the water lies this far under the sand
SPRITE = (270, 350)        # one figure's picture, design px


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
    cx = PLACES[place]

    def hand(s, k):
        """Drawn by a finger: finely stepped, and never quite steady."""
        p = np.array(s, np.float64)
        run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        t = np.linspace(0, run[-1], max(int(run[-1] / 0.06), len(p)) + 1)
        t = np.union1d(t, run)
        u, v = np.interp(t, run, p[:, 0]), np.interp(t, run, p[:, 1])
        u += 0.040 * np.sin(t * 5.3 + d * 1.7 + place + k * 2.0) + 0.016 * np.sin(t * 13.1 + d)
        v += 0.014 * np.sin(t * 6.7 + d * 0.9 + place * 2.3 + k) + 0.006 * np.sin(t * 15.0)
        return [(cx + a * HALF, FAR - b * (FAR - NEAR)) for a, b in zip(u, v)]

    return [hand(s, k) for k, s in enumerate(digit(d))]


def dots():
    return [[(0.0, y), (0.0005, y)] for y in DOTS]


def distance(lines, x, y, dot=False):
    """To the strokes, in x metres (y shrunk by RX/RY so that the brush is an ellipse)."""
    k = RX / RY
    best = np.full(x.shape, 9.0, np.float32)
    ys = y * k
    for s in lines:
        for (ax, ay), (bx, by) in zip(s[:-1], s[1:]):
            ay, by = ay * k, by * k
            ex, ey = bx - ax, by - ay
            t = np.clip(((x - ax) * ex + (ys - ay) * ey) / max(ex * ex + ey * ey, 1e-12), 0, 1)
            np.minimum(best, np.hypot(x - ax - t * ex, ys - ay - t * ey), out=best)
    return best - (0.012 if dot else 0.0)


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
    z += 0.0035 * (value_noise(x, y, 0.035, 3) - 0.5) + 0.0028 * (value_noise(x, y, 0.011, 4) - 0.5)
    z += 0.0022 * (value_noise(x, y, 0.0045, 5) - 0.5)
    return z.astype(np.float32)


def carved(base, x, y, d):
    """The sand with a channel pressed in it: flat damp floor, a sloping wall, a low soft rim pushed up beside it."""
    crumb = value_noise(x, y, 0.016, 7) - 0.5
    edge = d - RX + 0.0035 * crumb + 0.002 * (value_noise(x, y, 0.006, 8) - 0.5)
    wall = smooth(-0.014, 0.010, edge)
    floor = -0.013 + 0.0015 * (value_noise(x, y, 0.01, 9) - 0.5)
    lip = np.exp(-((edge - 0.016) / (LIP * 0.45)) ** 2) * (0.0100 + 0.006 * crumb)
    return (floor * (1 - wall) + (base * smooth(0.0, 0.05, edge) + lip) * wall).astype(np.float32)


def screen(x, y, z):
    return W / 2 + FOCAL * x / y, HORIZON - FOCAL * (z - EYE) / y


def box(place):
    """The sprite's top left on the art, for a figure's place or 4, the colon."""
    cx = 0.0 if place == 4 else PLACES[place]
    mid = (FAR + NEAR) / 2
    sx, sy = screen(cx, mid, 0)
    return int(round(sx - SPRITE[0] / 2)), int(round(sy - SPRITE[1] / 2 + 24))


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
    for z in np.linspace(0.016, -0.002, 10):
        yy = (EYE - z) / slope
        xx = across * yy
        d = distance(lines, xx, yy, dot)
        hit &= carved(sand(xx, yy), xx, yy, d) < z
    return hit.reshape(h, over, w, over).mean(axis=(1, 3)).astype(np.float32)


assert math.isclose(PLACES[0], -PLACES[3])
