"""Path traces the Shore: the pressed sand, its figures and the rocks. Red is the moon's light alone, green the sky's,
so the phone can colour each by the hour.

    blender -b --factory-startup -P tools/shore_scene.py -- SRC OUT [--only rocks,sand,figures] [--digits 0,5]
        [--samples 48]

SRC holds Poly Haven's `namaqualand_boulder_02/`, `_03/`, `_05/`, `boulder_01/`, `namaqualand_cliff_02/` and
`coastal_cliff_04/` (their 2k blend downloads)."""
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
ONLY = args[args.index('--only') + 1].split(',') if '--only' in args else ['rocks', 'sand', 'figures', 'foam']
DIGITS = [int(v) for v in args[args.index('--digits') + 1].split(',')] if '--digits' in args else list(range(10))
SAND_BOX = (0, 580, 1080, 980)
if '--box' in args:
    SAND_BOX = tuple(int(v) for v in args[args.index('--box') + 1].split(','))
PLACES = [int(v) for v in args[args.index('--places') + 1].split(',')] if '--places' in args else list(range(5))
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
    # a coat of water lies on the sand, thick by the sea and gone in patches nearer us; it follows the ripples,
    # not each grain
    def math_node(op, a, b=None):
        n = nt.nodes.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    xyz = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(pos.outputs['Position'], xyz.inputs[0])
    patch = nt.nodes.new('ShaderNodeTexNoise')
    patch.inputs['Scale'].default_value = 2.6
    nt.links.new(pos.outputs['Position'], patch.inputs['Vector'])
    wet = math_node('ADD', math_node('MULTIPLY', math_node('SUBTRACT', xyz.outputs[1], 3.3), 0.55),
                    math_node('MULTIPLY', math_node('SUBTRACT', patch.outputs[0], 0.5), 3.0))
    wet = math_node('MINIMUM', math_node('MAXIMUM', wet, 0.0), 1.0)
    nt.links.new(math_node('ADD', math_node('MULTIPLY', wet, 0.7), 0.3), bsdf.inputs['Coat Weight'])
    nt.links.new(math_node('ADD', math_node('MULTIPLY', wet, -0.11), 0.17), bsdf.inputs['Coat Roughness'])
    bsdf.inputs['Coat IOR'].default_value = 1.33
    fine = nt.nodes.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 55.0
    nt.links.new(pos.outputs['Position'], fine.inputs['Vector'])
    film = nt.nodes.new('ShaderNodeBump')
    film.inputs['Strength'].default_value = 0.5
    film.inputs['Distance'].default_value = 0.006
    nt.links.new(fine.outputs[0], film.inputs['Height'])
    nt.links.new(film.outputs[0], bsdf.inputs['Coat Normal'])
    return m


def sheen_light():
    """What the wet sand mirrors along the moon's way: a tall soft glow standing where its reflections look, seen by
    nothing but glossy rays. Blue, so that it has a channel of its own."""
    m = bpy.data.materials.new('sheen')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    att = nt.nodes.new('ShaderNodeAttribute')
    att.attribute_name = 'glow'
    em.inputs[0].default_value = (0, 0, 1, 1)
    nt.links.new(att.outputs['Fac'], em.inputs[1])
    em.inputs[1].default_value = 1.0
    nt.links.new(em.outputs[0], out.inputs[0])
    rows = np.linspace(560.0, 1900.0, 90)
    cols = np.linspace(-300.0, 1500.0, 140)
    c, r = np.meshgrid(cols, rows)
    y = S.rows_to_y(r)
    ground = np.stack([(c - S.W / 2) / S.FOCAL * y, y, np.zeros_like(y)], -1)
    ray = ground - (0, 0, S.EYE)
    ray[..., 2] *= -1
    ray /= np.linalg.norm(ray, axis=-1, keepdims=True)
    verts = (ground + ray * 30.0).reshape(-1, 3)
    path = 985.0 - 0.04 * (r - S.HORIZON)
    wide = 55.0 + 0.11 * (r - S.HORIZON)
    fall = np.interp(r, [560, 700, 850, 1000, 1150, 1350, 1900], [1.6, 1.4, 1.0, 0.55, 0.36, 0.16, 0.04])
    glow = (5.0 * fall * (np.exp(-((c - path) / wide) ** 2) + 0.035)).ravel()
    n, k = r.shape
    i = np.arange(n * k).reshape(n, k)[:-1, :-1].ravel()
    ob = mesh_from('sheen', verts, np.stack([i, i + k, i + k + 1, i + 1], -1), m)
    ob.data.attributes.new('glow', 'FLOAT', 'POINT').data.foreach_set('value', glow.astype(np.float32))
    ob.visible_camera = ob.visible_diffuse = ob.visible_shadow = ob.visible_transmission = False
    return ob


