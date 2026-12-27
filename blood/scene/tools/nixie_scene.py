"""Models Nixie's instrument and tubes and path traces them in layers, for tools/nixie_pack.py.

    nice -n 10 blender -b --factory-startup -t 20 -P tools/nixie_scene.py -- OUT [--samples 64] [--only a,b] [--scale 1]

Writes OUT/<pass>.npy (height x width x 4, linear, the top row first). Passes: case_dark case_day light0..light3
back_dark back_day mesh_dark mesh_day glass_dark glass_day lit_back lit_mesh lit_glass lamp_amber lamp_red.

World units are art px (x across, z up, y away); the camera is orthographic and looks down by TILT, so a point's row
is v = 1000 - (y sin t + z cos t)."""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nixie_layout as L  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 64
ONLY = args[args.index('--only') + 1].split(',') if '--only' in args else None
SCALE = float(args[args.index('--scale') + 1]) if '--scale' in args else 1.0
os.makedirs(OUT, exist_ok=True)

SIN, COS = math.sin(L.TILT), math.cos(L.TILT)
R = random.Random(16)


def Z(v, y=0.0):
    """The height at which a point `y` away shows on row `v`."""
    return (1000.0 - v - y * SIN) / COS


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

groups = {}


def put(ob, group):
    if group not in groups:
        c = bpy.data.collections.new(group)
        scene.collection.children.link(c)
        groups[group] = c
    groups[group].objects.link(ob)
    return ob


# ---- materials ----

