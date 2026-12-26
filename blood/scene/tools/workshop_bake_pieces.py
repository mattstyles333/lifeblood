"""The workshop, piece by piece, in the canonical layout of workshop_bake_geo."""
import math

from workshop_bake_geo import *  # noqa: F401,F403

FRONT_Z = 0.0
BACK_Z = -0.40


def Y(a):
    return CANON[a]


def blend(a, b):
    return lambda y: (a, b, min(max((y - Y(a)) / (Y(b) - Y(a)), 0.0), 1.0))


def ledge(m, x0, x1, ya, yb, z_back, z_front, round_end, bevel, mat=M_FRONT, top=M_DECK, step=0.028, part=0,
          left_round=0.0, anchors=None):
    """A floor: its front face, its rounded end in plan, and the deck on top. `ya`, `yb` are anchors below and above."""
    lo, hi = Y(ya), Y(yb)
    R = max(round_end, bevel)
    # The plan outline of the front: along the front, round the right end, back to the wall.
    path = []  # (x, z, out_x, out_z)
    if left_round > 0:
        n = 14
        for k in range(n):
            a = math.pi / 2 * (1 - k / n)
            path.append((x0 + left_round - math.sin(a) * left_round, z_front - left_round + math.cos(a) * left_round,
                         -math.sin(a), math.cos(a)))
        xs = x0 + left_round
    else:
        xs = x0
    n = max(1, int(math.ceil((x1 - R - xs) / step)))
    for k in range(n + 1):
        path.append((xs + (x1 - R - xs) * k / n, z_front, 0.0, 1.0))
    for k in range(1, 17):
        a = math.pi / 2 * k / 16
        path.append((x1 - R + math.sin(a) * R, z_front - R + math.cos(a) * R, math.sin(a), math.cos(a)))
    n = max(1, int(math.ceil((z_front - R - z_back) / 0.05)))
    for k in range(1, n + 1):
        path.append((x1, z_front - R + (z_back - z_front + R) * k / n, 1.0, 0.0))
    # The profile, bottom to top: (inwards, height, anchor, normal out, normal up).
    prof = []
    for k in range(4):
        a = math.pi / 2 * k / 3
        prof.append((bevel * (1 - math.sin(a)), lo + bevel * (1 - math.cos(a)), ya, math.sin(a), -math.cos(a)))
    n = max(1, int(math.ceil((hi - lo - 2 * bevel) / 0.03)))
    for k in range(1, n):
        y = lo + bevel + (hi - lo - 2 * bevel) * k / n
        prof.append((0.0, y, blend(ya, yb)(y), 1.0, 0.0))
    for k in range(4):
        a = math.pi / 2 * k / 3
        prof.append((bevel * (1 - math.cos(a)), hi - bevel * (1 - math.sin(a)), yb, math.cos(a), math.sin(a)))
    rows = []
    for inward, y, anchor, no, ny in prof:
        material = top if ny > 0.8 else mat
        rows.append([m.vert(x - ox * inward, y, z - oz * inward, (ox * no, ny, oz * no), material, part, anchor)
                     for x, z, ox, oz in path])
    m.grid(rows)
    # The deck: strips from the outline's inner edge straight back to the wall.
    inner = [(x - ox * bevel, z - oz * bevel) for x, z, ox, oz in path]
    steps = 12
    cols = []
    for x, z in inner:
        cols.append([m.vert(x, hi, z + (z_back - z) * (j / steps) ** 1.15, (0, 1, 0), top, part, yb)
                     for j in range(steps + 1)])
    m.grid(cols, flip=True)


