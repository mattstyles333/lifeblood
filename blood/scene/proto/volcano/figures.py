"""The figures of the melt, baked one by one: a hand-drawn smooth outline, one flow solved inside it (Laplace, from a
source to a sink), the dark wrinkled skin with its openings stretched along that flow, and the broken rock lip.

    python3 -P figures.py OUT.npz [FIGURES, such as 0,colon]

A cell is CW x CH art pixels, W of them to a figure's width; (X0, Y0) is its corner in figure widths. Per cell:
  R  inside and just outside: temperature, (K - 800) / 700.  Further out: how much the lip covers the crust.
  G  inside: the sky's sheen on the skin.  Outside: the lip rock's own tone.
  B  outside: how much of the melt's light that bit of the lip catches.
  A  signed distance to the opening, 0.5 + d / 96 (art pixels, inside positive).
and the flow's direction, a third the size.
"""
import sys

import numpy as np

W = 287.0
CW, CH = 360, 420
X0, Y0 = -0.125, -0.10
FW, FH = 120, 140
S = 2  # baked at twice the size, then averaged down

# ---- the figures: strokes of (x, y, half width) in figure widths, a smooth curve through them
RING = [(.53, .13, .115), (.70, .22, .135), (.775, .46, .145), (.775, .74, .135), (.70, 1.01, .150), (.52, 1.12, .130),
        (.34, 1.03, .150), (.26, .80, .130), (.265, .50, .120), (.34, .24, .135), (.53, .13, .115)]
SHAPES = {
    0: dict(strokes=[RING], source=[(.53, .12)], sink=[(.52, 1.13)]),
    1: dict(strokes=[[(.27, .39, .085), (.41, .27, .110), (.58, .13, .140)],
                     [(.59, .14, .135), (.565, .45, .122), (.55, .80, .135), (.555, 1.11, .150)]],
            source=[(.27, .39), (.58, .12)], sink=[(.555, 1.12)]),
    2: dict(strokes=[[(.27, .35, .125), (.35, .17, .130), (.53, .12, .125), (.70, .19, .140), (.74, .37, .140),
                      (.67, .56, .120), (.50, .76, .112), (.35, .94, .125), (.29, 1.09, .140)],
                     [(.29, 1.10, .135), (.50, 1.085, .120), (.76, 1.10, .140)]],
            source=[(.27, .36)], sink=[(.76, 1.10)]),
    3: dict(strokes=[[(.28, .22, .112), (.46, .12, .125), (.66, .17, .130), (.71, .33, .130), (.64, .50, .125),
                      (.46, .585, .100)],
                     [(.46, .585, .100), (.66, .65, .130), (.745, .84, .142), (.69, 1.04, .140), (.50, 1.12, .130),
                      (.28, 1.02, .120)]],
            source=[(.28, .22)], sink=[(.28, 1.02)]),
    4: dict(strokes=[[(.645, .12, .140), (.47, .38, .115), (.33, .62, .112), (.23, .84, .128)],
                     [(.23, .85, .122), (.46, .835, .105), (.82, .85, .120)],
                     [(.655, .12, .135), (.63, .48, .118), (.645, .80, .130), (.63, 1.12, .148)]],
            source=[(.645, .11)], sink=[(.63, 1.13), (.83, .85), (.22, .85)]),
    5: dict(strokes=[[(.72, .14, .115), (.55, .155, .112), (.355, .145, .135)],
                     [(.355, .15, .130), (.325, .37, .108), (.31, .585, .125)],
                     [(.31, .58, .125), (.49, .52, .112), (.68, .60, .135), (.745, .80, .145), (.69, 1.02, .142),
                      (.50, 1.12, .130), (.27, 1.03, .115)]],
            source=[(.72, .14)], sink=[(.27, 1.03)]),
    6: dict(strokes=[[(.69, .15, .100), (.51, .19, .118), (.36, .37, .125), (.285, .63, .128), (.285, .87, .140),
                      (.38, 1.06, .140), (.56, 1.12, .130), (.71, 1.02, .138), (.745, .85, .130), (.68, .68, .125),
                      (.52, .61, .112), (.33, .69, .105)]],
            source=[(.70, .15)], sink=[(.55, 1.13)]),
    7: dict(strokes=[[(.25, .16, .130), (.48, .135, .112), (.73, .15, .140)],
                     [(.73, .16, .135), (.60, .43, .115), (.48, .74, .120), (.42, 1.12, .148)]],
            source=[(.24, .16)], sink=[(.42, 1.13)]),
    8: dict(strokes=[[(.52, .12, .110), (.68, .19, .128), (.70, .38, .130), (.52, .555, .108), (.32, .71, .128),
                      (.265, .91, .138), (.36, 1.07, .138), (.52, 1.12, .128), (.69, 1.07, .140), (.755, .90, .132),
                      (.69, .71, .125), (.52, .555, .108), (.33, .40, .125), (.34, .21, .128), (.52, .12, .110)]],
            source=[(.52, .11)], sink=[(.52, 1.13)]),
    9: dict(strokes=[[(.70, .55, .105), (.52, .655, .112), (.34, .58, .130), (.28, .40, .135), (.35, .20, .140),
                      (.52, .12, .130), (.68, .19, .140), (.745, .39, .132), (.745, .62, .125), (.66, .89, .122),
                      (.52, 1.06, .122), (.34, 1.11, .112)]],
            source=[(.34, 1.11)], sink=[(.50, .11)]),
    10: dict(strokes=[[(.515, .395, .128), (.53, .43, .128)], [(.545, .79, .130), (.53, .825, .130)]],
             source=[(.51, .35), (.55, .755)], sink=[(.53, .49), (.52, .875)]),
}
# The colon's cell stands DOTS_AT figure widths right of the clock's colon middle less half of one.
NAMES = list(range(10)) + [10]