def material(name, base=(0.5, 0.5, 0.5), metal=0.0, rough=0.5, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = strength
    return m


class Nodes:
    def __init__(self, m):
        self.t = m.node_tree
        self.b = self.t.nodes['Principled BSDF']
        self.coord = self.t.nodes.new('ShaderNodeTexCoord')
        self.geo = self.t.nodes.new('ShaderNodeNewGeometry')

    def noise(self, size, stretch=(1, 1, 1), detail=4.0, rough=0.6):
        """Noise with features about `size` units wide, stretched."""
        mp = self.t.nodes.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = [1.0 / (size * s) for s in stretch]
        self.t.links.new(self.geo.outputs['Position'], mp.inputs['Vector'])
        n = self.t.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = 1.0
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        self.t.links.new(mp.outputs['Vector'], n.inputs['Vector'])
        return n.outputs['Fac']

    def ramp(self, src, stops):
        r = self.t.nodes.new('ShaderNodeValToRGB')
        e = r.color_ramp.elements
        while len(e) < len(stops):
            e.new(0.5)
        for el, (pos, col) in zip(e, stops):
            el.position = pos
            el.color = (*col, 1) if isinstance(col, tuple) else (col, col, col, 1)
        self.t.links.new(src, r.inputs['Fac'])
        return r.outputs['Color']

    def mix(self, fac, a, b, blend='MIX'):
        n = self.t.nodes.new('ShaderNodeMix')
        n.data_type = 'RGBA'
        n.blend_type = blend
        for sock, val in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(val, (int, float)):
                sock.default_value = val
            elif isinstance(val, tuple):
                sock.default_value = (*val, 1)
            else:
                self.t.links.new(val, sock)
        return n.outputs[2]

    def set(self, name, src):
        self.t.links.new(src, self.b.inputs[name])

    def bump(self, src, strength, distance, below=None):
        n = self.t.nodes.new('ShaderNodeBump')
        n.inputs['Strength'].default_value = strength
        n.inputs['Distance'].default_value = distance
        self.t.links.new(src, n.inputs['Height'])
        if below:
            self.t.links.new(below, n.inputs['Normal'])
        self.t.links.new(n.outputs['Normal'], self.b.inputs['Normal'])
        return n.outputs['Normal']


def aluminium(name, tint=(0.55, 0.52, 0.47), grime=1.0):
    """Brushed: fine lines along x and almost nothing else; what wear there is is modelled where hands and screws
    make it."""
    m = material(name, tint, 1.0, 0.42)
    n = Nodes(m)
    brush = n.noise(1.5, (150, 1, 1), 2.0)
    wide = n.noise(5.0, (90, 1, 1), 2.0)
    soft = n.noise(150, (2.0, 1, 1), 2.0, 0.5)
    fine = n.noise(1.3, (1, 1, 1), 2.0)
    col = n.mix(1.0, tint, n.ramp(brush, [(0.34, 0.70), (0.66, 1.26)]), 'MULTIPLY')
    col = n.mix(1.0, col, n.ramp(wide, [(0.35, 0.86), (0.65, 1.12)]), 'MULTIPLY')
    col = n.mix(1.0, col, n.ramp(soft, [(0.3, 1.0 - 0.14 * grime), (0.7, 1.06)]), 'MULTIPLY')
    col = n.mix(n.ramp(fine, [(0.70, 0.0), (0.76, 0.5 * grime)]), col, (0.05, 0.038, 0.026))
    n.set('Base Color', col)
    n.set('Roughness', n.ramp(brush, [(0.3, 0.33), (0.7, 0.50)]))
    n.bump(brush, 0.20, 0.7)
    return m


def crackle(name):
    """Black wrinkle paint, rubbed shiny in places, with dust."""
    m = material(name, (0.012, 0.011, 0.01), 0.0, 0.38)
    n = Nodes(m)
    v = n.t.nodes.new('ShaderNodeTexVoronoi')
    v.feature = 'DISTANCE_TO_EDGE'
    v.inputs['Scale'].default_value = 1.0 / 7.0
    warp = n.t.nodes.new('ShaderNodeVectorMath')
    warp.operation = 'MULTIPLY_ADD'
    warp.inputs[1].default_value = (9, 9, 9)
    n.t.links.new(n.noise(11), warp.inputs[0])
    n.t.links.new(n.geo.outputs['Position'], warp.inputs[2])
    n.t.links.new(warp.outputs[0], v.inputs['Vector'])
    ridge = n.ramp(v.outputs['Distance'], [(0.0, 0.0), (0.28, 1.0)])
    fine = n.noise(2.5)
    first = n.bump(ridge, 0.7, 2.2)
    n.bump(fine, 0.4, 1.0, first)
    wear = n.noise(90, (1.6, 1, 1), 7.0, 0.75)
    col = n.mix(n.ramp(wear, [(0.62, 0.0), (0.7, 0.8)]), (0.010, 0.010, 0.009), (0.10, 0.08, 0.055))
    dust = n.noise(1.6, detail=2.0)
    col = n.mix(n.ramp(dust, [(0.70, 0.0), (0.74, 0.8)]), col, (0.28, 0.24, 0.18))
    n.set('Base Color', col)
    n.set('Roughness', n.ramp(wear, [(0.4, 0.46), (0.75, 0.24)]))
    return m


ALU = aluminium('alu', (0.36, 0.335, 0.30))
ALU_DARK = aluminium('alu_dark', (0.12, 0.105, 0.09), 0.8)
BRIGHT = material('bright', (0.44, 0.41, 0.36), 1.0, 0.42)       # where it is scratched or rubbed through
GRIME = material('grime', (0.030, 0.021, 0.013), 0.3, 0.6)
STEEL = aluminium('steel', (0.30, 0.29, 0.28), 0.7)
NICKEL = material('nickel', (0.42, 0.40, 0.36), 1.0, 0.28)
CRACKLE = crackle('crackle')
BAKELITE = material('bakelite', (0.012, 0.009, 0.008), 0.0, 0.22)
CERAMIC = material('ceramic', (0.10, 0.085, 0.062), 0.0, 0.45)
BRASS = material('brass', (0.36, 0.23, 0.08), 1.0, 0.34)
ANODE = material('anode', (0.075, 0.055, 0.042), 0.85, 0.42)     # the dark nickel mesh
ANODE_BACK = material('anode_back', (0.035, 0.025, 0.02), 0.7, 0.55)
MICA = material('mica', (0.26, 0.23, 0.19), 0.35, 0.3)
WIRE = material('wire', (0.20, 0.16, 0.12), 1.0, 0.35)
DARKHOLE = material('hole', (0.004, 0.003, 0.003), 0.0, 0.7)
INK = material('ink', (0.01, 0.008, 0.006), 0.0, 0.6)
PAPER = material('dial', (0.16, 0.125, 0.075), 0.0, 0.55)
DUSTY = material('dustfleck', (0.30, 0.27, 0.21), 0.0, 0.8)
WOOD = material('bench', (0.05, 0.028, 0.014), 0.0, 0.5)

_n = Nodes(WOOD)
_g = _n.noise(6, (40, 1, 1), 5.0)
_n.set('Base Color', _n.ramp(_g, [(0.35, (0.022, 0.012, 0.006)), (0.65, (0.09, 0.05, 0.024))]))
_n = Nodes(PAPER)
_n.set('Base Color', _n.ramp(_n.noise(30, detail=6.0), [(0.3, (0.12, 0.09, 0.05)), (0.7, (0.19, 0.15, 0.09))]))


def glass_material(name, tint=(1, 1, 1), rough=0.015, ior=1.5, smudge=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*tint, 1)
    b.inputs['Transmission Weight'].default_value = 1.0
    b.inputs['Roughness'].default_value = rough
    b.inputs['IOR'].default_value = ior
    if smudge:
        n = Nodes(m)
        s = n.noise(36, (1, 1, 3), 7.0, 0.75)
        n.set('Roughness', n.ramp(s, [(0.45, rough), (0.62, 0.09), (0.75, 0.02)]))
        # the glass is never quite true
        n.bump(n.noise(60, (1, 1, 2.5), 1.0), 0.12, 6.0)
    return m


GLASS = glass_material('glass')
GETTER = material('getter', (0.34, 0.25, 0.16), 0.9, 0.34)
_n = Nodes(GETTER)
_alpha = _n.ramp(_n.noise(26, (1, 1, 0.6), 6.0, 0.7), [(0.45, 0.0), (0.66, 0.9)])
_n.set('Alpha', _alpha)


# ---- shapes ----

def mesh_object(name, verts, faces, mat, group, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    me.update()
    return put(bpy.data.objects.new(name, me), group)


def box(x0, x1, y0, y1, z0, z1, mat, group, bevel=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, affect='EDGES', profile=0.5)
    me = bpy.data.meshes.new('box')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    ob = put(bpy.data.objects.new('box', me), group)
    mod = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    mod.keep_sharp = True
    return ob


def lathe(cx, cy, profile, mat, group, n=96, axis='z', origin_z=0.0, smooth=True):
    """`profile` is (radius, height) pairs. With axis 'y' the height runs towards the camera from (cx, cy, origin_z)."""
    verts, faces = [], []
    for r, h in profile:
        for i in range(n):
            a = 2 * math.pi * i / n
            if axis == 'z':
                verts.append((cx + r * math.cos(a), cy + r * math.sin(a), h))
            else:
                verts.append((cx + r * math.cos(a), cy - h, origin_z + r * math.sin(a)))
    for k in range(len(profile) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    ob = mesh_object('lathe', verts, faces, mat, group, smooth)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    if smooth:
        ob.data.set_sharp_from_angle(angle=math.radians(40))
    return ob


def tube(points, radius, mat, group, cyclic=False):
    cu = bpy.data.curves.new('wire', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = radius
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    s = cu.splines.new('POLY')
    s.points.add(len(points) - 1)
    for p, co in zip(s.points, points):
        p.co = (*co, 1)
    s.use_cyclic_u = cyclic
    cu.materials.append(mat)
    return put(bpy.data.objects.new('wire', cu), group)


def text(body, size, pos, mat, group, face=True):
    cu = bpy.data.curves.new('text', 'FONT')
    cu.body = body
    cu.size = size
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.extrude = 0.4
    cu.space_character = 1.15
    cu.materials.append(mat)
    ob = put(bpy.data.objects.new('text', cu), group)
    ob.location = pos
    ob.rotation_euler = (math.radians(90), 0, 0)
    return ob


def screw(u, v, y, r, group='case', turn=None):
    """A slotted cheese head, facing the camera, its seat at depth y."""
    z = Z(v, y)
    lathe(u, y, [(r * 1.32, 0.0), (r * 1.30, 2.0), (r * 1.06, 2.6), (r * 1.02, 1.0)], ALU_DARK, group, 48, 'y', z)
    head = lathe(u, y, [(r, 0.0), (r, 7.0), (r * 0.9, 9.5), (r * 0.55, 10.8), (0.01, 11.2)], STEEL, group, 48, 'y', z)
    a = R.uniform(0, math.pi) if turn is None else turn
    cut = box(-r * 1.2, r * 1.2, -4.0, 4.0, -r * 0.14, r * 0.14, DARKHOLE, group, 0)
    cut.rotation_euler = (0, a, 0)
    cut.location = (u, y - 10.6, z)
    cut.hide_render = True
    cut.hide_viewport = True
    mod = head.modifiers.new('slot', 'BOOLEAN')
    mod.object = cut
    mod.operation = 'DIFFERENCE'
    mod.solver = 'EXACT'
    mod.material_mode = 'TRANSFER'


# ---- the instrument ----

jewels = []


def facets(u, z, r, mat):
    """A cut jewel: the front half of a coarse ball, flat faced."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=Matrix.Rotation(0.3, 4, 'Y'))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y > 0.05], context='VERTS')
    for vert in bm.verts:
        vert.co = Vector((u + vert.co.x * r, -115.0 + vert.co.y * r * 0.62, z + vert.co.z * r))
    me = bpy.data.meshes.new('jewel')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return put(bpy.data.objects.new('jewel', me), 'case')


def lit(ob, u, v, r, edge, core):
    """The jewel as it shines: a soft core behind the facets, each face its own strength."""
    rng = random.Random(7)
    z = Z(v, -112)
    ob.data.materials.clear()
    levels = []
    for k in range(10):
        t = k / 9
        colour = tuple(a + (b - a) * t * t for a, b in zip(edge, core))
        m = material('lit%d_%d' % (int(u), k), (0.0, 0.0, 0.0), 0.0, 0.3, colour, 0.16 + 1.5 * t ** 2)
        ob.data.materials.append(m)
        levels.append(m)
    for face in ob.data.polygons:
        c = face.center
        far = math.hypot(c.x - u, c.z - z) / r
        glow = math.exp(-(far / 0.52) ** 2) * rng.uniform(0.6, 1.4)
        face.material_index = min(max(int(glow * 9 + 0.5), 0), 9)


def case():
    # the top deck, aluminium: its top face carries the sockets, its front is the worn rail
    top = Z(915.0)
    box(30, 1050, -130, 140, Z(1082.0, -130), top, ALU, 'case', 5.0)
    # a darker chassis under it, set back, with the black panel on its face
    box(52, 1028, -100, 130, Z(1402.0, -112), Z(1082.0, -100), ALU_DARK, 'case', 4.0)
    box(70, 1010, -112, -96, Z(1376.0, -112), Z(1098.0, -112), CRACKLE, 'case', 4.0)
    # the foot flange and two end cheeks
    box(36, 1044, -126, -60, Z(1414.0, -126), Z(1388.0, -126), ALU_DARK, 'case', 4.0)
    for x0, x1 in ((14.0, 36.0), (1046.0, 1066.0)):
        box(x0, x1, -112, 130, Z(1412.0, -112), Z(940.0, -112), BAKELITE, 'case', 7.0)
    for u, v in ((66, 1000), (1014, 1000)):
        screw(u, v, -130, 21)
    for u, v in ((104, 1334), (976, 1334), (976, 1124)):
        screw(u, v, -112, 15)
    for u in (250, 830):
        screw(u, 1050, -130, 8)

    # bakelite collars and ceramic sockets under the tubes
    for cx in L.TUBES:
        lathe(cx, 0, [(R_ := 112.0, top - 1), (112.0, top + 8), (106.0, top + 13), (100.0, top + 13),
                      (98.0, top + 4)], BAKELITE, 'case')
        lathe(cx, 0, [(98.0, top), (98.0, top + 16), (92.0, top + 19), (60.0, top + 19), (0.1, top + 19)], CERAMIC,
              'case')
        # two socket screws and solder tags that stick out
        for side in (-1, 1):
            lathe(cx + side * 104, -36, [(7.5, top + 8), (7.5, top + 17), (4.0, top + 20), (0.1, top + 20)], NICKEL,
                  'case', 24)
            tube([(cx + side * 62, -88, top + 4), (cx + side * 70, -104, top + 18), (cx + side * 78, -106, top + 17)],
                 2.4, BRASS, 'case')

    # the colon: a small neon bulb on a ceramic post
    cx = L.COLON_X
    lathe(cx, 0, [(30.0, top), (30.0, top + 12), (18.0, top + 16), (13.0, top + 22)], BAKELITE, 'case', 48)
    lathe(cx, 0, [(12.0, top + 16), (12.0, Z(700.0)), (19.0, Z(694.0)), (20.0, Z(668.0)), (15.0, Z(664.0))], NICKEL,
          'case', 48)
    for side, v in ((-1, 624.0), (1, 556.0)):
        tube([(cx + side * 9, 8, Z(668.0)), (cx + side * 17, 8, Z(648.0)), (cx + side * 17, 8, Z(v)), (cx, 6, Z(v))],
             1.0, WIRE, 'case')
    for v in (556.0, 624.0):
        tube([(cx - 9, 0, Z(v)), (cx + 9, 0, Z(v))], 5.0, WIRE, 'case')
    bulb = [(16.0, Z(668.0)), (27.0, Z(655.0)), (28.0, Z(540.0)), (24.0, Z(520.0)), (13.0, Z(507.0)), (6.0, Z(500.0)),
            (7.0, Z(490.0)), (0.1, Z(484.0))]
    lathe(cx, 0, bulb, glass_material('bulb', (1, 0.96, 0.9), 0.02, 1.25, False), 'case', 48)

    # the lamps: a nickel bezel and a faceted jewel each
    def jewel(u, v, r, colour, group_mat):
        z = Z(v, -112)
        lathe(u, -112, [(r * 1.42, 0.0), (r * 1.40, 8.0), (r * 1.24, 12.0), (r * 1.10, 9.0), (r * 1.04, 3.0)],
              NICKEL if r < 30 else BRASS, 'case', 48, 'y', z)
        lathe(u, -112, [(r * 1.04, 2.0), (r, 3.0), (0.1, 3.0)], DARKHOLE, 'case', 48, 'y', z)
        jewels.append((u, v, r, facets(u, z, r, group_mat)))

    amber = glass_material('amber', (0.42, 0.17, 0.02), 0.06, 1.55, False)
    ruby = glass_material('ruby', (0.34, 0.012, 0.008), 0.06, 1.65, False)
    for u, v in L.AMBER:
        jewel(u, v, L.AMBER_R, None, amber)
    jewel(L.RED[0], L.RED[1], L.RED_R, None, ruby)

    # the meter: bakelite bezel, an aged dial, ticks and a small legend
    mu, mv, mw, mh = L.METER
    face = -124.0
    box(mu - mw / 2, mu + mw / 2, -130, -100, Z(mv + mh / 2, -130), Z(mv - mh / 2, -130), BAKELITE, 'case', 9.0)
    dial = -133.0
    box(mu - mw / 2 + 22, mu + mw / 2 - 22, dial, -129, Z(mv + mh / 2 - 34, dial), Z(mv - mh / 2 + 20, dial), PAPER,
        'case', 1.0)
    pu, pv = L.NEEDLE_PIVOT
    for i in range(21):
        a = (i / 20 - 0.5) * 2 * L.NEEDLE_SWING
        r0, r1 = L.NEEDLE_LONG - (15 if i % 5 == 0 else 8), L.NEEDLE_LONG - 2
        tube([(pu + r0 * math.sin(a), dial - 1, Z(pv - r0 * math.cos(a), dial - 1)),
              (pu + r1 * math.sin(a), dial - 1, Z(pv - r1 * math.cos(a), dial - 1))], 1.5 if i % 5 == 0 else 0.9, INK,
             'case')
    for i, label in ((0, '0'), (10, '50'), (20, '100')):
        a = (i / 20 - 0.5) * 2 * L.NEEDLE_SWING
        r = L.NEEDLE_LONG - 30
        text(label, 15, (pu + r * math.sin(a), dial - 1, Z(pv - r * math.cos(a), dial - 1)), INK, 'case')
    text('mA', 19, (pu, dial - 1, Z(pv - 42, dial - 1)), INK, 'case')
    lathe(pu, -133, [(26.0, 0.0), (26.0, 6.0), (20.0, 12.0), (0.1, 13.0)], BAKELITE, 'case', 48, 'y', Z(pv + 8, -133))
    for du, dv in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        screw(mu + du * (mw / 2 - 13), mv + dv * (mh / 2 - 13), -130, 6)

    # two knobs, knurled, with a painted index
    for u, v, r, a in ((380.0, 1304.0, 50.0, -0.7), (560.0, 1316.0, 33.0, 0.5)):
        z = Z(v, -112)
        lathe(u, -112, [(r * 1.18, 0.0), (r * 1.16, 5.0), (r * 1.0, 8.0)], NICKEL, 'case', 64, 'y', z)
        k = lathe(u, -112, [(r, 6.0), (r, 36.0), (r * 0.86, 40.0), (r * 0.80, 58.0), (r * 0.72, 62.0), (0.1, 63.0)],
                  BAKELITE, 'case', 120, 'y', z)
        for vert in k.data.vertices:                                    # knurling on the skirt
            dx, dz = vert.co.x - u, vert.co.z - z
            d = math.hypot(dx, dz)
            if d > r * 0.93:
                f = 1.0 - 0.07 * (0.5 + 0.5 * math.sin(36 * math.atan2(dz, dx)))
                vert.co.x, vert.co.z = u + dx * f, z + dz * f
        tube([(u + math.sin(a) * r * 0.18, -176, z + math.cos(a) * r * 0.18),
              (u + math.sin(a) * r * 0.70, -175, z + math.cos(a) * r * 0.70)], 2.6, CERAMIC, 'case')

    text('HT', 17, (112, -114, Z(1243.0, -114)), CERAMIC, 'case')
    text('— 170 V', 15, (190, -114, Z(1243.0, -114)), CERAMIC, 'case')
    text('Nr 1405', 14, (905, -131, Z(1062.0, -131)), INK, 'case')

    wear()

    # thin dust: many small specks, more along the ledges
    for _ in range(1100):
        u = R.uniform(40, 1040)
        where = R.random()
        if where < 0.45:
            v, y = R.uniform(918, 1078), -130.6
        elif where < 0.6:
            v, y = R.uniform(1064, 1080), -130.6
        else:
            v, y = R.uniform(1100, 1372), -112.6
        k = R.uniform(0.3, 1.0) ** 2 * 1.15
        box(u - k, u + k, y, y + 0.5, Z(v, y) - k * 0.7, Z(v, y) + k * 0.7, DUSTY, 'case', 0)


def stroke(points, radius, mat, y=-130.25):
    """A mark on a face at depth y, thinning to its ends."""
    ob = tube([(u, y, Z(v, y)) for u, v in points], radius, mat, 'case')
    for i, pt in enumerate(ob.data.splines[0].points):
        t = i / max(len(points) - 1, 1)
        pt.radius = 0.15 + math.sin(math.pi * t) ** 0.6


def scratch(u, v, angle, long, radius, mat=None, bend=0.0):
    pts = []
    for i in range(9):
        t = i / 8 - 0.5
        side = bend * (0.25 - t * t) * long
        pts.append((u + t * long * math.cos(angle) - side * math.sin(angle),
                    v + t * long * math.sin(angle) + side * math.cos(angle)))
    stroke(pts, radius, mat or BRIGHT)


def wear():
    """What forty years on a bench leave on the rail."""
    # a few real scratches
    scratch(322, 978, 0.17, 190, 0.75, bend=0.05)
    scratch(352, 990, 0.20, 70, 0.45)
    scratch(712, 1036, -0.09, 150, 0.6, bend=-0.04)
    scratch(874, 962, 0.62, 62, 0.7)
    scratch(588, 946, -0.42, 34, 0.55)
    scratch(180, 1042, -0.05, 120, 0.4)
    # hairlines where it is picked up, at both ends
    for _ in range(46):
        u = R.choice((R.gauss(120, 45), R.gauss(955, 45), R.uniform(60, 1020)))
        scratch(u, R.uniform(930, 1070), R.gauss(0.0, 0.22), R.uniform(5, 22), R.uniform(0.14, 0.24))
    # round each screw: the marks of the driver, and dirt that stayed
    for u, v, r, y in ((66, 1000, 21, -130.25), (1014, 1000, 21, -130.25), (250, 1050, 8, -130.25),
                       (830, 1050, 8, -130.25), (104, 1334, 15, -112.25), (976, 1334, 15, -112.25)):
        for _ in range(int(r * 0.9)):
            a, span, far = R.uniform(0, 6.3), R.uniform(0.25, 1.1), r * R.uniform(1.36, 1.85)
            stroke([(u + far * math.cos(a + span * i / 6), v + far * math.sin(a + span * i / 6)) for i in range(7)],
                   R.uniform(0.18, 0.42), BRIGHT if R.random() < 0.6 else GRIME, y)
        for _ in range(int(r * 2)):
            a, far, k = R.uniform(0.2, 2.9), r * R.uniform(1.32, 1.6), R.uniform(0.4, 1.5)
            x, z = u + far * math.cos(a), v + far * math.sin(a)
            box(x - k, x + k, y, y + 0.4, Z(z, y) - k * 0.6, Z(z, y) + k * 0.6, GRIME, 'case', 0)
    # the edges: rubbed bright along the top, chipped, dirt lying along the foot
    for _ in range(150):
        top = R.random() < 0.55
        u = R.uniform(34, 1046)
        if top:
            v = 919.5 + R.gauss(0, 0.8)
            stroke([(u + R.uniform(2, 20) * i / 3, v + R.uniform(-0.5, 0.5)) for i in range(4)],
                   R.uniform(0.3, 1.0), BRIGHT, -130.8)
        else:
            v = 1076.0 + R.gauss(0, 2.0)
            stroke([(u + R.uniform(3, 34) * i / 3, v + R.uniform(-1.2, 1.2)) for i in range(4)],
                   R.uniform(0.5, 1.8), GRIME, -130.6)


def bench():
    """Behind the instrument by day: the bench's board, far back."""
    wall = material('wall', (0.05, 0.046, 0.042), 0.0, 0.9)
    n = Nodes(wall)
    n.set('Base Color', n.ramp(n.noise(240, detail=3.0), [(0.3, (0.040, 0.037, 0.034)), (0.7, (0.058, 0.053, 0.047))]))
    n.bump(n.noise(7, detail=2.0), 0.25, 1.5)
    box(-500, 1600, 420, 470, -1500, 1600, wall, 'bench', 0)
    box(-500, 1600, -60, 440, Z(1420.0, -60) - 80, Z(1420.0, -60) - 30, WOOD, 'bench', 3)


# ---- the tubes ----

def envelope(cx):
    """Outer profile of the glass, then the inner, as one closed shell."""
    R0, wall = L.GLASS_R - 3, 5.0
    foot, sh, dome = Z(L.GLASS_FOOT), Z(L.GLASS_SHOULDER), Z(L.GLASS_DOME)
    pip = Z(L.GLASS_PIP)
    out = [(R0 - 16, foot), (R0 - 4, foot + 6), (R0, foot + 22), (R0, sh)]
    for i in range(1, 13):                          # the shoulder, a quarter of a squashed circle
        a = math.radians(90 * i / 12)
        out.append((24 + (R0 - 24) * math.cos(a) ** 0.82, sh + (dome - sh) * math.sin(a)))
    out += [(20, dome + 5), (17, dome + 12), (21, dome + 24), (20, pip - 16), (12, pip - 5), (0.1, pip)]
    inner = []
    for r, h in out:
        t = min(max((h - sh) / (dome - sh), 0.0), 1.0)
        w = wall + 9.0 * t
        inner.append((max(r - w, 0.05), h - (w if h > sh else 0)))
    return out + inner[::-1]


def hexmesh(cx, y_at, half, z0, z1, cell, radius, mat, group):
    """A honeycomb of wire bent round the cathodes: `y_at(x)` is its depth at x from the middle."""
    a = cell / math.sqrt(3)                 # corner radius of a flat-topped row
    col = 0
    cu = bpy.data.curves.new('mesh', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = radius
    cu.bevel_resolution = 1

    def stroke(p, q):
        if max(abs(p[0]), abs(q[0])) > half or min(p[1], q[1]) < z0 or max(p[1], q[1]) > z1:
            return
        s = cu.splines.new('POLY')
        s.points.add(1)
        for k, (x, z) in enumerate((p, q)):
            s.points[k].co = (cx + x, y_at(x), z, 1)

    x = -half - cell
    while x < half + cell:
        z = z0 + (col % 2) * cell / 2
        while z < z1 + cell:
            pts = [(x + a * math.cos(math.radians(60 * i)), z + a * math.sin(math.radians(60 * i))) for i in range(6)]
            for i in (0, 1, 2):             # three sides each, the neighbours give the rest
                stroke(pts[i], pts[i + 1])
            z += cell
        x += 1.5 * a
        col += 1
    cu.materials.append(mat)
    put(bpy.data.objects.new('mesh', cu), group)


def tube_parts(i, cx):
    rng = random.Random(100 + i)
    lathe(cx, 0, envelope(cx), GLASS, 'glass%d' % i, 96)
    # the getter's silvery-brown smudge inside the dome, a different shape in each
    side = -1 if i % 2 == 0 else 1
    blob = lathe(cx, 0, [(100.0, Z(350.0)), (96.0, Z(318.0)), (78.0, Z(292.0)), (48.0, Z(276.0)), (16.0, Z(270.0))],
                 GETTER, 'glass%d' % i, 64)
    bm = bmesh.new()
    bm.from_mesh(blob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if (v.co.x - cx) * side < -20 or v.co.y < -30], context='VERTS')
    bm.to_mesh(blob.data)
    bm.free()

    # dust that has settled on the glass, most on the dome
    for _ in range(95):
        a = rng.uniform(-1.4, 1.4)
        high = rng.random() < 0.45
        v = rng.uniform(272.0, 345.0) if high else rng.uniform(345.0, 880.0)
        r = L.GLASS_R - 2.4
        if v < L.GLASS_SHOULDER:
            t = min((L.GLASS_SHOULDER - v) / (L.GLASS_SHOULDER - L.GLASS_DOME), 1.0)
            r = 24 + (r - 24) * max(1.0 - t * t, 0.0) ** 0.41
        x, y = cx + r * math.sin(a), -r * math.cos(a)
        k = 0.25 + rng.random() ** 3 * 0.75
        box(x - k, x + k, y - 0.6, y, Z(v, y) - k, Z(v, y) + k, DUSTY, 'glass%d' % i, 0)

    top_v, foot_v = 352.0, 836.0
    front = lambda x: -58.0 * math.sqrt(max(1.0 - (x / 104.0) ** 2, 0.0))
    back = lambda x: 62.0 * math.sqrt(max(1.0 - (x / 104.0) ** 2, 0.0))
    hexmesh(cx, front, 84.0, Z(805.0, -55), Z(378.0, -55), 23.0, 1.05, ANODE, 'front')
    hexmesh(cx, back, 82.0, Z(805.0, 55), Z(378.0, 55), 23.0, 1.1, ANODE_BACK, 'back')
    # the anode's frame: two side rods and a band top and bottom, with a rivet on each
    for x in (-86.0, 86.0):
        tube([(cx + x, front(x), Z(372.0, -30)), (cx + x, front(x), Z(812.0, -30))], 2.6, ANODE, 'front')
    for v in (376.0, 808.0):
        pts = [(cx + x, front(x), Z(v, front(x))) for x in range(-86, 87, 6)]
        tube(pts, 5.0, ANODE, 'front')
        rv = v - 2 if v < 500 else v + 2
        lathe(cx, front(0) - 3, [(9.5, 0.0), (9.0, 4.0), (6.0, 6.5), (0.1, 7.0)], NICKEL, 'front', 24, 'y',
              Z(rv, front(0) - 3))
    # mica: a pale disc above and below, seen nearly edge on
    for v, r in ((top_v, 96.0), (foot_v, 100.0)):
        z = Z(v)
        lathe(cx, 0, [(0.1, z - 3), (r - 2, z - 3), (r, z), (r - 2, z + 3), (0.1, z + 3)], MICA, 'back', 72)
        for k in range(5):
            a = k * 1.35 + i
            lathe(cx + 74 * math.cos(a), 56 * math.sin(a), [(7.0, z - 6), (7.0, z + 7), (3.0, z + 9), (0.1, z + 9)],
                  NICKEL, 'back', 20)
    # the rods that hold the cathodes, the middle stem, and the leads down into the pressed foot
    for x, y in ((-74.0, 30.0), (74.0, 34.0), (-30.0, 52.0), (36.0, 50.0)):
        tube([(cx + x, y, Z(top_v - 22 - rng.uniform(0, 14))), (cx + x, y, Z(foot_v + 8))], 3.0, ANODE_BACK, 'back')
    tube([(cx + rng.uniform(-8, 8), 20, Z(272.0)), (cx, 20, Z(top_v))], 3.5, ANODE, 'back')
    for k in range(11):
        x = -70 + 14 * k
        y = 36 * math.cos(k * 2.2)
        tube([(cx + x * 0.75, y, Z(foot_v)), (cx + x * 0.95 + rng.uniform(-3, 3), y, Z(854.0)),
              (cx + x * 0.62, y * 0.8, Z(882.0)), (cx + x * 0.62, y * 0.8, Z(900.0))], 1.7, WIRE, 'back')
    # the pressed glass foot and its collar ring
    lathe(cx, 0, [(40.0, Z(888.0)), (78.0, Z(884.0)), (84.0, Z(874.0)), (50.0, Z(866.0)), (20.0, Z(860.0)),
                  (0.1, Z(860.0))], glass_material('press%d' % i, (0.75, 0.72, 0.62), 0.12, 1.5, False), 'back')
    lathe(cx, 0, [(91.0, Z(884.0)), (95.0, Z(878.0)), (95.0, Z(870.0)), (90.0, Z(866.0))], NICKEL, 'front', 72)


# ---- light ----

world = bpy.data.worlds.new('w')
scene.world = world
world.use_nodes = True
BG = world.node_tree.nodes['Background']

lamps = {}


def area(name, pos, aim, size_x, size_y, colour, power):
    l = bpy.data.lights.new(name, 'AREA')
    l.shape = 'RECTANGLE'
    l.size, l.size_y = size_x, size_y
    l.color = colour
    l.energy = power
    ob = bpy.data.objects.new(name, l)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    lamps[name] = ob
    return ob


def rig():
    # dark: a faint warm key from the upper left, a thin edge light from behind on each side
    area('key', (-260, -800, 1150), (480, 0, 0), 420, 420, (1.0, 0.84, 0.66), 2.6e6)
    area('rim_l', (-420, 260, 620), (300, 0, 250), 60, 900, (1.0, 0.80, 0.62), 1.6e6)
    area('rim_r', (1500, 200, 560), (780, 0, 250), 70, 900, (0.86, 0.88, 1.0), 1.3e6)
    # low in front: what a brushed face needs to be seen at all
    area('front', (200, -1100, -250), (540, -120, -10), 1200, 260, (1.0, 0.82, 0.62), 0.6e6)
    area('strip', (1100, -900, 760), (650, 0, 200), 90, 700, (1.0, 0.88, 0.75), 0.5e6)
    # for the glass alone: a wide dim panel that lies on each tube as a broad soft light, and rims too broad to draw
    # a hard line
    area('soft', (-520, -760, 620), (540, 0, 380), 420, 900, (1.0, 0.86, 0.70), 2.4e6)
    area('top', (540, -500, 1500), (540, 0, 700), 900, 260, (1.0, 0.90, 0.78), 1.6e6)
    area('rim_gl', (-520, 120, 560), (300, 0, 300), 340, 900, (1.0, 0.80, 0.62), 0.9e6)
    area('rim_gr', (1600, 80, 520), (780, 0, 300), 340, 900, (0.86, 0.88, 1.0), 0.7e6)
    # day: a window high on the left, soft and a little cool, and the room's dim answer
    area('window', (-700, -760, 1180), (520, 0, 80), 520, 640, (0.80, 0.87, 1.0), 2.4e7)
    area('room', (1500, -900, 300), (540, 0, 100), 800, 800, (1.0, 0.90, 0.80), 3.0e6)


def emitter(name, pos, rx, rz, strength, colour, group):
    """A glowing shape the camera never sees: a lit figure or lamp, as far as what it lights is concerned."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    bmesh.ops.scale(bm, vec=(rx, rx * 0.35, rz), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material(name, (0, 0, 0), 0, 1, colour, strength))
    ob = put(bpy.data.objects.new(name, me), group)
    ob.location = pos
    ob.visible_camera = False
    ob.visible_transmission = False     # or the glass shows the shape itself
    return ob


case()
bench()
rig()
for i, cx in enumerate(L.TUBES):
    tube_parts(i, cx)
    emitter('glow%d' % i, (cx, -4, Z(L.DIGIT_V)), 46, 140, 16.0, (1, 1, 1), 'glow%d' % i)
    # what spills over the front edge: a warm pool on the rail under each tube
    emitter('pool%d' % i, (cx, -178, Z(900.0, -178)), 34, 9, 30.0, (1, 1, 1), 'pool%d' % i)
emitter('colon_glow', (L.COLON_X, -18, Z(590.0)), 9, 46, 14.0, (1.0, 0.32, 0.05), 'colon_glow')

cam = bpy.data.cameras.new('cam')
cam.type = 'ORTHO'
camera = bpy.data.objects.new('cam', cam)
scene.collection.objects.link(camera)
scene.camera = camera


def frame_rows(x0, v0, w, h):
    d = Vector((0, COS, -SIN))
    up = Vector((0, SIN, COS))
    s = 1000.0 - (v0 + h / 2)
    camera.location = Vector((x0 + w / 2, 0, 0)) + up * s - d * 3000
    camera.rotation_euler = (math.radians(90) - L.TILT, 0, 0)
    cam.ortho_scale = max(w, h)
    cam.clip_end = 20000
    scene.render.resolution_x = round(w * SCALE)
    scene.render.resolution_y = round(h * SCALE)


scene.render.engine = 'CYCLES'
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.015
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 10
scene.cycles.transparent_max_bounces = 24
scene.cycles.sample_clamp_indirect = 6.0
scene.render.threads_mode = 'FIXED'
scene.render.threads = 20
scene.view_settings.view_transform = 'Standard'
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.color_depth = '16'


def render(name, show, lights, film, world_colour=(0, 0, 0), world_strength=0.0, hold=()):
    if ONLY and name not in ONLY:
        return
    for g, c in groups.items():
        c.hide_render = g not in show and g not in hold
        for ob in c.objects:
            if ob.type in ('MESH', 'CURVE', 'FONT') and not ob.hide_viewport:
                ob.is_holdout = g in hold
    for n, ob in lamps.items():
        ob.hide_render = n not in lights
    BG.inputs['Color'].default_value = (*world_colour, 1)
    BG.inputs['Strength'].default_value = world_strength
    scene.render.film_transparent = film
    path = os.path.join(OUT, name + '.exr')
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    np.save(os.path.join(OUT, name + '.npy'), a.reshape(h, w, 4)[::-1].astype(np.float16))
    bpy.data.images.remove(img)
    os.remove(path)
    print('DONE', name, flush=True)


TUBE_GLASS = tuple('glass%d' % i for i in range(4))
GLOWS = tuple('glow%d' % i for i in range(4))
DARK = ('key', 'rim_l', 'rim_r', 'strip', 'front')
DAY = ('window', 'room', 'strip', 'rim_r')

frame_rows(0, L.ART_TOP, 1080, L.ART_H)
render('case_dark', ('case', 'colon_glow'), DARK, False, (0.0, 0.0, 0.0), 0.0)
render('case_day', ('case', 'bench', 'colon_glow'), DAY, False, (0.05, 0.056, 0.066), 1.0)
for i in range(4):
    render('light%d' % i, ('case', 'glow%d' % i, 'pool%d' % i), (), False)

# the lamps lit: a square about one of them
half = 100
for name, (u, v), edge, core in (('lamp_amber', L.AMBER[2], (1.0, 0.22, 0.004), (1.0, 0.56, 0.08)),
                                  ('lamp_red', L.RED, (1.0, 0.006, 0.003), (1.0, 0.09, 0.04))):
    for ju, jv, jr, ob in jewels:
        if (ju, jv) == (u, v):
            lit(ob, u, v, jr, edge, core)
    frame_rows(u - half, v - half, 2 * half, 2 * half)
    render(name, ('case',), (), False)

frame_rows(0, L.TUBE_TOP, 1080, L.TUBE_H)
render('back_dark', ('back',), DARK, True, (0.05, 0.035, 0.025), 0.4)
render('back_day', ('back',), DAY, True, (0.05, 0.056, 0.066), 1.0)
render('mesh_dark', ('front',), DARK, True, (0.05, 0.035, 0.025), 0.4)
render('mesh_day', ('front',), DAY, True, (0.05, 0.056, 0.066), 1.0)
GLASS_DARK = ('key', 'soft', 'top', 'rim_gl', 'rim_gr', 'strip')
render('glass_dark', TUBE_GLASS, GLASS_DARK, False)
render('glass_day', TUBE_GLASS, DAY + ('soft',), False, (0.012, 0.014, 0.018), 1.0)
render('lit_back', ('back',) + GLOWS, (), False, hold=('front',))
render('lit_mesh', ('front',) + GLOWS, (), False)
render('lit_glass', TUBE_GLASS + GLOWS, (), False)
