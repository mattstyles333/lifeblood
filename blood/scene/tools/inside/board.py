"""The Inside theme's mainboard, modelled here and nowhere else: no scan, photograph or picture goes in.

Places are art pixels of a 1080 x 1440 frame, y down, 30 to the millimetre (so the frame is 36 x 48 mm and every part
has its true size). 1 Blender unit is 1 mm, the solder mask's face is z = 0.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ART_W, ART_H = 1080, 1440
PX = 30.0
# Where the time stands (art px): no part may enter it. The gold variant covers it.
DIGITS = (112, 582, 968, 862)
# The camera's window on the board (art px): what is baked, at ZOOM texture px to an art px. Parts run off it.
ZOOM = 1.2
WIN = (90, 70)
GOLD_ROWS = (580, 980)  # texture rows the plating's light is kept for
# Live things, art px. The shader and the stage know the same numbers (pack.py writes them out).
LENSES = [(150, 196, 72), (322, 198, 42)]  # x, y, radius of the glass
LED = (800, 966)
# The long runs light travels, start to end, in the order the shader and inside.blood number them (GROUPS in pack.py).
# None enters a figure's cell: they go above the time, under it, or through the gaps between figures and the colon.
ROUTES = {
    # a message: the antenna's clip, down the right, over the time, down beside the colon, into the processor
    'antenna': [(930, 134), (930, 152), (914, 168), (914, 336), (934, 356), (934, 414), (914, 434), (914, 546),
                (890, 570), (600, 570), (575, 595), (575, 918)],
    # processor <-> memory, one run for each working agent
    'mem1': [(528, 920), (528, 900), (512, 884), (204, 884), (188, 900), (188, 990), (210, 1012)],
    'mem2': [(552, 920), (552, 882), (538, 868), (324, 868), (309, 853), (309, 556), (291, 538)],
    'mem3': [(720, 920), (720, 890), (736, 874), (756, 874), (771, 859), (771, 590), (771, 556), (740, 526)],
    # the supply: up out of the dark at the foot to the battery's connector
    'power': [(448, 1215), (448, 960), (448, 872), (464, 856), (490, 856), (506, 840), (506, 560), (536, 530),
              (562, 502)],
    # the audio codec and what it drives, round the left
    'audio': [(424, 492), (424, 536), (404, 556), (122, 556), (104, 574), (104, 880), (140, 916), (208, 950)],
}
PET_STANDS = (955, 1072)


def mm(px, py):
    return ((px - ART_W / 2) / PX, (ART_H / 2 - py) / PX)


def linked(obj):
    bpy.context.collection.objects.link(obj)
    return obj


# ---- textures of our own

def image(name, rgb):
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True)
    im.colorspace_settings.name = 'Non-Color'
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = rgb if rgb.ndim == 3 else rgb[..., None]
    im.pixels.foreach_set(px[::-1].ravel())
    im.pack()
    return im


def smooth_noise(rng, w, h, cell):
    gw, gh = w // cell + 3, h // cell + 3
    g = rng.random((gh, gw), dtype=np.float32)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32) / cell
    xi, yi = x.astype(int), y.astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    return (g[yi, xi] * (1 - fx) * (1 - fy) + g[yi, xi + 1] * fx * (1 - fy)
            + g[yi + 1, xi] * (1 - fx) * fy + g[yi + 1, xi + 1] * fx * fy)


def grime(rng):
    """What handling leaves, over the whole frame: two thumb prints, smears and hair scratches. 0 clean, 1 marked."""
    w, h = ART_W, ART_H
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    out = np.zeros((h, w), np.float32)
    warp = smooth_noise(rng, w, h, 45) * 26 + smooth_noise(rng, w, h, 13) * 9
    for cx, cy, a, b, turn in ((590, 1010, 105, 140, 0.5), (900, 330, 90, 120, -0.7), (330, 1200, 100, 130, 1.1)):
        u = (x - cx) * math.cos(turn) + (y - cy) * math.sin(turn)
        v = -(x - cx) * math.sin(turn) + (y - cy) * math.cos(turn)
        r = np.hypot(u / a, v / b)
        ridge = 0.5 + 0.5 * np.sin(np.hypot(u, v * 0.75) * 0.95 + warp)
        out = np.maximum(out, np.clip(1.25 - r * r * 1.25, 0, 1) * (ridge ** 2) * 0.55 * smooth_noise(rng, w, h, 35) * 2 * np.clip(smooth_noise(rng, w, h, 70) * 2 - 0.3, 0, 1))
    out += np.clip(smooth_noise(rng, w, h, 90) - 0.55, 0, 1) * 0.9 * smooth_noise(rng, w, h, 7)
    for _ in range(520):
        px, py, ang = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(0, math.pi)
        t = np.arange(int(rng.uniform(6, 60)))
        xs, ys = (px + t * math.cos(ang)).astype(int), (py + t * math.sin(ang)).astype(int)
        keep = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        out[ys[keep], xs[keep]] += rng.uniform(0.3, 1.0)
    return np.clip(out, 0, 1).astype(np.float32)


# ---- materials

def material(name, colour, rough, metallic=0.0, bump=None, vary=0.0, mottle=0.0, smear=0.0, coat=0.0, alpha=1.0, brush=0.0):
    """`bump`: (noise scale per mm, depth mm). `vary`: roughness patches. `mottle`: colour patches. `smear`: how much
    the frame's grime roughens it."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*colour, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metallic
    if coat:
        p.inputs['Coat Weight'].default_value = coat
        p.inputs['Coat Roughness'].default_value = 0.12
    geo = nt.nodes.new('ShaderNodeNewGeometry')

    def noise(scale, detail=4):
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        nt.links.new(geo.outputs['Position'], n.inputs['Vector'])
        return n.outputs['Fac']

    def span(src, a, b, c, d):
        r = nt.nodes.new('ShaderNodeMapRange')
        r.inputs['From Min'].default_value, r.inputs['From Max'].default_value = a, b
        r.inputs['To Min'].default_value, r.inputs['To Max'].default_value = c, d
        nt.links.new(src, r.inputs['Value'])
        return r.outputs['Result']

    def math_(op, a, b):
        n = nt.nodes.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    r = None
    if vary:
        r = span(noise(0.9, 6), 0.38, 0.64, max(rough - vary * 0.4, 0.02), rough + vary)
    if smear and 'grime' in bpy.data.images:
        place = nt.nodes.new('ShaderNodeMapping')
        place.inputs['Scale'].default_value = (PX / ART_W, PX / ART_H, 1)
        place.inputs['Location'].default_value = (0.5, 0.5, 0)
        nt.links.new(geo.outputs['Position'], place.inputs['Vector'])
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image, tex.extension = bpy.data.images['grime'], 'EXTEND'
        nt.links.new(place.outputs['Vector'], tex.inputs['Vector'])
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(tex.outputs['Color'], sep.inputs['Color'])
        base = r if r is not None else span(noise(1.0), 0, 1, rough, rough)
        r = math_('ADD', base, math_('MULTIPLY', sep.outputs[0], smear))
    if r is not None:
        nt.links.new(r, p.inputs['Roughness'])
    if mottle:
        mix = nt.nodes.new('ShaderNodeVectorMath')
        mix.operation = 'SCALE'
        mix.inputs[0].default_value = colour
        nt.links.new(span(noise(2.3, 7), 0.35, 0.68, 1 - mottle, 1 + mottle), mix.inputs['Scale'])
        nt.links.new(mix.outputs[0], p.inputs['Base Color'])
    if brush:  # fine straight graining: noise drawn out along x
        place = nt.nodes.new('ShaderNodeVectorMath')
        place.operation = 'MULTIPLY'
        nt.links.new(geo.outputs['Position'], place.inputs[0])
        place.inputs[1].default_value = (0.6, 22.0, 22.0)
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = 1.0
        nt.links.new(place.outputs[0], n.inputs['Vector'])
        b = nt.nodes.new('ShaderNodeBump')
        b.inputs['Distance'].default_value = brush
        b.inputs['Strength'].default_value = 1.0
        nt.links.new(n.outputs['Fac'], b.inputs['Height'])
        nt.links.new(b.outputs[0], p.inputs['Normal'])
    if bump:
        b = nt.nodes.new('ShaderNodeBump')
        b.inputs['Distance'].default_value = bump[1]
        b.inputs['Strength'].default_value = 1.0
        nt.links.new(noise(bump[0], 2), b.inputs['Height'])
        nt.links.new(b.outputs[0], p.inputs['Normal'])
    return m


