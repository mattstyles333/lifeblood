"""Honeycomb's worker bee, modelled in millimetres and path traced with the comb's lamps, one picture for each heading
and step of her walk, her shadow with her. From blood/scene:

    blender -b --factory-startup -P tools/hive_bee.py -- OUT SAMPLES [one]

Writes OUT/bee-<heading>-<step>.png (SIZE square); `one` renders a single large look at her instead."""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

args = sys.argv[sys.argv.index('--') + 1:]
OUT, SAMPLES = args[0], int(args[1])
ONE = len(args) > 2
os.makedirs(OUT, exist_ok=True)

SIZE = 192            # a sprite, art px
PX_MM = 11.4          # art px per millimetre
HEADINGS, STEPS = 8, 4
rng = random.Random(12)


def mat(name, colour=(0.5, 0.5, 0.5), rough=0.5, spec=0.5, attr=False, **more):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes['Principled BSDF']
    n.inputs['Base Color'].default_value = (*colour, 1)
    n.inputs['Roughness'].default_value = rough
    n.inputs['Specular IOR Level'].default_value = spec
    for k, v in more.items():
        n.inputs[k].default_value = v
    if attr:
        a = m.node_tree.nodes.new('ShaderNodeAttribute')
        a.attribute_name = 'colour'
        m.node_tree.links.new(a.outputs['Color'], n.inputs['Base Color'])
    return m


def make(name, verts, faces, material, colours=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if colours is not None:
        a = me.attributes.new('colour', 'FLOAT_COLOR', 'POINT')
        for i, c in enumerate(colours):
            a.data[i].color = (*c, 1)
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def body(centre, radii, material, colour_at=None, shape=None, n=48):
    """An ellipsoid, x along her; `shape(u)` scales the section, u from -1 (hind) to 1 (fore)."""
    verts, faces, cols = [], [], []
    rows = n // 2 + 1
    for i in range(rows):
        th = math.pi * i / (rows - 1)
        u = -math.cos(th)
        ring = math.sin(th)
        for j in range(n):
            a = 2 * math.pi * j / n
            s = shape(u) if shape else 1.0
            p = Vector((u * radii[0], math.cos(a) * ring * radii[1] * s, math.sin(a) * ring * radii[2] * s))
            verts.append(Vector(centre) + p)
            cols.append(colour_at(u, a) if colour_at else (0.02, 0.012, 0.006))
    for i in range(rows - 1):
        for j in range(n):
            a, b = i * n, (i + 1) * n
            faces.append((a + j, a + (j + 1) % n, b + (j + 1) % n, b + j))
    return make('body', verts, faces, material, cols), verts, cols


def hairs(material, count, centre, radii, length, colour, where=lambda u, a: True, lean=-0.5, shape=None, width=0.035):
    verts, faces, cols = [], [], []
    made = 0
    while made < count:
        d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
        u, a = d.x, math.atan2(d.z, d.y)
        if not where(u, a):
            continue
        made += 1
        s = shape(u) if shape else 1.0
        base = Vector(centre) + Vector((d.x * radii[0], d.y * radii[1] * s, d.z * radii[2] * s))
        nrm = Vector((d.x / radii[0], d.y / radii[1] / s, d.z / radii[2] / s)).normalized()
        way = (nrm + Vector((lean, 0, 0)) + Vector((rng.gauss(0, 0.35), rng.gauss(0, 0.35), rng.gauss(0, 0.35)))).normalized()
        side = way.orthogonal().normalized() * width
        other = way.cross(side).normalized() * width
        tip = base + way * length * rng.uniform(0.55, 1.35)
        k = len(verts)
        verts += [base + side, base - side * 0.5 + other, base - side * 0.5 - other, tip]
        faces += [(k, k + 1, k + 3), (k + 1, k + 2, k + 3), (k + 2, k, k + 3)]
        c = colour(u, a) if callable(colour) else colour
        v = rng.uniform(0.6, 1.35)
        cols += [(c[0] * v, c[1] * v, c[2] * v)] * 4
    make('hairs', verts, faces, material, cols, smooth=False)


def tube(points, radii, material, n=10, colour=(0.012, 0.008, 0.005), fuzz=0):
    verts, faces = [], []
    for i, p in enumerate(points):
        p = Vector(p)
        way = (Vector(points[min(i + 1, len(points) - 1)]) - Vector(points[max(i - 1, 0)])).normalized()
        e = way.orthogonal().normalized()
        f = way.cross(e)
        for j in range(n):
            a = 2 * math.pi * j / n
            verts.append(p + (e * math.cos(a) + f * math.sin(a)) * radii[i])
    for i in range(len(points) - 1):
        for j in range(n):
            a, b = i * n, (i + 1) * n
            faces.append((a + j, a + (j + 1) % n, b + (j + 1) % n, b + j))
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple((len(points) - 1) * n + j for j in range(n)))
    make('tube', verts, faces, material, [colour] * len(verts))
    if fuzz:
        hv, hf, hc = [], [], []
        for _ in range(fuzz):
            i = rng.randrange(len(points) - 1)
            t = rng.random()
            p = Vector(points[i]).lerp(Vector(points[i + 1]), t)
            r = radii[i] + (radii[i + 1] - radii[i]) * t
            d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
            base = p + d * r * 0.8
            tip = p + d * (r + rng.uniform(0.15, 0.4))
            s = d.orthogonal().normalized() * 0.022
            k = len(hv)
            hv += [base + s, base - s, tip]
            hf.append((k, k + 1, k + 2))
            hc += [(0.20, 0.12, 0.035)] * 3
        make('legfuzz', hv, hf, material, hc, smooth=False)


