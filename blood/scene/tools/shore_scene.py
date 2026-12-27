"""Path traces the Shore: the pressed sand, its figures and the rocks. Red is the moon's light alone, green the sky's,
so the phone can colour each by the hour.

    blender -b --factory-startup -P tools/shore_scene.py -- SRC OUT [--only rocks,sand,figures] [--digits 0,5]
        [--samples 48]

SRC holds Poly Haven's `namaqualand_boulder_02/`, `_03/`, `_05/` and `boulder_01/` (their 2k blend downloads)."""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shore_strokes as S  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT = os.path.abspath(args[0]), os.path.abspath(args[1])
ONLY = args[args.index('--only') + 1].split(',') if '--only' in args else ['rocks', 'sand', 'figures']
DIGITS = [int(v) for v in args[args.index('--digits') + 1].split(',')] if '--digits' in args else list(range(10))
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 48
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 3
scene.cycles.filter_width = 1.3
scene.render.threads_mode = 'FIXED'
scene.render.threads = 24
scene.render.resolution_x, scene.render.resolution_y = S.W, S.H
scene.render.film_transparent = True
scene.view_settings.view_transform = 'Raw'
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.color_depth = '16'

cam = bpy.data.cameras.new('cam')
cam.sensor_fit = 'HORIZONTAL'
cam.sensor_width = 36
cam.lens = 36 * S.FOCAL / S.W
cam.shift_y = (S.HORIZON - S.H / 2) / S.W
eye = bpy.data.objects.new('cam', cam)
scene.collection.objects.link(eye)
eye.location = (0, 0, S.EYE)
eye.rotation_euler = (math.pi / 2, 0, 0)
scene.camera = eye

# the moon: ahead and to the right, low; a small soft disc
MOON = Vector((0.30, 1.0, 0.27)).normalized()
sun = bpy.data.lights.new('moon', 'SUN')
sun.color = (1, 0, 0)
sun.energy = 2.6
sun.angle = math.radians(1.5)
moon = bpy.data.objects.new('moon', sun)
scene.collection.objects.link(moon)
moon.rotation_euler = MOON.to_track_quat('Z', 'Y').to_euler()
world = bpy.data.worlds.new('sky')
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0, 1, 0, 1)
bg.inputs[1].default_value = 0.55


def mesh_from(name, verts, faces, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def sand_material():
    """Black basalt sand: near black grains, a few pale and glassy ones, damp enough to glint."""
    m = bpy.data.materials.new('sand')
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    pos = nt.nodes.new('ShaderNodeNewGeometry')
    vor = nt.nodes.new('ShaderNodeTexVoronoi')
    vor.inputs['Scale'].default_value = 240.0
    nt.links.new(pos.outputs['Position'], vor.inputs['Vector'])
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(vor.outputs['Color'], sep.inputs[0])

    def ramp(out, stops):
        r = nt.nodes.new('ShaderNodeValToRGB')
        r.color_ramp.interpolation = 'CONSTANT'
        els = r.color_ramp.elements
        while len(els) < len(stops):
            els.new(0.5)
        for e, (at, v) in zip(els, stops):
            e.position, e.color = at, (v, v, v, 1)
        nt.links.new(out, r.inputs[0])
        return r.outputs[0]

    nt.links.new(ramp(sep.outputs[0], [(0, .012), (.3, .024), (.65, .045), (.92, .09), (.988, .42)]), bsdf.inputs['Base Color'])
    nt.links.new(ramp(sep.outputs[1], [(0, .55), (.55, .38), (.86, .22), (.975, .07)]), bsdf.inputs['Roughness'])
    bsdf.inputs['IOR'].default_value = 1.45
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.9
    bump.inputs['Distance'].default_value = 0.004
    nt.links.new(vor.outputs['Distance'], bump.inputs['Height'])
    bump.invert = True
    nt.links.new(bump.outputs[0], bsdf.inputs['Normal'])
    return m


def grid(rows, cols, name, mat, z_of):
    """A sheet of sand laid out in screen space, so that it is as fine near by as far off."""
    y = S.rows_to_y(rows).astype(np.float32)[:, None]
    x = ((cols - S.W / 2) / S.FOCAL).astype(np.float32)[None, :] * y
    y = np.repeat(y, x.shape[1], 1)
    z = z_of(x, y)
    verts = np.stack([x, y, z], -1).reshape(-1, 3)
    n, m = x.shape
    i = np.arange((n - 1) * m - 0).reshape(n - 1, m)[:, :-1].ravel()
    faces = np.stack([i, i + m, i + m + 1, i + 1], -1)
    return mesh_from(name, verts, faces, mat), x, y


def pebbles(mat):
    rng = np.random.default_rng(11)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1)
    proto = bpy.context.object
    v = np.array([p.co[:] for p in proto.data.vertices], np.float32)
    v *= (0.75 + 0.5 * S.value_noise(v[:, 0] + v[:, 2], v[:, 1] - v[:, 2], 0.8, 5))[:, None]
    proto.data.vertices.foreach_set('co', v.ravel())
    proto.data.materials.clear()
    proto.data.materials.append(mat)
    stone = bpy.data.materials.new('stone')
    stone.use_nodes = True
    stone.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.24, .24, .24, 1)
    stone.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .2
    proto.data.materials.clear()
    proto.data.materials.append(stone)
    mesh = proto.data
    bpy.data.objects.remove(proto)
    for k in range(520):
        row = rng.uniform(640, 1560)
        y = S.rows_to_y(row)
        x = (rng.uniform(-20, 1100) - S.W / 2) / S.FOCAL * y
        big = rng.random() ** 6
        r = 0.005 + 0.018 * big
        # none where the figures are pressed
        if S.NEAR - 0.14 < y < S.FAR + 0.14 and abs(x) * S.FOCAL / y < 430:
            continue
        ob = bpy.data.objects.new('p', mesh)
        ob.location = (x, y, float(S.sand(np.float32(x), np.float32(y))) + r * 0.15)
        ob.scale = (r * rng.uniform(.8, 1.4), r * rng.uniform(.8, 1.3), r * rng.uniform(.55, .9))
        ob.rotation_euler = (0, 0, rng.uniform(0, 6.3))
        scene.collection.objects.link(ob)