def materials():
    return {
        'mask': material('mask', (0.0045, 0.0047, 0.0050), 0.36, bump=(14, 0.008), vary=0.03, mottle=0.04, smear=0.05),
        'trace': material('trace', (0.125, 0.074, 0.024), 0.24, metallic=0.6, bump=(14, 0.006), vary=0.08,
                          mottle=0.2, smear=0.2),
        'edge': material('edge', (0.10, 0.075, 0.032), 0.55, bump=(9, 0.03), mottle=0.4),
        'gold': material('gold', (0.66, 0.42, 0.15), 0.33, metallic=1, bump=(22, 0.006), vary=0.12, mottle=0.12,
                         smear=0.3),
        'enig': material('enig', (0.80, 0.52, 0.17), 0.38, metallic=1),
        'run': material('run', (0.20, 0.115, 0.034), 0.22, metallic=0.7, bump=(14, 0.004)),
        'tin': material('tin', (0.56, 0.55, 0.52), 0.24, metallic=1, bump=(5, 0.02), vary=0.2),
        'term': material('term', (0.50, 0.47, 0.42), 0.36, metallic=1, bump=(18, 0.008), vary=0.15),
        'mlcc': material('mlcc', (0.17, 0.095, 0.042), 0.42, bump=(20, 0.006), mottle=0.25),
        'mlcc2': material('mlcc2', (0.25, 0.20, 0.13), 0.48, bump=(20, 0.006), mottle=0.2),
        'resist': material('resist', (0.008, 0.008, 0.009), 0.24, bump=(16, 0.004)),
        'ferrite': material('ferrite', (0.052, 0.052, 0.056), 0.55, bump=(12, 0.012), mottle=0.35),
        'mould': material('mould', (0.011, 0.011, 0.012), 0.50, brush=0.0022),
        'mark': material('mark', (0.040, 0.039, 0.037), 0.75, bump=(30, 0.008), mottle=0.5),
        'substrate': material('substrate', (0.012, 0.030, 0.018), 0.30, bump=(14, 0.008), mottle=0.3),
        'underfill': material('underfill', (0.014, 0.009, 0.005), 0.12, bump=(1.6, 0.018)),
        'flux': material('flux', (0.055, 0.030, 0.009), 0.05, bump=(3.5, 0.03)),
        'can': material('can', (0.43, 0.41, 0.37), 0.33, metallic=1, brush=0.004, smear=0.16),
        'can2': material('can2', (0.31, 0.295, 0.27), 0.37, metallic=1, brush=0.0035),
        'lid': material('lid', (0.50, 0.48, 0.44), 0.30, metallic=1, brush=0.0025),
        'steel': material('steel', (0.52, 0.50, 0.46), 0.22, metallic=1, vary=0.2),
        'anod': material('anod', (0.022, 0.022, 0.024), 0.33, metallic=0.8, bump=(18, 0.006), vary=0.1),
        'black': material('black', (0.004, 0.004, 0.004), 0.45),
        'plastic': material('plastic', (0.016, 0.015, 0.014), 0.36, bump=(12, 0.008), vary=0.1),
        'ivory': material('ivory', (0.36, 0.31, 0.22), 0.44, bump=(12, 0.006)),
        'glass': material('glass', (0.0025, 0.004, 0.0045), 0.015),
        'iris': material('iris', (0.010, 0.040, 0.032), 0.08, metallic=1),
        'kapton': material('kapton', (0.075, 0.022, 0.004), 0.20, bump=(4, 0.015), mottle=0.2, coat=0.6),
        'kline': material('kline', (0.17, 0.085, 0.020), 0.34, metallic=0.8, bump=(14, 0.006)),
        'led': material('led', (0.55, 0.50, 0.40), 0.18),
        'ledlens': material('ledlens', (0.11, 0.085, 0.055), 0.06),
        'lint': material('lint', (0.22, 0.20, 0.17), 0.8),
        'dust': material('dust', (0.30, 0.27, 0.22), 0.7),
    }


# ---- shapes

def mesh_of(name, verts, faces, mat, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(faces))
        me.set_sharp_from_angle(angle=math.radians(40))
    me.update()
    return me


def put(mesh, x, y, z=0.0, turn=0.0, name='p'):
    ob = bpy.data.objects.new(name, mesh)
    ob.location = (x, y, z)
    ob.rotation_euler.z = turn
    return linked(ob)


def box_mesh(sx, sy, sz, bevel, mat, z0=0.0, segments=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = v.co.z * sz + sz / 2 + z0
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect='EDGES', profile=0.6)
    me = bpy.data.meshes.new('box')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(50))
    return me