def wing(material, vein, root, long, broad, angle, lift, hind=False):
    """A wing from `root`, laid back along her, `angle` out from her line and `lift` up."""
    rot = Matrix.Rotation(-angle, 4, 'Z') @ Matrix.Rotation(lift, 4, 'Y')

    def at(t, v):
        # t out along the wing, v across it, -1 the leading edge to 1 the trailing.
        w = broad * (math.sin(math.pi * min(t * 0.86 + 0.07, 1)) ** 0.7) * (0.55 + 0.55 * t)
        if t > 0.86:
            w *= math.sqrt(max(1 - ((t - 0.86) / 0.14) ** 2, 0.0))
        lead = -0.18 * w
        y = lead + (v + 1) / 2 * w
        side = 1 if angle >= 0 else -1
        p = Vector((-t * long, side * y, 0.10 * math.sin(t * 3.0) * (v + 0.3)))
        return Vector(root) + rot @ p

    n, m = 30, 10
    verts = [at(i / n, -1 + 2 * j / m) for i in range(n + 1) for j in range(m + 1)]
    faces = [(i * (m + 1) + j, i * (m + 1) + j + 1, (i + 1) * (m + 1) + j + 1, (i + 1) * (m + 1) + j)
             for i in range(n) for j in range(m)]
    make('wing', verts, faces, material)
    veins = [[(0, -1), (0.35, -0.98), (0.7, -0.9), (0.9, -0.72), (0.99, -0.2)],   # the leading edge
             [(0.0, -0.8), (0.3, -0.66), (0.55, -0.58), (0.72, -0.82)],
             [(0.55, -0.58), (0.74, -0.34), (0.9, -0.45), (0.9, -0.72)],
             [(0.0, -0.5), (0.25, -0.2), (0.5, -0.12), (0.68, 0.02), (0.82, 0.16), (0.94, 0.2)],
             [(0.5, -0.12), (0.55, -0.58)], [(0.68, 0.02), (0.74, -0.34)], [(0.82, 0.16), (0.82, -0.40)],
             [(0.0, -0.3), (0.2, 0.3), (0.42, 0.46), (0.62, 0.62)],
             [(0.25, -0.2), (0.42, 0.46)], [(0.42, 0.46), (0.68, 0.02)], [(0.0, 0.1), (0.3, 0.75)]]
    if hind:
        veins = [veins[0][:4], veins[1], veins[3][:4], veins[7]]
    for line in veins:
        pts = []
        for (a, b), (c, d) in zip(line, line[1:]):
            for k in range(5):
                pts.append(at(a + (c - a) * k / 5, b + (d - b) * k / 5))
        pts.append(at(*line[-1]))
        tube(pts, [0.035 * (1 - 0.6 * i / len(pts)) for i in range(len(pts))], vein, n=5)


