"""Path-traces the crust of `crust.py` from the shader's camera.

    blender -b --factory-startup -P render.py -- CRUST.npz SCANS_DIR OUT_DIR PASS[,PASS..] [--scale S] [--samples N]

PASS: night, day, light0..light3 (the light a figure in that cell throws), light4 (the colon's).
SCANS_DIR holds r50/ (ambientCG Rock050 2K) and dr/ (Poly Haven dark_rock 2K): docs/sources.md.
"""
import math
import os
import sys

import bpy
import numpy as np

PITCH, AWAY, FOCAL, ANCHOR = 0.80, 2.25, 2250.0, 760.0
ART_W, ART_H = 1080, 1600

args = sys.argv[sys.argv.index('--') + 1:]
crust, scans, out, passes = args[:4]
scale = float(args[args.index('--scale') + 1]) if '--scale' in args else 1.0
samples = int(args[args.index('--samples') + 1]) if '--samples' in args else 64

scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)

# ---- the ground
data = np.load(crust)
h = data['h']
ny, nx = h.shape
x0, x1, y0, y1 = data['extent']
xs, ys = np.meshgrid(np.linspace(x0, x1, nx, dtype=np.float32), np.linspace(y0, y1, ny, dtype=np.float32))
co = np.stack([xs, ys, h], -1).reshape(-1, 3)
idx = np.arange(nx * ny, dtype=np.int32).reshape(ny, nx)
quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
mesh = bpy.data.meshes.new('crust')
mesh.vertices.add(len(co))
mesh.vertices.foreach_set('co', co.ravel())
mesh.loops.add(quads.size)
mesh.loops.foreach_set('vertex_index', quads.ravel())
mesh.polygons.add(len(quads))
mesh.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
mesh.polygons.foreach_set('use_smooth', np.ones(len(quads), bool))
mesh.update(calc_edges=True)
for name in ('rough', 'glass', 'crest'):
    mesh.attributes.new(name, 'FLOAT', 'POINT').data.foreach_set('value', data[name].ravel())
ground = bpy.data.objects.new('crust', mesh)
scene.collection.objects.link(ground)

# ---- basalt: scanned rock for its grain, pits and breakage, over a black glassy skin
mat = bpy.data.materials.new('basalt')
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()