def hash2(i, j, seed):
    h = (i.astype(np.uint32) * np.uint32(374761393)) ^ (j.astype(np.uint32) * np.uint32(668265263))
    h = (h ^ np.uint32((seed * 2246822519) & 0xffffffff)) * np.uint32(1274126177)
    h ^= h >> np.uint32(15)
    h *= np.uint32(2654435761)
    return (h >> np.uint32(8)).astype(np.float32) / np.float32(1 << 24)


def noise(x, y, seed=0):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = (x - ix).astype(np.float32), (y - iy).astype(np.float32)
    ix, iy = ix.astype(np.int64), iy.astype(np.int64)
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = hash2(ix, iy, seed), hash2(ix + 1, iy, seed)
    c, d = hash2(ix, iy + 1, seed), hash2(ix + 1, iy + 1, seed)
    return a + (b - a) * fx + (c - a + (a - b - c + d) * fx) * fy


def fbm(x, y, seed=0, octaves=3):
    s, amp, total = 0.0, 0.5, 0.0
    for o in range(octaves):
        s = s + amp * noise(x, y, seed + o * 17)
        x, y = 1.6 * x + 1.2 * y, -1.2 * x + 1.6 * y
        total += amp
        amp *= 0.5
    return s / total


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bilinear(a, x, y):
    x = np.clip(x, 0, a.shape[1] - 1.001)
    y = np.clip(y, 0, a.shape[0] - 1.001)
    i, j = x.astype(np.int32), y.astype(np.int32)
    fx, fy = x - i, y - j
    return ((a[j, i] * (1 - fx) + a[j, i + 1] * fx) * (1 - fy)
            + (a[j + 1, i] * (1 - fx) + a[j + 1, i + 1] * fx) * fy)


def blur(a, k):
    """Three box means, near enough a Gaussian."""
    if k < 1:
        return a
    for _ in range(3):
        for axis in (0, 1):
            pad = [(k + 1, k) if i == axis else (0, 0) for i in range(2)]
            c = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis, dtype=np.float64)
            n = a.shape[axis]
            a = (np.take(c, range(2 * k + 1, 2 * k + 1 + n), axis) - np.take(c, range(n), axis)) / (2 * k + 1)
    return a.astype(np.float32)


def curve(pts, per=40):
    """Catmull-Rom through the points (closed when the ends meet)."""
    p = np.array(pts, np.float32)
    closed = np.allclose(p[0, :2], p[-1, :2])
    first = p[-2] if closed else 2 * p[0] - p[1]
    last = p[1] if closed else 2 * p[-1] - p[-2]
    p = np.vstack([first, p, last])
    out = []
    t = np.linspace(0, 1, per)[:, None]
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.vstack(out)


