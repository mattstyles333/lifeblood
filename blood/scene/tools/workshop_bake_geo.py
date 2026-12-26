"""Workshop's own geometry. Every vertex says where it stands: x and z in window widths, and its height as
mix(Y[a], Y[b], t) + dy, where Y are the anchors the interface's floors give at run time. Nothing here imports Blender."""
import math

# Anchors: heights the running scene fills in (workshop.blood `anchors` mirrors this order).
BOTTOM, TOP, F0T, F0B, F1T, F1B, F2T, F2B, F3T, F3B, BTN, LO, HI = range(13)  # LO, HI: the foot and head of a drawn-again piece
W = 1.0
H = 2340.0 / 1080.0


def v_of(v):  # window fraction from the top -> world height
    return (1.0 - v) * H


# The layout the light is baked in, from the picture: floor fronts as fractions from the top.
CANON = {
    BOTTOM: 0.0, TOP: H,
    F0T: v_of(0.205), F0B: v_of(0.250),
    F1T: v_of(0.365), F1B: v_of(0.402),
    F2T: v_of(0.605), F2B: v_of(0.680),
    F3T: v_of(0.680), F3B: v_of(0.890),
    BTN: v_of(0.815),
    LO: 0.0, HI: 0.10,
}

# Materials.
(M_WALL, M_FRONT, M_DECK, M_STEEL, M_CABLE, M_RED, M_GLASS, M_LEAF, M_WHITE, M_BULB, M_POT, M_PAPER, M_NICHE, M_LAPTOP,
 M_WOOD, M_DARK) = range(16)

ALBEDO = {
    M_WALL: (0.66, 0.58, 0.49), M_FRONT: (0.76, 0.69, 0.60), M_DECK: (0.66, 0.575, 0.47), M_STEEL: (0.50, 0.47, 0.43),
    M_CABLE: (0.58, 0.008, 0.018), M_RED: (0.62, 0.008, 0.022), M_GLASS: (0.03, 0.027, 0.024),
    M_LEAF: (0.085, 0.20, 0.022), M_WHITE: (0.78, 0.73, 0.65), M_BULB: (1.0, 0.78, 0.45), M_POT: (0.72, 0.65, 0.55),
    M_PAPER: (0.82, 0.76, 0.66), M_NICHE: (0.45, 0.39, 0.32), M_LAPTOP: (0.58, 0.55, 0.50), M_WOOD: (0.68, 0.57, 0.43),
    M_DARK: (0.09, 0.08, 0.07),
}