def render(name, border=None):
    scene.render.use_border = border is not None
    scene.render.use_crop_to_border = border is not None
    if border:
        x0, y0, w, h = border
        scene.render.border_min_x = x0 / S.W
        scene.render.border_max_x = (x0 + w) / S.W
        scene.render.border_min_y = 1 - (y0 + h) / S.H
        scene.render.border_max_y = 1 - y0 / S.H
    scene.render.filepath = f'{OUT}/{name}.exr'
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(scene.render.filepath)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    np.save(f'{OUT}/{name}.npy', a.reshape(h, w, 4)[::-1].astype(np.float16))
    bpy.data.images.remove(im)
    os.remove(scene.render.filepath)
    print('rendered', name, w, h, flush=True)


SAND = sand_material()

# ---- the sand and its figures
if 'sand' in ONLY or 'figures' in ONLY:
    rows = np.arange(585.0, 1580.0, 1.35)
    cols = np.arange(-60.0, 1141.0, 1.35)
    ob, gx, gy = grid(rows, cols, 'sand', SAND, S.sand)
    base = S.sand(gx, gy)
    pebbles(SAND)

    def shape(z):
        co = np.stack([gx, gy, z], -1).astype(np.float32).ravel()
        ob.data.vertices.foreach_set('co', co)
        ob.data.update()

    if 'sand' in ONLY:
        render('sand')
    if 'figures' in ONLY:
        for place in range(5):
            x0, y0 = S.box(place)
            sx = S.W / 2 + S.FOCAL * gx / gy
            sy = S.HORIZON + S.FOCAL * S.EYE / gy
            near = (np.abs(sx - x0 - S.SPRITE[0] / 2) < 165) & (sy > y0 - 30) & (sy < y0 + S.SPRITE[1] + 30)
            for d in ([10] if place == 4 else DIGITS):
                lines = S.dots() if d == 10 else S.strokes(place, d)
                z = base.copy()
                dist = S.distance(lines, gx[near], gy[near], d == 10)
                z[near] = S.carved(base[near], gx[near], gy[near], dist)
                shape(z)
                render(f'fig{place}_{d}', (x0, y0, *S.SPRITE))
                np.save(f'{OUT}/water{place}_{d}.npy', S.water(lines, place, d == 10))
            shape(base)
    for o in list(scene.collection.objects):
        if o.type == 'MESH':
            bpy.data.objects.remove(o)