def prism(loops, z, thick, bevel, mat, edge=None, segments=3):
    """Outlines in mm (the first outside, the rest holes) cut from a sheet whose top is at `z`."""
    cu = bpy.data.curves.new('c', 'CURVE')
    cu.dimensions, cu.fill_mode = '2D', 'BOTH'
    cu.extrude = max(thick / 2 - bevel, 0.0005)
    cu.bevel_depth, cu.bevel_resolution, cu.offset = bevel, segments - 1, -bevel
    for pts in loops:
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for p, (x, y) in zip(sp.points, pts):
            p.co = (x, y, 0, 1)
        sp.use_cyclic_u = True
    ob = linked(bpy.data.objects.new('c', cu))
    ob.location.z = z - thick / 2
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    me.materials.clear()
    me.materials.append(mat)
    if edge is not None:
        me.materials.append(edge)
        for p in me.polygons:
            if abs(p.normal.z) < 0.9:
                p.material_index = 1
    out = linked(bpy.data.objects.new('prism', me))
    out.location.z = z - thick / 2
    return out


def rounded(x0, y0, x1, y1, r, n=5):
    """A rounded rectangle given in art px, as mm points."""
    pts = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            t = math.radians(a + 90 * i / n)
            pts.append(mm(cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


def ring(px, py, r, n=28):
    return [mm(px + r * math.cos(2 * math.pi * i / n), py + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def lathe(profile, px, py, mat, n=72, z=0.0):
    """Turns (radius mm, height mm) round an upright axis."""
    verts = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), h) for r, h in profile
             for i in range(n)]
    faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
             for k in range(len(profile) - 1) for i in range(n)]
    return put(mesh_of('lathe', verts, faces, mat, True), *mm(px, py), z)


_DISCS = {}


def disc(px, py, r, mat, z=0.012, thick=0.02, hole=0.0):
    """A pad, a via ring, a dot: one mesh for each shape, placed many times (curves for thousands of them are slow)."""
    key = (round(r, 2), round(hole, 2), round(thick, 4), mat.name)
    if key not in _DISCS:
        n = 20 if r < 8 else 40
        radii = [(r, -thick), (r, -0.004), (r - 0.12 if r > 2 else r * 0.93, 0.0), (hole, 0.0), (hole, -thick)]
        verts = [(q / PX * math.cos(2 * math.pi * i / n), q / PX * math.sin(2 * math.pi * i / n), h)
                 for q, h in radii for i in range(n)]
        rows = len(radii) if hole else 4
        faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
                 for k in range(rows - 1) for i in range(n)]
        _DISCS[key] = mesh_of('disc', verts, faces, mat)
    return put(_DISCS[key], *mm(px, py), z)


def ribbon(points, widths, z, mat, thick=0.0):
    """A flat strip along 3D mm points, `widths` mm across."""
    verts, faces = [], []
    n = len(points)
    for i, p in enumerate(points):
        a, b = Vector(points[max(i - 1, 0)]), Vector(points[min(i + 1, n - 1)])
        d = b - a
        side = Vector((-d.y, d.x, 0)).normalized() * widths / 2
        base = Vector(p)
        verts += [tuple(base + side + Vector((0, 0, z))), tuple(base - side + Vector((0, 0, z)))]
    for i in range(n - 1):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    if thick:
        m = len(verts)
        verts += [(x, y, h - thick) for x, y, h in verts]
        faces += [tuple(m + k for k in f[::-1]) for f in faces]
        for i in range(n - 1):
            for s in (0, 1):
                a, b = 2 * i + s, 2 * i + 2 + s
                faces.append((a, b, b + m, a + m))
    return put(mesh_of('ribbon', verts, faces, mat, True), 0, 0)


# ---- traces

def chamfer(pts, c=14.0):
    """Cuts every corner of an art-px polyline at 45 degrees."""
    out = [pts[0]]
    for a, b, d in zip(pts, pts[1:], pts[2:]):
        u, v = Vector((a[0] - b[0], a[1] - b[1])), Vector((d[0] - b[0], d[1] - b[1]))
        k = min(c, u.length * 0.45, v.length * 0.45)
        u.normalize()
        v.normalize()
        out += [(b[0] + u.x * k, b[1] + u.y * k), (b[0] + v.x * k, b[1] + v.y * k)]
    out.append(pts[-1])
    return out


def offset(pts, d):
    """The polyline `d` px to the side, mitred."""
    out = []
    n = len(pts)
    for i in range(n):
        normals = []
        for a, b in ((i - 1, i), (i, i + 1)):
            if 0 <= a and b < n:
                v = Vector((pts[b][0] - pts[a][0], pts[b][1] - pts[a][1])).normalized()
                normals.append(Vector((-v.y, v.x)))
        m = sum(normals, Vector((0, 0))).normalized()
        k = d / max(m.dot(normals[0]), 0.4)
        out.append((pts[i][0] + m.x * k, pts[i][1] + m.y * k))
    return out


def inset(pts, d):
    """A closed outline (clockwise on screen) moved `d` px inward, every corner mitred."""
    loop = [pts[-1]] + pts + [pts[0]]
    return offset(loop, d)[1:-1]