def outline(shape, x, y, seed):
    """Signed distance (art pixels, inside positive) of the strokes' union, their joins rounded."""
    # A hand's wander: slow and small.
    wx = x + (fbm(x * W / 90, y * W / 90, seed) - 0.5) * 0.045
    wy = y + (fbm(x * W / 90, y * W / 90, seed + 5) - 0.5) * 0.045
    each = []
    for stroke in shape['strokes']:
        best = np.full(x.shape, -9.0, np.float32)
        for cx, cy, r in curve(stroke):
            best = np.maximum(best, r - np.hypot(wx - cx, wy - cy))
        each.append(best * W)
    top = np.maximum.reduce(each)
    k = 5.0
    soft = top + k * np.log(sum(np.exp((e - top) / k) for e in each))
    # Where two strokes are one and the same, the soft union must not swell.
    return np.minimum(soft, top + 4.0).astype(np.float32)


def jut(x, y, seed):
    """How far the broken rock of the lip stands into the opening, piece by piece: what makes the outline rock's."""
    px, py = x * W, y * W
    wx = px + (fbm(px / 17, py / 17, seed + 60) - 0.5) * 16
    wy = py + (fbm(px / 17, py / 17, seed + 61) - 0.5) * 16
    a = noise(wx / 23, wy / 23, seed + 62)
    b = noise(wx / 9, wy / 9, seed + 63)
    return (smooth(0.35, 0.75, a) * 10 - 3 + (b - 0.5) * 6 + (noise(px / 3.5, py / 3.5, seed + 64) - 0.5) * 2.2
            ).astype(np.float32)


def flow(shape, d):
    """phi solves Laplace inside the opening, 0 at the sources and 1 at the sinks, nothing through the banks; the melt
    runs along its gradient. d at the flow's own size (a third)."""
    h, w = d.shape
    ys, xs = np.mgrid[0:h, 0:w] + 0.5
    fx, fy = X0 + xs * 3 / W, Y0 + ys * 3 / W
    mask = d > -5
    fixed = np.full(d.shape, np.nan)
    for value, spots in ((0.0, shape['source']), (1.0, shape['sink'])):
        for sx, sy in spots:
            fixed[mask & (np.hypot(fx - sx, fy - sy) < 0.07)] = value
    free = mask & np.isnan(fixed)
    known = np.where(np.isnan(fixed), 0.0, fixed)

    def around(a):
        p = np.pad(a, 1)
        return p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
    degree = around(mask.astype(float)) + 1e-9

    def apply(u):
        return np.where(free, degree * u - around(np.where(free, u, 0.0)), 0.0)
    rhs = np.where(free, around(np.where(mask, known, 0.0)), 0.0)
    u = np.where(free, 0.5, 0.0)
    r = rhs - apply(u)
    z = r / degree
    p = z.copy()
    rz = (r * z).sum()
    for _ in range(3000):
        ap = apply(p)
        a = rz / max((p * ap).sum(), 1e-30)
        u += a * p
        r -= a * ap
        z = r / degree
        new = (r * z).sum()
        if new < 1e-18:
            break
        p = z + new / rz * p
        rz = new
    phi = np.where(free, u, known)
    gx, gy = np.zeros(d.shape), np.zeros(d.shape)
    for axis, g in ((1, gx), (0, gy)):
        fwd = np.where(np.roll(mask, -1, axis), np.roll(phi, -1, axis), phi)
        back = np.where(np.roll(mask, 1, axis), np.roll(phi, 1, axis), phi)
        g[...] = np.where(mask, fwd - back, 0.0)
    n = np.hypot(gx, gy) + 1e-12
    vx, vy = np.where(mask, gx / n, 0).astype(np.float32), np.where(mask, gy / n, 0).astype(np.float32)
    # Smoothed, and carried out over the banks.
    # Where it wells up and drains away the gradient fans out, which skin does not: there the line of the flow (its
    # double angle, so either way along it is the same) is filled in again from all round.
    cos2, sin2 = vx * vx - vy * vy, 2 * vx * vy
    lost = np.zeros(d.shape, bool)
    for sx, sy in shape['source'] + shape['sink']:
        lost |= np.hypot(fx - sx, fy - sy) < 0.17
    good = (mask & ~lost).astype(np.float32)
    for field in (cos2, sin2):
        field *= good
        for _ in range(250):
            p = np.pad(field, 1)
            mean = around(field) / 4
            field[:] = np.where(good > 0, field, mean)
    angle = 0.5 * np.arctan2(blur(sin2.astype(np.float32), 2), blur(cos2.astype(np.float32), 2))
    ax, ay = np.cos(angle), np.sin(angle)
    # Which way along it: the gradient's, and slower where that turns round.
    way = np.where(ax * blur(vx, 4) + ay * blur(vy, 4) < 0, -1.0, 1.0)
    ax, ay = (ax * way).astype(np.float32), (ay * way).astype(np.float32)
    strength = np.clip(np.hypot(blur(vx, 5), blur(vy, 5)) / np.maximum(blur(mask.astype(np.float32), 5), 0.05), 0, 1)
    return np.cos(angle).astype(np.float32), np.sin(angle).astype(np.float32), ax * strength, ay * strength


