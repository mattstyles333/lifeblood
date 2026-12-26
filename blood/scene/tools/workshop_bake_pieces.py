"""The workshop, piece by piece, in the canonical layout of workshop_bake_geo."""
import math

from workshop_bake_geo import *  # noqa: F401,F403

FRONT_Z = 0.0
BACK_Z = -0.40


def Y(a):
    return CANON[a]


def blend(a, b):
    return lambda y: (a, b, min(max((y - Y(a)) / (Y(b) - Y(a)), 0.0), 1.0))


def ledge(m, x0, x1, ya, yb, z_back, z_front, round_end, bevel, mat=M_FRONT, top=M_DECK, step=0.045, part=0,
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


def plant_pot(m, x, z, anchor, floor, s, leaves, seed=0.0):
    """A pot, and a few broad leaves on bent stalks."""
    y = Y(floor) if anchor is None else anchor
    r, h = 0.050 * s, 0.082 * s
    lathe(m, x, y, z, [(0.0, 0.0), (r * 0.76, 0.0), (r * 0.82, 0.002), (r * 0.87, 0.006), (r, h - 0.006),
                       (r * 0.99, h - 0.001), (r * 0.95, h), (r * 0.90, h), (r * 0.86, h - 0.003), (r * 0.84, h - 0.014),
                       (0.0, h - 0.012)], M_POT, floor, 40)
    # Where each leaf goes: sideways, up, towards the eye, size.
    PLACES = [(-0.052, 0.075, 0.012, 1.0), (0.050, 0.062, 0.020, 0.95), (-0.010, 0.115, -0.012, 0.9),
              (0.026, 0.100, 0.006, 0.82), (-0.038, 0.035, 0.040, 0.78), (0.018, 0.030, 0.046, 0.72),
              (-0.018, 0.080, 0.030, 0.66), (0.055, 0.028, -0.006, 0.62)]
    for k, (dx, up, dz, size) in enumerate(PLACES[:leaves]):
        base = (x + dx * 0.12 * s, y + h - 0.014, z + dz * 0.12 * s)
        mid = (x + dx * 0.45 * s, y + h + up * s * 0.75, z + dz * 0.4 * s)
        tip = (x + dx * s * 0.8, y + h + up * s, z + dz * s * 0.8)
        tube(m, spline([(*base, floor), (*mid, floor), (*tip, floor)], 0.02), 0.0019 * s, M_LEAF, 6, 1, 0.03)
        way = 1 if dx > 0 else -1
        lean = (way * (0.55 + 0.25 * math.sin(k * 2.7 + seed)), -0.35 - 0.35 * math.sin(k * 1.9 + seed) ** 2, 0.35)
        leaf(m, tip, lean, (0.15 * -way, 0.55, 0.82), 0.078 * s * size, 0.058 * s * size, anchor=floor, curl=0.30)


def books(m, x, z, floor, n, w=0.095, y0=None):
    y = Y(floor) if y0 is None else y0
    for k in range(n):
        dx = [0.0, 0.006, -0.004, 0.003][k % 4]
        box(m, x - w / 2 + dx, x + w / 2 + dx, y + 0.0185 * k + 0.0005, y + 0.0185 * (k + 1), z - 0.035, z + 0.035,
            0.005, M_POT if k % 2 else M_WOOD, floor, 0.02)


def cable(m, points, clips=(), part=0):
    tube(m, spline(points, 0.022), 0.0068, M_CABLE, 8, part, 0.03, True)
    for x, y, z, anchor, axis in clips:
        lathe(m, x, y, z, [(0.0075, -0.0075), (0.0105, -0.0065), (0.0112, -0.004), (0.0112, 0.004), (0.0105, 0.0065),
                           (0.0075, 0.0075)], M_STEEL, anchor, 20, part, axis=axis)


# The window: its middle, half width, half height and how square. Mirrors `workshop_0.frag`.
WINDOW = (0.50, 0.43, 0.37, 2.7)


def home():
    """The building behind Home. Returns the far part and what stands in front of the pet."""
    m, fg = Mesh(), Mesh()
    z = BACK_Z
    # The back wall, and the round window in its top storey: a true circle, so all of it stands on the top floor.
    cx, rx, ry, p = WINDOW
    cy = Y(F0T) + ry + 0.004
    head = Y(F0T) + 1.05
    holed_wall(m, cx, cy, rx, ry, p, (-0.12, 1.12, Y(F0T), head), z, M_WALL, lambda y: F0T, 120, 6)
    ring_profile(m, cx, cy, rx, ry, p, [(-0.004, z - 0.01), (-0.004, z + 0.030), (-0.001, z + 0.034), (0.008, z + 0.035),
                                        (0.012, z + 0.031), (0.012, z + 0.012)], M_STEEL, lambda y: F0T, 96)
    ring_profile(m, cx, cy, rx, ry, p, [(0.012, z + 0.012), (0.020, z + 0.024), (0.036, z + 0.026), (0.050, z + 0.018),
                                        (0.058, z + 0.0)], M_WHITE, lambda y: F0T, 100)
    rows = []
    for j in range(25):
        y = -0.1 + (Y(F0T) + 0.1) * j / 24
        at = None
        for a, b in ((BOTTOM, F3B), (F3B, F3T), (F2B, F2T), (F2T, F1B), (F1B, F1T), (F1T, F0B), (F0B, F0T)):
            if Y(a) <= y <= Y(b) + 1e-6:
                at = blend(a, b)(y)
                break
        rows.append([m.vert(-0.12 + 1.24 * i / 44, y, z, (0, 0, 1), M_WALL, 0, at or BOTTOM) for i in range(9)])
    m.grid(rows)
    for x0, x1, y0, y1, a0, a1 in ((1.12, 2.7, -0.1, Y(F0T), BOTTOM, F0T), (1.12, 2.7, Y(F0T), head, F0T, F0T),
                                   (-0.12, 2.7, -2.6, -0.1, BOTTOM, BOTTOM)):
        rows = []
        for j in range(9):
            y = y0 + (y1 - y0) * j / 8
            at = BOTTOM if a0 == a1 else (a0, a1, min(max((y - Y(a0)) / (Y(a1) - Y(a0)), 0.0), 1.0))
            rows.append([m.vert(x0 + (x1 - x0) * i / 8, y, z, (0, 0, 1), M_WALL, 0, at) for i in range(9)])
        m.grid(rows)

    # Floors: the ledge under the time, the machines' shelf, the desk's floor, the plinth, the ground.
    ledge(m, -0.14, 1.17, F0B, F0T, z, 0.0, 0.05, 0.014)
    ledge(m, -0.14, 0.80, F1B, F1T, z, -0.004, 0.03, 0.012)
    ledge(m, -0.14, 1.17, F2B, F2T, z, 0.0, 0.15, 0.022)
    ledge(m, -0.14, 1.17, F3B, F3T, z, -0.028, 0.11, 0.008, top=M_WALL, anchors=None)
    # The ground at the foot, running on past the window's foot: no step or edge under the lower wall.
    rows = []
    for j in range(21):
        zz = z + (1.7 - z) * (j / 20) ** 1.5
        rows.append([m.vert(x, Y(F3B), zz, (0, 1, 0), M_DECK, 0, F3B)
                     for x in [-0.18 + 1.36 * i / 40 for i in range(41)] + [1.5, 1.9, 2.3, 2.7]])
    m.grid(rows, flip=True)

    # The alcove behind the desk, its wall lamp, and a soft step behind the machines.
    arch(m, -0.14, 0.80, F2T, F1B, 0.235, 0.775, 0.048, 0.12, -0.215, z + 0.002)
    lathe(m, 0.150, Y(F2T) + 0.255, -0.215, [(0.0, 0.028), (0.016, 0.025), (0.026, 0.015), (0.030, 0.0),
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
            None, 0.09, anchor_y=((F2T, F1T, max(i / steps - 0.01, 0.0)), (F2T, F1T, t)))
        box(m, x + 0.012, 1.14, Y(F2T), top - rise, z, zz - 0.06, 0.004, M_WALL, None, 0.2,
            anchor_y=(F2T, (F2T, F1T, i / steps)), skip=('-y', '-z', '+x'))
    # One sweep from a curl at its foot up and away to the right.
    def step_at(i, up):
        t = i / (steps - 1)
        return (0.805 + 0.010 * i + 0.0016 * i * i + 0.022, Y(F2T) + rise * (i + 1) + up, -0.095 - 0.022 * i + 0.02,
                (F2T, F1T, min(t * 0.92 + 0.08, 1.0)))
    foot, head = step_at(0, 0.10), step_at(10, 0.20)
    rail = [(foot[0] + 0.018, foot[1] - 0.030, foot[2] + 0.02, foot[3]), (foot[0] - 0.014, foot[1] - 0.006, foot[2] + 0.015, foot[3]),
            (foot[0] - 0.004, foot[1] + 0.040, foot[2], foot[3]), step_at(2, 0.155), step_at(4, 0.140), step_at(6, 0.135),
            step_at(8, 0.160), head, (1.16, head[1] + 0.11, head[2] - 0.02, F1T)]
    tube(m, spline(rail, 0.03), 0.0105, M_STEEL, 8, 0, 0.04, True)
    for i, up in ((0, 0.118), (4, 0.140), (7, 0.148), (10, 0.190)):
        p = step_at(i, up)
        tube(m, [(p[0], Y(F2T) + rise * (i + 1), p[2], (F2T, F1T, (i + 1) / steps)), p], 0.0060, M_STEEL, 6, 0, 0.3)

    # The lamp, books and pot on the top ledge.
    f = Y(F0T)
    lx, lz = 0.905, -0.11
    lathe(m, lx, f, lz, [(0.0, 0.0), (0.045, 0.0), (0.047, 0.003), (0.047, 0.009), (0.043, 0.013), (0.012, 0.016),
                         (0.0, 0.016)], M_STEEL, F0T, 32)
    lathe(m, lx, f, lz, [(0.0065, 0.014), (0.0052, 0.030), (0.0052, 0.158), (0.009, 0.166)], M_STEEL, F0T, 16, 10)
    lathe(m, lx, f, lz, [(0.070, 0.150), (0.078, 0.150), (0.0805, 0.154), (0.079, 0.162), (0.073, 0.180),
                         (0.062, 0.197), (0.046, 0.211), (0.026, 0.220), (0.010, 0.2235), (0.0, 0.224)], M_STEEL, F0T,
          40, 10)
    lathe(m, lx, f, lz, [(0.0, 0.124), (0.034, 0.127), (0.058, 0.137), (0.073, 0.150)], M_BULB, F0T, 28, 10)
    books(m, 0.795, -0.11, F0T, 3)
    plant_pot(m, 0.030, -0.12, None, F0T, 0.85, 11, 1.0)

    # The trailing vine down the left edge.
    top, bottom = Y(TOP) + 0.03, Y(F1T) + 0.05
    up = blend(F1T, TOP)
    vine = [(0.040 + 0.016 * math.sin(k * 2.1) - 0.020 * k / 8, top + (bottom - top) * k / 8, 0.030,
             up(top + (bottom - top) * k / 8)) for k in range(9)]
    tube(m, spline(vine, 0.03), 0.0024, M_LEAF, 6, 1, 0.04)
    for k in range(13):
        t = (k + 0.5) / 13
        i = min(int(t * 8), 7)
        p = add(vine[i][:3], mul(sub(vine[i + 1][:3], vine[i][:3]), t * 8 - i))
        side = 1.0 if k % 2 else -0.55
        size = (0.062 - 0.022 * t) * (1.0 + 0.14 * math.sin(k * 2.3))
        a = up(p[1])
        q = (p[0] + 0.016 * side, p[1] - 0.006, p[2] + 0.012 + 0.006 * (k % 3))
        tube(m, [(*p, a), (*q, a)], 0.0014, M_LEAF, 5, 1, 0.02)
        leaf(m, q, (side * 0.55, -0.85, 0.15 + 0.1 * math.sin(k)), (0.22 * side, 0.2, 1.0), size, size * 0.86,
             anchor=a, curl=0.20)
    for k, (dx, turn) in enumerate([(0.085, -0.5), (0.165, 0.45)]):
        p = (dx, Y(TOP) - 0.030 - 0.018 * k, 0.04)
        leaf(m, p, (turn, -0.8, 0.2), (0, 0.3, 1), 0.066, 0.056, anchor=TOP, curl=0.25)
    tube(m, spline([(-0.05, Y(TOP) + 0.01, 0.04, TOP), (0.09, Y(TOP) - 0.025, 0.04, TOP),
                    (0.17, Y(TOP) - 0.048, 0.04, TOP)], 0.03), 0.0024, M_LEAF, 6, 1, 0.04)

    # The plant beside the alcove.
    plant_pot(m, 0.092, -0.12, None, F2T, 1.40, 7, 0.4)

    # The desk, in front of him: a round-ended board on two steel drums.
    f = Y(F2T)
    top = f + 0.100
    slab(fg, 0.488, -0.055, 0.330, 0.074, top - 0.026, top, 0.009, M_FRONT, F2T)
    for x in (0.262, 0.714):
        lathe(fg, x, f, -0.058, [(0.0, 0.0), (0.043, 0.0), (0.046, 0.003), (0.046, 0.010), (0.043, 0.012),
                                 (0.043, 0.062), (0.046, 0.064), (0.046, 0.071), (0.043, 0.074)], M_STEEL, F2T, 24)
    for k, (dx, w) in enumerate(((0.0, 0.110), (0.007, 0.102))):
        box(fg, 0.262 + dx - w / 2, 0.262 + dx + w / 2, top + 0.019 * k + 0.0008, top + 0.019 * (k + 1), -0.093, -0.018,
            0.0045, M_POT if k else M_PAPER, F2T, 0.03)
    cup = top + 0.038
    lathe(fg, 0.262, cup, -0.055, [(0.0, 0.0), (0.022, 0.0), (0.025, 0.004), (0.026, 0.046), (0.0245, 0.049),
                                   (0.022, 0.049), (0.021, 0.046), (0.021, 0.010), (0.0, 0.010)], M_WHITE, F2T, 32)
    tube(fg, spline([(0.286, cup + 0.039, -0.055, F2T), (0.300, cup + 0.037, -0.055, F2T),
                     (0.304, cup + 0.025, -0.055, F2T), (0.297, cup + 0.013, -0.055, F2T),
                     (0.285, cup + 0.012, -0.055, F2T)], 0.008), 0.0038, M_WHITE, 8)
    # The laptop, its back to us, the lid leaning away.
    box(fg, 0.490, 0.648, top, top + 0.007, -0.092, 0.012, 0.003, M_WHITE, F2T, 0.08)
    tube(fg, [(0.512, top + 0.012, -0.070, F2T), (0.650, top + 0.012, -0.070, F2T)], 0.0062, M_STEEL, 8, 0, 0.2, True)
    start = len(fg.v)
    box(fg, 0.522, 0.648, top + 0.006, top + 0.086, -0.079, -0.072, 0.0032, M_LAPTOP, F2T, 0.03)
    for v in fg.v[start:]:
        lift = v[5] + Y(v[2]) - (top + 0.006)
        v[1] -= lift * 0.24
        v[0] += lift * 0.08
    # The one red button, on a steel base.
    bx = 0.736
    lathe(fg, bx, top, -0.050, [(0.0, 0.0), (0.048, 0.0), (0.050, 0.003), (0.050, 0.019), (0.048, 0.023),
                                (0.038, 0.024), (0.0365, 0.021)], M_STEEL, F2T, 32)
    lathe(fg, bx, top, -0.050, [(0.035, 0.018), (0.035, 0.040), (0.033, 0.045), (0.028, 0.047), (0.0, 0.049)], M_RED,
          F2T, 32)
    lathe(fg, bx + 0.049, top + 0.012, -0.050, [(0.0, 0.0), (0.010, 0.0), (0.010, 0.015), (0.0085, 0.018), (0.0, 0.019)],
          M_STEEL, F2T, 20, axis='x')

    # The one red cable, from the lamp through every floor to the button and down to the words' button.
    f0, f1, f2 = Y(F0T) + 0.0075, Y(F1T) + 0.0075, Y(F2T) + 0.0075
    cable(m, [(0.905, f0 + 0.004, -0.10, F0T), (0.928, f0, -0.050, F0T), (0.916, f0 - 0.004, 0.006, F0T),
              (0.908, Y(F0B) + 0.012, 0.010, F0B), (0.880, Y(F0B) - 0.034, -0.020, F0B),
              (0.790, Y(F0B) - 0.048, -0.130, F0B), (0.722, Y(F0B) - 0.070, -0.300, F0B),
              (0.700, Y(F0B) - 0.130, -0.385, F0B), (0.700, f1 + 0.050, -0.375, F1T), (0.716, f1, -0.270, F1T),
              (0.760, f1, -0.130, F1T), (0.780, f1 - 0.003, -0.020, F1T), (0.780, f1 - 0.020, 0.008, F1T),
              (0.780, Y(F1B) - 0.010, 0.006, F1B), (0.784, Y(F1B) - 0.050, -0.060, F1B),
              (0.792, f2 + 0.070, -0.170, F2T), (0.795, f2 + 0.004, -0.150, F2T), (0.820, f2, -0.100, F2T)],
          [(0.800, Y(F0B) - 0.047, -0.120, F0B, 'x'), (0.780, Y(F1B) + 0.012, 0.008, F1B, 'y')])
    # And along the machines' shelf, behind them, to each in turn.
    cable(m, [(-0.12, f1, -0.19, F1T), (0.20, f1, -0.19, F1T), (0.34, f1, -0.150, F1T), (0.46, f1, -0.19, F1T),
              (0.70, f1, -0.215, F1T), (0.716, f1, -0.270, F1T)])
    # From the button, over the desk's end, to the floor.
    y = top + 0.012
    cable(fg, [(0.803, y, -0.050, F2T), (0.832, y - 0.004, -0.048, F2T), (0.858, y - 0.040, -0.040, F2T),
               (0.868, f2 + 0.014, -0.030, F2T), (0.878, f2, 0.000, F2T), (0.885, f2 - 0.012, 0.014, F2T),
               (0.885, Y(F2B) + 0.010, 0.014, F2B)],
          [(0.885, Y(F2T) - 0.050, 0.015, (F2T, F2B, 0.5), 'y')])
    # The end that goes to the words' button (part 9): it follows the button, or ducks behind the floor.
    tail = [(0.885, Y(F2B) + 0.012, 0.014, F2B), (0.884, Y(F2B) - 0.040, -0.004, F2B),
            (0.874, Y(F2B) - 0.100, -0.012, F2B), (0.872, Y(BTN) + 0.060, -0.012, BTN),
            (0.868, Y(BTN) + 0.022, -0.012, BTN), (0.845, Y(BTN) + 0.001, -0.014, BTN), (0.800, Y(BTN), -0.020, BTN)]
    cable(m, tail, [(0.872, Y(BTN) + 0.075, -0.012, BTN, 'y')], part=9)
    return m, fg


def machine_body(m, w=0.168, h=0.122):
    """The white case they share: feet, a rounded body, a dark window in its face, a knob and vents."""
    for x in (-w * 0.33, w * 0.33):
        for z in (-0.04, 0.035):
            lathe(m, x, 0.0, z, [(0.0, 0.0), (0.012, 0.0), (0.013, 0.012), (0.0, 0.012)], M_STEEL, BOTTOM, 8)
    box(m, -w / 2, w / 2, 0.010, 0.010 + h, -0.058, 0.058, 0.030, M_WHITE, BOTTOM, 0.05)
    # The window: a dark plate with a rounded white rim standing proud of it.
    cx, cy, rx, ry = 0.010, 0.010 + h * 0.56, w * 0.33, h * 0.30
    path = [(cx + px, cy + py) for px, py in
            (superellipse(0, 0, rx, ry, 5, math.tau * k / 24) for k in range(25))]
    rows = [[m.vert(cx, cy, 0.0595, (0, 0, 1), M_GLASS, 0, BOTTOM) for _ in path],
            [m.vert(x, y, 0.0595, (0, 0, 1), M_GLASS, 0, BOTTOM) for x, y in path]]
    m.grid(rows)
    tube(m, [(x, y, 0.062, BOTTOM) for x, y in path], 0.0072, M_WHITE, 7, 0, 0.05)
    tube(m, [(cx + (x - cx) * 0.87, cy + (y - cy) * 0.82, 0.0615, BOTTOM) for x, y in path], 0.0022, M_STEEL, 5, 0, 0.05)
    lathe(m, -w * 0.27, 0.030, 0.058, [(0.0, 0.0), (0.011, 0.0), (0.011, 0.006), (0.008, 0.010), (0.0, 0.010)],
          M_STEEL, BOTTOM, 12, axis='z')
    for k in range(3):
        box(m, -w / 2 - 0.0008, -w / 2 + 0.004, 0.080 + k * 0.009, 0.084 + k * 0.009, 0.0, 0.030, 0.0012, M_DARK,
            BOTTOM, 0.05)


def gear(m, cx, cy, z, r, teeth, part):
    """A toothed wheel facing the room; it turns about its own middle."""
    n = teeth * 4
    rows = []
    for radius, zz, nz in ((0.0, z + 0.007, 1.0), (r * 0.34, z + 0.007, 1.0), (r * 0.40, z + 0.003, 0.7),
                           (r * 0.74, z + 0.003, 1.0), (r * 0.80, z + 0.006, 0.7), (1.0, z + 0.006, 1.0),
                           (1.0, z - 0.002, 0.0)):
        row = []
        for k in range(n + 1):
            a = math.tau * k / n
            tooth = r * (1.0 if (k % 4) in (1, 2) else 0.84)
            rr = tooth if radius == 1.0 else radius
            normal = (math.cos(a) * (1 - nz), math.sin(a) * (1 - nz), nz)
            row.append(m.vert(cx + math.cos(a) * rr, cy + math.sin(a) * rr, zz, normal, M_STEEL, part, BOTTOM))
        rows.append(row)
    m.grid(rows)


def bar(m, a, b, r, part, mat=M_WHITE):
    tube(m, [(*a, BOTTOM), (*b, BOTTOM)], r, mat, 6, part, 0.025, True)
    for p in (a, b):
        lathe(m, p[0], p[1], p[2] - r * 1.25, [(0.0, 0.0), (r * 1.35, 0.0), (r * 1.35, r * 2.5), (0.0, r * 2.5)],
              M_STEEL, BOTTOM, 8, part, axis='z')


# Where the arm's joints are, from the machine's foot. Mirrors `shaders/workshop_0.vert`.
SHOULDER = (0.094, 0.098, 0.020)
ELBOW = (0.140, 0.140, 0.020)
HAND = (0.168, 0.084, 0.020)


def gears_machine():
    m = Mesh()
    machine_body(m)
    gear(m, -0.008, 0.079, 0.0605, 0.028, 15, 2)
    gear(m, 0.033, 0.069, 0.0605, 0.019, 10, 3)
    for gx, gy, gr, part in ((-0.008, 0.079, 0.028, 2), (0.033, 0.069, 0.019, 3)):
        lathe(m, gx, gy, 0.066, [(0.0, 0.006), (gr * 0.13, 0.005), (gr * 0.17, 0.0)][::-1], M_STEEL, BOTTOM, 8, part, 'z')
        for k in range(3):
            a = math.tau * k / 3
            tube(m, [(gx, gy, 0.0665, BOTTOM), (gx + math.cos(a) * gr * 0.72, gy + math.sin(a) * gr * 0.72, 0.0665, BOTTOM)],
                 0.0018, M_STEEL, 6, part, 0.05)
    lathe(m, 0.050, 0.098, 0.060, [(0.0, 0.0), (0.006, 0.0), (0.005, 0.004), (0.0, 0.006)], M_BULB, BOTTOM, 8, 8, 'z')
    # A rail with a stack of work on it, and the arm over it.
    tube(m, [(0.084, 0.030, 0.02, BOTTOM), (0.215, 0.030, 0.02, BOTTOM)], 0.009, M_STEEL, 6, 0, 0.05, True)
    lathe(m, 0.208, 0.0, 0.02, [(0.009, 0.0), (0.006, 0.006), (0.006, 0.028)], M_STEEL, BOTTOM, 8)
    for k in range(3):
        box(m, 0.142 + 0.002 * (k % 2), 0.194 + 0.002 * (k % 2), 0.040 + 0.0125 * k, 0.052 + 0.0125 * k, -0.006, 0.046,
            0.003, M_PAPER, BOTTOM, 0.05)
    bar(m, SHOULDER, ELBOW, 0.0065, 4)
    bar(m, ELBOW, HAND, 0.0055, 5)
    lathe(m, HAND[0], HAND[1] - 0.004, HAND[2], [(0.010, -0.006), (0.010, 0.002), (0.0, 0.004)], M_STEEL, BOTTOM, 8, 5)
    return m


def drum_machine():
    m = Mesh()
    machine_body(m)
    cy = 0.090
    for x0, x1, r, mat in ((-0.044, -0.030, 0.019, M_STEEL), (-0.030, 0.048, 0.0235, M_PAPER),
                           (0.048, 0.062, 0.019, M_STEEL)):
        lathe(m, x0, cy, 0.064, [(0.0, 0.0), (r * 0.8, 0.0), (r, 0.003), (r, x1 - x0 - 0.003), (r * 0.8, x1 - x0),
                                 (0.0, x1 - x0)], mat, BOTTOM, 12, 6, 'x')
    lathe(m, 0.052, 0.102, 0.062, [(0.0, 0.0), (0.006, 0.0), (0.005, 0.004), (0.0, 0.006)], M_BULB, BOTTOM, 8, 8, 'z')
    # The tongue of paper: off the drum, out of the window, down and along the floor.
    path = [(cy + 0.0238, 0.066), (cy + 0.012, 0.086), (cy - 0.010, 0.092), (cy - 0.035, 0.093), (0.022, 0.095),
            (0.006, 0.104), (0.0035, 0.122), (0.0045, 0.140), (0.010, 0.151), (0.019, 0.153)]
    fine = []
    for i in range(len(path) - 1):
        for k in range(2):
            t = k / 2
            fine.append((path[i][0] * (1 - t) + path[i + 1][0] * t, path[i][1] * (1 - t) + path[i + 1][1] * t))
    fine.append(path[-1])
    rows = []
    for i, (y, z) in enumerate(fine):
        y0, z0 = fine[max(i - 1, 0)]
        y1, z1 = fine[min(i + 1, len(fine) - 1)]
        n = norm((0.0, z1 - z0, -(y1 - y0)))
        rows.append([m.vert(-0.020 + 0.058 * k / 3, y, z, n, M_PAPER, 7, BOTTOM) for k in range(4)])
    m.grid(rows, flip=True)
    return m


def shelf():
    """A shelf for one row of Sessions: the row's words stand on its front."""
    m = Mesh()
    ledge(m, -0.14, 0.945, LO, HI, -0.19, 0.0, 0.05, 0.014, step=0.3)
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
        holed_wall(m, cx, cy, rx, ry, 9.0, (x0, x0 + cell, 0.0, 0.25), 0.0, M_FRONT, at, 40, 2)
        outline = [superellipse(cx, cy, rx, ry, 9.0, math.tau * k / 40) for k in range(41)]
        inner = [superellipse(cx, cy, rx - 0.008, ry - 0.008, 9.0, math.tau * k / 40) for k in range(41)]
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
                                     (0.0, 0.012)], M_STEEL, at(floor), 16)
    return m