def arch(m, xa, xb, ya, yb, h0, h1, top_gap, radius, z_front, z_back, mat=M_WALL):
    """A thick wall between two floors with a round-shouldered alcove cut in it."""
    lo, hi = Y(ya), Y(yb)
    at = blend(ya, yb)
    htop = hi - top_gap
    rim = 0.012

    def arc_y(x):
        if x < h0 + radius:
            d = (h0 + radius - x) / radius
        elif x > h1 - radius:
            d = (x - (h1 - radius)) / radius
        else:
            return htop
        return htop - radius * (1 - math.sqrt(max(1 - d * d, 0.0)))

    xs = [h0 + radius * (1 - math.cos(math.pi / 2 * k / 10)) for k in range(11)]
    xs += [h0 + radius + (h1 - h0 - 2 * radius) * k / 12 for k in range(1, 12)]
    xs += [h1 - radius * (1 - math.cos(math.pi / 2 * k / 10)) for k in range(10, -1, -1)]
    rows_n = 22
    for x0, x1, n in ((xa, h0, 7), (h1, xb, 7)):
        rows = []
        for j in range(rows_n + 1):
            y = lo + (hi - lo) * j / rows_n
            rows.append([m.vert(x0 + (x1 - x0) * i / n, y, z_front, (0, 0, 1), mat, 0, at(y)) for i in range(n + 1)])
        m.grid(rows)
    rows = []
    for j in range(7):
        row = []
        for x in xs:
            base = arc_y(x)
            y = base + (hi - base) * j / 6
            row.append(m.vert(x, y, z_front, (0, 0, 1), mat, 0, at(y)))
        rows.append(row)
    m.grid(rows)
    # The reveal: round the opening, from the face back into the alcove.
    path = [(h0, lo + (htop - radius - lo) * k / 12, 1.0, 0.0) for k in range(12)]
    for k in range(13):
        a = math.pi / 2 * k / 12
        path.append((h0 + radius * (1 - math.cos(a)), htop - radius * (1 - math.sin(a)), math.cos(a), -math.sin(a)))
    path += [(h0 + radius + (h1 - h0 - 2 * radius) * k / 10, htop, 0.0, -1.0) for k in range(1, 10)]
    for k in range(13):
        a = math.pi / 2 * (1 - k / 12)
        path.append((h1 - radius * (1 - math.cos(a)), htop - radius * (1 - math.sin(a)), -math.cos(a), -math.sin(a)))
    path += [(h1, htop - radius + (lo - htop + radius) * k / 12, -1.0, 0.0) for k in range(1, 13)]
    prof = [(rim, z_front, 0.0), (rim * 0.3, z_front - rim * 0.3, 0.7), (0.0, z_front - rim, 1.0)]
    prof += [(0.0, z_front + (z_back - z_front) * k / 6, 1.0) for k in range(2, 7)]
    rows = []
    for out, z, side in prof:
        rows.append([m.vert(x - ox * out, y - oy * out, z, (ox * side, oy * side, 1 - side), mat, 0,
                            at(y - oy * out)) for x, y, ox, oy in path])
    m.grid(rows, flip=True)


def plant_pot(m, x, z, anchor, floor, s, leaves, seed=0):
    y = Y(floor) if anchor is None else anchor
    r, h = 0.052 * s, 0.085 * s
    lathe(m, x, y, z, [(0.0, 0.0), (r * 0.78, 0.0), (r * 0.9, 0.006), (r, h - 0.006), (r * 0.96, h), (r * 0.86, h),
                       (r * 0.84, h - 0.014), (0.0, h - 0.014)], M_POT, floor, 28)
    for k in range(leaves):
        a = 2.4 * k + seed
        lift = 0.35 + 0.65 * ((k * 7) % 5) / 5
        stem = 0.02 * s + 0.085 * s * ((k * 3) % 7) / 7
        base = (x + 0.012 * s * math.sin(a), y + h - 0.012, z + 0.012 * s * math.cos(a))
        tip = (x + 0.04 * s * math.sin(a), y + h + stem, z + 0.035 * s * math.cos(a))
        tube(m, [(*base, floor), (*tip, floor)], 0.0022 * s, M_LEAF, 5, 1, 0.02)
        big = 0.75 + 0.35 * ((k * 5) % 6) / 5
        leaf(m, tip, (math.sin(a), lift - 0.55, math.cos(a) * 0.55 + 0.35), (0, 0.65, 0.75), 0.072 * s * big,
             0.052 * s * big, anchor=floor)


def books(m, x, z, floor, n, w=0.095, y0=None):
    y = Y(floor) if y0 is None else y0
    for k in range(n):
        dx = [0.0, 0.006, -0.004, 0.003][k % 4]
        box(m, x - w / 2 + dx, x + w / 2 + dx, y + 0.0185 * k + 0.0005, y + 0.0185 * (k + 1), z - 0.035, z + 0.035,
            0.005, M_POT if k % 2 else M_WOOD, floor, 0.02)