def meander(a, b, amp, pitch, teeth):
    """A length-matching serpentine on the way from a to b (art px), 45-degree flanks."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    n = Vector((-d.y, d.x))
    span = teeth * pitch
    start = a + d * ((b - a).length - span) / 2
    pts = [tuple(a), tuple(start)]
    for k in range(teeth):
        s = start + d * (k * pitch)
        side = n * amp * (1 if k % 2 == 0 else -1)
        for q in (s + d * pitch * 0.2 + side * 0.7, s + d * pitch * 0.35 + side, s + d * pitch * 0.65 + side,
                  s + d * pitch * 0.8 + side * 0.7, s + d * pitch):
            pts.append(tuple(q))
    pts.append(tuple(b))
    return pts


def on_board(x, y, margin=8):
    """Whether an art place is on the laminate, clear of its edge."""
    for dx, dy in ((0, 0), (margin, 0), (-margin, 0), (0, margin), (0, -margin)):
        px, py, inside = x + dx, y + dy, False
        for (ax, ay), (bx, by) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
            if (ay > py) != (by > py) and px < ax + (bx - ax) * (py - ay) / (by - ay):
                inside = not inside
        if not inside:
            return False
    return True


class Board:
    def __init__(self, seed=7):
        self.rng = np.random.default_rng(seed)
        self.taken = [DIGITS]
        self.signals = []  # (group, art-px polyline): what a pulse can run along
        self.pad_mesh = {}

    def reserve(self, x0, y0, x1, y1):
        self.taken.append((x0, y0, x1, y1))

    def free(self, x0, y0, x1, y1):
        if x0 < 14 or x1 > ART_W - 14 or y0 < 40 or y1 > 1350:
            return False
        if not (on_board(x0, y0) and on_board(x1, y1) and on_board(x0, y1) and on_board(x1, y0)):
            return False
        return all(x1 <= a or x0 >= c or y1 <= b or y0 >= d for a, b, c, d in self.taken)

    def trace(self, pts, width, m, group=None, via=True, z=0.012, mat='trace'):
        if not all(on_board(*p, 2) for p in pts):
            return
        pts3 = [(*mm(*p), 0) for p in pts]
        self.laid = getattr(self, 'laid', 0) + 1
        ribbon(pts3, width / PX, z + 0.010 + (self.laid % 17) * 0.00035, m[mat], 0.024)
        if group is not None:
            self.signals.append((group, pts))
        if via:
            for p in (pts[0], pts[-1]):
                disc(p[0], p[1], width * 0.95 + 1.2, m['trace'], 0.022, hole=width * 0.34)

    def bus(self, way, count, pitch, width, m, group=None, c=16.0):
        base = chamfer(way, c)
        for k in range(count):
            self.trace(offset(base, (k - (count - 1) / 2) * pitch), width, m,
                       group if group is not None and k % 2 == 0 else None)


# ---- parts

def solder(sx, sy, h, m):
    """A fillet at one end of a chip part: a concave wedge from the end face down to the pad (mm, +x outward)."""
    prof = [(0.0, h), (0.02, h * 0.62), (0.055, h * 0.30), (0.11, h * 0.12), (sx, 0.022), (0.0, 0.0)]
    n = len(prof)
    verts = []
    for y, shrink in ((-sy / 2, 0.55), (-sy * 0.36, 1.0), (sy * 0.36, 1.0), (sy / 2, 0.55)):
        verts += [(x * shrink, y, z * shrink) for x, z in prof]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
             for j in range(3) for i in range(n)]
    return mesh_of('fillet', verts, faces, m['tin'], True)


SIZES = {'01005': (0.40, 0.20, 0.20), '0201': (0.60, 0.30, 0.30), '0402': (1.00, 0.50, 0.50),
         '0603': (1.60, 0.80, 0.80)}


class Chips:
    """The chip parts, each kind's meshes made once and placed many times."""

    def __init__(self, m):
        self.m = m
        self.made = {}

    def meshes(self, size, kind):
        key = (size, kind)
        if key not in self.made:
            m = self.m
            L, W, H = SIZES[size]
            if kind == 'res':
                H *= 0.55
            if kind == 'ind':
                H *= 1.15
            body_mat = {'cap': m['mlcc'], 'cap2': m['mlcc2'], 'res': m['resist'], 'ind': m['ferrite']}[kind]
            body = box_mesh(L * 0.62, W * (0.94 if kind != 'res' else 0.98), H * (1.0 if kind != 'ind' else 1.05),
                            H * 0.1, body_mat, 0.025)
            term = box_mesh(L * 0.21, W, H, H * 0.14, m['term'], 0.022)
            pad = box_mesh(L * 0.36, W * 1.14, 0.018, 0.005, m['gold'], 0.0)
            self.made[key] = (body, term, pad, solder(L * 0.2, W, H * 0.72, m), L)
        return self.made[key]

    def put(self, px, py, size, kind, turn):
        body, term, pad, fillet, L = self.meshes(size, kind)
        x, y = mm(px, py)
        c, s = math.cos(turn), math.sin(turn)
        jitter = self.rng.normal(0, 0.028)
        put(body, x, y, 0, turn + jitter)
        for side in (-1, 1):
            a = L * 0.40 * side
            put(term, x + c * a, y + s * a, 0, turn + jitter)
            e = L * 0.56 * side
            put(pad, x + c * e, y + s * e, 0, turn)  # pads are printed true; the part sits a little off them
            f = L * 0.505 * side
            put(fillet, x + math.cos(turn + jitter) * f, y + math.sin(turn + jitter) * f, 0,
                turn + jitter + (0 if side > 0 else math.pi))


def scatter(board, chips, region, count, mix, along=None):
    """Fills a region with rows of like parts, as a pick-and-place lays decoupling."""
    rng = board.rng
    x0, y0, x1, y1 = region
    done = tries = 0
    while done < count and tries < count * 30:
        tries += 1
        size = mix[rng.integers(len(mix))]
        L, W, _ = SIZES[size]
        upright = rng.random() < 0.5
        w, h = (W * PX * 1.3, L * PX * 1.45) if upright else (L * PX * 1.45, W * PX * 1.3)
        kind = ['cap', 'cap', 'cap', 'cap2', 'res', 'res', 'ind'][rng.integers(7)]
        run = int(rng.integers(2, 7))
        px, py = rng.uniform(x0, x1), rng.uniform(y0, y1)
        px, py = round(px / 6) * 6, round(py / 6) * 6
        for i in range(run):
            qx, qy = (px + i * (w + 5), py) if upright else (px, py + i * (h + 5))
            if not board.free(qx - w / 2 - 2, qy - h / 2 - 2, qx + w / 2 + 2, qy + h / 2 + 2) or done >= count:
                break
            chips.put(qx + rng.normal(0, 0.5), qy + rng.normal(0, 0.5), size, kind, math.pi / 2 if upright else 0)
            board.reserve(qx - w / 2, qy - h / 2, qx + w / 2, qy + h / 2)
            done += 1


def marking(m, board, x0, y0, w, z):
    """A laser mark that says nothing: a square of burnt dots, a pin-1 ring and short uneven dashes."""
    rng = board.rng
    dot = box_mesh(0.062, 0.062, 0.004, 0.0, m['mark'])
    cell = 2.3
    for i in range(14):
        for j in range(14):
            if i == 0 or j == 13 or rng.random() < 0.45:
                put(dot, *mm(x0 + i * cell, y0 + j * cell), z)
    for row in range(3):
        x = x0 + 46
        while x < x0 + w:
            step = rng.uniform(2.6, 4.2)
            for k in range(int(rng.integers(1, 4))):
                put(dot, *mm(x, y0 + 4 + row * 12 + k * 2.4 - rng.integers(2)), z)
            x += step * (1.0 if rng.random() > 0.12 else 2.6)


def package(board, m, x0, y0, x1, y1, h, pins=None, fill=True, mark=True):
    """A moulded package: on its underfill, a matt top with a pin-1 dimple."""
    if fill:
        prism([rounded(x0 - 9, y0 - 9, x1 + 9, y1 + 9, 16)], 0.05, 0.08, 0.035, m['underfill'])
    prism([rounded(x0, y0, x1, y1, 8)], h, h - 0.05, 0.09, m['mould'])
    disc(x0 + 20, y1 - 20, 6.5, m['black'], h + 0.001, 0.004)
    if mark:
        marking(m, board, x0 + 34, y0 + 34, (x1 - x0) * 0.62, h + 0.001)
    if pins:
        lead = box_mesh(0.34, 0.13, 0.05, 0.015, m['tin'], 0.02)
        pitch = pins
        k = y0 + 16
        while k <= y1 - 16:
            for side, x in ((0, x0 - 4), (1, x1 + 4)):
                put(lead, *mm(x, k), 0)
            k += pitch
        k = x0 + 16
        while k <= x1 - 16:
            for y in (y0 - 4, y1 + 4):
                put(lead, *mm(k, y), 0, math.pi / 2)
            k += pitch
    board.reserve(x0 - 14, y0 - 14, x1 + 14, y1 + 14)