class Mesh:
    def __init__(self):
        self.v = []  # [x, z, a, b, t, dy, nx, ny, nz, mat, part]
        self.tri = []
        self.grids = []  # (first, step along a row, step between rows, columns, rows, flip)
        self.loose = []  # triangles that are not of a grid
        self.piece = 0

    def y(self, i):
        v = self.v[i]
        return CANON[v[2]] * (1 - v[4]) + CANON[v[3]] * v[4] + v[5]

    def pos(self, i):
        v = self.v[i]
        return (v[0], self.y(i), v[1])

    def vert(self, x, y, z, n, mat, part=0, anchor=None):
        """`y` is in the canonical layout; `anchor` is a, or (a, b, t)."""
        if anchor is None:
            anchor = BOTTOM
        if isinstance(anchor, int):
            anchor = (anchor, anchor, 0.0)
        a, b, t = anchor
        dy = y - (CANON[a] * (1 - t) + CANON[b] * t)
        length = math.sqrt(sum(c * c for c in n)) or 1.0
        self.v.append([x, z, a, b, t, dy, n[0] / length, n[1] / length, n[2] / length, mat, part])
        return len(self.v) - 1

    def quad(self, a, b, c, d):  # counter-clockwise seen from outside
        self.tri.append((a, b, c))
        self.tri.append((a, c, d))

    def fan(self, a, b, c):
        self.tri.append((a, b, c))
        self.loose.append((a, b, c))

    def facing(self, rows):
        total = 0.0
        for j in range(len(rows) - 1):
            for i in range(len(rows[0]) - 1):
                a, b, c, d = rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]
                p = [self.pos(k) for k in (a, b, c, d)]
                face = cross(sub(p[2], p[0]), sub(p[3], p[1]))
                n = [sum(self.v[k][6 + q] for k in (a, b, c, d)) for q in range(3)]
                total += sum(x * y for x, y in zip(face, n))
        return total

    def grid(self, rows, flip=False):
        first, cols = rows[0][0], len(rows[0])
        along = rows[0][1] - first
        down = rows[1][0] - first
        assert all(rows[j][i] == first + j * down + i * along for j in range(len(rows)) for i in range(cols))
        flip = self.facing(rows) < 0  # the normals say which side is out; the winding follows them
        self.grids.append((first, along, down, cols, len(rows), int(flip)))
        for j in range(len(rows) - 1):
            r0, r1 = rows[j], rows[j + 1]
            for i in range(len(r0) - 1):
                if flip:
                    self.quad(r0[i], r1[i], r1[i + 1], r0[i + 1])
                else:
                    self.quad(r0[i], r0[i + 1], r1[i + 1], r1[i])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    n = math.sqrt(sum(c * c for c in a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def stations(lo, hi, r, step, bevel=3):
    """Grid lines along one side of a rounded box: a few across each rounded edge, `step` apart between."""
    out = [lo + r * (1 - math.cos(math.pi / 2 * k / bevel)) for k in range(bevel)] if r > 0 else []
    inner = max(hi - lo - 2 * r, 0.0)
    n = max(1, int(math.ceil(inner / step)))
    out += [lo + r + inner * k / n for k in range(n + 1)]
    out += [hi - r * (1 - math.cos(math.pi / 2 * k / bevel)) for k in range(bevel - 1, -1, -1)] if r > 0 else []
    return out


def box(m, x0, x1, y0, y1, z0, z1, r, mat, anchor=None, step=0.05, part=0, skip=(), top_mat=None, anchor_y=None,
        round_x=None):
    """A box with rounded edges. `skip` names faces left out ('-x', '+x', '-y', '+y', '-z', '+z'). `anchor_y` is
    (lower, upper) anchors: heights below the middle follow the first, above it the second."""
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
    lines = [stations(x0, x1, r, step), stations(y0, y1, r, step), stations(z0, z1, r, step)]
    lo, hi = (x0, y0, z0), (x1, y1, z1)

    def place(p):
        core = [min(max(p[k], lo[k] + r), hi[k] - r) for k in range(3)]
        d = [p[k] - core[k] for k in range(3)]
        length = math.sqrt(sum(c * c for c in d))
        if length < 1e-9:
            return p, None
        return [core[k] + d[k] / length * r for k in range(3)], [c / length for c in d]

    mid = (y0 + y1) / 2
    for axis, sign, u_axis, v_axis in ((0, -1, 2, 1), (0, 1, 1, 2), (1, -1, 0, 2), (1, 1, 2, 0), (2, -1, 1, 0), (2, 1, 0, 1)):
        name = ('-' if sign < 0 else '+') + 'xyz'[axis]
        if name in skip:
            continue
        rows = []
        for v in lines[v_axis]:
            row = []
            for u in lines[u_axis]:
                p = [0.0, 0.0, 0.0]
                p[axis] = hi[axis] if sign > 0 else lo[axis]
                p[u_axis] = u
                p[v_axis] = v
                q, n = place(p)
                if n is None:
                    n = [0.0, 0.0, 0.0]
                    n[axis] = sign
                material = top_mat if top_mat is not None and n[1] > 0.75 else mat
                a = anchor
                if anchor_y is not None:
                    a = anchor_y[0] if p[1] < mid else anchor_y[1]
                row.append(m.vert(q[0], q[1], q[2], n, material, part, a))
            rows.append(row)
        m.grid(rows)


def lathe(m, cx, cy, cz, profile, mat, anchor=None, seg=28, part=0, axis='y'):
    """Turns a profile of (radius, along) points about an axis. A point twice in a row makes a hard edge."""
    pts = []
    for i, (r, h) in enumerate(profile):
        pts.append((r, h))
    normals = []
    for i, (r, h) in enumerate(pts):
        near = []
        for j, k in ((i - 1, i), (i, i + 1)):
            if j >= 0 and k < len(pts):
                dr, dh = pts[k][0] - pts[j][0], pts[k][1] - pts[j][1]
                length = math.hypot(dr, dh)
                if length > 1e-9:
                    near.append((dh / length, -dr / length))
        n = (sum(c[0] for c in near), sum(c[1] for c in near))
        length = math.hypot(*n) or 1.0
        normals.append((n[0] / length, n[1] / length))
    rows = []
    for (r, h), (nr, nh) in zip(pts, normals):
        row = []
        for s in range(seg + 1):
            a = math.tau * s / seg
            c, sn = math.cos(a), math.sin(a)
            if axis == 'y':
                p, n = (cx + r * sn, cy + h, cz + r * c), (nr * sn, nh, nr * c)
            elif axis == 'z':
                p, n = (cx + r * c, cy + r * sn, cz + h), (nr * c, nr * sn, nh)
            else:  # x
                p, n = (cx + h, cy + r * c, cz + r * sn), (nh, nr * c, nr * sn)
            row.append(m.vert(p[0], p[1], p[2], n, mat, part, anchor))
        rows.append(row)
    m.grid(rows)


def round_path(points, radius, steps=6):
    """A polyline with its corners rounded. Each point is (x, y, z, anchor)."""
    out = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = points[i - 1], points[i], points[i + 1]
        d0, d1 = sub(a[:3], b[:3]), sub(c[:3], b[:3])
        l0, l1 = math.sqrt(sum(v * v for v in d0)), math.sqrt(sum(v * v for v in d1))
        r = min(radius, l0 * 0.45, l1 * 0.45)
        p0, p1 = add(b[:3], mul(d0, r / l0)), add(b[:3], mul(d1, r / l1))
        for k in range(steps + 1):
            t = k / steps
            p = add(add(mul(p0, (1 - t) * (1 - t)), mul(b[:3], 2 * t * (1 - t))), mul(p1, t * t))
            out.append((p[0], p[1], p[2], b[3]))
    out.append(points[-1])
    return out


def tube(m, points, radius, mat, seg=10, part=0, step=0.04, caps=False):
    """A round bar along (x, y, z, anchor) points. Between two points of different anchors the height is shared."""
    path = []
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        d = sub(b[:3], a[:3])
        length = math.sqrt(sum(v * v for v in d))
        n = max(1, int(math.ceil(length / step)))
        for k in range(n):
            t = k / n
            p = add(a[:3], mul(d, t))
            if a[3] == b[3]:
                anchor = a[3]
            else:
                pa = a[3] if isinstance(a[3], int) else a[3][0]
                pb = b[3] if isinstance(b[3], int) else b[3][0]
                anchor = (pa, pb, t)
            path.append((p[0], p[1], p[2], anchor))
    path.append(points[-1])
    rows, side = [], None
    for i, p in enumerate(path):
        ahead = norm(sub(path[min(i + 1, len(path) - 1)][:3], path[max(i - 1, 0)][:3]))
        if side is None:
            side = norm(cross(ahead, (0, 0, 1) if abs(ahead[2]) < 0.9 else (1, 0, 0)))
        side = norm(sub(side, mul(ahead, sum(x * y for x, y in zip(side, ahead)))))
        other = cross(ahead, side)
        row = []
        for s in range(seg + 1):
            a = math.tau * s / seg
            n = add(mul(side, math.cos(a)), mul(other, math.sin(a)))
            q = add(p[:3], mul(n, radius))
            row.append(m.vert(q[0], q[1], q[2], n, mat, part, p[3]))
        rows.append(row)
    m.grid(rows)
    if caps:
        for row, p, way in ((rows[0], path[0], -1), (rows[-1], path[-1], 1)):
            ahead = norm(sub(path[min(1, len(path) - 1)][:3], path[0][:3]) if way < 0 else sub(path[-1][:3], path[-2][:3]))
            n = mul(ahead, way)
            c = m.vert(p[0], p[1], p[2], n, mat, part, p[3])
            ring = [m.vert(*m.pos(i), n, mat, part, p[3]) for i in row]
            for i in range(len(ring) - 1):
                if way < 0:
                    m.fan(c, ring[i + 1], ring[i])
                else:
                    m.fan(c, ring[i], ring[i + 1])


def superellipse(cx, cy, rx, ry, power, t):
    c, s = math.cos(t), math.sin(t)
    return (cx + rx * math.copysign(abs(c) ** (2 / power), c), cy + ry * math.copysign(abs(s) ** (2 / power), s))


def ray_rect(cx, cy, dx, dy, x0, x1, y0, y1):
    """Where the ray from (cx, cy) leaves the rectangle."""
    far = 1e9
    if dx > 1e-9:
        far = min(far, (x1 - cx) / dx)
    if dx < -1e-9:
        far = min(far, (x0 - cx) / dx)
    if dy > 1e-9:
        far = min(far, (y1 - cy) / dy)
    if dy < -1e-9:
        far = min(far, (y0 - cy) / dy)
    return (cx + dx * far, cy + dy * far)


def holed_wall(m, cx, cy, rx, ry, power, rect, z, mat, anchor_of, seg=96, rings=18, part=0):
    """A flat wall with a soft round opening: rings from the opening's edge out to the rectangle's."""
    x0, x1, y0, y1 = rect
    corners = [math.atan2(y - cy, x - cx) % math.tau for x in (x0, x1) for y in (y0, y1)]
    angles = sorted([math.tau * k / seg for k in range(seg)] + corners)
    angles.append(angles[0] + math.tau)
    rows = [[] for _ in range(rings + 1)]
    for a in angles:
        t = a
        # The opening's point in this direction.
        dx, dy = math.cos(a), math.sin(a)
        k = (abs(dx / rx) ** power + abs(dy / ry) ** power) ** (-1 / power)
        inner = (cx + dx * k, cy + dy * k)
        outer = ray_rect(cx, cy, dx, dy, x0, x1, y0, y1)
        for j in range(rings + 1):
            f = (j / rings) ** 1.6
            x, y = inner[0] + (outer[0] - inner[0]) * f, inner[1] + (outer[1] - inner[1]) * f
            rows[j].append(m.vert(x, y, z, (0, 0, 1), mat, part, anchor_of(y)))
    m.grid(rows, flip=True)


def ring_profile(m, cx, cy, rx, ry, power, profile, mat, anchor_of, seg=120, part=0):
    """Sweeps a profile of (outward, z) points round a superellipse: a window's frame."""
    path = []
    for k in range(seg + 1):
        a = math.tau * k / seg
        dx, dy = math.cos(a), math.sin(a)
        s = (abs(dx / rx) ** power + abs(dy / ry) ** power) ** (-1 / power)
        path.append((cx + dx * s, cy + dy * s))
    out_n = []
    for k in range(seg + 1):
        p0, p1 = path[(k - 1) % seg], path[(k + 1) % seg]
        tx, ty = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(tx, ty)
        out_n.append((ty / length, -tx / length))
    rows = []
    for i, (o, z) in enumerate(profile):
        near = []
        for j, k in ((i - 1, i), (i, i + 1)):
            if j >= 0 and k < len(profile):
                do, dz = profile[k][0] - profile[j][0], profile[k][1] - profile[j][1]
                length = math.hypot(do, dz)
                if length > 1e-9:
                    near.append((dz / length, -do / length))
        no, nz = sum(c[0] for c in near), sum(c[1] for c in near)
        length = math.hypot(no, nz) or 1.0
        no, nz = no / length, nz / length
        # The profile runs from the opening outwards, facing the room.
        no, nz = -no, -nz
        row = []
        for (x, y), (ox, oy) in zip(path, out_n):
            px, py = x + ox * o, y + oy * o
            row.append(m.vert(px, py, z, (ox * no, oy * no, nz), mat, part, anchor_of(py)))
        rows.append(row)
    m.grid(rows)


def leaf(m, base, tip_dir, up, length, width, mat=M_LEAF, anchor=None, part=1, curl=0.35):
    """A broad leaf from its stem, bent along its length and folded a little at the rib. Both sides."""
    d = norm(tip_dir)
    side = norm(cross(d, up))
    n = norm(cross(side, d))
    for way in (1, -1):
        rows = []
        for j in range(8):
            t = j / 7
            # Broad shoulders close to the stem, drawn out to a point.
            wide = width * (1.0 - t) ** 0.8 * min(t * 5 + 0.55, 1.0) * (1 + 0.9 * t * (1 - t))
            spine = add(add(base, mul(d, length * t)), mul(n, -curl * length * t * t + way * 0.0002))
            row = []
            for i in range(5):
                s = i / 4 * 2 - 1
                p = add(add(spine, mul(side, s * wide * 0.52)), mul(n, abs(s) * wide * 0.20))
                p = add(p, mul(d, -length * 0.11 * s * s * (1 - t) ** 3))
                nn = norm(add(add(n, mul(side, -s * 0.45)), mul(d, curl * t * 1.4)))
                row.append(m.vert(p[0], p[1], p[2], mul(nn, way), mat, part, anchor))
            rows.append(row)
        m.grid(rows)
