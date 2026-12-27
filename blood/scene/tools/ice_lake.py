"""Black ice's far shore (the fractures are tools/ice_cracks.py).

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_lake.py -- BAKE N52E106.hgt.gz

One camera: 1 unit over the ice, looking level, the horizon on row HORIZON of a 1080 x 1750 picture.
BAKE/range.png: red open-sky light, green low sun, blue distance, alpha where land stands."""
import gzip
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
BAKE, DEM = args[0], args[1]
W, H, HORIZON, FOCAL, EYE = 1080, 1750, 560.0, 1800.0, 1.0


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    cam = bpy.data.cameras.new('c')
    cam.sensor_fit = 'HORIZONTAL'
    cam.sensor_width = 36.0
    cam.lens = 36.0 * FOCAL / W
    cam.shift_y = -(H / 2 - HORIZON) / W
    cam.clip_end = 5000
    co = bpy.data.objects.new('c', cam)
    co.location = (0, 0, EYE)
    co.rotation_euler = (math.pi / 2, 0, 0)
    s.collection.objects.link(co)
    s.camera = co
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y = W, H
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'
    s.view_settings.view_transform = 'Raw'
    w = bpy.data.worlds.new('w')
    s.world = w
    return s


def obj(s, name, verts, faces, uvs=None, mat=None, smooth=False):
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, [], faces)
    if uvs:
        for layer, data in uvs.items():
            l = m.uv_layers.new(name=layer)
            k = 0
            for f in faces:
                for v in f:
                    l.data[k].uv = data[v]
                    k += 1
    if mat:
        m.materials.append(mat)
    for p in m.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, m)
    s.collection.objects.link(o)
    return o


# ---------------------------------------------------------------- the far shore
# Real ground: the Primorsky range over Lake Baikal's north-west shore, SRTM heights (docs/sources.md), tile N52E106.
LAKE, LIFT = 455.0, 1.25
VIEW = (220, 280, 330.0)   # where the eye stands, in 601ths of the tile, and its compass bearing


def mountains():
    s = fresh()
    a = np.frombuffer(gzip.open(DEM).read(), '>i2').reshape(3601, 3601).astype(np.float32)
    a = np.maximum(a, LAKE)
    lat_m = 111200.0
    lon_m = lat_m * math.cos(math.radians(52.5))
    e0, n0 = VIEW[0] / 601 * lon_m, (1 - VIEW[1] / 601) * lat_m
    az = math.radians(VIEW[2])
    # a fan of ground before the eye: a column for every screen column or so, rows ever farther apart
    cols = 1400
    dist = [500.0]
    while dist[-1] < 46000:
        dist.append(dist[-1] + max(25.0, dist[-1] * 0.0035))
    d = np.array(dist)
    screen = np.linspace(-80, 1160, cols)
    th = np.arctan((screen - 540) / FOCAL)
    D, TH = np.meshgrid(d, th, indexing='ij')
    ahead, side = D, D * np.tan(TH)
    e = e0 + ahead * math.sin(az) + side * math.cos(az)
    n = n0 + ahead * math.cos(az) - side * math.sin(az)
    fx = np.clip(e / lon_m * 3600, 0, 3599.0)
    fy = np.clip((1 - n / lat_m) * 3600, 0, 3599.0)
    ix, iy = fx.astype(int), fy.astype(int)
    ax, ay = fx - ix, fy - iy
    h = (a[iy, ix] * (1 - ax) * (1 - ay) + a[iy, ix + 1] * ax * (1 - ay)
         + a[iy + 1, ix] * (1 - ax) * ay + a[iy + 1, ix + 1] * ax * ay) - LAKE
    # the shore on the sun's side lies lower, so that the sun stands clear over it
    left = np.clip((np.tan(TH) * FOCAL + 540 - 60) / 420.0, 0.28, 1.0)
    z = h * LIFT * left - D * D / (2 * 6371000.0) * 0.87
    z[h < 1.0] -= 6.0
    # metres, but 1 unit = 1 eye height above the ice; the eye 3 m up
    k = 1.0 / 3.0
    verts = np.stack([side * k, ahead * k, z * k], -1).reshape(-1, 3)
    R, C = D.shape
    idx = np.arange(R * C).reshape(R, C)
    faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)

    mat = bpy.data.materials.new('land')
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    geo = N('ShaderNodeNewGeometry')
    cam = N('ShaderNodeCameraData')

    def math_(op, x, y=None):
        m = N('ShaderNodeMath')
        m.operation = op
        for j, v in enumerate((x, y)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[j].default_value = v
            else:
                L(v, m.inputs[j])
        return m.outputs[0]

    def ramp(v, lo, hi, x=0.0, y=1.0):
        m = N('ShaderNodeMapRange')
        m.clamp = True
        m.interpolation_type = 'SMOOTHSTEP'
        L(v, m.inputs['Value'])
        m.inputs['From Min'].default_value = lo
        m.inputs['From Max'].default_value = hi
        m.inputs['To Min'].default_value = x
        m.inputs['To Max'].default_value = y
        return m.outputs['Result']

    def tex(scale, detail):
        m = N('ShaderNodeTexNoise')
        m.inputs['Scale'].default_value = scale
        m.inputs['Detail'].default_value = detail
        L(geo.outputs['Position'], m.inputs['Vector'])
        return m.outputs['Fac']

    nsep = N('ShaderNodeSeparateXYZ')
    L(geo.outputs['True Normal'], nsep.inputs[0])
    psep = N('ShaderNodeSeparateXYZ')
    L(geo.outputs['Position'], psep.inputs[0])
    # snow lies on gentle ground and more of it higher up; forest breaks it lower down
    lie = math_('ADD', ramp(nsep.outputs['Z'], 0.86, 0.97), ramp(psep.outputs['Z'], 60.0, 260.0, -0.25, 0.3))
    lie = math_('ADD', lie, ramp(tex(0.02, 8), 0.35, 0.65, -0.35, 0.3))
    snow = ramp(lie, 0.45, 1.05)
    dot = N('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    L(geo.outputs['True Normal'], dot.inputs[0])
    dot.inputs[1].default_value = Vector((-0.92, -0.2, 0.33)).normalized()
    facing = math_('MAXIMUM', dot.outputs['Value'], 0.0)
    sky = math_('ADD', 0.05, math_('MULTIPLY', snow, 0.55))
    sky = math_('MULTIPLY', sky, ramp(nsep.outputs['Z'], 0.5, 1.0, 0.6, 1.0))
    sun = math_('MULTIPLY', facing, math_('ADD', 0.12, math_('MULTIPLY', snow, 0.85)))
    far = ramp(cam.outputs['View Distance'], 500.0, 14000.0)
    col = N('ShaderNodeCombineColor')
    L(sky, col.inputs[0])
    L(sun, col.inputs[1])
    L(far, col.inputs[2])
    em = N('ShaderNodeEmission')
    L(col.outputs[0], em.inputs['Color'])
    out = N('ShaderNodeOutputMaterial')
    L(em.outputs[0], out.inputs['Surface'])
    me = bpy.data.meshes.new('land')
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.materials.append(mat)
    o = bpy.data.objects.new('land', me)
    s.collection.objects.link(o)
    s.camera.location = (0, 0, 1.0)
    s.camera.data.clip_end = 100000
    s.cycles.samples = 32
    s.cycles.use_denoising = False
    s.render.dither_intensity = 0.0
    s.render.filepath = f'{BAKE}/range.png'
    bpy.ops.render.render(write_still=True)


mountains()