def cable(m, points, clips=()):
    tube(m, round_path(points, 0.028), 0.0072, M_CABLE, 10, 3, 0.022)
    for x, y, z, anchor, axis in clips:
        lathe(m, x, y, z, [(0.0095, -0.007), (0.0118, -0.005), (0.0118, 0.005), (0.0095, 0.007)], M_STEEL, anchor, 16,
              axis=axis)


def home():
    """The building behind Home. Returns the far part and what stands in front of the pet."""
    m, fg = Mesh(), Mesh()
    z = BACK_Z
    # The back wall, and the round window in its top storey.
    upper = blend(F0T, TOP)
    cx, cy, rx, ry, power = 0.535, Y(F0T) + 0.245, 0.405, 0.285, 2.6
    holed_wall(m, cx, cy, rx, ry, power, (-0.12, 1.12, Y(F0T), Y(TOP) + 0.14), z, M_WALL, upper)
    ring_profile(m, cx, cy, rx, ry, power, [(0.0, z - 0.012), (0.0, z + 0.022), (0.006, z + 0.036), (0.016, z + 0.042),
                                            (0.030, z + 0.038), (0.038, z + 0.024), (0.046, z + 0.004),
                                            (0.050, z + 0.0)], M_WHITE, upper)
    rows = []
    for j in range(61):
        y = -0.1 + (Y(F0T) + 0.1) * j / 60
        at = None
        for a, b in ((BOTTOM, F3B), (F3B, F3T), (F2B, F2T), (F2T, F1B), (F1B, F1T), (F1T, F0B), (F0B, F0T)):
            if Y(a) <= y <= Y(b) + 1e-6:
                at = blend(a, b)(y)
                break
        rows.append([m.vert(-0.12 + 1.24 * i / 44, y, z, (0, 0, 1), M_WALL, 0, at or BOTTOM) for i in range(45)])
    m.grid(rows)
    for x0, x1, y0, y1, a0, a1 in ((1.12, 2.7, -0.1, Y(F0T), BOTTOM, F0T), (1.12, 2.7, Y(F0T), Y(TOP) + 0.14, F0T, TOP),
                                   (-0.12, 2.7, -2.6, -0.1, BOTTOM, BOTTOM)):
        rows = []
        for j in range(9):
            y = y0 + (y1 - y0) * j / 8
            at = BOTTOM if a0 == a1 else (a0, a1, min(max((y - Y(a0)) / (Y(a1) - Y(a0)), 0.0), 1.0))
            rows.append([m.vert(x0 + (x1 - x0) * i / 8, y, z, (0, 0, 1), M_WALL, 0, at) for i in range(9)])
        m.grid(rows)

    # Floors: the ledge under the time, the machines' shelf, the desk's floor, the plinth, the ground.
    ledge(m, -0.14, 0.945, F0B, F0T, z, 0.0, 0.05, 0.014)
    ledge(m, -0.14, 0.80, F1B, F1T, z, -0.004, 0.03, 0.012)
    ledge(m, -0.14, 0.985, F2B, F2T, z, 0.0, 0.15, 0.022)
    ledge(m, -0.14, 0.925, F3B, F3T, z, -0.028, 0.11, 0.008, top=M_WALL, anchors=None)
    # The ground at the foot, coming forward, with a step on the left.
    rows = []
    for j in range(17):
        zz = z + (0.52 - z) * j / 16
        rows.append([m.vert(x, Y(F3B), zz, (0, 1, 0), M_DECK, 0, F3B)
                     for x in [-0.18 + 1.36 * i / 40 for i in range(41)] + [1.5, 1.9, 2.3, 2.7]])
    m.grid(rows, flip=True)
    for k in range(3):
        box(m, -0.2, 0.135 - 0.045 * k, Y(F3B) + 0.026 * k, Y(F3B) + 0.026 * (k + 1), -0.028, 0.14 - 0.05 * k, 0.007,
            M_DECK, F3B, 0.03)

    # The alcove behind the desk, its wall lamp, and a soft step behind the machines.
    arch(m, -0.14, 0.80, F2T, F1B, 0.235, 0.775, 0.045, 0.11, -0.295, z + 0.002)
    lathe(m, 0.150, Y(F2T) + 0.255, -0.295, [(0.0, 0.028), (0.016, 0.025), (0.026, 0.015), (0.030, 0.0),
                                             (0.034, -0.001), (0.036, 0.006), (0.033, 0.008)][::-1], M_BULB,
          blend(F2T, F1B)(Y(F2T) + 0.255), 24, axis='z')

    # The stair up to the machines, curving away to the right, and its rail.
    steps = 11
    rise = (Y(F1T) - Y(F2T)) / steps
    for i in range(steps):
        t = (i + 1) / steps
        x = 0.805 + 0.010 * i + 0.0016 * i * i
        zz = -0.095 - 0.022 * i
        top = Y(F2T) + rise * (i + 1)
        box(m, x, 1.14, Y(F2T) if i == 0 else top - rise - 0.014, top, max(zz - 0.12, z), zz + 0.02, 0.006, M_DECK,
            None, 0.035, anchor_y=((F2T, F1T, max(i / steps - 0.01, 0.0)), (F2T, F1T, t)))
        box(m, x + 0.012, 1.14, Y(F2T), top - rise, z, zz - 0.06, 0.004, M_WALL, None, 0.06,
            anchor_y=(F2T, (F2T, F1T, i / steps)), skip=('-y', '-z', '+x'))
    rail = []
    for k in range(13):
        t = k / 12
        i = t * (steps - 1)
        x = 0.805 + 0.010 * i + 0.0016 * i * i + 0.022
        zz = -0.095 - 0.022 * i + 0.02
        rail.append((x, Y(F2T) + rise * (i + 1) + 0.155, zz, (F2T, F1T, min(t * 0.92 + 0.08, 1.0))))
    start = (rail[0][0] - 0.008, Y(F2T) + rise + 0.105, rail[0][2] + 0.008, rail[0][3])
    rail.append((1.14, rail[-1][1] + 0.06, rail[-1][2] - 0.03, F1T))
    tube(m, round_path([start] + rail, 0.02, 3), 0.0085, M_STEEL, 12, 0, 0.025, True)
    for k in (0, 4, 8, 11):
        p = rail[k]
        i = k / 12 * (steps - 1)
        foot = Y(F2T) + rise * (math.floor(i) + 1)
        tube(m, [(p[0], foot, p[2], (F2T, F1T, (math.floor(i) + 1) / steps)), p], 0.0058, M_STEEL, 10, 0, 0.05)

    # The lamp, books and pot on the top ledge.
    f = Y(F0T)
    lx, lz = 0.905, -0.11
    lathe(m, lx, f, lz, [(0.0, 0.0), (0.046, 0.0), (0.046, 0.012), (0.040, 0.017), (0.0, 0.018)], M_STEEL, F0T)
    lathe(m, lx, f, lz, [(0.0075, 0.016), (0.0065, 0.165)], M_STEEL, F0T, 14)
    lathe(m, lx, f, lz, [(0.0, 0.150), (0.074, 0.150), (0.078, 0.154), (0.076, 0.163), (0.066, 0.188), (0.047, 0.209),
                         (0.024, 0.220), (0.0, 0.223)], M_STEEL, F0T, 40)
    lathe(m, lx, f, lz, [(0.0, 0.1485), (0.066, 0.1495)][::-1], M_BULB, F0T, 40)
    books(m, 0.795, -0.11, F0T, 3)
    plant_pot(m, 0.030, -0.12, None, F0T, 0.85, 11, 1.0)

    # The trailing vine down the left edge.
    vine = []
    top, bottom = Y(TOP) + 0.03, Y(F1T) + 0.03
    for k in range(15):
        t = k / 14
        vine.append((0.034 + 0.020 * math.sin(t * 11.0) - 0.022 * t, top + (bottom - top) * t, 0.035 + 0.01 * math.sin(t * 7),
                     blend(F1T, TOP)(top + (bottom - top) * t)))
    tube(m, vine, 0.0028, M_LEAF, 5, 1, 0.02)
    for k in range(21):
        t = (k + 0.4) / 21
        i = min(int(t * 14), 13)
        u = t * 14 - i
        p = add(vine[i][:3], mul(sub(vine[i + 1][:3], vine[i][:3]), u))
        side = (1 if k % 2 else -0.7) * (0.7 + 0.3 * ((k * 7) % 3) / 2)
        size = (0.043 + 0.022 * ((k * 5) % 4) / 3) * (1.0 - 0.35 * t * t)
        a = blend(F1T, TOP)(p[1])
        q = (p[0] + 0.022 * side, p[1] - 0.004, p[2] + 0.012 + 0.008 * (k % 3))
        tube(m, [(*p, a), (*q, a)], 0.0017, M_LEAF, 5, 1, 0.02)
        leaf(m, q, (side * 0.8, -0.65 - 0.25 * ((k * 3) % 3), 0.2), (0.25 * side, 0.3, 1.0), size, size * 0.82,
             anchor=a, curl=0.22)
    for k, (dx, a) in enumerate([(0.06, 0.3), (0.115, -0.15), (0.175, -0.5)]):
        p = (dx, Y(TOP) - 0.022 - 0.014 * k, 0.04)
        leaf(m, p, (0.55 if k % 2 else -0.3, -0.75, 0.2), (0, 0.3, 1), 0.064, 0.052, anchor=TOP, curl=0.25)
    tube(m, [(-0.05, Y(TOP) + 0.01, 0.04, TOP), (0.09, Y(TOP) - 0.02, 0.04, TOP), (0.19, Y(TOP) - 0.05, 0.04, TOP)],
         0.0028, M_LEAF, 5, 1)

    # A plant at the foot, close to the eye.
    plant_pot(m, 0.955, 0.17, None, F3B, 1.35, 13, 2.2)

    # The plant beside the alcove.
    plant_pot(m, 0.092, -0.13, None, F2T, 1.45, 12, 0.4)

    # The desk, in front of him, with what is on it.
    f = Y(F2T)
    top = f + 0.088
    ledge_top = top
    # A thick rounded board on two steel drums.
    box(fg, 0.215, 0.775, top - 0.022, top, -0.135, -0.025, 0.011, M_FRONT, F2T, 0.022)
    for x in (0.285, 0.70):
        lathe(fg, x, f, -0.08, [(0.0, 0.0), (0.033, 0.0), (0.035, 0.004), (0.035, 0.064), (0.033, 0.067)], M_STEEL,
              F2T, 28)
    books(fg, 0.285, -0.082, F2T, 2, 0.092, top)
    cup = top + 0.037
    lathe(fg, 0.295, cup, -0.082, [(0.0, 0.0), (0.021, 0.0), (0.024, 0.004), (0.024, 0.047), (0.022, 0.049),
                                   (0.019, 0.047), (0.019, 0.010), (0.0, 0.010)], M_WHITE, F2T, 24)
    tube(fg, [(0.318, cup + 0.038, -0.082, F2T), (0.333, cup + 0.036, -0.082, F2T), (0.337, cup + 0.025, -0.082, F2T),
              (0.330, cup + 0.013, -0.082, F2T), (0.318, cup + 0.011, -0.082, F2T)], 0.0042, M_WHITE, 8)
    # The laptop, its back to us.
    box(fg, 0.450, 0.590, top, top + 0.008, -0.085, -0.030, 0.0035, M_LAPTOP, F2T, 0.02)
    start = len(fg.v)
    box(fg, 0.462, 0.592, top + 0.006, top + 0.088, -0.092, -0.084, 0.0035, M_LAPTOP, F2T, 0.02)
    for v in fg.v[start:]:
        lift = v[5] + Y(v[2]) - (top + 0.006)
        v[1] -= lift * 0.22
    lathe(fg, 0.527, top + 0.046, -0.094, [(0.0, -0.002), (0.011, -0.002)][::-1], M_WHITE, F2T, 20, axis='z')
    # The one red button.
    lathe(fg, 0.700, top, -0.078, [(0.0, 0.0), (0.048, 0.0), (0.050, 0.004), (0.050, 0.022), (0.047, 0.026),
                                   (0.035, 0.026)], M_STEEL, F2T, 36)
    lathe(fg, 0.700, top, -0.078, [(0.035, 0.022), (0.035, 0.043), (0.032, 0.047), (0.0, 0.049)], M_RED, F2T, 36)
    lathe(fg, 0.749, top + 0.013, -0.078, [(0.0, 0.0), (0.012, 0.0), (0.012, 0.016), (0.008, 0.019)], M_STEEL, F2T, 16,
          axis='x')

    # The one red cable, from the lamp through every floor to the button and down to the words' button.
    f0, f1, f2 = Y(F0T) + 0.0075, Y(F1T) + 0.0075, Y(F2T) + 0.0075
    under0 = Y(F0B) - 0.078
    cable(m, [(0.905, f0, -0.11, F0T), (0.925, f0, -0.06, F0T), (0.905, f0, 0.007, F0T), (0.905, Y(F0B), 0.013, F0B),
              (0.90, Y(F0B) - 0.030, 0.0, F0B), (0.86, Y(F0B) - 0.042, -0.05, F0B), (0.74, Y(F0B) - 0.050, -0.22, F0B),
              (0.69, Y(F0B) - 0.085, -0.385, F0B), (0.69, f1, -0.385, F1T), (0.70, f1, -0.21, F1T),
              (0.772, f1, -0.12, F1T), (0.778, f1, 0.006, F1T),
              (0.778, Y(F1B) - 0.012, 0.006, F1B), (0.778, Y(F1B) - 0.035, -0.12, F1B),
              (0.79, f2 + 0.02, -0.21, F2T), (0.785, f2, -0.12, F2T), (0.80, f2, -0.078, F2T)],
          [(0.905, Y(F0B) - 0.004, 0.013, F0B, 'y')])
    # And along the machines' shelf, behind them, to each in turn.
    cable(m, [(-0.12, f1, -0.19, F1T), (0.30, f1, -0.19, F1T), (0.38, f1, -0.12, F1T), (0.47, f1, -0.19, F1T),
              (0.70, f1, -0.21, F1T)])
    y = Y(F2T) + 0.101
    cable(fg, [(0.762, y, -0.078, F2T), (0.805, y, -0.078, F2T), (0.835, f2 + 0.01, -0.06, F2T),
               (0.885, f2, -0.02, F2T), (0.885, f2, 0.012, F2T), (0.885, Y(F2B), 0.012, F2B),
               (0.885, Y(F2B) - 0.05, -0.01, F2B), (0.855, Y(F2B) - 0.11, -0.012, F2B),
               (0.855, Y(BTN) + 0.06, -0.012, BTN), (0.895, Y(BTN) + 0.03, -0.012, BTN),
               (0.895, Y(BTN), -0.012, BTN), (0.84, Y(BTN), -0.012, BTN), (0.80, Y(BTN), -0.018, BTN)],
          [(0.885, Y(F2B) - 0.015, 0.008, F2B, 'y'), (0.855, Y(BTN) + 0.10, -0.012, BTN, 'y')])
    return m, fg