def steer(cos2, sin2, x, y, px, py):
    """The axis at (x, y), turned to agree with the last step (px, py)."""
    angle = 0.5 * np.arctan2(bilinear(sin2, x, y), bilinear(cos2, x, y))
    vx, vy = np.cos(angle), np.sin(angle)
    way = np.where(vx * px + vy * py < 0, -1.0, 1.0)
    return vx * way, vy * way


def streak(src, vx, vy, steps, stride, x, y):
    """Line-integral convolution: `src` averaged along the field from every pixel."""
    total = bilinear(src, x, y)
    cos2, sin2 = vx * vx - vy * vy, 2 * vx * vy
    for way in (1.0, -1.0):
        px, py = x.copy(), y.copy()
        lx, ly = bilinear(vx, px, py) * way, bilinear(vy, px, py) * way
        for _ in range(steps):
            lx, ly = steer(cos2, sin2, px, py, lx, ly)
            px += stride * lx
            py += stride * ly
            total += bilinear(src, px, py)
    return total / (2 * steps + 1)


def stretched(a):
    return np.clip(0.5 + (a - a.mean()) / (a.std() * 4 + 1e-6), 0, 1)


def openings(rng, d, vx, vy, crest, ss):
    """Small oval openings, each drawn along the flow so that it bends with it. Sizes vary widely; they crowd and merge
    where the skin bulges and close toward the banks."""
    h, w = d.shape
    torn = np.zeros(d.shape, np.float32)
    heat = np.zeros(d.shape, np.float32)

    def stamp(count, long, wide, strength, lean):
        ys, xs = np.nonzero(d > 4 * ss)
        keep = rng.random(len(ys))
        order = rng.permutation(len(ys))
        made = 0
        for k in order:
            if made >= count:
                break
            cy, cx = ys[k], xs[k]
            c = crest[cy, cx]
            if keep[k] > 0.12 + 0.88 * c ** lean:
                continue
            made += 1
            length = np.exp(rng.uniform(np.log(long[0]), np.log(long[1]))) * ss
            half = length * rng.uniform(*wide) * (0.7 + 0.5 * c)
            half = min(half, max(d[cy, cx] * 0.55, 1.2 * ss))
            # The streamline through the seed.
            n = 5
            line = [(float(cx), float(cy))]
            for way in (1.0, -1.0):
                px, py = float(cx), float(cy)
                lx, ly = way * float(vx[cy, cx]), way * float(vy[cy, cx])
                for _ in range(n):
                    at = int(min(max(py, 0), h - 1)), int(min(max(px, 0), w - 1))
                    ux, uy = float(vx[at]), float(vy[at])
                    lx, ly = (ux, uy) if ux * lx + uy * ly >= 0 else (-ux, -uy)
                    px += length / (2 * n) * lx
                    py += length / (2 * n) * ly
                    line = line + [(px, py)] if way > 0 else [(px, py)] + line
            line = np.array(line)
            lo = np.maximum((line.min(0) - half - 2).astype(int), 0)
            hi = np.minimum((line.max(0) + half + 3).astype(int), [w, h])
            if (hi <= lo).any():
                continue
            gy, gx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]].astype(np.float32)
            # Its rim is uneven.
            gx += (noise(gx / (3.5 * ss), gy / (3.5 * ss), 71) - 0.5) * 2.6 * ss
            gy += (noise(gx / (3.5 * ss), gy / (3.5 * ss), 72) - 0.5) * 2.6 * ss
            best = np.full(gx.shape, 9.0, np.float32)
            for i in range(len(line) - 1):
                ax, ay = line[i]
                bx, by = line[i + 1]
                ex, ey = bx - ax, by - ay
                t = np.clip(((gx - ax) * ex + (gy - ay) * ey) / max(ex * ex + ey * ey, 1e-9), 0, 1)
                along = (i + t) / (len(line) - 1) * 2 - 1
                r = half * np.sqrt(np.clip(1 - along * along * 0.9, 0.05, 1))
                best = np.minimum(best, np.hypot(gx - ax - t * ex, gy - ay - t * ey) / r)
            soft = np.clip((1 - best) * half / (1.3 * ss) + 0.5, 0, 1)
            # A thread of skin stays between an opening and its neighbours.
            rim = np.clip(1 - np.abs((best - 1) * half - 1.1 * ss) / (1.1 * ss), 0, 1) * (1 - 0.55 * c)
            s = rng.uniform(*strength) * (0.55 + 0.45 * c)
            win = np.s_[lo[1]:hi[1], lo[0]:hi[0]]
            torn[win] *= 1 - 0.75 * rim
            heat[win] *= 1 - 0.75 * rim
            torn[win] = np.maximum(torn[win], soft * s)
            # Hotter in its middle than at its rim.
            heat[win] = np.maximum(heat[win], soft * s * np.clip(1.25 - 0.6 * best, 0, 1))

    area = (d > 4 * ss).sum() / ss ** 2 / 30000.0
    stamp(int(14 * area), (28, 55), (0.12, 0.19), (0.8, 1.0), 3.0)
    stamp(int(120 * area), (14, 30), (0.16, 0.25), (0.65, 1.0), 1.4)
    stamp(int(520 * area), (7, 13), (0.17, 0.27), (0.5, 0.95), 0.9)
    stamp(int(850 * area), (3.5, 7), (0.22, 0.34), (0.35, 0.8), 0.6)
    return torn, heat


