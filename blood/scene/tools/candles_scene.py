"""Models the candle tray and path traces it, for tools/candles_pack.py. All of it our own.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/candles_scene.py -- OUT [bg d0_0 d1_4 colon small ...]

Writes OUT/<name>.npy (height x width x 4, linear, the top row first):
  bg_dark, bg_day      the empty tray, art rows 0..BG_H
  d<place>_<digit>     one digit of candles: r, g, b = the light its three flicker groups throw, each alone, as
                       luminance; a = where wax is
  colon<k>             the same for the colon's pairs at four heights: the battery
  agent<k>, ask        a lit glass cup in colour"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles_layout as L  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
ONLY = args[1:]
os.makedirs(OUT, exist_ok=True)
R = random.Random(19)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def link(ob, coll):
    coll.objects.link(ob)
    return ob


def collection(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


# ---- materials ----

def new_material(name, base, rough=0.5, metal=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Specular IOR Level'].default_value = spec
    return m


def noisy(m, size, detail=5.0):
    t = m.node_tree
    geo = t.nodes.new('ShaderNodeNewGeometry')
    mp = t.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1 / size,) * 3
    n = t.nodes.new('ShaderNodeTexNoise')
    n.inputs['Scale'].default_value = 1.0
    n.inputs['Detail'].default_value = detail
    n.inputs['Roughness'].default_value = 0.62
    t.links.new(geo.outputs['Position'], mp.inputs['Vector'])
    t.links.new(mp.outputs['Vector'], n.inputs['Vector'])
    return n.outputs['Fac']


def ramp(m, source, stops):
    t = m.node_tree
    r = t.nodes.new('ShaderNodeValToRGB')
    el = r.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
    el[1].position, el[1].color = stops[-1][0], (*stops[-1][1], 1)
    for at, c in stops[1:-1]:
        e = el.new(at)
        e.color = (*c, 1)
    t.links.new(source, r.inputs['Fac'])
    return r.outputs['Color']


def bump(m, source, distance, strength=1.0, after=None):
    t = m.node_tree
    b = t.nodes.new('ShaderNodeBump')
    b.inputs['Distance'].default_value = distance
    b.inputs['Strength'].default_value = strength
    t.links.new(source, b.inputs['Height'])
    if after:
        t.links.new(after.outputs['Normal'], b.inputs['Normal'])
    return b


GLOW_DEEP = []  # per group: the emission socket of the wax


def wax_material(name):
    """Wax: cream, a little glossy; `glow` (a vertex attribute) is the light that scatters through it from the flame."""
    m = new_material(name, (0.72, 0.47, 0.17), rough=0.34)
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    b.inputs['Subsurface Weight'].default_value = 1.0
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.55, 0.3)
    b.inputs['Subsurface Scale'].default_value = 7.0
    attr = t.nodes.new('ShaderNodeAttribute')
    attr.attribute_name = 'glow'
    mottle = noisy(m, 7.0, 3.0)
    mul = t.nodes.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    var = t.nodes.new('ShaderNodeMapRange')
    var.inputs['From Min'].default_value = 0.25
    var.inputs['From Max'].default_value = 0.75
    var.inputs['To Min'].default_value = 0.72
    var.inputs['To Max'].default_value = 1.15
    t.links.new(mottle, var.inputs['Value'])
    t.links.new(attr.outputs['Fac'], mul.inputs[0])
    t.links.new(var.outputs['Result'], mul.inputs[1])
    strength = t.nodes.new('ShaderNodeMath')
    strength.operation = 'MULTIPLY'
    strength.inputs[1].default_value = 0.0
    t.links.new(mul.outputs[0], strength.inputs[0])
    b.inputs['Emission Color'].default_value = (1, 1, 1, 1)
    t.links.new(strength.outputs[0], b.inputs['Emission Strength'])
    fine = bump(m, noisy(m, 3.0), 0.5, 0.6)
    t.links.new(fine.outputs['Normal'], b.inputs['Normal'])
    return m, strength.inputs[1]


WAX = [wax_material('wax%d' % g) for g in range(3)]
GLOW = 0.6  # emission of wax right under a flame

wick_mat = new_material('wick', (0.006, 0.004, 0.003), rough=0.9, spec=0.2)

iron = new_material('iron', (0.1, 0.06, 0.04), rough=0.3, metal=0.55)
_b = iron.node_tree.nodes['Principled BSDF']
_t = iron.node_tree
_t.links.new(ramp(iron, noisy(iron, 46.0, 9.0), [(0.38, (0.022, 0.017, 0.015)), (0.5, (0.075, 0.047, 0.031)),
                                              (0.63, (0.14, 0.078, 0.037))]), _b.inputs['Base Color'])
_t.links.new(ramp(iron, noisy(iron, 95.0, 6.0), [(0.42, (0.11,) * 3), (0.62, (0.55,) * 3)]), _b.inputs['Roughness'])
_t.links.new(bump(iron, noisy(iron, 5.0, 4.0), 1.6, 0.8, bump(iron, noisy(iron, 30.0, 2.0), 7.0, 0.7)).outputs['Normal'],
             _b.inputs['Normal'])

rust = new_material('rust', (0.1, 0.05, 0.03), rough=0.45, metal=0.7)
_b = rust.node_tree.nodes['Principled BSDF']
_t = rust.node_tree
_t.links.new(ramp(rust, noisy(rust, 26.0, 10.0), [(0.36, (0.02, 0.015, 0.013)), (0.5, (0.13, 0.075, 0.042)),
                                              (0.64, (0.32, 0.17, 0.075))]), _b.inputs['Base Color'])
_t.links.new(ramp(rust, noisy(rust, 60.0, 6.0), [(0.42, (0.24,) * 3), (0.62, (0.68,) * 3)]), _b.inputs['Roughness'])
_t.links.new(bump(rust, noisy(rust, 3.2, 3.0), 1.4, 0.9, bump(rust, noisy(rust, 17.0, 3.0), 5.0, 0.9)).outputs['Normal'],
             _b.inputs['Normal'])

old_wax = new_material('oldwax', (0.55, 0.43, 0.27), rough=0.24)
old_wax.node_tree.nodes['Principled BSDF'].inputs['Subsurface Weight'].default_value = 0.4
old_wax.node_tree.nodes['Principled BSDF'].inputs['Subsurface Scale'].default_value = 5.0


# the front rim and its lugs: dark forged iron, worn smooth on top
rim_iron = new_material('rimiron', (0.07, 0.045, 0.032), rough=0.34, metal=0.8)
_b = rim_iron.node_tree.nodes['Principled BSDF']
_t = rim_iron.node_tree
_t.links.new(ramp(rim_iron, noisy(rim_iron, 34.0, 8.0), [(0.4, (0.035, 0.024, 0.018)), (0.62, (0.17, 0.10, 0.052))]),
             _b.inputs['Base Color'])
_t.links.new(bump(rim_iron, noisy(rim_iron, 4.0, 3.0), 0.8, 0.6).outputs['Normal'], _b.inputs['Normal'])

wax_pool = new_material('pool', (0.62, 0.45, 0.24), rough=0.1)
_b = wax_pool.node_tree.nodes['Principled BSDF']
_b.inputs['Transmission Weight'].default_value = 0.55
_b.inputs['IOR'].default_value = 1.44
_b.inputs['Emission Color'].default_value = (1.0, 0.45, 0.1, 1)
_b.inputs['Emission Strength'].default_value = 0.012


def mesh_object(name, bm, coll, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    return link(ob, coll)


def lathe(rings, seg, place):
    """rings: list of (radius(theta), z(theta), glow); joins them into a surface."""
    bm = bmesh.new()
    glow = bm.verts.layers.float.new('glow')
    made = []
    for radius, z, g in rings:
        row = []
        for k in range(seg):
            th = math.tau * k / seg
            rr = radius(th)
            v = bm.verts.new((place[0] + rr * math.cos(th), place[1] + rr * math.sin(th), place[2] + z(th)))
            v[glow] = g(th) if callable(g) else g
            row.append(v)
        made.append(row)
    for a, b in zip(made, made[1:]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    bm.faces.new(made[-1])
    return bm


def tube(points, radii, seg, coll, mat, glow=0.0):
    bm = bmesh.new()
    layer = bm.verts.layers.float.new('glow')
    rows = []
    for i, (p, r) in enumerate(zip(points, radii)):
        p = Vector(p)
        d = Vector(points[min(i + 1, len(points) - 1)]) - Vector(points[max(i - 1, 0)])
        d.normalize()
        a = d.orthogonal().normalized()
        b = d.cross(a)
        row = []
        for k in range(seg):
            th = math.tau * k / seg
            v = bm.verts.new(p + (a * math.cos(th) + b * math.sin(th)) * r)
            v[layer] = glow(i) if callable(glow) else glow
            row.append(v)
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    bm.faces.new(rows[0][::-1])
    bm.faces.new(rows[-1])
    return mesh_object('tube', bm, coll, mat)


THROUGH = [19.0]        # how far down a candle its flame's light shows through


def through(h, z):
    """The light scattering through wax at height z of a candle h tall."""
    return math.exp(-max(h - z, 0.0) / THROUGH[0]) + 0.045 * math.exp(-max(h - z, 0.0) / 80.0)


def puddle(x, y, reach, coll, mat, seed, high=5.0, glow=0.0):
    """Wax that ran out on the iron: a flat, ragged, rounded pool."""
    off = Vector((seed * 3.1, seed * 1.7, 0))

    def edge(th):
        return reach * (1.0 + 0.62 * noise.noise(off + Vector((math.cos(th) * 1.6, math.sin(th) * 1.6, 0)))
                        + 0.2 * noise.noise(off + Vector((math.cos(th) * 5, math.sin(th) * 5, 3))))

    rings = []
    for t, z in ((1.0, -0.4), (0.97, 0.45), (0.88, 0.82), (0.7, 0.9), (0.45, 1.0), (0.2, 1.05)):
        rings.append((lambda th, t=t: edge(th) * t, lambda th, z=z: z * high, glow * (1.3 - t)))
    return mesh_object('puddle', lathe(rings, 40, (x, y, 0)), coll, mat)


def candle(x, y, h, rad, coll, wax, seed, lean, drips=True):
    off = Vector((seed * 2.3, seed * 0.7, seed))
    deep = R.uniform(0.5, 1.9)      # how far the flame has melted into it
    side = R.uniform(1.5, 6.5)      # how much lower one side of the rim burnt

    def wob(th, z):
        return 1.0 + 0.09 * noise.noise(off + Vector((math.cos(th) * 1.4, math.sin(th) * 1.4, z / 26.0))) \
            + 0.035 * noise.noise(off + Vector((math.cos(th) * 5, math.sin(th) * 5, z / 7.0)))

    def lip(th):
        # the rim burns lower on one side
        return h + 3.4 * noise.noise(off + Vector((math.cos(th) * 1.3, math.sin(th) * 1.3, 9))) \
            - side * max(math.cos(th - seed), 0.0) ** 3

    seg = 48
    rings = []
    for i in range(15):
        t = i / 14.0
        swell = 1.0 + 0.16 * max(1.0 - t * 7.0, 0.0) ** 2
        rings.append((lambda th, t=t, swell=swell: rad * swell * wob(th, t * h),
                      lambda th, t=t: t * (lip(th) - 2.0), lambda th, t=t: through(h, t * h)))
    for rr, dz, g in ((0.99, -0.6, 1.0), (0.93, 0.5, 1.15), (0.82, 0.5, 1.25), (0.72, -0.8, 1.3), (0.6, -3.6, 1.0),
                      (0.3, -5.2, 0.85), (0.08, -5.6, 0.8)):
        rings.append((lambda th, rr=rr: rad * rr * wob(th, h), lambda th, dz=dz: lip(th) + (dz * deep if dz < 0 else dz), g))
    ob = mesh_object('candle', lathe(rings, seg, (x, y, 0)), coll, wax)
    for v in ob.data.vertices:
        t = min(max(v.co.z / h, 0.0), 1.0)
        v.co.x += lean[0] * t
        v.co.y += lean[1] * t
    top = Vector((x + lean[0], y + lean[1], h))

    # the wick: up out of the melt and over, its tip burnt
    bend = R.uniform(0, math.tau)
    pts = [top + Vector((math.cos(bend) * 4.0 * t * t, math.sin(bend) * 4.0 * t * t, -6.0 + 15.0 * t - 2.0 * t * t))
           for t in (0.0, 0.25, 0.5, 0.7, 0.85, 1.0)]
    tube(pts, [1.2, 1.15, 1.05, 0.95, 0.85, 0.65], 8, coll, wick_mat)

    if drips:
        for d in range(R.choice((1, 2, 2, 3))):
            th = R.uniform(math.pi * 1.0, math.pi * 2.0) if d < 2 else R.uniform(0, math.tau)
            to = R.uniform(0.05, 0.6)
            n = 12
            path, wide = [], []
            for i in range(n):
                t = i / (n - 1)
                z = h - 0.5 - t * (1.0 - to) * h
                a = th + 0.12 * noise.noise(off + Vector((d, t * 4, 0)))
                rr = rad * wob(a, z) + 0.2
                path.append((x + lean[0] * z / h + rr * math.cos(a), y + lean[1] * z / h + rr * math.sin(a), z))
                wide.append(1.7 + 0.5 * noise.noise(off + Vector((t * 6, d, 4))) + (1.7 if i == n - 2 else 0.0)
                            + (-0.9 if i == n - 1 else 0.0) + (0.9 if i < 2 else 0.0))
            tube(path, wide, 10, coll, wax, glow=lambda i, path=path: through(h, path[i][2]) * 0.9)
    puddle(x + R.uniform(-4, 4), y + R.uniform(-5, 2), rad * R.uniform(1.15, 1.6), coll, wax, seed + 0.5,
           high=R.uniform(2.5, 6.0), glow=0.08)
    return top


def lamp(name, at, power, colour, radius, coll):
    d = bpy.data.lights.new(name, 'POINT')
    d.energy = power
    d.color = colour
    d.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, d)
    ob.location = at
    return link(ob, coll)


FLAME = 80000.0  # watts: world units are pixels


# ---- the tray ----
tray = collection('tray')


def floor_disc():
    rings = [(lambda th, r=r: r, lambda th: 0.0, 0.0) for r in (L.TRAY_R + 8, L.TRAY_R * 0.6, L.TRAY_R * 0.3, 4.0)]
    mesh_object('floor', lathe(rings, 128, (540, 0, 0)), tray, iron, smooth=False)


def band(prof, mat, seg=240, lumpy=1.6):
    """A ring of iron: prof is (radius, height) up and over."""
    rings = []
    for i, (r, z) in enumerate(prof):
        rings.append((lambda th, r=r, i=i: r + lumpy * noise.noise(Vector((th * 40, i, 0))),
                      lambda th, z=z, i=i: z + lumpy * noise.noise(Vector((th * 33, i, 5))), 0.0))
    bm = lathe(rings, seg, (540, 0, 0))
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[-1]], context='FACES_ONLY')
    mesh_object('band', bm, tray, mat)


def block(at, size, turn, mat, coll, bevel=3.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    ob = mesh_object('block', bm, coll, mat, smooth=False)
    ob.location = at
    ob.rotation_euler = (0, 0, turn)
    m = ob.modifiers.new('b', 'BEVEL')
    m.width = bevel
    m.segments = 3
    return ob


TR = L.TRAY_R
floor_disc()
# the wall and its rounded lip
band([(TR - 8, -2), (TR - 4, 10), (TR - 4, L.RIM_H - 10), (TR + 1, L.RIM_H + 3), (TR + 14, L.RIM_H + 8),
      (TR + 34, L.RIM_H + 9), (TR + 52, L.RIM_H + 6), (TR + 62, L.RIM_H - 5), (TR + 58, L.RIM_H - 20),
      (TR + 24, L.RIM_H - 28), (TR + 18, -76), (TR + 30, -86), (TR + 30, -112), (TR + 12, -122), (TR - 6, -190), (TR - 40, -420)],
     rim_iron, lumpy=0.7)
# lugs round the rim
for k in range(14):
    th = math.tau * (k + 0.5) / 14 + 0.05 * (L.jitter(k) - 0.5)
    at = (540 + (TR + 56) * math.cos(th), (TR + 56) * math.sin(th), L.RIM_H - 24)
    block(at, (26, 40, 76), th, rim_iron, tray, 5.0)
    block((at[0], at[1], at[2] + 42), (33, 48, 11), th, rim_iron, tray, 3.0)
    rivet = bmesh.new()
    bmesh.ops.create_icosphere(rivet, subdivisions=2, radius=5.5)
    ob = mesh_object('rivet', rivet, tray, rim_iron)
    ob.location = (at[0] + 14 * math.cos(th), at[1] + 14 * math.sin(th), at[2] - 6)


def pool(x, y, reach, seed, high):
    """Old wax: a thin rounded pool, half clear, its edge standing a little proud."""
    off = Vector((seed * 3.1, seed * 1.7, 0))

    def edge(th):
        return reach * (1.0 + 0.3 * noise.noise(off + Vector((math.cos(th) * 1.1, math.sin(th) * 1.1, 0))))

    rings = [(lambda th, t=t: edge(th) * t, lambda th, z=z: z * high, 0.0) for t, z in
             ((1.0, -0.2), (0.985, 0.55), (0.95, 0.92), (0.89, 1.0), (0.8, 0.72), (0.62, 0.48), (0.35, 0.42),
              (0.08, 0.45))]
    mesh_object('pool', lathe(rings, 56, (x, y, 0)), tray, wax_pool)


# old pools along the foot of the wall, a few with what is left of a candle in them
for k, (deg, inset, reach) in enumerate(((193, 62, 34), (207, 120, 17), (232, 58, 22), (262, 74, 15), (288, 52, 27),
                                         (322, 100, 14), (352, 58, 30), (14, 66, 19), (58, 60, 24), (121, 66, 28),
                                         (158, 80, 16))):
    th = math.radians(deg)
    x, y = 540 + (TR - inset) * math.cos(th), (TR - inset) * math.sin(th)
    pool(x, y, reach, k + 7, R.uniform(2.6, 3.8))
    pool(x + reach * 0.8 * R.uniform(-1, 1), y + reach * 0.5 * R.uniform(-1, 1), reach * 0.45, k + 40, 2.4)
    if k in (0, 4, 8):
        h = R.uniform(10, 20)
        bm = lathe([(lambda th, rr=rr: rr, lambda th, z=z: z, 0.0) for rr, z in
                    ((13, 0), (10.5, h * 0.4), (10, h), (7.5, h + 1.5), (3, h - 2))], 32, (x, y, 0))
        mesh_object('stub', bm, tray, old_wax)
        tube([(x, y, h - 3), (x + 1, y, h + 6), (x + 6, y - 1, h + 8)], [1.5, 1.3, 0.9], 6, tray, wick_mat)
    elif k in (6, 9):
        tube([(x, y, 2), (x + 2, y, 9), (x + 9, y - 2, 11)], [1.5, 1.3, 1.0], 6, tray, wick_mat)

# ---- camera ----
cam_data = bpy.data.cameras.new('cam')
cam_data.sensor_fit = 'HORIZONTAL'
cam_data.sensor_width = 36.0
cam_data.lens = 36.0 * L.FAR / 1080.0
cam_data.shift_y = (L.CY - 1170.0) / 1080.0
cam_data.clip_start = 100.0
cam_data.clip_end = 30000.0
cam = bpy.data.objects.new('cam', cam_data)
cam.location = (540.0, -L.FAR * math.cos(L.ELEV), L.FAR * math.sin(L.ELEV))
cam.rotation_euler = (math.pi / 2 - L.ELEV, 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.use_denoising = True
scene.cycles.sample_clamp_indirect = 6.0
scene.cycles.max_bounces = 6
scene.render.resolution_x, scene.render.resolution_y = 1080, 2340
scene.render.use_border = True
scene.render.use_crop_to_border = True
scene.view_settings.view_transform = 'Raw'
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '16'
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new('w')
scene.world.use_nodes = True
BG = scene.world.node_tree.nodes['Background']


def shoot(box, samples, world=(0, 0, 0)):
    """Renders art pixels box = (x0, row0, w, h)."""
    x0, v0, w, h = box
    r = scene.render
    r.border_min_x, r.border_max_x = x0 / 1080.0, (x0 + w) / 1080.0
    r.border_min_y, r.border_max_y = 1.0 - (v0 + h) / 2340.0, 1.0 - v0 / 2340.0
    scene.cycles.samples = min(samples, int(os.environ.get('CANDLES_SAMPLES', '999')))
    BG.inputs['Color'].default_value = (*world, 1)
    path = os.path.join(OUT, '_shot.exr')
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    iw, ih = img.size
    a = np.empty(iw * ih * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    os.remove(path)
    a = a.reshape(ih, iw, 4)[::-1]
    # the border may round a pixel either way, also off the window's sides
    full = np.zeros((h, w, 4), np.float32)
    cut = max(0, -x0)
    wide = min(iw, w - cut)
    full[:min(ih, h), cut:cut + wide] = a[:min(ih, h), :wide]
    return full


def shoot_wide(box, samples, world=(0, 0, 0)):
    """As `shoot`, for a box that may reach past the window's sides: the frame is widened round it."""
    x0, v0, w, h = box
    pad = max(0, -x0, x0 + w - 1080)
    if pad == 0:
        return shoot(box, samples, world)
    wide = 1080 + 2 * pad
    r = scene.render
    r.resolution_x = wide
    cam_data.lens = 36.0 * L.FAR / wide
    cam_data.shift_y = (L.CY - 1170.0) / wide
    r.border_min_x, r.border_max_x = (x0 + pad) / wide, (x0 + pad + w) / wide
    r.border_min_y, r.border_max_y = 1.0 - (v0 + h) / 2340.0, 1.0 - v0 / 2340.0
    scene.cycles.samples = min(samples, int(os.environ.get('CANDLES_SAMPLES', '999')))
    BG.inputs['Color'].default_value = (*world, 1)
    path = os.path.join(OUT, '_shot.exr')
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    iw, ih = img.size
    a = np.empty(iw * ih * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    os.remove(path)
    r.resolution_x = 1080
    cam_data.lens = 36.0 * L.FAR / 1080.0
    cam_data.shift_y = (L.CY - 1170.0) / 1080.0
    full = np.zeros((h, w, 4), np.float32)
    a = a.reshape(ih, iw, 4)[::-1]
    full[:min(ih, h), :min(iw, w)] = a[:h, :w]
    return full


def want(name):
    return not ONLY or any(name == o or name.startswith(o + '_') or (o.endswith('*') and name.startswith(o[:-1]))
                           for o in ONLY)


def save(name, a):
    np.save(os.path.join(OUT, name + '.npy'), a.astype(np.float16))
    print('DONE', name, flush=True)


LUMA = np.array((0.2126, 0.7152, 0.0722), np.float32)


def lit_set(name, candles, box, samples=56):
    """candles: (x, y, h, radius, group, seed, lean). The three groups' light and the wax mask."""
    coll = collection(name)
    lamps = [[], [], []]
    state = R.getstate()
    R.seed(name.__hash__() if False else sum(map(ord, name)))
    for x, y, h, rad, g, seed, lean in candles:
        R.seed(seed * 977 + int(x))
        top = candle(x, y, h, rad, coll, WAX[g][0], seed, lean)
        lamps[g].append(lamp('l', top + Vector((0, -2.0, 21.0)), 0.0, (1, 1, 1), 5.0, coll))
    R.setstate(state)
    out = np.zeros((box[3], box[2], 4), np.float32)
    for g in range(3):
        if not lamps[g]:
            continue
        for k in range(3):
            WAX[k][1].default_value = GLOW if k == g else 0.0
            for ob in lamps[k]:
                ob.data.energy = FLAME if k == g else 0.0
        out[..., g] = shoot_wide(box, samples)[..., :3] @ LUMA
    # the mask: wax alone, glowing white, in front of black
    for k in range(3):
        for ob in lamps[k]:
            ob.data.energy = 0.0
    swap = []
    white = bpy.data.materials.new('white')
    white.use_nodes = True
    nt = white.node_tree
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    black = bpy.data.materials.new('black')
    black.use_nodes = True
    b = black.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0, 0, 0, 1)
    b.inputs['Specular IOR Level'].default_value = 0.0
    waxes = [w[0] for w in WAX]
    for c in (coll, tray):
        for ob in c.objects:
            if ob.type == 'MESH':
                m = ob.data.materials[0]
                swap.append((ob, m))
                ob.data.materials[0] = white if m in waxes or (c is coll and m is wick_mat) else black
    out[..., 3] = np.clip(shoot_wide(box, 8)[..., 0], 0, 1)
    for ob, m in swap:
        ob.data.materials[0] = m
    for ob in list(coll.objects):
        data = ob.data
        kind = ob.type
        bpy.data.objects.remove(ob)
        (bpy.data.meshes if kind == 'MESH' else bpy.data.lights).remove(data)
    bpy.data.collections.remove(coll)
    bpy.data.materials.remove(white)
    bpy.data.materials.remove(black)
    save(name, out)