def grain_mesh(name, mat, sub, rough, seed):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=1)
    proto = bpy.context.object
    me = proto.data
    bpy.data.objects.remove(proto)
    v = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', v)
    v = v.reshape(-1, 3)
    v *= np.random.default_rng(seed).uniform(1 - rough, 1 + rough, len(v))[:, None].astype(np.float32)
    me.vertices.foreach_set('co', v.ravel())
    me.materials.append(mat)
    return me


def scatter(meshes, at, size, rng, name='grains', turn=True):
    """Instances at `at` (n x 3) of one of `meshes`, each of radii `size` (n x 3)."""
    made = []
    for p, s in zip(at.tolist(), size.tolist()):
        ob = bpy.data.objects.new(name, meshes[int(rng.integers(len(meshes)))])
        ob.location, ob.scale = p, s
        if turn:
            ob.rotation_euler = tuple(rng.uniform(0, 6.3, 3))
        scene.collection.objects.link(ob)
        made.append(ob)
    return made


def rim_grains(meshes, lines, place, dot, rng):
    """Loose wet sand heaped along a figure's edge: thick in places, a thin scatter in others, some slumped into the
    channel, crumbs flung out."""
    x0, y0 = S.box(place)
    n = 60000
    sx = rng.uniform(x0, x0 + S.SPRITE[0], n)
    y = S.rows_to_y(rng.uniform(y0 + 4, y0 + S.SPRITE[1] - 4, n))
    x = (sx - S.W / 2) / S.FOCAL * y
    edge = S.distance(lines, x.astype(np.float32), y.astype(np.float32), dot) - S.RX
    heap = S.heaped(x, y)
    near = np.exp(-((edge - 0.022) / 0.020) ** 2) * (0.25 + 0.75 * heap)
    out = 0.012 * np.exp(-((edge - 0.04) / 0.022) ** 2) * (edge > 0)
    slump = 0.25 * np.exp(-((edge + 0.006) / 0.006) ** 2) * (S.value_noise(x, y, 0.05, 41) > 0.68)
    keep = rng.random(n) < near * 0.55 + out + slump
    x, y, edge, heap = x[keep], y[keep], edge[keep], heap[keep]
    big = rng.random(len(x)) ** 3
    r = 0.0042 + 0.0105 * big * (0.45 + 0.55 * heap)
    pile = rng.random(len(x)) ** 2 * (0.3 + 0.7 * heap) * 0.022 * np.exp(-((edge - 0.022) / 0.016) ** 2)
    z = S.carved(S.sand(x.astype(np.float32), y.astype(np.float32)), x, y, edge + S.RX) + r * 0.4 + pile
    size = r[:, None] * rng.uniform((0.8, 0.8, 0.55), (1.4, 1.3, 1.0), (len(x), 3))
    return scatter(meshes, np.stack([x, y, z], -1), size, rng)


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
    for k in range(260):
        row = rng.uniform(640, 1560)
        y = S.rows_to_y(row)
        x = (rng.uniform(-20, 1100) - S.W / 2) / S.FOCAL * y
        big = rng.random() ** 6
        r = 0.004 + 0.008 * big
        # none where the figures are pressed
        if S.NEAR - 0.14 < y < S.FAR + 0.14 and abs(x) * S.FOCAL / y < 500:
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
    sheen_light()
    rng = np.random.default_rng(5)
    # on the sand the moon stands higher and to the right, so that grains and heaps are round and not their own shadow
    moon.rotation_euler = Vector((0.55, -0.10, 0.83)).normalized().to_track_quat('Z', 'Y').to_euler()
    grain = [grain_mesh(f'grain{i}', SAND, 1, 0.45, i) for i in range(5)]

    def shape(z):
        co = np.stack([gx, gy, z], -1).astype(np.float32).ravel()
        ob.data.vertices.foreach_set('co', co)
        ob.data.update()

    if 'sand' in ONLY:
        render('sand', SAND_BOX)
    if 'figures' in ONLY:
        for place in PLACES:
            x0, y0 = S.box(place)
            sx = S.W / 2 + S.FOCAL * gx / gy
            sy = S.HORIZON + S.FOCAL * S.EYE / gy
            near = (np.abs(sx - x0 - S.SPRITE[0] / 2) < 180) & (sy > y0 - 30) & (sy < y0 + S.SPRITE[1] + 30)
            for d in ([10] if place == 4 else DIGITS):
                lines = S.dots() if d == 10 else S.strokes(place, d)
                z = base.copy()
                dist = S.distance(lines, gx[near], gy[near], d == 10)
                z[near] = S.carved(base[near], gx[near], gy[near], dist)
                shape(z)
                loose = rim_grains(grain, lines, place, d == 10, rng)
                render(f'fig{place}_{d}', (x0, y0, *S.SPRITE))
                bpy.data.batch_remove(loose)
                np.save(f'{OUT}/water{place}_{d}.npy', S.water(lines, place, d == 10))
            shape(base)
    bpy.data.batch_remove([o for o in scene.collection.objects if o.type == 'MESH'])
    moon.rotation_euler = MOON.to_track_quat('Z', 'Y').to_euler()