def soc(board, m, chips, x0, y0, x1, y1):
    """The processor with its memory on top (package on package): substrate, underfill bead, memory package."""
    prism([rounded(x0 - 14, y0 - 14, x1 + 14, y1 + 14, 24)], 0.08, 0.12, 0.05, m['underfill'])
    prism([rounded(x0, y0, x1, y1, 6)], 0.55, 0.5, 0.03, m['substrate'])
    ball = box_mesh(0.14, 0.22, 0.05, 0.02, m['gold'], 0.55)
    k = x0 + 14
    while k < x1 - 10:
        for y in (y0 + 9, y1 - 9):
            put(ball, *mm(k, y), 0)
            put(ball, *mm(x0 + 9 if y < (y0 + y1) / 2 else x1 - 9, y0 + (k - x0)), 0, math.pi / 2)
        k += 10.5
    prism([rounded(x0 + 22, y0 + 22, x1 - 22, y1 - 22, 14)], 1.32, 0.76, 0.12, m['can2'])
    disc(x0 + 46, y1 - 46, 7, m['steel'], 1.322, 0.004)
    marking(m, board, x0 + 52, y0 + 56, (x1 - x0) * 0.5, 1.322)
    board.reserve(x0 - 20, y0 - 20, x1 + 20, y1 + 20)


def shield(board, m, pts_px, h, mat='can', holes=()):
    """A stamped shield can: a lid with a turned-down rim, spot welds and vent holes."""
    loop = [mm(*p) for p in pts_px]
    inner = [mm(*p) for p in inset(pts_px, 15)]
    prism([loop, *[ring(x, y, r)[::-1] for x, y, r in holes]], h, 0.14, 0.05, m[mat])
    prism([loop, inner[::-1]], h - 0.1, h - 0.14, 0.04, m[mat])
    prism([inner, [mm(*p) for p in inset(pts_px, 19)][::-1]], h + 0.018, 0.05, 0.02, m[mat])
    for i, a in enumerate(pts_px):
        b = pts_px[(i + 1) % len(pts_px)]
        n = int(math.dist(a, b) // 46)
        for k in range(1, n):
            t = k / n
            q = inset(pts_px, 8)
            qa, qb = q[i], q[(i + 1) % len(q)]
            disc(qa[0] + (qb[0] - qa[0]) * t, qa[1] + (qb[1] - qa[1]) * t, 3.2, m['steel'], h + 0.004, 0.01)
    xs, ys = [p[0] for p in pts_px], [p[1] for p in pts_px]
    board.reserve(min(xs) - 8, min(ys) - 8, max(xs) + 8, max(ys) + 8)


def fence(board, m, x0, y0, x1, y1):
    """An open shield: the soldered wall with its holes, the lid gone, parts inside."""
    for inset, z, t, bev in ((0, 0.9, 0.88, 0.05), (-3, 0.93, 0.07, 0.025)):
        prism([rounded(x0 + inset, y0 + inset, x1 - inset, y1 - inset, 26),
               rounded(x0 + 13 - inset * 2, y0 + 13 - inset * 2, x1 - 13 + inset * 2, y1 - 13 + inset * 2, 18)[::-1]],
              z, t, bev, m['can'])
    hole = [(x, y) for x in np.arange(x0 + 34, x1 - 30, 24) for y in (y0 + 6.5, y1 - 6.5)]
    hole += [(x, y) for y in np.arange(y0 + 34, y1 - 30, 24) for x in (x0 + 6.5, x1 - 6.5)]
    for x, y in hole:
        disc(x, y, 4.2, m['black'], 0.934, 0.008)
    for px, py in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        board.reserve(min(px, px) - 2, py - 2, px + 2, py + 2)
    board.reserve(x0 - 8, y0 - 8, x1 + 8, y0 + 22)
    board.reserve(x0 - 8, y1 - 22, x1 + 8, y1 + 8)
    board.reserve(x0 - 8, y0, x0 + 22, y1)
    board.reserve(x1 - 22, y0, x1 + 8, y1)


def camera_module(board, m, px, py, half, lens):
    """A camera module: steel carrier, anodised barrel with stepped rings, a coated dome of glass."""
    r = lens / PX
    prism([rounded(px - half, py - half, px + half, py + half, half * 0.24)], 1.3, 1.25, 0.1, m['can'], m['can2'])
    prism([rounded(px - half + 9, py - half + 9, px + half - 9, py + half - 9, half * 0.2)], 1.45, 0.2, 0.04, m['anod'])
    lathe([(r * 1.34, 1.4), (r * 1.33, 2.25), (r * 1.26, 2.34), (r * 1.18, 2.30), (r * 1.16, 2.38), (r * 1.06, 2.36),
           (r * 1.01, 2.20), (r, 2.12)], px, py, m['anod'])
    lathe([(r * 1.14, 2.375), (r * 1.10, 2.40), (r * 1.07, 2.37)], px, py, m['steel'])
    for k, (rr, h) in enumerate(((0.90, 2.10), (0.80, 2.07), (0.70, 2.04), (0.61, 2.02), (0.52, 2.0))):
        lathe([(r * (rr + 0.085), h), (r * rr, h + 0.03), (r * (rr - 0.015), h - 0.03)], px, py, m['plastic'])
    lathe([(r * 0.42, 1.98), (r * 0.30, 2.0), (r * 0.28, 1.96)], px, py, m['iris'])
    lathe([(r * 0.28, 1.95), (0.001, 1.95)], px, py, m['black'])
    for cx, cy in ((px - half + 15, py - half + 15), (px + half - 15, py + half - 15)):
        disc(cx, cy, 6, m['black'], 1.462, 0.01)
    board.reserve(px - half - 8, py - half - 8, px + half + 8, py + half + 8)


def b2b(board, m, x0, y0, x1, y1):
    """A board-to-board connector's socket: a moulded frame, two rows of gold contacts, metal end guards."""
    prism([rounded(x0, y0, x1, y1, 9), rounded(x0 + 13, y0 + 12, x1 - 13, y1 - 12, 4)[::-1]], 0.72, 0.68, 0.05,
          m['plastic'])
    prism([rounded(x0 + 30, (y0 + y1) / 2 - 7, x1 - 30, (y0 + y1) / 2 + 7, 4)], 0.66, 0.6, 0.04, m['plastic'])
    pin = box_mesh(0.13, 0.42, 0.09, 0.03, m['gold'], 0.0)
    k = x0 + 34
    while k < x1 - 30:
        for y in (y0 - 3, y1 + 3):
            put(pin, *mm(k, y), 0.02)
        for y in (y0 + 8, y1 - 8):
            put(pin, *mm(k, y), 0.68)
        k += 12
    for x in (x0 + 4, x1 - 22):
        prism([rounded(x, y0 + 5, x + 18, y1 - 5, 5)], 0.80, 0.09, 0.03, m['steel'])
    board.reserve(x0 - 10, y0 - 14, x1 + 10, y1 + 14)


def screw(board, m, px, py, r):
    """A pan head with a six-lobed socket, its plating worn bright at the rim, on a gold ground ring."""
    disc(px, py, r * PX * 1.55, m['gold'], 0.03, hole=r * PX * 0.9)
    lathe([(r * 1.12, 0.02), (r * 1.12, 0.12), (r * 1.06, 0.14), (r * 0.9, 0.14)], px, py, m['steel'])
    lathe([(r, 0.12), (r, 0.42), (r * 0.95, 0.50)], px, py, m['anod'])
    lathe([(r * 0.95, 0.50), (r * 0.86, 0.555)], px, py, m['steel'])  # the worn edge
    star = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        rr = r * PX * (0.46 + 0.11 * math.cos(6 * a))
        star.append((px + rr * math.cos(a), py + rr * math.sin(a)))
    prism([ring(px, py, r * PX * 0.86, 64), [mm(*p) for p in star][::-1]], 0.56, 0.08, 0.02, m['anod'])
    disc(px, py, r * PX * 0.62, m['black'], 0.50, 0.02)
    board.reserve(px - r * PX * 1.6, py - r * PX * 1.6, px + r * PX * 1.6, py + r * PX * 1.6)


def coax(board, m, px, py):
    """A coax socket and the cable's clip on it."""
    for x in (-27, 27):
        prism([rounded(px + x - 9, py - 14, px + x + 9, py + 14, 3)], 0.03, 0.04, 0.008, m['gold'])
    lathe([(0.72, 0.02), (0.72, 0.34), (0.66, 0.40), (0.55, 0.40), (0.53, 0.20), (0.24, 0.18)], px, py, m['gold'])
    lathe([(0.24, 0.18), (0.22, 0.45), (0.14, 0.52), (0.001, 0.53)], px, py, m['gold'])
    board.reserve(px - 40, py - 30, px + 40, py + 30)


def flex(board, m):
    """The flex cable: polyimide with its copper showing, rising out of its latch in a true bend and going under the
    left shield."""
    way = []
    p0, p1, p2, p3 = (262, 1214), (150, 1222), (86, 1186), (88, 1046)
    for i in range(41):
        t = i / 40
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0]
        y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1]
        z = 0.55 + 1.5 * math.sin(math.pi * min(t * 1.25, 1.0)) ** 2 + 0.2 * t
        way.append((*mm(x, y), z))
    ribbon(way, 3.0, 0, m['kapton'], 0.07)
    for k in range(13):
        d = (k - 6) * 0.205
        line = []
        for i, p in enumerate(way):
            a, b = Vector(way[max(i - 1, 0)]), Vector(way[min(i + 1, len(way) - 1)])
            side = Vector((-(b - a).y, (b - a).x, 0)).normalized()
            line.append(tuple(Vector(p) + side * d))
        ribbon(line, 0.10, 0.012, m['kline'])
    # the latch it sits in
    prism([rounded(250, 1166, 312, 1262, 8)], 0.85, 0.8, 0.07, m['ivory'])
    prism([rounded(246, 1170, 270, 1258, 5)], 1.0, 0.22, 0.05, m['plastic'])
    lead = box_mesh(0.5, 0.11, 0.07, 0.02, m['tin'], 0.02)
    for k in range(12):
        put(lead, *mm(319, 1174 + k * 7.4), 0)
    for y in (1158, 1270):
        prism([rounded(262, y - 7, 300, y + 7, 3)], 0.25, 0.22, 0.04, m['tin'])
    board.reserve(10, 1050, 334, 1285)