def machine_body(m, w=0.168, h=0.122):
    """The white case they share: feet, a rounded body, a dark window in its face, a knob and vents."""
    for x in (-w * 0.33, w * 0.33):
        for z in (-0.04, 0.035):
            lathe(m, x, 0.0, z, [(0.0, 0.0), (0.012, 0.0), (0.013, 0.012), (0.0, 0.012)], M_STEEL, BOTTOM, 14)
    box(m, -w / 2, w / 2, 0.010, 0.010 + h, -0.058, 0.058, 0.030, M_WHITE, BOTTOM, 0.022)
    # The window: a dark plate with a rounded white rim standing proud of it.
    cx, cy, rx, ry = 0.010, 0.010 + h * 0.56, w * 0.33, h * 0.30
    path = [(cx + px, cy + py) for px, py in
            (superellipse(0, 0, rx, ry, 5, math.tau * k / 48) for k in range(49))]
    rows = [[m.vert(cx, cy, 0.0595, (0, 0, 1), M_GLASS, 0, BOTTOM) for _ in path],
            [m.vert(x, y, 0.0595, (0, 0, 1), M_GLASS, 0, BOTTOM) for x, y in path]]
    m.grid(rows)
    tube(m, [(x, y, 0.061, BOTTOM) for x, y in path], 0.006, M_WHITE, 8, 0, 0.05)
    lathe(m, -w * 0.27, 0.030, 0.058, [(0.0, 0.0), (0.011, 0.0), (0.011, 0.006), (0.008, 0.010), (0.0, 0.010)],
          M_STEEL, BOTTOM, 20, axis='z')
    for k in range(3):
        box(m, -w / 2 - 0.0008, -w / 2 + 0.004, 0.080 + k * 0.009, 0.084 + k * 0.009, 0.0, 0.030, 0.0012, M_DARK,
            BOTTOM, 0.02)