def node(kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def link(a, b):
    nt.links.new(a, b)


def math_(op, a, b=None, c=None):
    n = node('ShaderNodeMath', operation=op)
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            link(v, n.inputs[i])
    return n.outputs[0]


coords = node('ShaderNodeNewGeometry').outputs['Position']


def scan(path, size, turn, data_map=True):
    m = node('ShaderNodeMapping')
    link(coords, m.inputs['Vector'])
    m.inputs['Scale'].default_value = (1 / size,) * 3
    m.inputs['Rotation'].default_value = (0, 0, turn)
    t = node('ShaderNodeTexImage')
    t.image = bpy.data.images.load(path)
    if data_map:
        t.image.colorspace_settings.name = 'Non-Color'
    t.projection = 'BOX'
    t.projection_blend = 0.3
    link(m.outputs[0], t.inputs['Vector'])
    return t.outputs['Color']


def grey(socket):
    n = node('ShaderNodeRGBToBW')
    link(socket, n.inputs[0])
    return n.outputs[0]


r50 = os.path.join(scans, 'r50', 'Rock050_2K-JPG_')
dr = os.path.join(scans, 'dr', '')
col_a = grey(scan(r50 + 'Color.jpg', 0.42, 0.7, False))
disp_a = grey(scan(r50 + 'Displacement.jpg', 0.42, 0.7))
disp_b = grey(scan(dr + 'disp.jpg', 0.9, 2.1))
disp_c = grey(scan(r50 + 'Displacement.jpg', 0.13, 2.4))
rough_b = grey(scan(dr + 'rough.jpg', 0.33, 1.3))
rough_attr = node('ShaderNodeAttribute', attribute_name='rough').outputs['Fac']
glass_attr = node('ShaderNodeAttribute', attribute_name='glass').outputs['Fac']

# Vesicles: the bubbles frozen in the skin, open where it is rough.
vor = node('ShaderNodeTexVoronoi', feature='F1')
vor.inputs['Scale'].default_value = 230.0
link(coords, vor.inputs['Vector'])
patch = node('ShaderNodeTexNoise')
patch.inputs['Scale'].default_value = 14.0
link(coords, patch.inputs['Vector'])
pits = math_('MULTIPLY', math_('SUBTRACT', 1.0, math_('MULTIPLY', vor.outputs['Distance'], 2.6), None),
             math_('GREATER_THAN', patch.outputs['Fac'], 0.52))
pits = math_('MAXIMUM', pits, 0.0)

height = math_('ADD', math_('MULTIPLY', disp_a, 0.010), math_('MULTIPLY', disp_b, 0.012))
height = math_('ADD', height, math_('MULTIPLY', disp_c, 0.0028))
height = math_('SUBTRACT', height, math_('MULTIPLY', pits, 0.0016))
bump = node('ShaderNodeBump')
bump.inputs['Distance'].default_value = 1.0
bump.inputs['Strength'].default_value = 0.8
link(height, bump.inputs['Height'])

p = node('ShaderNodeBsdfPrincipled')
ramp = node('ShaderNodeMix', data_type='RGBA')
ramp.inputs['A'].default_value = (0.012, 0.0115, 0.011, 1)
ramp.inputs['B'].default_value = (0.040, 0.040, 0.043, 1)
link(math_('MULTIPLY', col_a, 2.2), ramp.inputs['Factor'])
link(ramp.outputs['Result'], p.inputs['Base Color'])
rough = math_('ADD', math_('MULTIPLY', rough_attr, 0.55), math_('MULTIPLY', math_('SUBTRACT', rough_b, 0.6), 0.5))
rough = math_('ADD', rough, math_('SUBTRACT', 0.10, math_('MULTIPLY', glass_attr, 0.14)))
rough = math_('ADD', rough, math_('MULTIPLY', math_('SUBTRACT', 0.5, node('ShaderNodeAttribute', attribute_name='crest').outputs['Fac']), 0.3))
grain = node('ShaderNodeTexNoise')
grain.inputs['Scale'].default_value = 260.0
link(coords, grain.inputs['Vector'])
rough = math_('ADD', rough, math_('MULTIPLY', math_('SUBTRACT', grain.outputs['Fac'], 0.5), 0.9))
rough = math_('MINIMUM', math_('MAXIMUM', rough, 0.14), 0.85)
link(rough, p.inputs['Roughness'])
p.inputs['IOR'].default_value = 1.6
# The thin glass skin: a silver-blue sheen at a low angle.
p.inputs['Specular IOR Level'].default_value = 0.6
link(math_('MULTIPLY', glass_attr, 0.45), p.inputs['Metallic'])
spec = node('ShaderNodeMix', data_type='RGBA')
spec.inputs['A'].default_value = (0.012, 0.0115, 0.011, 1)
spec.inputs['B'].default_value = (0.20, 0.23, 0.28, 1)
link(glass_attr, spec.inputs['Factor'])
colour = node('ShaderNodeMix', data_type='RGBA')
link(math_('MULTIPLY', glass_attr, math_('MULTIPLY', col_a, 2.6)), colour.inputs['Factor'])
link(ramp.outputs['Result'], colour.inputs['A'])
link(spec.outputs['Result'], colour.inputs['B'])
# Silver on the backs of the folds, soot in the creases, and the grain of crystals catching the light.
crest_attr = node('ShaderNodeAttribute', attribute_name='crest').outputs['Fac']
speck = node('ShaderNodeTexNoise')
speck.inputs['Scale'].default_value = 330.0
speck.inputs['Detail'].default_value = 2.0
link(coords, speck.inputs['Vector'])
blot = node('ShaderNodeTexNoise')
blot.inputs['Scale'].default_value = 9.0
blot.inputs['Detail'].default_value = 7.0
blot.inputs['Roughness'].default_value = 0.68
link(coords, blot.inputs['Vector'])
gain = math_('ADD', 0.25, math_('MULTIPLY', crest_attr, 1.35))
gain = math_('MULTIPLY', gain, math_('ADD', 1.0, math_('MULTIPLY', math_('SUBTRACT', blot.outputs['Fac'], 0.5), 3.0)))
gain = math_('ADD', gain, math_('MULTIPLY', math_('MAXIMUM', math_('SUBTRACT', speck.outputs['Fac'], 0.60), 0.0), 34.0))
shade = node('ShaderNodeVectorMath', operation='SCALE')
link(colour.outputs['Result'], shade.inputs[0])
link(math_('MAXIMUM', gain, 0.12), shade.inputs['Scale'])
link(shade.outputs[0], p.inputs['Base Color'])
link(bump.outputs['Normal'], p.inputs['Normal'])
o = node('ShaderNodeOutputMaterial')
link(p.outputs[0], o.inputs['Surface'])
mesh.materials.append(mat)

# ---- the camera
cam = bpy.data.cameras.new('cam')
cam.sensor_fit = 'HORIZONTAL'
cam.sensor_width = 36.0
cam.lens = 36.0 * FOCAL / ART_W
cam.shift_y = -(ART_H / 2 - ANCHOR) / ART_W
camera = bpy.data.objects.new('cam', cam)
camera.location = (0, -AWAY * math.cos(PITCH), AWAY * math.sin(PITCH))
camera.rotation_euler = (math.pi / 2 - PITCH, 0, 0)
scene.collection.objects.link(camera)
scene.camera = camera

world = bpy.data.worlds.new('sky')
scene.world = world
world.use_nodes = True


def sky(low, high, strength):
    wt = world.node_tree
    wt.nodes.clear()
    tc = wt.nodes.new('ShaderNodeTexCoord')
    sep = wt.nodes.new('ShaderNodeSeparateXYZ')
    wt.links.new(tc.outputs['Generated'], sep.inputs[0])
    mix = wt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['A'].default_value = (*low, 1)
    mix.inputs['B'].default_value = (*high, 1)
    wt.links.new(sep.outputs['Z'], mix.inputs['Factor'])
    bg = wt.nodes.new('ShaderNodeBackground')
    wt.links.new(mix.outputs['Result'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = strength
    end = wt.nodes.new('ShaderNodeOutputWorld')
    wt.links.new(bg.outputs[0], end.inputs['Surface'])


lights = []


def clear_lights():
    for l in lights:
        bpy.data.objects.remove(l)
    lights.clear()


def lamp(kind, location, energy, colour, size=0.0, towards=None):
    l = bpy.data.lights.new(kind, kind)
    l.energy, l.color = energy, colour
    if kind == 'SUN':
        l.angle = size
    elif kind == 'AREA':
        l.size = size
    else:
        l.shadow_soft_size = size
    ob = bpy.data.objects.new(kind, l)
    ob.location = location
    if towards is not None:
        import mathutils
        ob.rotation_euler = (mathutils.Vector(towards) - mathutils.Vector(location)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(ob)
    lights.append(ob)
    return ob


def height_at(x, y):
    i = int(np.clip((x - x0) / (x1 - x0) * (nx - 1), 0, nx - 1))
    j = int(np.clip((y - y0) / (y1 - y0) * (ny - 1), 0, ny - 1))
    return float(h[max(j - 20, 0):j + 21, max(i - 20, 0):i + 21].max())


def art_to_ground(px, py, z=0.02):
    a, b, c, s = (px - 540) / FOCAL, (py - ANCHOR) / FOCAL, math.cos(PITCH), math.sin(PITCH)
    o = (0, -AWAY * c, AWAY * s)
    d = (a, c - s * b, -s - c * b)
    t = (z - o[2]) / d[2]
    return o[0] + d[0] * t, o[1] + d[1] * t


# Where the shader's time stands on a 1080 x 2340 phone with clock = 0.035, 0.25, 0.93, 0.135.
CELL_W = 1080 * 0.93 / 3.50
LEFT = 540 - 1.855 * CELL_W
TOP = (0.25 + 0.135 / 2) * 2340 - CELL_W * 1.25 / 2


def slot_lights(slot):
    """Small warm-white lamps round one figure's place, just over the crust."""
    if slot < 4:
        cx = LEFT + CELL_W * (0.78 * slot + (0.40 if slot > 1 else 0.0)) + 0.5 * CELL_W
        ring = [(cx + 0.30 * CELL_W * math.cos(a), TOP + CELL_W * (0.625 + 0.50 * math.sin(a))) for a in np.arange(10) * math.tau / 10]
        power = 0.05
    else:
        cx = LEFT + 1.855 * CELL_W
        ring = [(cx, TOP + CELL_W * 1.25 * 0.37), (cx, TOP + CELL_W * 1.25 * 0.66)]
        power = 0.038
    for px, py in ring:
        x, y = art_to_ground(px, py, 0.05)
        lamp('POINT', (x, y, height_at(x, y) + 0.022), power, (1, 1, 1), 0.012)


scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.render.threads_mode = 'FIXED'
scene.render.threads = 24
scene.render.use_persistent_data = True
scene.view_settings.view_transform = 'Standard'
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_depth = '16'
os.makedirs(out, exist_ok=True)

for name in passes.split(','):
    clear_lights()
    w, ht = ART_W, ART_H
    if name == 'night':
        sky((0.010, 0.013, 0.022), (0.022, 0.030, 0.055), 1.0)
        # The moon, low behind and to the left, and a soft cold patch of sky it hazes.
        lamp('SUN', (0, 0, 0), 1.0, (0.62, 0.72, 0.95), 0.05, towards=(0.62, -0.50, -0.34))
        lamp('AREA', (-0.3, 2.4, 0.9), 5.0, (0.55, 0.68, 1.0), 1.2, towards=(0, 0.1, 0))
        lamp('AREA', (1.8, 0.2, 0.8), 1.2, (0.55, 0.68, 1.0), 0.8, towards=(0, 0, 0))
    elif name == 'day':
        sky((0.42, 0.42, 0.55), (0.10, 0.18, 0.42), 0.6)
        lamp('SUN', (0, 0, 0), 2.6, (0.82, 0.82, 0.95), 0.12, towards=(0.62, -0.42, -0.34))
        lamp('AREA', (-0.3, 2.4, 0.8), 14.0, (0.72, 0.72, 0.92), 1.6, towards=(0, 0.1, 0))
    elif name == 'height':
        # Not light: how high each pixel's rock stands, for the pages' parallax and the openings' broken edges.
        sky((0, 0, 0), (0, 0, 0), 0.0)
        flat = bpy.data.materials.new('height')
        flat.use_nodes = True
        ft = flat.node_tree
        ft.nodes.clear()
        geo = ft.nodes.new('ShaderNodeNewGeometry')
        sep = ft.nodes.new('ShaderNodeSeparateXYZ')
        ft.links.new(geo.outputs['Position'], sep.inputs[0])
        rng_ = ft.nodes.new('ShaderNodeMapRange')
        rng_.inputs['From Min'].default_value, rng_.inputs['From Max'].default_value = -0.03, 0.22
        ft.links.new(sep.outputs['Z'], rng_.inputs['Value'])
        em = ft.nodes.new('ShaderNodeEmission')
        ft.links.new(rng_.outputs['Result'], em.inputs['Color'])
        end = ft.nodes.new('ShaderNodeOutputMaterial')
        ft.links.new(em.outputs[0], end.inputs['Surface'])
        mesh.materials[0] = flat
        scene.view_settings.view_transform = 'Raw'
        scene.cycles.use_denoising = False
        scene.cycles.samples = 8
    else:
        sky((0, 0, 0), (0, 0, 0), 0.0)
        slot_lights(int(name[5:]))
        w, ht = ART_W // 2, ART_H // 2
    scene.render.resolution_x, scene.render.resolution_y = int(w * scale), int(ht * scale)
    scene.render.filepath = os.path.join(out, name + '.png')
    bpy.ops.render.render(write_still=True)
    print('PASS', name, flush=True)
    mesh.materials[0] = mat
    scene.view_settings.view_transform = 'Standard'
    scene.cycles.use_denoising = True
    scene.cycles.samples = samples