def bee(step, wing_beat):
    """Her, heading +x, feet on z = 0, at step `step` of STEPS of a tripod walk."""
    skin = mat('skin', rough=0.42, spec=0.35, attr=True)
    fur = mat('fur', rough=0.6, spec=0.25, attr=True)
    eye = mat('eye', (0.006, 0.004, 0.003), 0.12, 0.6, **{'Coat Weight': 0.3})
    membrane = mat('membrane', (0.55, 0.48, 0.40), 0.12, 0.8, **{'Alpha': 0.20, 'Transmission Weight': 0.0})
    vein = mat('vein', (0.055, 0.032, 0.015), 0.35, 0.5, attr=True)
    leg = mat('leg', rough=0.34, spec=0.45, attr=True)
    Z = 2.55

    # ---- abdomen: six tergites, amber fore and dark aft, pale felt at each joint.
    def bands(u, a):
        s = (1 - u) / 2                      # 0 at the waist, 1 at the tip
        k = min(int(s * 5.6), 5)
        f = s * 5.6 - int(s * 5.6)
        dorsal = math.sin(a)
        amber = (0.46, 0.165, 0.012)
        dark = (0.018, 0.009, 0.004)
        dark_from = (0.72, 0.50, 0.42, 0.34, 0.14, 0.0)[k]
        c = amber if f < dark_from else dark
        if dorsal < -0.2:
            c = (0.30, 0.15, 0.03)
        return c

    def taper(u):
        s = (1 - u) / 2
        groove = 1 - 0.06 * math.exp(-((s * 5.6) % 1.0) ** 2 / 0.006)
        return groove * (1.0 - 0.38 * max(s - 0.45, 0) ** 1.4 * 2.2 - 0.25 * max(0.2 - s, 0) * 4)

    ab = (-3.05, 0, Z + 0.05)
    body(ab, (3.35, 2.15, 1.85), skin, bands, taper, 96)
    hairs(fur, 2600, ab, (3.33, 2.13, 1.83), 0.34, (0.34, 0.20, 0.075), shape=taper, lean=-1.1, width=0.022,
          where=lambda u, a: ((1 - u) / 2 * 5.6) % 1.0 < 0.30)
    hairs(fur, 1500, ab, (3.33, 2.13, 1.83), 0.25, (0.10, 0.06, 0.02), shape=taper, lean=-1.2, width=0.018)
    # ---- thorax, furred all over.
    th = (1.55, 0, Z + 0.25)
    body(th, (1.95, 1.95, 1.75), skin, lambda u, a: (0.04, 0.022, 0.008))
    hairs(fur, 9000, th, (1.9, 1.9, 1.7), 0.62, lambda u, a: (0.46, 0.25, 0.055) if u > -0.6 else (0.38, 0.20, 0.05),
          lean=-0.25, width=0.028)
    body((-0.2, 0, Z), (0.55, 0.62, 0.55), skin)
    # ---- head.
    hd = (4.35, 0, Z - 0.25)
    body(hd, (1.05, 1.75, 1.45), skin, lambda u, a: (0.022, 0.013, 0.006),
         lambda u: 1.0 - 0.18 * max(u, 0))
    hairs(fur, 1800, hd, (1.0, 1.6, 1.4), 0.38, (0.36, 0.23, 0.08), lean=0.1, width=0.02,
          where=lambda u, a: abs(math.cos(a)) < 0.66 or u < -0.3)
    for side in (-1, 1):
        ob, _, _ = body((0, 0, 0), (0.82, 0.52, 1.22), eye)
        ob.location = (4.55, side * 1.38, Z - 0.20)
        ob.rotation_euler = (side * 0.35, 0.15, side * -0.30)
        # antennae: a straight scape, an elbow, a jointed whip.
        wave = 0.35 * math.sin(step / STEPS * 2 * math.pi + side)
        root = Vector((5.3, side * 0.38, Z + 0.15))
        elbow = root + Vector((0.75, side * 0.75, 0.85))
        tube([root, elbow], [0.14, 0.11], leg)
        pts, p = [elbow], elbow.copy()
        way = Vector((0.85, side * (0.42 + 0.2 * wave), 0.12)).normalized()
        for i in range(10):
            way = (way + Vector((0, side * 0.01, -0.085 + 0.01 * wave))).normalized()
            p = p + way * 0.34
            pts.append(p.copy())
        tube(pts, [0.125 - 0.004 * i - (0.022 if i % 2 else 0) for i in range(len(pts))], leg)
        tube([(5.3, side * 0.5, Z - 1.25), (5.75, side * 0.12, Z - 1.6)], [0.22, 0.09], leg)
    # ---- wings, folded back, a little open.
    for side in (-1, 1):
        flutter = wing_beat * (1 if side > 0 else 0.6)
        wing(membrane, vein, (2.0, side * 0.7, Z + 2.02), 8.6, 2.55, side * (0.25 + 0.05 * flutter), 0.05 + 0.05 * flutter)
        wing(membrane, vein, (1.2, side * 0.85, Z + 1.75), 5.8, 1.75, side * (0.36 + 0.07 * flutter), 0.03, True)
    # ---- legs: a tripod gait.
    phase = step / STEPS
    for i, (x, reach, spread) in enumerate(((2.75, 3.0, 3.5), (1.55, -0.1, 4.6), (0.6, -3.9, 4.0))):
        for side in (-1, 1):
            group = (i + (side > 0)) % 2
            t = (phase + 0.5 * group) % 1.0
            swing = t < 0.5
            k = t * 2 if swing else (t - 0.5) * 2
            slide = (-0.75 + 1.5 * k) if swing else (0.75 - 1.5 * k)
            up = math.sin(math.pi * k) * 0.8 if swing else 0.0
            hip = Vector((x, side * 0.9, Z - 1.0))
            foot = Vector((x + reach + slide, side * spread, 0.12 + up))
            knee = hip.lerp(foot, 0.36) + Vector((0.15 * reach, side * 0.55, 1.55 + up * 0.4))
            ankle = hip.lerp(foot, 0.76) + Vector((0, side * 0.25, 0.50 + up * 0.8))
            wide = 1.9 if i == 2 else 1.0
            dark = (0.020, 0.011, 0.005)
            tan = (0.10, 0.045, 0.010)
            tube([hip, hip.lerp(knee, 0.3), hip.lerp(knee, 0.75), knee], [0.30, 0.34, 0.27, 0.16], leg, colour=dark, fuzz=130)
            tube([knee, knee.lerp(ankle, 0.35), knee.lerp(ankle, 0.8), ankle],
                 [0.17, 0.21 * wide, 0.25 * wide, 0.13], leg, colour=tan if i < 2 else dark, fuzz=110)
            pts = [ankle, ankle.lerp(foot, 0.42), ankle.lerp(foot, 0.7) + Vector((0, 0, -0.05)), foot]
            tube(pts, [0.17 * wide ** 0.5, 0.13, 0.09, 0.07], leg, colour=tan, fuzz=40)
            way = (foot - ankle)
            way.z = 0
            way.normalize()
            for c in (-1, 1):
                tip = foot + way * 0.3 + Vector((-way.y, way.x, 0)) * 0.18 * c
                tube([foot, foot.lerp(tip, 0.6) + Vector((0, 0, 0.1)), tip + Vector((0, 0, -0.08))], [0.055, 0.045, 0.012], leg, n=5)