def gear(m, cx, cy, z, r, teeth, part):
    """A toothed wheel facing the room; it turns about its own middle."""
    n = teeth * 8
    rows = []
    for radius, zz, nz in ((0.0, z + 0.007, 1.0), (r * 0.34, z + 0.007, 1.0), (r * 0.40, z + 0.003, 0.7),
                           (r * 0.74, z + 0.003, 1.0), (r * 0.80, z + 0.006, 0.7), (1.0, z + 0.006, 1.0),
                           (1.0, z - 0.002, 0.0)):
        row = []
        for k in range(n + 1):
            a = math.tau * k / n
            tooth = r * (1.0 if (k % 8) in (2, 3, 4, 5) else 0.84)
            rr = tooth if radius == 1.0 else radius
            normal = (math.cos(a) * (1 - nz), math.sin(a) * (1 - nz), nz)
            row.append(m.vert(cx + math.cos(a) * rr, cy + math.sin(a) * rr, zz, normal, M_STEEL, part, BOTTOM))
        rows.append(row)
    m.grid(rows)


def bar(m, a, b, r, part, mat=M_WHITE):
    tube(m, [(*a, BOTTOM), (*b, BOTTOM)], r, mat, 10, part, 0.03, True)
    for p in (a, b):
        lathe(m, p[0], p[1], p[2] - r * 1.25, [(0.0, 0.0), (r * 1.35, 0.0), (r * 1.35, r * 2.5), (0.0, r * 2.5)],
              M_STEEL, BOTTOM, 14, part, axis='z')


