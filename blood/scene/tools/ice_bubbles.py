"""Path traces Black ice's trapped bubbles: 48 flat lenses of air seen from inside the ice.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_bubbles.py -- BAKE [SAMPLES]

The camera is already in the ice (the ice's surface is laid on in the shader), so air is a lens of index 1/1.31: its
slanted rim turns the light round inside and shines, its flat faces let the black water through, and frost on the upper
face scatters. Three lights, each its own render: the open sky, the low sun from behind on the left, and the sun from
the front, which is what brings out the frost. Written as BAKE/bubbles_{sky,sun,front}.png, 8 x 6 cells of CELL px."""
import math
import random
import sys

import bmesh
import bpy
from mathutils import Vector, noise

args = sys.argv[sys.argv.index('--') + 1:]
BAKE = args[0]
SAMPLES = int(args[1]) if len(args) > 1 else 96
CELL, COLS, ROWS = 160, 8, 6
ELEVATION = math.radians(28)   # how steeply the eye looks down into the ice
SPAN = 2.5                     # a cell is this many disc radii across

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def lens(i):
    """One bubble, radius about 1, flat on z = 0: an irregular outline, sometimes two or three run together."""
    r = random.Random(1000 + i)
    kind = 0 if i < 24 else 1 if i < 36 else 2
    lobes = [(0.0, 0.0, 1.0)]
    if kind == 1:
        for _ in range(r.choice((1, 2, 2, 3))):
            a, d = r.uniform(0, math.tau), r.uniform(0.55, 0.85)
            lobes.append((math.cos(a) * d, math.sin(a) * d, r.uniform(0.45, 0.7)))
        big = max(math.hypot(x, y) + s for x, y, s in lobes)
        lobes = [(x / big * 1.05, y / big * 1.05, s / big * 1.05) for x, y, s in lobes]
    wobble = r.uniform(0.015, 0.075) if kind < 2 else r.uniform(0.01, 0.03)
    squash = r.uniform(0.82, 1.0)
    spin = r.uniform(0, math.tau)
    thick = r.uniform(0.07, 0.18) if kind < 2 else r.uniform(0.45, 0.75)
    seed = Vector((r.uniform(-50, 50), r.uniform(-50, 50), 0.0))

    def edge(theta):
        c, s = math.cos(theta), math.sin(theta)
        far = 0.0
        for x, y, q in lobes:
            along = x * c + y * s
            off = x * x + y * y - along * along
            if off < q * q:
                far = max(far, along + math.sqrt(q * q - off))
        n = noise.noise(seed + Vector((c * 1.7, s * 1.7, 0))) + 0.45 * noise.noise(seed + Vector((c * 4.5, s * 4.5, 3)))
        f = far * (1.0 + wobble * 1.6 * n)
        a = theta - spin
        return f * math.hypot(math.cos(a), math.sin(a) * squash)

    mesh = bpy.data.meshes.new(f'b{i}')
    bm = bmesh.new()
    N, M = 72, 14
    rings = []
    for j in range(M + 1):
        # from under the middle, round the rim, to over the middle
        t = -math.pi / 2 + math.pi * j / M
        out = math.cos(t) ** 0.55 if 0 < j < M else 0.0
        z = math.sin(t)
        ring = []
        if j in (0, M):
            ring = [bm.verts.new((0, 0, z * thick * 0.5))]
        else:
            for k in range(N):
                th = math.tau * k / N
                e = edge(th) * out
                lump = 1.0 + 0.12 * noise.noise(seed + Vector((math.cos(th) * e * 2.2, math.sin(th) * e * 2.2, 7 + z)))
                ring.append(bm.verts.new((math.cos(th) * e, math.sin(th) * e, z * thick * (0.5 if z > 0 else 0.3) * lump)))
        rings.append(ring)
    for j in range(M):
        a, b = rings[j], rings[j + 1]
        for k in range(N):
            n = (k + 1) % N
            if len(a) == 1:
                bm.faces.new((a[0], b[n], b[k]))
            elif len(b) == 1:
                bm.faces.new((a[k], a[n], b[0]))
            else:
                bm.faces.new((a[k], a[n], b[n], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    return mesh, r


def material(i, r):
    m = bpy.data.materials.new(f'air{i}')
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    N = t.nodes.new
    L = t.links.new
    geo = N('ShaderNodeNewGeometry')
    obj = N('ShaderNodeTexCoord')
    shift = N('ShaderNodeVectorMath')
    shift.operation = 'ADD'
    shift.inputs[1].default_value = (r.uniform(-9, 9), r.uniform(-9, 9), r.uniform(-9, 9))
    L(obj.outputs['Object'], shift.inputs[0])

    def tex(scale, detail, rough=0.6):
        n = N('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        L(shift.outputs[0], n.inputs['Vector'])
        return n.outputs['Fac']

    def math_(op, a, b=None):
        n = N('ShaderNodeMath')
        n.operation = op
        for k, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = v
            else:
                L(v, n.inputs[k])
        return n.outputs[0]

    def ramp(v, lo, hi, a=0.0, b=1.0):
        n = N('ShaderNodeMapRange')
        n.clamp = True
        L(v, n.inputs['Value'])
        n.inputs['From Min'].default_value = lo
        n.inputs['From Max'].default_value = hi
        n.inputs['To Min'].default_value = a
        n.inputs['To Max'].default_value = b
        return n.outputs['Result']

    # how much frost this one carries: some are milk white, some nearly clear
    much = r.choice((0.1, 0.18, 0.3, 0.45, 0.7)) if i < 36 else r.choice((0.1, 0.2, 0.4))
    sep = N('ShaderNodeSeparateXYZ')
    L(geo.outputs['True Normal'], sep.inputs[0])
    top = ramp(sep.outputs['Z'], 0.3, 0.95)
    cloud = ramp(tex(r.uniform(1.0, 2.2), 6), 0.36, 0.66)
    grain = ramp(tex(r.uniform(9, 16), 3, 0.7), 0.45, 0.68)
    frost = math_('MULTIPLY', top, math_('ADD', math_('MULTIPLY', cloud, much), math_('MULTIPLY', grain, much * 0.7)))
    # and a thin crust all round the rim
    frost = math_('ADD', frost, math_('MULTIPLY', ramp(tex(6, 5), 0.45, 0.7), 0.10))
    frost = math_('MINIMUM', frost, 0.95)

    bump = N('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.15
    bump.inputs['Distance'].default_value = 0.08
    L(tex(7, 4), bump.inputs['Height'])
    glass = N('ShaderNodeBsdfGlass')
    glass.inputs['IOR'].default_value = 1 / 1.31
    glass.inputs['Roughness'].default_value = 0.06
    L(bump.outputs[0], glass.inputs['Normal'])
    rough = N('ShaderNodeBsdfDiffuse')
    rough.inputs['Color'].default_value = (0.8, 0.8, 0.8, 1)
    through = N('ShaderNodeBsdfTranslucent')
    through.inputs['Color'].default_value = (0.7, 0.7, 0.7, 1)
    ice = N('ShaderNodeAddShader')
    half = N('ShaderNodeMixShader')
    half.inputs[0].default_value = 0.4
    L(rough.outputs[0], half.inputs[1])
    L(through.outputs[0], half.inputs[2])
    mix = N('ShaderNodeMixShader')
    L(frost, mix.inputs[0])
    L(glass.outputs[0], mix.inputs[1])
    L(half.outputs[0], mix.inputs[2])
    out = N('ShaderNodeOutputMaterial')
    L(mix.outputs[0], out.inputs['Surface'])
    return m


sin_e = math.sin(ELEVATION)
for i in range(COLS * ROWS):
    mesh, r = lens(i)
    mesh.materials.append(material(i, r))
    o = bpy.data.objects.new(f'b{i}', mesh)
    cx, cy = (i % COLS - COLS / 2 + 0.5) * SPAN, (ROWS / 2 - 0.5 - i // COLS) * SPAN
    o.location = (cx, cy / sin_e, 0)
    scene.collection.objects.link(o)

cam = bpy.data.cameras.new('c')
cam.type = 'ORTHO'
cam.ortho_scale = SPAN * COLS
co = bpy.data.objects.new('c', cam)
forward = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
co.location = -forward * 60
co.rotation_euler = (math.pi / 2 - ELEVATION, 0, 0)
scene.collection.objects.link(co)
scene.camera = co

world = bpy.data.worlds.new('w')
scene.world = world
world.use_nodes = True
wt = world.node_tree
bg = wt.nodes['Background']


def sky_world(on):
    """Bright low over the far shore, dim overhead, black below: what a bubble's faces can turn towards the eye."""
    for n in list(wt.nodes):
        if n.type not in ('OUTPUT_WORLD', 'BACKGROUND'):
            wt.nodes.remove(n)
    for link in list(bg.inputs['Color'].links):
        wt.links.remove(link)
    if not on:
        bg.inputs['Color'].default_value = (0, 0, 0, 1)
        return
    co_ = wt.nodes.new('ShaderNodeTexCoord')
    sep = wt.nodes.new('ShaderNodeSeparateXYZ')
    wt.links.new(co_.outputs['Generated'], sep.inputs[0])
    ramp = wt.nodes.new('ShaderNodeValToRGB')
    half = wt.nodes.new('ShaderNodeMath')
    half.operation = 'MULTIPLY_ADD'
    half.inputs[1].default_value = 0.5
    half.inputs[2].default_value = 0.5
    wt.links.new(sep.outputs['Z'], half.inputs[0])
    wt.links.new(half.outputs[0], ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.004, 0.004, 0.004, 1)
    e[1].position, e[1].color = 0.45, (0.02, 0.02, 0.02, 1)
    for pos, v in ((0.53, 1.6), (0.62, 0.75), (1.0, 0.35)):
        k = ramp.color_ramp.elements.new(pos)
        k.color = (v, v, v, 1)
    wt.links.new(ramp.outputs['Color'], bg.inputs['Color'])


def sun(name, azimuth, height, power):
    d = bpy.data.lights.new(name, 'SUN')
    d.energy = power
    d.angle = math.radians(6)
    o = bpy.data.objects.new(name, d)
    a, h = math.radians(azimuth), math.radians(height)
    to = Vector((math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h)))
    o.rotation_euler = to.to_track_quat('Z', 'Y').to_euler()
    scene.collection.objects.link(o)
    return o


scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 24
scene.cycles.max_bounces = 12
scene.render.film_transparent = True
scene.cycles.film_transparent_glass = True
scene.cycles.film_transparent_roughness = 0.4
scene.render.resolution_x, scene.render.resolution_y = CELL * COLS, CELL * ROWS
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'Standard'

suns = {'sun': sun('sun', -55, 14, 9.0), 'front': sun('front', 150, 48, 3.0)}
for name in ('sky', 'sun', 'front'):
    sky_world(name == 'sky')
    for k, o in suns.items():
        o.hide_render = k != name
    scene.render.filepath = f'{BAKE}/bubbles_{name}.png'
    bpy.ops.render.render(write_still=True)
