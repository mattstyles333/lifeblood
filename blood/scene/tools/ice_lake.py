"""Black ice's solid things: the mountains over the far shore, and the fracture sheets standing in the ice.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_lake.py -- BAKE N52E106.hgt.gz

One camera: 1 unit over the ice, looking level, the horizon on row HORIZON of a 1080 x 1750 picture.
BAKE/range.png: red open-sky light, green low sun, blue distance, alpha where land stands.
BAKE/cracks.png: red the sheet's own light, green where it can flash, blue how far along a growing crack (0: does not
grow), alpha cover."""
import gzip
import math
import random
import sys

import bpy
import numpy as np
from mathutils import Vector, noise

args = sys.argv[sys.argv.index('--') + 1:]
BAKE, DEM = args[0], args[1]
ONLY = args[2] if len(args) > 2 else 'both'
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


# ---------------------------------------------------------------- fracture sheets

def ground(px, py):
    """The point of the ice that is seen at this screen point."""
    d = EYE * FOCAL / (py - HORIZON)
    return Vector(((px - 540) * d / FOCAL, d, 0.0))


# each: screen points of where it meets the surface, how deep it goes (screen px at its place), how strong, grows
CRACKS = [
    ([(-90, 1500), (120, 1385), (330, 1330), (520, 1265), (760, 1235), (930, 1150), (1170, 1120)], 190, 1.0, False),
    ([(-80, 800), (170, 790), (360, 735), (560, 730), (760, 690), (1150, 640)], 62, 0.85, False),
    ([(760, 1235), (820, 1340), (980, 1390), (1040, 1500), (1180, 1560)], 120, 0.75, False),
    ([(360, 735), (300, 660), (330, 600), (260, 570)], 3, 0.5, False),
    ([(560, 730), (700, 790), (900, 775), (1120, 830)], 3, 0.45, False),
    ([(-60, 1010), (60, 930), (30, 860), (90, 800)], 3, 0.35, False),
    ([(520, 1265), (560, 1350), (640, 1385), (660, 1470), (750, 1520)], 45, 0.8, True),
    ([(120, 1385), (90, 1480), (160, 1600)], 3, 0.5, False),
    ([(150, 640), (330, 622), (520, 600), (760, 596), (1000, 585)], 2, 0.5, False),
]