# Where the arm's joints are, from the machine's foot. Mirrors `shaders/workshop_0.vert`.
SHOULDER = (0.094, 0.098, 0.020)
ELBOW = (0.140, 0.140, 0.020)
HAND = (0.168, 0.084, 0.020)


def gears_machine():
    m = Mesh()
    machine_body(m)
    gear(m, -0.008, 0.079, 0.0625, 0.028, 11, 2)
    gear(m, 0.033, 0.069, 0.0625, 0.019, 8, 3)
    lathe(m, 0.050, 0.098, 0.060, [(0.0, 0.0), (0.006, 0.0), (0.005, 0.004), (0.0, 0.006)], M_BULB, BOTTOM, 12, 8, 'z')
    # A rail with a stack of work on it, and the arm over it.
    tube(m, [(0.084, 0.030, 0.02, BOTTOM), (0.215, 0.030, 0.02, BOTTOM)], 0.009, M_STEEL, 12, 0, 0.02, True)
    lathe(m, 0.208, 0.0, 0.02, [(0.009, 0.0), (0.006, 0.006), (0.006, 0.028)], M_STEEL, BOTTOM, 12)
    for k in range(3):
        box(m, 0.142 + 0.002 * (k % 2), 0.194 + 0.002 * (k % 2), 0.040 + 0.0125 * k, 0.052 + 0.0125 * k, -0.006, 0.046,
            0.003, M_PAPER, BOTTOM, 0.02)
    bar(m, SHOULDER, ELBOW, 0.0065, 4)
    bar(m, ELBOW, HAND, 0.0055, 5)
    lathe(m, HAND[0], HAND[1] - 0.004, HAND[2], [(0.010, -0.006), (0.010, 0.002), (0.0, 0.004)], M_STEEL, BOTTOM, 14, 5)
    return m