def lumps(board, m, chips):
    """The few big ones: power inductors, tantalum capacitors, a crystal in its steel lid."""
    for x, y, w, h in ((402, 1204, 0, 0), (232, 1122, 52, 52), (292, 1122, 52, 52), (862, 1090, 58, 58),
                       (930, 1090, 58, 58), (866, 1210, 60, 52), (700, 132, 44, 34)):
        if not w or not board.free(x - w / 2, y - h / 2, x + w / 2, y + h / 2):
            continue
        prism([rounded(x - w / 2 - 3, y - h / 2 + 8, x - w / 2 + 9, y + h / 2 - 8, 2)], 0.05, 0.05, 0.01, m['tin'])
        prism([rounded(x + w / 2 - 9, y - h / 2 + 8, x + w / 2 + 3, y + h / 2 - 8, 2)], 0.05, 0.05, 0.01, m['tin'])
        prism([rounded(x - w / 2, y - h / 2, x + w / 2, y + h / 2, w * 0.2)], 1.1, 1.08, 0.12, m['ferrite'])
        disc(x, y, w * 0.26, m['ferrite'], 1.105, 0.01)
        board.reserve(x - w / 2 - 6, y - h / 2 - 4, x + w / 2 + 6, y + h / 2 + 4)
    for x, y, turn in ((364, 530, 0), (986, 560, 1), (60, 120, 1), (1000, 990, 1)):
        w, h = (44, 78) if turn else (78, 44)
        if not board.free(x - w / 2, y - h / 2, x + w / 2, y + h / 2):
            continue
        prism([rounded(x - w / 2, y - h / 2, x + w / 2, y + h / 2, 5)], 0.95, 0.9, 0.09,
              material('tant', (0.33, 0.17, 0.028), 0.42, bump=(14, 0.008), mottle=0.15))
        band = (x - w / 2 + 6, y - h / 2 + 3, x + w / 2 - 6, y - h / 2 + 13) if turn else (
            x - w / 2 + 6, y - h / 2 + 4, x - w / 2 + 17, y + h / 2 - 4)
        prism([rounded(*band, 1)], 0.952, 0.008, 0.002, m['mlcc'])
        board.reserve(x - w / 2 - 6, y - h / 2 - 6, x + w / 2 + 6, y + h / 2 + 6)
    x, y = 356, 1062
    if board.free(x - 26, y - 34, x + 26, y + 34):
        pass
    for x, y in ((446, 560 - 24), (452, 1222)):
        if board.free(x - 30, y - 18, x + 30, y + 18):
            prism([rounded(x - 30, y - 18, x + 30, y + 18, 7)], 0.5, 0.46, 0.05, m['ivory'])
            prism([rounded(x - 24, y - 13, x + 24, y + 13, 9)], 0.66, 0.17, 0.05, m['lid'])
            board.reserve(x - 34, y - 22, x + 34, y + 22)