def area(at, to, size, power, colour):
    d = bpy.data.lights.new('a', 'AREA')
    d.size, d.energy, d.color = size, power * 2.2, colour
    ob = bpy.data.objects.new('a', d)
    ob.location = at
    ob.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)


def stage(size, mm_across, heading, step, tilt):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bee(step, math.sin(step / STEPS * 2 * math.pi))
    pivot = bpy.data.objects.new('pivot', None)
    bpy.context.collection.objects.link(pivot)
    for o in bpy.data.objects:
        if o is not pivot and o.parent is None:
            o.parent = pivot
    pivot.rotation_euler = (0, 0, heading)
    ground = make('ground', [(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [(0, 1, 2, 3)], mat('g'), smooth=False)
    ground.is_shadow_catcher = True
    s = bpy.context.scene
    cam = bpy.data.cameras.new('c')
    cam.type = 'ORTHO'
    cam.ortho_scale = mm_across
    c = bpy.data.objects.new('c', cam)
    # The viewer looks a little from below, so her side and legs show.
    c.rotation_euler = (tilt, 0, 0)
    c.location = (0, -60 * math.sin(tilt), 1.8 + 60 * math.cos(tilt))
    bpy.context.collection.objects.link(c)
    s.camera = c
    area((-30, 26, 16), (0, 0, 2), 9, 17000, (1.0, 0.76, 0.52))
    area((26, -6, 7), (0, 0, 2), 5, 7000, (1.0, 0.64, 0.30))
    area((4, 30, 9), (0, 0, 2), 6, 7000, (1.0, 0.80, 0.55))
    area((-6, -30, 40), (0, 0, 2), 26, 7000, (0.80, 0.68, 0.60))
    area((-10, 14, 22), (0, 0, 2), 3, 1800, (1.0, 0.94, 0.85))
    s.world = s.world or bpy.data.worlds.new('w')
    s.world.use_nodes = True
    s.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.03, 0.016, 0.006, 1)
    s.render.engine = 'CYCLES'
    s.cycles.samples = SAMPLES
    s.cycles.use_denoising = True
    s.cycles.transparent_max_bounces = 16
    s.render.threads_mode = 'FIXED'
    s.render.threads = 16
    s.render.film_transparent = True
    s.render.resolution_x = s.render.resolution_y = size
    s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'


def shoot(name):
    bpy.context.scene.render.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)


if ONE:
    stage(900, 19.0, math.radians(20), 1, math.radians(32))
    shoot('bee-look')
else:
    for h in range(HEADINGS):
        for step in range(STEPS):
            stage(SIZE, SIZE / PX_MM, h * 2 * math.pi / HEADINGS, step, math.radians(30))
            shoot('bee-%d-%d' % (h, step))