# ---- the rocks
def rock_material(src, name):
    """The scan's own colour and relief, in grey, dark and wet."""
    img = None
    for n in os.listdir(f'{SRC}/{src}/textures'):
        if 'diff' in n:
            img = bpy.data.images.load(f'{SRC}/{src}/textures/{n}')
    nor = None
    for n in os.listdir(f'{SRC}/{src}/textures'):
        if 'nor' in n:
            nor = bpy.data.images.load(f'{SRC}/{src}/textures/{n}')
            nor.colorspace_settings.name = 'Non-Color'
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    bw = nt.nodes.new('ShaderNodeRGBToBW')
    nt.links.new(tex.outputs[0], bw.inputs[0])
    dim = nt.nodes.new('ShaderNodeMath')
    dim.operation = 'POWER'
    dim.inputs[1].default_value = 1.7
    nt.links.new(bw.outputs[0], dim.inputs[0])
    dark = nt.nodes.new('ShaderNodeMath')
    dark.operation = 'MULTIPLY'
    dark.inputs[1].default_value = 0.4
    nt.links.new(dim.outputs[0], dark.inputs[0])
    nt.links.new(dark.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.34
    if nor:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = nor
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = 1.4
        nt.links.new(t.outputs[0], nm.inputs['Color'])
        nt.links.new(nm.outputs[0], bsdf.inputs['Normal'])
    return m


def scan(src, lod):
    with bpy.data.libraries.load(f'{SRC}/{src}/{src}.blend') as (have, take):
        take.objects = [n for n in have.objects if n.endswith(f'LOD{lod}')]
    me = take.objects[0].data
    me.materials.clear()
    me.materials.append(rock_material(src, src))
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', v)
    v = v.reshape(-1, 3)
    centre = (v.min(0) + v.max(0)) / 2
    v -= (centre[0], centre[1], v[:, 2].min())
    me.vertices.foreach_set('co', v.ravel())
    return me


def place(me, at, scale, turn, tilt=(0, 0)):
    ob = bpy.data.objects.new('rock', me)
    ob.location, ob.scale, ob.rotation_euler = at, scale, (tilt[0], tilt[1], math.radians(turn))
    scene.collection.objects.link(ob)


if 'rocks' in ONLY:
    rocks = [scan(f'namaqualand_boulder_0{n}', 1) for n in (3, 5)] + [scan('boulder_01', 1)]
    heap = scan('namaqualand_boulder_02', 1)
    rng = np.random.default_rng(23)
    wide = [max(np.ptp([v.co[0] for v in me.vertices]), np.ptp([v.co[1] for v in me.vertices])) for me in rocks + [heap]]

    def boulder(col, foot, y, px, kind=None):
        """A block `px` wide on the art, standing with its foot at height `foot` metres over the sea."""
        k = int(rng.integers(len(rocks))) if kind is None else kind
        s = px / S.FOCAL * y / wide[k]
        place((rocks + [heap])[k], ((col - S.W / 2) / S.FOCAL * y, y, foot), (s, s, s * rng.uniform(.85, 1.2)),
              rng.uniform(0, 360), tuple(rng.uniform(-.25, .25, 2)))

    # the headland: blocks piled under a ridge that falls from the top left to a low point past the middle
    ridge = [(-80, 115), (60, 135), (140, 175), (215, 250), (300, 262), (390, 318), (480, 345), (560, 360), (640, 378)]
    cols, tops = zip(*ridge)
    for col in np.arange(-90.0, 625.0, 13.0):
        t = float(np.interp(col, cols, tops)) + rng.uniform(-10, 14)
        y = float(np.interp(col, [-90, 200, 640], [55, 75, 140])) + rng.uniform(-6, 6)
        high = (S.HORIZON - t) / S.FOCAL * y + S.EYE
        px = float(np.clip((S.HORIZON - t) * 0.55, 22, 120))
        step = px / S.FOCAL * y * 0.34
        level = -0.3 * step
        while level + step * 1.2 < high:
            boulder(col + rng.uniform(-18, 18), level, y + rng.uniform(-3, 3), px * rng.uniform(.8, 1.3))
            level += step
        boulder(col, high - step * 1.3, y, px * rng.uniform(.6, 1.0))
    # sea rocks, then the heap at the near left, standing in the surf
    for col, row, y, px in [(330, 470, 27, 74), (385, 476, 25, 40), (255, 486, 22, 118), (150, 500, 19, 190),
                            (20, 505, 18, 230), (95, 545, 13.5, 180), (-30, 570, 11.5, 250), (190, 560, 12.0, 96),
                            (70, 610, 9.6, 130), (235, 530, 15.0, 70), (-10, 650, 8.3, 150)]:
        foot = S.EYE - (row - S.HORIZON) / S.FOCAL * y
        boulder(col, foot, y, px)
    boulder(120, -0.05, 16.0, 260, 3)
    # the sea: whatever lies under it is not seen
    bpy.ops.mesh.primitive_plane_add(size=1200, location=(0, 560, 0))
    bpy.context.object.is_holdout = True
    moon.rotation_euler = Vector((0.55, 0.75, 0.36)).normalized().to_track_quat('Z', 'Y').to_euler()
    sun.energy = 3.0
    bg.inputs[1].default_value = 0.22
    render('rocks')
print('done', flush=True)