def drum_machine():
    m = Mesh()
    machine_body(m)
    cy = 0.090
    for x0, x1, r, mat in ((-0.044, -0.030, 0.019, M_STEEL), (-0.030, 0.048, 0.0235, M_PAPER),
                           (0.048, 0.062, 0.019, M_STEEL)):
        lathe(m, x0, cy, 0.064, [(0.0, 0.0), (r * 0.8, 0.0), (r, 0.003), (r, x1 - x0 - 0.003), (r * 0.8, x1 - x0),
                                 (0.0, x1 - x0)], mat, BOTTOM, 24, 6, 'x')
    lathe(m, 0.052, 0.102, 0.062, [(0.0, 0.0), (0.006, 0.0), (0.005, 0.004), (0.0, 0.006)], M_BULB, BOTTOM, 12, 8, 'z')
    # The tongue of paper: off the drum, out of the window, down and along the floor.
    path = [(cy + 0.0238, 0.066), (cy + 0.012, 0.086), (cy - 0.010, 0.092), (cy - 0.035, 0.093), (0.022, 0.095),
            (0.006, 0.104), (0.0035, 0.122), (0.0035, 0.142)]
    fine = []
    for i in range(len(path) - 1):
        for k in range(4):
            t = k / 4
            fine.append((path[i][0] * (1 - t) + path[i + 1][0] * t, path[i][1] * (1 - t) + path[i + 1][1] * t))
    fine.append(path[-1])
    rows = []
    for i, (y, z) in enumerate(fine):
        y0, z0 = fine[max(i - 1, 0)]
        y1, z1 = fine[min(i + 1, len(fine) - 1)]
        n = norm((0.0, z1 - z0, -(y1 - y0)))
        rows.append([m.vert(-0.020 + 0.058 * k / 6, y, z, n, M_PAPER, 7, BOTTOM) for k in range(7)])
    m.grid(rows, flip=True)
    return m