def sheets():
    s = fresh()

    def material(strength, grows, seed):
        mat = bpy.data.materials.new(f'crack{seed}')
        mat.use_nodes = True
        t = mat.node_tree
        t.nodes.clear()
        N, L = t.nodes.new, t.links.new
        uv = N('ShaderNodeUVMap')
        uv.uv_map = 'sheet'
        sep = N('ShaderNodeSeparateXYZ')
        L(uv.outputs[0], sep.inputs[0])
        along, down = sep.outputs['X'], sep.outputs['Y']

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

        def tex(sx, sy, detail, rough, lo, hi):
            c = N('ShaderNodeCombineXYZ')
            L(math_('MULTIPLY_ADD' if False else 'MULTIPLY', along, sx), c.inputs[0])
            L(math_('MULTIPLY', down, sy), c.inputs[1])
            c.inputs[2].default_value = seed * 7.3
            n = N('ShaderNodeTexNoise')
            n.inputs['Scale'].default_value = 1.0
            n.inputs['Detail'].default_value = detail
            n.inputs['Roughness'].default_value = rough
            L(c.outputs[0], n.inputs['Vector'])
            m = N('ShaderNodeMapRange')
            m.clamp = True
            m.interpolation_type = 'SMOOTHSTEP'
            L(n.outputs['Fac'], m.inputs['Value'])
            m.inputs['From Min'].default_value = lo
            m.inputs['From Max'].default_value = hi
            return m.outputs[0]

        # feathers running down and aslant; broad cloudy patches; some stretches nearly unseen
        feather = tex(34.0, 2.2, 5, 0.65, 0.42, 0.72)
        cloud = tex(6.0, 2.6, 6, 0.6, 0.38, 0.70)
        present = tex(2.6, 0.01, 3, 0.5, 0.30, 0.62)
        fade = math_('POWER', math_('SUBTRACT', 1.0, down), 1.7)
        # conchoidal ribs: arcs about points along the top, broken and uneven, as a brittle face parts
        def arcs(cx, spacing):
            dx = math_('SUBTRACT', math_('FRACT', math_('MULTIPLY', along, cx)), 0.5)
            dx = math_('MULTIPLY', dx, 420.0 / cx)
            dy = math_('MULTIPLY', down, 170.0)
            rr = math_('SQRT', math_('ADD', math_('MULTIPLY', dx, dx), math_('MULTIPLY', dy, dy)))
            rr = math_('ADD', rr, math_('MULTIPLY', tex(9.0, 3.0, 3, 0.5, 0.3, 0.7), 26.0))
            wave = math_('SINE', math_('MULTIPLY', rr, math.tau / spacing))
            return math_('POWER', math_('MAXIMUM', wave, 0.0), 5.0)

        ribs = math_('MULTIPLY', math_('ADD', arcs(2.3, 13.0), arcs(5.1, 7.0)), tex(5.0, 2.0, 3, 0.5, 0.40, 0.66))
        feather = math_('ADD', feather, math_('MULTIPLY', ribs, 1.1))
        body = math_('MULTIPLY', fade, math_('ADD', 0.05, math_('ADD', math_('MULTIPLY', feather, 0.42),
                                                               math_('MULTIPLY', cloud, 0.34))))
        body = math_('MULTIPLY', body, math_('MULTIPLY_ADD' if False else 'ADD', 0.25, math_('MULTIPLY', present, 0.9)))
        # where it breaks the surface: a thin line, bright in places only
        line = math_('MULTIPLY', math_('LESS_THAN', down, 0.035), math_('ADD', 0.02, math_('MULTIPLY', tex(14.0, 0.01, 4, 0.7, 0.46, 0.72), 0.6)))
        # and its far edge, faint, where it stops in the dark
        cover = math_('MINIMUM', math_('MULTIPLY', math_('ADD', body, math_('MULTIPLY', line, 0.75)), strength), 0.95)
        ends = math_('MINIMUM', math_('MULTIPLY', along, 14.0), math_('MULTIPLY', math_('SUBTRACT', 1.0, along), 14.0))
        if grows:
            cover = math_('MULTIPLY', cover, math_('MINIMUM', ends, 1.0))
        light = math_('MINIMUM', math_('ADD', math_('ADD', 0.35, math_('MULTIPLY', cloud, 0.4)),
                                       math_('MULTIPLY', line, 0.6)), 1.0)
        flash = math_('MULTIPLY', tex(9.0, 1.4, 3, 0.5, 0.52, 0.70), math_('SUBTRACT', 1.0, math_('MULTIPLY', down, 0.7)))
        col = N('ShaderNodeCombineColor')
        L(light, col.inputs[0])
        L(flash, col.inputs[1])
        if grows:
            L(math_('MAXIMUM', along, 0.004), col.inputs[2])
        em = N('ShaderNodeEmission')
        L(col.outputs[0], em.inputs['Color'])
        clear = N('ShaderNodeBsdfTransparent')
        mix = N('ShaderNodeMixShader')
        L(cover, mix.inputs[0])
        L(clear.outputs[0], mix.inputs[1])
        L(em.outputs[0], mix.inputs[2])
        out = N('ShaderNodeOutputMaterial')
        L(mix.outputs[0], out.inputs['Surface'])
        return mat

    for k, (points, deep, strength, grows) in enumerate(CRACKS):
        r = random.Random(40 + k)
        # jagged on screen: each leg broken again and again, sideways
        line = points
        rough = 0.11
        for _ in range(5):
            finer = [line[0]]
            for (ax, ay), (bx, by) in zip(line, line[1:]):
                dx, dy = bx - ax, by - ay
                off = r.uniform(-rough, rough)
                finer += [(ax + dx * 0.5 - dy * off * 0.6, ay + dy * 0.5 + dx * off * 0.6), (bx, by)]
            line = finer
            rough *= 0.78
        total = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        verts, faces, uvs = [], [], []
        gone = 0.0
        ROWS_ = 14
        for i, (px, py) in enumerate(line):
            if i:
                gone += math.dist(line[i - 1], line[i])
            u = gone / total
            top = ground(px, py)
            d = top.y
            reach = deep * d / FOCAL * (0.6 + 0.75 * (0.5 + noise.noise(Vector((u * 7.0, k * 3.1, 0)))))
            lean = (noise.noise(Vector((u * 3.0, k * 1.7, 5.0))) * 1.3 + (0.5 if k % 2 else -0.5))
            for j in range(ROWS_ + 1):
                v = j / ROWS_
                wave = noise.noise(Vector((u * 16.0, v * 2.0, k * 2.0))) * reach * 0.18
                verts.append((top.x + lean * reach * v * 0.9 + wave, top.y + lean * reach * 0.6 * v, -reach * v))
                uvs.append((u * total / 420.0 if not grows else u, v))
            if i:
                a, b = (i - 1) * (ROWS_ + 1), i * (ROWS_ + 1)
                faces += [(a + j, b + j, b + j + 1, a + j + 1) for j in range(ROWS_)]
        obj(s, f'sheet{k}', verts, faces, uvs={'sheet': uvs}, mat=material(strength, grows, k + 1))

    s.cycles.samples = 48
    s.cycles.use_denoising = False
    s.cycles.transparent_max_bounces = 16
    s.render.dither_intensity = 0.0
    s.render.filepath = f'{BAKE}/cracks.png'
    bpy.ops.render.render(write_still=True)


if ONLY in ('both', 'range'):
    mountains()
if ONLY in ('both', 'cracks'):
    sheets()