def digit_box(centre):
    return (int(round(centre - L.CELL_W / 2)), L.CELL_TOP, L.CELL_W, L.CELL_H)


for p, px in enumerate(L.PLACES):
    for d in range(10):
        if not want(f'd{p}_{d}'):
            continue
        cs = [(px + x, y, h, rad, g, d * 50 + i + 1, (lx, ly))
              for i, (x, y, h, rad, lx, ly, g, _) in enumerate(L.figure(d))]
        lit_set(f'd{p}_{d}', cs, digit_box(px))

def colon_box():
    u, v, _ = L.screen(L.COLON_X, 0.0, 0.0)
    return (int(round(u)) - L.SMALL_W // 2, int(round(v)) - L.SMALL_UP, L.SMALL_W, L.SMALL_H)


def small_box(x, y):
    u, v, _ = L.screen(x, y, 0.0)
    return (int(round(u)) - L.SMALL_W // 2, int(round(v)) - L.SMALL_UP, L.SMALL_W, L.SMALL_H)


for k in range(4):
    if want(f'colon{k}'):
        THROUGH[0] = 46.0
        lit_set(f'colon{k}', [(x, y, L.colon_high(k, i), 11.5, i % 3, 60 + i, (0.0, 0.0))
                              for i, (x, y) in enumerate(L.COLON)], colon_box())
        THROUGH[0] = 19.0


def glass_material(name, tint):
    m = new_material(name, tint, rough=0.06)
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Transmission Weight'].default_value = 1.0
    b.inputs['IOR'].default_value = 1.45
    return m


def cup(name, at, tint, lamp_colour, power, glow):
    """A little glass with a light in it."""
    coll = collection(name)
    x, y = at
    g = glass_material(name, tint)
    prof = [(3, 1), (21, 2), (24, 7), (27, 46), (28.5, 48), (26.5, 49), (24.5, 46), (22, 9), (3, 8)]
    mesh_object('glass', lathe([(lambda th, r=r: r, lambda th, z=z: z, 0.0) for r, z in prof], 48, (x, y, 0)), coll, g)
    # ribs, so that it reads as a glass and not a stick
    for k in range(14):
        th = math.tau * k / 14
        tube([(x + 23.8 * math.cos(th), y + 23.8 * math.sin(th), 8), (x + 26.8 * math.cos(th), y + 26.8 * math.sin(th), 43)],
             [1.7, 1.9], 8, coll, g)
    wax = new_material(name + 'w', tint, rough=0.4)
    bw = wax.node_tree.nodes['Principled BSDF']
    bw.inputs['Emission Color'].default_value = (*lamp_colour, 1)
    bw.inputs['Emission Strength'].default_value = glow
    mesh_object('tealight', lathe([(lambda th, r=r: r, lambda th, z=z: z, 0.0) for r, z in
                                   ((20, 9), (20, 24), (17, 25), (4, 23))], 32, (x, y, 0)), coll, wax)
    tube([(x, y, 22), (x + 1, y, 31)], [1.3, 0.9], 6, coll, wick_mat)
    lamp('c', (x, y, 41), power, lamp_colour, 6.0, coll)
    return coll


def small(name, at, **k):
    coll = cup(name, at, **k)
    save(name, shoot_wide(small_box(*at), 96))
    for ob in list(coll.objects):
        data, kind = ob.data, ob.type
        bpy.data.objects.remove(ob)
        (bpy.data.meshes if kind == 'MESH' else bpy.data.lights).remove(data)
    bpy.data.collections.remove(coll)


for k, at in enumerate(L.AGENTS):
    if want(f'agent{k}'):
        small(f'agent{k}', at, tint=(0.95, 0.85, 0.62), lamp_colour=(1.0, 0.55, 0.16), power=200000.0, glow=1.0)
if want('ask'):
    small('ask', L.ASK, tint=(0.9, 0.012, 0.008), lamp_colour=(1.0, 0.012, 0.004), power=520000.0, glow=2.2)

# ---- the tray itself ----
for name, world in (('bg_dark', (0, 0, 0)), ('bg_day', (0.010, 0.013, 0.022))):
    if not want(name):
        continue
    coll = collection(name)
    # what the flames of the time throw on the rim and the iron round them
    for px in L.PLACES:
        lamp('t', (px, -40, 150), 360000.0, (1.0, 0.50, 0.17), 60.0, coll)
    lamp('front', (640, -260, 210), 140000.0, (1.0, 0.52, 0.2), 30.0, coll)
    lamp('rimr', (1050, -200, 150), 200000.0, (1.0, 0.50, 0.18), 20.0, coll)
    lamp('riml', (20, -230, 190), 150000.0, (1.0, 0.50, 0.18), 16.0, coll)
    for a in (-2.45, -2.0, -1.55, -1.1, -0.65):
        lamp('lip', (540 + (TR - 70) * math.cos(a), (TR - 70) * math.sin(a), 165), 150000.0, (1.0, 0.54, 0.22), 14.0,
             coll)
    for x, y in ((140, -760), (540, -840), (940, -760)):
        lamp('edge', (x, y, 210), 130000.0, (1.0, 0.52, 0.2), 40.0, coll)
    if name == 'bg_day':
        # dusk in a window high on the left, cool
        lamp('window', (-500, -500, 900), 2.6e7, (0.45, 0.58, 1.0), 260.0, coll)
        lamp('back', (1500, 900, 500), 5.0e6, (0.75, 0.66, 0.9), 200.0, coll)
    save(name, shoot((0, 0, 1080, L.BG_H), 128, world))
    for ob in list(coll.objects):
        data = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.lights.remove(data)
    bpy.data.collections.remove(coll)