def lip(rng, d, x, y, seed, ss):
    """Broken slabs of rock standing round the opening, 15-30 art pixels of them, with black gaps between."""
    h, w = d.shape
    px, py = x * W, y * W
    px = px + (fbm(px / 14, py / 14, seed + 40) - 0.5) * 12
    py = py + (fbm(px / 14, py / 14, seed + 41) - 0.5) * 12
    size = 36.0
    ix, iy = np.floor(px / size), np.floor(py / size)
    first = np.full(x.shape, 9.0, np.float32)
    second = first.copy()
    who = np.zeros(x.shape, np.float32)
    sx, sy = np.zeros(x.shape, np.float32), np.zeros(x.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            gx, gy = (ix + dx).astype(np.int64), (iy + dy).astype(np.int64)
            ox = (ix + dx + hash2(gx, gy, seed + 1) - px / size).astype(np.float32)
            oy = (iy + dy + hash2(gx, gy, seed + 2) - py / size).astype(np.float32)
            r = np.sqrt(ox * ox + oy * oy)
            near = r < first
            second = np.where(near, first, np.minimum(second, r))
            who = np.where(near, hash2(gx, gy, seed + 3), who)
            sx, sy = np.where(near, ox, sx), np.where(near, oy, sy)
            first = np.where(near, r, first)
    gap = (second - first) * size
    wide = 12.0 + 24.0 * np.mod(who * 5.3, 1.0)
    out = -d
    cover = (1 - smooth(wide - 1.5, wide + 1.0, out + (fbm(px / 6, py / 6, seed + 4) - 0.5) * 9)) * smooth(-0.5, 1.5, out)
    crack = smooth(1.0, 4.2, gap + (fbm(px / 5, py / 5, seed + 5) - 0.5) * 3)
    # Each slab: tipped its own way, its edges rounded off, rough on top.
    tx, ty = (np.mod(who * 7.31, 1) - 0.5) * 1.1, (np.mod(who * 3.77, 1) - 0.5) * 1.1
    height = (7.0 * smooth(0.0, 9.0, gap) + (sx * tx + sy * ty) * 11.0
              + 7.0 * (1 - smooth(2.0, wide, out)) * (0.4 + np.mod(who * 2.9, 1.0))
              + 5.0 * fbm(px / 11, py / 11, seed + 6) + 2.4 * fbm(px / 3.6, py / 3.6, seed + 7)
              + 1.1 * fbm(px / 1.6, py / 1.6, seed + 8))
    height = blur(height.astype(np.float32), 1)
    hy, hx = np.gradient(height)
    hx, hy = hx * ss * 0.8, hy * ss * 0.8
    n = np.sqrt(hx * hx + hy * hy + 1)
    nx, ny, nz = -hx / n, -hy / n, 1 / n
    # The sky behind and to the left.
    lx, ly, lz = -0.55, -0.70, 0.45
    lit = np.clip(nx * lx + ny * ly + nz * lz, 0, 1)
    glint = np.clip(lit, 0, 1) ** 12 * smooth(0.45, 0.75, fbm(px / 2.2, py / 2.2, seed + 9))
    tone = (0.09 + 0.60 * lit ** 2 + 0.9 * glint) * (0.55 + 0.9 * fbm(px / 7, py / 7, seed + 10)) * (0.2 + 0.8 * crack)
    # What faces the melt: toward rising d, seen from low in the opening.
    gy_, gx_ = np.gradient(blur(d, 3 * ss))
    g = np.hypot(gx_, gy_) + 1e-6
    face = np.clip(nx * gx_ / g * 0.85 + ny * gy_ / g * 0.85 + nz * 0.30, 0, 1)
    catch = face * np.exp(-out / 15.0) * (0.25 + 0.75 * crack) * (0.5 + 1.0 * fbm(px / 4.5, py / 4.5, seed + 11))
    # The broken inner edge itself glows.
    catch = catch * (0.3 + 1.7 * np.mod(who * 9.1, 1.0)) + 0.8 * np.exp(-np.abs(out - 2.0) / 3.4) * smooth(0.50, 0.75, fbm(px / 13, py / 13, seed + 12))
    return cover.astype(np.float32), np.clip(tone, 0, 1).astype(np.float32), np.clip(catch, 0, 1).astype(np.float32)


def figure(n):
    shape = SHAPES[n]
    seed = 100 + 37 * n
    rng = np.random.default_rng(seed)
    ss = S
    ys, xs = np.mgrid[0:CH * ss, 0:CW * ss].astype(np.float32) + 0.5
    x, y = X0 + xs / (ss * W), Y0 + ys / (ss * W)
    d = outline(shape, x, y, seed) - jut(x, y, seed)  # art pixels
    d3 = outline(shape, X0 + (np.mgrid[0:FH, 0:FW][1] + 0.5) * 3 / W, Y0 + (np.mgrid[0:FH, 0:FW][0] + 0.5) * 3 / W, seed)
    cx_, cy_, sx, sy = flow(shape, d3)
    gx, gy = xs / (ss * 3) - 0.5, ys / (ss * 3) - 0.5
    cos2 = bilinear(cx_ * cx_ - cy_ * cy_, gx, gy)
    sin2 = bilinear(2 * cx_ * cy_, gx, gy)
    angle = 0.5 * np.arctan2(sin2, cos2)
    vx, vy = np.cos(angle).astype(np.float32), np.sin(angle).astype(np.float32)
    px, py = xs / ss, ys / ss
    ix, iy = xs - 0.5, ys - 0.5

    def lic(cell, length, seed_, way=(vx, vy)):
        src = noise(px / cell, py / cell, seed_)
        return stretched(streak(src, way[0], way[1], 14, length * ss / 28, ix, iy)).astype(np.float32)

    # The bulge: a rounded swelling across the stroke, one side of it fuller than the other.
    deep = np.clip(d / 30.0, 0, 1)
    bulge = np.sqrt(np.clip(deep * (2 - deep), 0, 1))
    bands = lic(17.0, 90, seed + 1)
    swell = smooth(0.30, 0.72, fbm(px / 75, py / 75, seed + 2))
    crest = np.clip(bulge ** 1.6 * (0.15 + 0.75 * swell + 0.75 * (bands - 0.45)), 0, 1).astype(np.float32)
    torn, core = openings(rng, d * ss, vx, vy, crest, ss)
    fine = lic(2.2, 14, seed + 3)
    grain = noise(px / 1.7, py / 1.7, seed + 4)
    # Wrinkles lie across the flow: short bowed ridges, each its own length.
    across = lic(1.5, 20, seed + 5, (-vy, vx))
    broken = smooth(0.3, 0.7, lic(5.0, 8, seed + 12))
    crease = np.clip(0.5 + (across - 0.5) * (0.5 + 1.4 * broken), 0, 1)
    # Merged: where it bulges most the openings run together into bright bands.
    merged = smooth(0.74, 1.08, crest + 0.55 * (lic(6.0, 50, seed + 6) - 0.5) + 0.20 * (fine - 0.5))

    skin = 920 + 165 * bulge * (0.3 + 0.7 * swell) + 80 * (bands - 0.5) + 60 * (fine - 0.5) - 60 * (crease - 0.45)
    hot = 1095 + 135 * crest + 220 * core + 30 * (fine - 0.5)
    T = skin + (hot - skin) * smooth(0.12, 0.55, torn)
    molten = 1225 + 190 * merged + 70 * (fine - 0.5) - 120 * (crease - 0.5) + 110 * core - 90 * (grain - 0.4)
    T = T + (np.maximum(molten, T) - T) * merged * 0.92
    # Cooler and darker under the banks, but for a thread of light where the skin parts from the rock.
    edge = 1 - smooth(0.0, 13.0, d)
    T = T - 190 * edge * (0.6 + 0.8 * noise(px / 19, py / 19, seed + 8))
    thread = np.exp(-((d - 2.5) / 2.4) ** 2) * smooth(0.55, 0.8, fbm(px / 16, py / 16, seed + 9))
    T = T + (1330 - T) * thread * 0.8

    # Relief: the bulge, the wrinkles standing up, the openings sunk; and the sky's sheen on the skin.
    relief = 20 * bulge + 3.4 * (crease - 0.5) + 1.2 * (fine - 0.5) + 0.7 * (grain - 0.5) - 3.2 * torn
    relief = blur(relief.astype(np.float32), 1)
    hy, hx = np.gradient(relief)
    hx, hy = hx * ss, hy * ss
    m = np.sqrt(hx * hx + hy * hy + 1)
    half = np.array([-0.35, -0.55, 0.76])
    half = half / np.linalg.norm(half)
    spec = np.clip((-hx * half[0] - hy * half[1] + half[2]) / m, 0, 1) ** 9
    sheen = (0.10 * np.clip(0.5 - hx * 0.6 - hy, 0, 1) + spec) * (1 - smooth(0.05, 0.6, torn)) * (1 - 0.8 * merged) * (0.45 + 1.1 * grain) * smooth(0, 5, d)

    cover, tone, catch = lip(rng, d, x, y, seed, ss)

    T = np.clip((T - 800) / 700, 0, 1)
    out = d < -3
    r = np.where(out, cover, T)
    g = np.where(d < 0, tone * cover, sheen)
    b = np.where(d < 0, catch * cover, 0)
    a = np.clip(0.5 + d / 96.0, 0, 1)
    rgba = np.stack([r, g, b, a], -1).astype(np.float32)
    rgba = rgba.reshape(CH, ss, CW, ss, 4).mean((1, 3))
    vec = np.stack([sx, sy], -1) * 0.5 + 0.5
    return np.clip(rgba * 255 + 0.5, 0, 255).astype(np.uint8), np.clip(vec * 255 + 0.5, 0, 255).astype(np.uint8)


if __name__ == '__main__':
    which = NAMES
    if len(sys.argv) > 2:
        which = [10 if s == 'colon' else int(s) for s in sys.argv[2].split(',')]
    out = {}
    for n in which:
        out[f'cell{n}'], out[f'flow{n}'] = figure(n)
        print('figure', n, flush=True)
    np.savez_compressed(sys.argv[1], **out)
