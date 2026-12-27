"""Black ice's solid things: the mountains over the far shore, and the fracture sheets standing in the ice.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_lake.py -- BAKE

One camera: 1 unit over the ice, looking level, the horizon on row HORIZON of a 1080 x 1750 picture.
BAKE/surface.png: red open-sky light, green low sun, blue snow, alpha where rock stands.
BAKE/cracks.png: red the sheet's own light, green where it can flash, blue how far along a growing crack (0: does not
grow), alpha cover."""
import math
import random
import sys

import bpy
from mathutils import Vector, noise

args = sys.argv[sys.argv.index('--') + 1:]
BAKE = args[0]
ONLY = args[1] if len(args) > 1 else 'both'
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


# ---------------------------------------------------------------- mountains

def skyline(x):
    """The row the range reaches at screen column x."""
    pts = [(-200, 540), (60, 548), (200, 530), (330, 488), (430, 500), (560, 452), (660, 470), (760, 400), (850, 420),
           (940, 345), (1010, 372), (1100, 330), (1300, 380)]
    for (a, ya), (b, yb) in zip(pts, pts[1:]):
        if x <= b:
            t = max(0.0, (x - a) / (b - a))
            return ya + (yb - ya) * t
    return 380


def ridged(p):
    total, amp, freq = 0.0, 1.0, 1.0
    for _ in range(5):
        n = 1.0 - abs(noise.noise(p * freq))
        total += amp * n * n
        amp *= 0.52
        freq *= 2.1
    return total


def mountains():
    s = fresh()
    mat = bpy.data.materials.new('rock')
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    geo = N('ShaderNodeNewGeometry')
    sep = N('ShaderNodeSeparateXYZ')
    L(geo.outputs['Normal'], sep.inputs[0])
    nz = N('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.09
    nz.inputs['Detail'].default_value = 5
    nz.inputs['Roughness'].default_value = 0.55
    L(geo.outputs['Position'], nz.inputs['Vector'])
    add = N('ShaderNodeMath')
    add.operation = 'ADD'
    L(sep.outputs['Z'], add.inputs[0])
    wide = N('ShaderNodeMapRange')
    L(nz.outputs['Fac'], wide.inputs['Value'])
    wide.inputs['From Min'].default_value = 0.35
    wide.inputs['From Max'].default_value = 0.65
    wide.inputs['To Min'].default_value = -0.5
    wide.inputs['To Max'].default_value = 0.35
    L(wide.outputs[0], add.inputs[1])
    snow = N('ShaderNodeMapRange')
    snow.clamp = True
    L(add.outputs[0], snow.inputs['Value'])
    snow.inputs['From Min'].default_value = 0.78
    snow.inputs['From Max'].default_value = 0.92
    colour = N('ShaderNodeMix')
    colour.data_type = 'RGBA'
    L(snow.outputs[0], colour.inputs[0])
    colour.inputs[6].default_value = (0.045, 0.045, 0.045, 1)
    colour.inputs[7].default_value = (0.7, 0.7, 0.7, 1)
    b = N('ShaderNodeBsdfDiffuse')
    L(colour.outputs[2], b.inputs['Color'])
    out = N('ShaderNodeOutputMaterial')
    L(b.outputs[0], out.inputs['Surface'])

    far = 600.0
    nx, ny = 900, 120
    x0, x1 = -260.0, 260.0
    verts, faces = [], []
    for j in range(ny + 1):
        v = j / ny
        y = far - 90 + 180 * v
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            column = 540 + x * FOCAL / far
            top = (HORIZON - skyline(column)) * far / FOCAL * 0.80
            r = ridged(Vector((x / 62.0, y / 130.0, 0.37)))
            rise = max(0.0, 1.0 - abs(v - 0.55) / 0.5) ** 0.8
            z = max(0.0, top * rise * (0.34 + 0.50 * r)) - 0.3
            # the shore: a low dark band of trees and rock all along
            z = max(z, (1.6 + 1.5 * noise.noise(Vector((x / 3.1, y / 5.0, 2.0)))) * (1.0 if v < 0.12 else 0.0))
            verts.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    obj(s, 'range', verts, faces, mat=mat)

    s.cycles.samples = 24
    s.cycles.use_denoising = False
    s.cycles.max_bounces = 2
    bg = s.world
    bg.use_nodes = True
    node = bg.node_tree.nodes['Background']
    sun_data = bpy.data.lights.new('sun', 'SUN')
    sun_data.angle = math.radians(1)
    sun = bpy.data.objects.new('sun', sun_data)
    to = Vector((-0.93, -0.22, 0.26)).normalized()
    sun.rotation_euler = to.to_track_quat('Z', 'Y').to_euler()
    s.collection.objects.link(sun)
    got = {}
    for name in ('sky', 'sun'):
        node.inputs['Color'].default_value = (0.5, 0.5, 0.5, 1) if name == 'sky' else (0, 0, 0, 1)
        sun_data.energy = 0.0 if name == 'sky' else 4.0
        s.render.filepath = f'{BAKE}/range_{name}.png'
        bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------- fracture sheets

def ground(px, py):
    """The point of the ice that is seen at this screen point."""
    d = EYE * FOCAL / (py - HORIZON)
    return Vector(((px - 540) * d / FOCAL, d, 0.0))


# each: screen points of where it meets the surface, how deep it goes (screen px at its place), how strong, grows
CRACKS = [
    ([(-80, 1470), (130, 1360), (300, 1300), (430, 1215), (640, 1190), (800, 1140), (960, 1140), (1160, 1040)], 85, 1.0,
     False),
    ([(-60, 732), (190, 712), (380, 668), (600, 672), (790, 630), (1140, 622)], 22, 0.8, False),
    ([(640, 668), (760, 735), (905, 775), (965, 880), (1130, 945)], 46, 0.85, False),
    ([(-60, 910), (60, 842), (230, 800), (330, 735), (455, 672)], 30, 0.55, False),
    ([(430, 1215), (380, 1340), (455, 1480), (420, 1640), (470, 1760)], 70, 0.6, False),
    ([(800, 1140), (905, 1260), (890, 1390), (1010, 1500), (1140, 1530)], 55, 0.45, False),
    ([(640, 1190), (668, 1270), (742, 1320), (765, 1405), (838, 1445)], 36, 0.8, True),
    ([(150, 640), (330, 622), (520, 600), (760, 596), (1000, 585)], 7, 0.6, False),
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
        body = math_('MULTIPLY', fade, math_('ADD', 0.05, math_('ADD', math_('MULTIPLY', feather, 0.42),
                                                               math_('MULTIPLY', cloud, 0.34))))
        body = math_('MULTIPLY', body, math_('MULTIPLY_ADD' if False else 'ADD', 0.25, math_('MULTIPLY', present, 0.9)))
        # where it breaks the surface: a thin line, bright in places only
        line = math_('MULTIPLY', math_('LESS_THAN', down, 0.035), math_('ADD', 0.12, tex(14.0, 0.01, 4, 0.7, 0.40, 0.68)))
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