def shelf():
    """A shelf for one row of Sessions: the row's words stand on its front."""
    m = Mesh()
    ledge(m, -0.14, 0.945, LO, HI, -0.19, 0.0, 0.05, 0.014)
    return m


NICHE_CELLS = 4


def niche():
    """One row of the app wall: four alcoves, each with a steel foot, and the calm strip for the names under them."""
    m = Mesh()
    CANON[HI] = 0.25
    cell = 1.0 / NICHE_CELLS
    at = blend(LO, HI)
    for i in range(NICHE_CELLS):
        x0, cx = i * cell, (i + 0.5) * cell
        cy, rx, ry = 0.150, 0.100, 0.070
        holed_wall(m, cx, cy, rx, ry, 9.0, (x0, x0 + cell, 0.0, 0.25), 0.0, M_FRONT, at, 72, 7)
        outline = [superellipse(cx, cy, rx, ry, 9.0, math.tau * k / 72) for k in range(73)]
        inner = [superellipse(cx, cy, rx - 0.008, ry - 0.008, 9.0, math.tau * k / 72) for k in range(73)]
        rows = []
        for ring, z, s in ((outline, 0.0, 0.0), ([((a[0] * 2 + b[0]) / 3, (a[1] * 2 + b[1]) / 3)
                                                  for a, b in zip(outline, inner)], -0.004, 0.6), (inner, -0.012, 1.0),
                           (inner, -0.075, 1.0)):
            row = []
            for x, y in ring:
                dx, dy = (cx - x) / rx, (cy - y) / ry
                d = norm((dx ** 7, dy ** 7, 0.0))
                row.append(m.vert(x, y, z, (d[0] * s, d[1] * s, 1.0 - s * 0.9), M_FRONT if z > -0.008 else M_NICHE, 0,
                                  at(y)))
            rows.append(row)
        m.grid(rows)
        rows = []
        for j in range(9):
            y = cy - ry + 2 * ry * j / 8
            rows.append([m.vert(cx - rx + 2 * rx * k / 10, y, -0.074, (0, 0, 1), M_NICHE, 0, at(y)) for k in range(11)])
        m.grid(rows)
        floor = cy - ry + 0.008
        lathe(m, cx, floor, -0.038, [(0.0, 0.0), (0.062, 0.0), (0.064, 0.003), (0.064, 0.009), (0.060, 0.012),
                                     (0.0, 0.012)], M_STEEL, at(floor), 32)
    return m