# ---- the foam: real bubbles
def plain(name, colour, rough, ior=1.45, through=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (colour, colour, colour, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['IOR'].default_value = ior
    b.inputs['Transmission Weight'].default_value = through
    return m


def cells(x, y, size, seed):
    """For points on the water: how far from the wall between their two nearest cell centres, in cells."""
    u, v = x / size, y / size
    iu, iv = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    one = np.full(x.shape, 9.0)
    two = one.copy()
    for dv in (-2, -1, 0, 1, 2):
        for du in (-2, -1, 0, 1, 2):
            i, j = iu + du, iv + dv
            h = (i * 374761393 + j * 668265263 + seed * 982451653) & 0xffffffff
            h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
            a = ((h ^ (h >> 16)) & 0xffff) / 65535.0
            h = (h * 2654435761) & 0xffffffff
            b = ((h >> 11) & 0xffff) / 65535.0
            d = np.hypot(i + a - u, j + b - v)
            nearer = d < one
            two = np.where(nearer, one, np.minimum(two, d))
            one = np.minimum(one, d)
    return two - one


def foam_front(x):
    """The sheet's own ragged front, in metres seaward of the wash's line."""
    return 0.13 * (S.value_noise(x, x * 0, 0.34, 51) - 0.5) + 0.07 * (S.value_noise(x, x * 0, 0.11, 52) - 0.5)


def lace(x, s):
    """How thick the foam lies at x metres across and s metres behind its front, 0..1."""
    n = lambda cell, seed: S.value_noise(x, s, cell, seed) - 0.5
    wx = x + 0.34 * n(0.42, 53) + 0.11 * n(0.13, 54)
    ws = s + 0.34 * n(0.42, 55) + 0.11 * n(0.13, 56)
    patch = S.value_noise(x, s, 0.62, 57)
    thick = S.smooth(0.25, 0.8, patch)
    big = cells(wx, ws * 0.8, 0.36, 58)
    mid = cells(wx, ws * 0.85, 0.15, 59)
    little = cells(wx, ws, 0.062, 60)
    far = S.smooth(0.0, 2.6, s)
    width = (0.34 - 0.26 * far) * (0.25 + 1.5 * thick)
    net = 1 - S.smooth(width * 0.45, width + 0.03, big)
    net = np.maximum(net, (1 - S.smooth(width * 0.35, width * 0.9 + 0.02, mid)) * S.smooth(0.45, 0.7, S.value_noise(x, s, 0.3, 61)))
    net *= 1 - 0.75 * (1 - S.smooth(0.05, 0.3, little)) * S.smooth(0.4, 0.75, S.value_noise(x, s, 0.19, 62))
    net *= 1 - S.smooth(2.2, 3.9, s + 1.6 * n(0.8, 63))
    # the front: a heaped, broken roll of foam, wide in places and a thread in others
    deep = 0.025 + 0.30 * S.smooth(0.3, 0.85, S.value_noise(x, x * 0, 0.45, 64)) ** 2
    front = np.exp(-np.maximum(s, 0) / deep) * (0.55 + 0.45 * S.smooth(0.03, 0.22, little + 0.3 * thick))
    return np.where(s < 0, 0.0, np.maximum(net, front * 1.15)).clip(0, 1)


def bubbles(x, y, z, much, rng, meshes, scale=1.0):
    big = rng.random(len(x)) ** 6
    r = (0.0032 + 0.014 * big * much) * scale
    lift = z + r * 0.25 + rng.random(len(x)) * 0.016 * much ** 3
    size = r[:, None] * rng.uniform((0.85, 0.85, 0.55), (1.25, 1.25, 0.9), (len(x), 3))
    return scatter(meshes, np.stack([x, y, lift], -1), size, rng, 'bubble', False)


def clear_scene():
    bpy.data.batch_remove([o for o in scene.collection.objects if o.type == 'MESH'])


if 'foam' in ONLY:
    rng = np.random.default_rng(31)
    froth = [grain_mesh(f'bubble{i}', plain(f'froth{i}', 0.55 + 0.12 * i, 0.12, 1.33, 0.25), 2, 0.04, i) for i in range(3)]
    n = 1_100_000
    y = np.sqrt(rng.uniform(4.9 ** 2, 9.6 ** 2, n))
    x = rng.uniform(-0.40, 0.40, n) * y
    s = y - S.FOAM_REST - foam_front(x)
    much = lace(x, s)
    keep = rng.random(n) < much ** 1.6 * 0.62 + 0.004 * ((s > 0) & (s < 2.5))
    bubbles(x[keep], y[keep], 0.0, much[keep], rng, froth)
    render('foam', (0, S.FOAM_ROWS[0], S.W, S.FOAM_ROWS[1] - S.FOAM_ROWS[0]))
    clear_scene()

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

    # the headland: one eroded cliff scan, drawn out so that its foot lies on the sea and its broken top follows a ridge
    # falling from the top left to a low point past the middle; a second, further one behind it gives depth
    def headland(src, far, deep, ridge, turn):
        me = scan(src, 1)
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', v)
        v = v.reshape(-1, 3).astype(np.float64)
        if turn:
            v[:, 0] *= -1
            me.flip_normals()
        lo, hi = v.min(0), v.max(0)
        u = (v[:, 0] - lo[0]) / (hi[0] - lo[0])
        up = np.clip((v[:, 2] - lo[2]) / (hi[2] - lo[2]), 0, 1)
        away = (v[:, 1] - lo[1]) / (hi[1] - lo[1])
        cols, rows = zip(*ridge)
        col = cols[0] + u * (cols[-1] - cols[0])
        # the scan's own outline, kept as its ragged top: its height here against its height on the whole
        tops = np.zeros(64)
        at = np.minimum((u * 64).astype(int), 63)
        np.maximum.at(tops, at, up)
        tops = np.convolve(np.pad(tops, 6, mode='edge'), np.ones(13) / 13, 'valid')
        own = np.interp(u, (np.arange(64) + 0.5) / 64, tops)
        y = far + (col - 300) * 0.05 + away * deep
        high = (S.HORIZON - np.interp(col, cols, rows)) / S.FOCAL * far + S.EYE
        z = -0.4 + (high + 0.4) * np.clip(up / np.maximum(own, 0.05) ** 0.6 / max(own.mean(), 0.3) ** 0.4, 0, 1.12)
        v = np.stack([(col - S.W / 2) / S.FOCAL * y, y, z], -1).astype(np.float32)
        me.vertices.foreach_set('co', v.ravel())
        me.update()
        place(me, (0, 0, 0), (1, 1, 1), 0)

    headland('namaqualand_cliff_02', 70.0, 16.0,
             [(-130, 60), (40, 96), (120, 170), (190, 196), (250, 270), (330, 300), (420, 352), (520, 372)], False)
    headland('coastal_cliff_04', 150.0, 14.0,
             [(150, 250), (330, 288), (450, 336), (560, 352), (640, 372), (690, 379)], False)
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
    moon.rotation_euler = Vector((0.55, 1.0, 0.42)).normalized().to_track_quat('Z', 'Y').to_euler()
    sun.energy = 3.0
    bg.inputs[1].default_value = 0.22
    render('rocks')
print('done', flush=True)