def led(board, m):
    px, py = LED
    prism([rounded(px - 15, py - 9, px + 15, py + 9, 3)], 0.22, 0.2, 0.03, m['led'])
    lathe([(0.24, 0.21), (0.22, 0.30), (0.15, 0.37), (0.001, 0.40)], px, py, m['ledlens'])
    for x in (-19, 19):
        prism([rounded(px + x - 6, py - 10, px + x + 6, py + 10, 2)], 0.05, 0.05, 0.015, m['tin'])
    board.reserve(px - 30, py - 16, px + 30, py + 16)


OUTLINE = [(58, 44), (386, 44), (400, 66), (452, 66), (466, 44), (1024, 44), (1060, 80), (1060, 430), (1046, 446),
           (1046, 520), (1066, 540), (1066, 1240), (1030, 1276), (742, 1276), (712, 1306), (712, 1362), (690, 1384),
           (372, 1384), (350, 1362), (350, 1318), (320, 1290), (44, 1290), (14, 1260), (14, 520), (34, 500),
           (34, 82)]


def build(m=None, gold_time=False):
    """The whole board. `gold_time` covers the time's place with the plating, for the layer the figures are cut from."""
    rng = np.random.default_rng(3)
    _DISCS.clear()
    if 'grime' not in bpy.data.images:
        image('grime', grime(rng))
    m = m or materials()
    b = Board()
    chips = Chips(m)
    chips.rng = b.rng

    # the laminate, with its milled edge and two gold-ringed holes
    holes = [ring(34 + 36, 540, 15)[::-1], ring(1012, 1232, 17)[::-1]]
    prism([[mm(*p) for p in OUTLINE], *holes], 0.0, 0.75, 0.025, m['mask'], m['edge'], 2)
    for x, y, r in ((70, 540, 15), (1012, 1232, 17)):
        disc(x, y, r + 13, m['gold'], 0.014, hole=r + 1)
        for k in range(8):
            a = k * math.pi / 4
            disc(x + (r + 7) * math.cos(a), y + (r + 7) * math.sin(a), 3.0, m['black'], 0.018, 0.01)
        b.reserve(x - r - 16, y - r - 16, x + r + 16, y + r + 16)

    # ---- the big things, top to foot
    camera_module(b, m, 150, 196, 106, 72)
    camera_module(b, m, 322, 198, 62, 42)
    shield(b, m, [(470, 92), (634, 92), (634, 286), (560, 286), (540, 310), (470, 310)], 1.15,
           holes=((492, 114, 9), (612, 114, 9)))
    fence(b, m, 662, 190, 890, 440)
    package(b, m, 728, 262, 816, 372, 0.7, pins=13, fill=False, mark=False)
    package(b, m, 96, 372, 330, 448, 0.8, mark=True)
    package(b, m, 96, 466, 330, 540, 0.8, mark=False)
    package(b, m, 390, 380, 520, 492, 0.75)
    coax(b, m, 930, 112)
    for y0, y1 in ((176, 300), ):
        prism([rounded(942, y0, 1026, y1, 12)], 0.03, 0.05, 0.01, m['gold'])
        b.reserve(936, y0 - 6, 1030, y1 + 6)
    screw(b, m, 978, 470, 1.15)
    b2b(b, m, 560, 472, 780, 530)

    soc(b, m, chips, 500, 918, 770, 1188)
    package(b, m, 208, 926, 392, 1096, 0.95)  # memory beside the processor
    shield(b, m, [(26, 912), (150, 912), (170, 932), (170, 1058), (26, 1058)], 1.3, 'can',
           holes=((48, 934, 8), (48, 1036, 8), (146, 1036, 8)))
    flex(b, m)
    package(b, m, 842, 946, 974, 1022, 1.0, pins=12, fill=False)  # he stands on this one, beside the last figure
    prism([rounded(850, 952, 966, 1016, 8)], 1.08, 0.08, 0.03, m['lid'])
    b2b(b, m, 400, 1236, 630, 1300)
    led(b, m)
    lumps(b, m, chips)
    b.reserve(*DIGITS)

    # ---- traces: they go somewhere
    for name, way in ROUTES.items():
        path = chamfer(way, 10)
        b.trace(path, 5.2, m, name, z=0.016, mat='run')
        # test points along the run and a pad at each end: what a passing pulse lights
        for k, (a, c) in enumerate(zip(path, path[1:])):
            length = math.dist(a, c)
            if length < 2:
                continue
            ux, uy = (c[0] - a[0]) / length, (c[1] - a[1]) / length
            for i in range(int(length // 110)):
                t = 70 + 110 * i
                side = 9 if (k + i) % 2 else -9
                disc(a[0] + ux * t - uy * side, a[1] + uy * t + ux * side, 3.6, m['gold'], 0.02)
            for t in np.arange(0, length + 8, 8):
                x, y = a[0] + ux * min(t, length), a[1] + uy * min(t, length)
                b.reserve(x - 8, y - 8, x + 8, y + 8)
        for x, y in (way[0], way[-1]):
            disc(x, y, 9, m['gold'], 0.024, hole=2.5)
    # processor <-> memory: a matched bus, the quiet one
    for k in range(12):
        y = 946 + k * 12.0
        teeth = 2 + (k % 3)
        b.trace(meander((394, y), (438, y), 3.6, 10, teeth), 2.7, m, via=False)
        b.trace([(458, y), (492, y)], 2.7, m, via=False)
    # battery connector -> processor: wide power copper
    for k, x in enumerate((470, 512, 556)):
        b.trace(chamfer([(x, 1232), (x, 1214), (x + 40, 1196), (x + 40, 1186)], 10), 11 - k * 2, m, via=False)
    # under each figure, the via its minute's energy comes up through
    for i, x in enumerate((211, 407, 674, 869)):
        b.trace([(x, 912), (x, 856)], 4.2, m, 'feed%d' % i)
    # buses that cross the board
    b.bus([(214, 330), (214, 354), (364, 354), (364, 520), (340, 544), (340, 548)], 7, 9, 3.0, m)
    b.bus([(456, 436), (436, 436), (436, 512), (470, 540), (470, 550)], 6, 8, 2.8, m)
    b.bus([(670, 500), (650, 500), (650, 530), (676, 546), (676, 556)], 8, 8, 2.8, m)
    b.bus([(760, 444), (760, 456), (842, 456), (874, 488), (874, 550)], 5, 9, 3.0, m)
    b.bus([(560, 312), (560, 356), (610, 406), (610, 470)], 9, 7.5, 2.6, m)
    b.bus([(392, 1150), (430, 1150), (430, 1190), (384, 1236), (384, 1270)], 6, 8.5, 2.8, m)
    b.bus([(784, 1150), (846, 1150), (846, 1230), (690, 1230), (670, 1250)], 5, 9, 3.0, m)
    b.bus([(636, 130), (700, 130), (720, 150), (880, 150), (890, 160)], 4, 9, 3.0, m)
    # and the little that fits beside the colon and inside the nought
    for x, y in ((540, 614), (540, 828)):
        chips.put(x, y, '0201', 'cap' if y < 720 else 'res', math.pi / 2)
    for x, y in ((660, 700), (690, 700), (660, 716), (690, 716), (660, 742), (690, 742), (505, 720), (575, 720)):
        disc(x, y, 4.6, m['gold'], 0.016, hole=1.8)
    b.bus([(92, 480), (92, 884), (130, 922)], 1, 9, 3.4, m)
    for _ in range(90):  # short runs from pads to vias
        x, y = b.rng.uniform(40, 1040), b.rng.uniform(70, 1330)
        if 575 < y < 868 or not on_board(x, y, 90):
            continue
        dx, dy = [(1, 0), (0, 1), (-1, 0), (0, -1)][b.rng.integers(4)]
        r1, r2 = b.rng.uniform(14, 60), b.rng.uniform(10, 24)
        mid = (x + dx * r1, y + dy * r1)
        end = (mid[0] + (dx + dy) * r2, mid[1] + (dy + dx) * r2)
        b.trace([(x, y), mid, end], 3.0, m, z=0.010)

    # ---- the small parts, in their rows
    fine = ('0201', '0201', '01005', '0201', '0402', '0402', '0603')
    scatter(b, chips, (676, 206, 876, 424), 46, ('0201', '01005', '0201'))
    for region, n, mix in (((356, 90, 466, 370), 26, fine), ((650, 90, 870, 180), 18, fine),
                           ((540, 320, 650, 460), 22, fine), ((60, 570, 50, 571), 0, fine),
                           ((40, 340, 90, 500), 8, fine), ((340, 500, 556, 556), 24, fine),
                           ((790, 450, 930, 556), 16, fine), ((380, 320, 470, 372), 8, ('0402', '0603')),
                           ((900, 330, 1030, 420), 10, ('0402', '0603', '0201')),
                           ((176, 888, 470, 920), 16, ('0201', '01005')), ((784, 892, 1040, 920), 12, fine),
                           ((784, 940, 1040, 1040), 34, fine), ((400, 920, 486, 930), 4, fine),
                           ((400, 1096, 480, 1190), 14, fine), ((180, 1104, 390, 1150), 22, fine),
                           ((340, 1150, 390, 1280), 16, fine), ((640, 1196, 860, 1270), 30, fine),
                           ((860, 1190, 1040, 1262), 18, ('0402', '0201', '0603')),
                           ((420, 1320, 690, 1356), 10, fine), ((40, 66, 380, 100), 6, fine),
                           ((344, 290, 460, 340), 10, fine), ((820, 540, 1020, 556), 8, ('01005', '0201')),
                           ((40, 880, 200, 906), 8, fine), ((40, 1070, 190, 1090), 6, fine)):
        scatter(b, chips, region, n, mix)
    scatter(b, chips, (30, 60, 1050, 556), 110, ('0201', '01005'))
    scatter(b, chips, (30, 884, 1050, 1290), 130, ('0201', '01005'))

    # test pads, fiducials, vias
    for x, y, r in ((368, 118, 9), (368, 146, 9), (652, 338, 8), (862, 520, 10), (46, 330, 11), (46, 364, 11),
                    (452, 540, 9), (822, 1090, 12), (822, 1124, 12), (180, 1140, 10), (660, 1330, 13), (430, 1338, 8)):
        if b.free(x - r, y - r, x + r, y + r):
            disc(x, y, r + 5, m['black'], 0.008, 0.012)
            disc(x, y, r, m['gold'], 0.02)
            b.reserve(x - r, y - r, x + r, y + r)
    via_done = 0
    for _ in range(9000):
        x, y = b.rng.uniform(24, 1056), b.rng.uniform(52, 1360)
        x, y = round(x / 11) * 11, round(y / 11) * 11
        if via_done < 650 and b.free(x - 5, y - 5, x + 5, y + 5):
            disc(x, y, 4.6, m['trace'] if b.rng.random() < 0.85 else m['gold'], 0.016, hole=1.8)
            b.reserve(x - 4, y - 4, x + 4, y + 4)
            via_done += 1

    # what nobody cleaned: flux by some joints, dust and two lints
    for x, y, r in ((470, 470, 16), (216, 1108, 22), (790, 1060, 14), (905, 205, 17), (352, 330, 13), (652, 1210, 19),
                    (148, 880, 12)):
        pts = []
        for i in range(20):
            a = 2 * math.pi * i / 20
            rr = r * (0.7 + 0.6 * b.rng.random())
            pts.append(mm(x + rr * math.cos(a), y + rr * 0.6 * math.sin(a)))
        prism([pts], 0.026, 0.024, 0.01, m['flux'])
    speck = box_mesh(1.0, 1.0, 1.0, 0.3, m['dust'], -0.5)
    for _ in range(1500):
        x, y = b.rng.uniform(14, 1066), b.rng.uniform(44, 1370)
        if not on_board(x, y, 3):
            continue
        size = 0.008 + 0.05 * b.rng.random() ** 4
        heights = [(500, 918, 770, 1188, 1.33), (842, 946, 974, 1022, 1.01), (208, 926, 392, 1096, 0.96)]
        z = next((h for a, c, d, e, h in heights if a + 25 < x < d - 25 and c + 25 < y < e - 25), 0.01)
        ob = put(speck, *mm(x, y), z, b.rng.uniform(0, 3))
        ob.scale = (size, size * b.rng.uniform(0.5, 1.6), size * 0.6)
    for x, y, a, ln, z in ((640, 1000, 0.4, 70, 1.36), (900, 1215, 3.4, 60, 0.2)):
        way = []
        for i in range(30):
            t = i / 29
            way.append((*mm(x + math.cos(a) * ln * t + 9 * math.sin(t * 7), y + math.sin(a) * ln * t + 7 * math.cos(t * 5)), z))
        ribbon(way, 0.016, 0, m['lint'])

    if gold_time:
        x0, y0, x1, y1 = 60, 556, 1030, 884
        prism([[mm(x0, y0), mm(x0, y1), mm(x1, y1), mm(x1, y0)]], 0.034, 0.02, 0.004, m['enig'])
    return b
