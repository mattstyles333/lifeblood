"""Black ice's fractures, path traced: each a thin air gap standing in the ice, under a surface that only refracts, with
its thin white line, side branches and chips where it meets the surface.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_cracks.py -- BAKE [samples [x0 y0 x1 y1]]

BAKE/cracks.png: red BASE plus light from the open sky, green from the bright patch that glints, blue how far along the growing
crack (0: does not grow), black where nothing is. The camera is tools/ice_lake.py's."""
import math
import random
import sys

import bpy
import numpy as np
from mathutils import Vector, noise

args = sys.argv[sys.argv.index('--') + 1:]
BAKE = args[0]
SAMPLES = int(args[1]) if len(args) > 1 else 256
CROP = [float(v) for v in args[2:6]] if len(args) > 5 else None
W, H, HORIZON, FOCAL, EYE = 1080, 1750, 560.0, 1800.0, 1.0
ICE = 1.31
BASE = 0.45

# each: screen points of where it meets the surface, depth of its plane (eye heights), strength, line width (px), grows
CRACKS = [
    # the front one, from the lower left to the right, over Bloody's head
    ([(-70, 1560), (150, 1450), (330, 1405), (520, 1318), (760, 1272), (930, 1196), (1140, 1160)], 0.19, 1.0, 2.4, False),
    # two that leave it at an angle
    ([(330, 1405), (392, 1500), (370, 1575), (420, 1700)], 0.11, 0.8, 1.7, False),
    ([(930, 1196), (1010, 1330), (1130, 1420)], 0.12, 0.7, 1.5, False),
    # behind the figures and far off
    ([(-60, 792), (230, 770), (520, 726), (790, 716), (1140, 668)], 0.17, 0.75, 1.4, False),
    ([(520, 726), (452, 668), (300, 634), (130, 606)], 0.12, 0.55, 1.0, False),
    ([(790, 716), (900, 800), (1140, 880)], 0.14, 0.6, 1.2, False),
    ([(230, 770), (120, 880), (-60, 930)], 0.10, 0.5, 1.0, False),
    # the one that creeps
    ([(520, 1318), (640, 1380), (655, 1452), (700, 1520), (690, 1610)], 0.12, 0.75, 1.6, True),
]


def ground(px, py, z=0.0):
    d = (EYE - z) * FOCAL / (py - HORIZON)
    return Vector(((px - 540) * d / FOCAL, d, z))


def walk(points, rng):
    """The crack on screen: nearly straight legs, each with small sharp kinks."""
    line = [Vector(points[0])]
    for a, b in zip(points, points[1:]):
        a, b = Vector(a), Vector(b)
        leg = b - a
        side = Vector((-leg.y, leg.x)).normalized()
        n = max(int(leg.length / 9.0), 2)
        off = 0.0
        for i in range(1, n + 1):
            t = i / n
            off = off * 0.85 + rng.gauss(0, 0.45)
            if rng.random() < 0.03:
                off += rng.gauss(0, 2.4)
            line.append(a + leg * t + side * off * min(1.0, 4 * t * (1 - t) + 0.0) + side * rng.gauss(0, 0.35) * (i < n))
    return line


def mesh(name, verts, faces, mat, uvs=None):
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, [], faces)
    if uvs:
        layer = m.uv_layers.new(name='sheet')
        k = 0
        for f in faces:
            for v in f:
                layer.data[k].uv = uvs[v]
                k += 1
    m.materials.append(mat)
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o


class Nodes:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()

    def new(self, kind, **inputs):
        n = self.t.nodes.new(kind)
        for k, v in inputs.items():
            self.set(n.inputs[int(k[1:])], v)
        return n

    def set(self, socket, v):
        if isinstance(v, (int, float, tuple)):
            socket.default_value = v
        else:
            self.t.links.new(v, socket)

    def math(self, op, a, b=None):
        n = self.new('ShaderNodeMath')
        n.operation = op
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        return n.outputs[0]

    def out(self, shader):
        o = self.new('ShaderNodeOutputMaterial')
        self.t.links.new(shader, o.inputs['Surface'])
        return self.mat


def surface():
    """The ice's face: bends a ray in and out and mirrors nothing (the live shader mirrors the sky)."""
    n = Nodes('face')
    r = n.new('ShaderNodeBsdfRefraction')
    r.inputs['Roughness'].default_value = 0.0
    r.inputs['IOR'].default_value = ICE
    return n.out(r.outputs[0])


def gap(seed, strength):
    """A thin air gap: what the ice-to-air face mirrors is added, the rest goes straight on. Fresnel, with total
    reflection past the critical angle; uv = (along in eye heights, down 0..1)."""
    n = Nodes(f'gap{seed}')
    uv = n.new('ShaderNodeUVMap')
    uv.uv_map = 'sheet'
    sep = n.new('ShaderNodeSeparateXYZ', i0=uv.outputs[0])
    along, down = sep.outputs['X'], sep.outputs['Y']
    back = n.new('ShaderNodeNewGeometry').outputs['Backfacing']
    ior = n.math('ADD', 1.0 / ICE, n.math('MULTIPLY', back, ICE - 1.0 / ICE))
    fr = n.new('ShaderNodeFresnel', i0=ior).outputs[0]
    # plumose feathers: fans of fine ridges spreading down from points along the top edge
    fan = 0.0
    for spacing, fine, shift in ((0.31, 17.0, 0.0), (0.17, 26.0, 0.4)):
        cell = n.math('ADD', n.math('DIVIDE', along, spacing), shift + seed * 0.37)
        dx = n.math('MULTIPLY', n.math('SUBTRACT', n.math('FRACT', cell), 0.5), 2.2)
        ang = n.math('ARCTAN2', dx, n.math('ADD', down, 0.12))
        k = n.math('ADD', n.math('MULTIPLY', n.math('FLOOR', cell), 7.13), seed * 3.1)
        ridge = n.math('SINE', n.math('ADD', n.math('MULTIPLY', ang, fine),
                                      n.math('MULTIPLY', n.math('SINE', n.math('MULTIPLY', ang, 7.0 + seed)), 2.5)))
        ridge = n.math('POWER', n.math('MAXIMUM', ridge, 0.0), 3.0)
        # only some fans catch at all
        there = n.math('MAXIMUM', n.math('SINE', n.math('MULTIPLY', k, 1.7)), 0.0)
        window = n.math('POWER', n.math('MAXIMUM', n.math('SUBTRACT', 1.0, n.math('POWER', n.math('DIVIDE', dx, 1.1), 2.0)), 0.0), 2.0)
        ridge = n.math('MULTIPLY', ridge, n.math('MULTIPLY', there, window))
        fan = n.math('ADD', fan, ridge)
    fade = n.math('POWER', n.math('SUBTRACT', 1.0, down), 2.0)
    lip = n.math('POWER', n.math('SUBTRACT', 1.0, down), 9.0)
    amount = n.math('MULTIPLY', fade, n.math('ADD', 0.36, n.math('MULTIPLY', fan, 0.75)))
    amount = n.math('MULTIPLY', n.math('ADD', amount, n.math('MULTIPLY', lip, 0.12)), strength)
    g = n.new('ShaderNodeBsdfGlossy')
    g.inputs['Roughness'].default_value = 0.16
    weight = n.math('MINIMUM', n.math('MULTIPLY', n.math('ADD', fr, 0.10), amount), 1.0)
    col = n.new('ShaderNodeCombineColor', i0=weight, i1=weight, i2=weight)
    g.inputs['Color'].default_value = (1, 1, 1, 1)
    n.t.links.new(col.outputs[0], g.inputs['Color'])
    clear = n.new('ShaderNodeBsdfTransparent')
    add = n.new('ShaderNodeAddShader', i0=clear.outputs[0], i1=g.outputs[0])
    return n.out(add.outputs[0])


def flat(name, rgb):
    """A plain light: broken ice at the surface, seen directly."""
    n = Nodes(name)
    em = n.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (*rgb, 1.0)
    return n.out(em.outputs[0])


def scene():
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
    s.cycles.samples = SAMPLES
    s.cycles.use_adaptive_sampling = False
    s.cycles.use_denoising = False
    s.cycles.transparent_max_bounces = 24
    s.cycles.sample_clamp_indirect = 6.0
    s.cycles.filter_width = 1.2
    s.render.dither_intensity = 0.0
    s.render.resolution_x, s.render.resolution_y = W, H
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGB'
    s.view_settings.view_transform = 'Raw'
    if CROP:
        s.render.use_border = True
        s.render.border_min_x, s.render.border_max_x = CROP[0] / W, CROP[2] / W
        s.render.border_min_y, s.render.border_max_y = 1 - CROP[3] / H, 1 - CROP[1] / H
        s.render.use_crop_to_border = True
    # the sky, seen only by what a gap mirrors up out of the ice: red broad and dim, green two bright patches
    w = bpy.data.worlds.new('w')
    s.world = w
    w.use_nodes = True
    t = w.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    d = N('ShaderNodeTexCoord').outputs['Generated']
    path = N('ShaderNodeLightPath')

    def math_(op, a, b=None):
        m = N('ShaderNodeMath')
        m.operation = op
        for j, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[j].default_value = v
            else:
                L(v, m.inputs[j])
        return m.outputs[0]

    def toward(x, y, z, sharp, power):
        dot = N('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        L(d, dot.inputs[0])
        dot.inputs[1].default_value = Vector((x, y, z)).normalized()
        return math_('MULTIPLY', math_('POWER', math_('MAXIMUM', dot.outputs['Value'], 0.0), sharp), power)

    up = N('ShaderNodeSeparateXYZ')
    L(d, up.inputs[0])
    z = up.outputs['Z']
    above = math_('GREATER_THAN', z, 0.0)
    red = math_('ADD', BASE, math_('MULTIPLY', above, math_('ADD', 0.5, toward(0.3, -0.5, 0.8, 3.0, 1.0))))
    green = math_('MULTIPLY', above, math_('ADD', toward(-0.8, -0.25, 0.3, 14.0, 5.0), toward(0.2, -0.7, 0.45, 24.0, 4.0)))
    # (a ray that meets no crack ends low in the ice, on BASE: tools/ice_pack.py takes it away again)
    col = N('ShaderNodeCombineColor')
    L(red, col.inputs[0])
    L(green, col.inputs[1])
    bg = N('ShaderNodeBackground')
    L(col.outputs[0], bg.inputs['Color'])
    out = N('ShaderNodeOutputWorld')
    L(bg.outputs[0], out.inputs['Surface'])
    return s


def sheet(k, line, deep, strength, mat, rng):
    """The plane going down from the surface line: leaning toward the eye, twisting slowly, its lower edge ragged."""
    ROWS = 24
    total = sum((b - a).length for a, b in zip(line, line[1:]))
    verts, faces, uvs = [], [], []
    gone, along = 0.0, 0.0
    ph = rng.uniform(0, 6.0)
    last = None
    reach = 1.0
    smooth = [sum(line[max(i - 9, 0):i + 10], Vector((0, 0))) / len(line[max(i - 9, 0):i + 10]) for i in range(len(line))]
    for i, p in enumerate(line):
        top = ground(p.x, p.y, -0.001)
        low = ground(smooth[i].x, smooth[i].y, -0.001)
        if last is not None:
            gone += (p - line[i - 1]).length
            along += (top - last).length
        last = top
        u = gone / total
        t = line[min(i + 6, len(line) - 1)] - line[max(i - 6, 0)]
        tg = ground(p.x + t.x, max(p.y + t.y, HORIZON + 8), -0.001) - top
        side = Vector((-tg.y, tg.x, 0.0)).normalized()
        if side.y > 0:
            side = -side                   # toward the eye
        # how steeply it dips: from nearly flat to steep, turning along the crack
        dip = math.radians(56.0 + 12.0 * math.sin(u * 7.0 + ph) + 4.0 * math.sin(u * 17.0 + ph * 2.0))
        reach = reach * 0.93 + 0.07 * rng.uniform(0.0, 2.0)
        h = deep * reach * min(1.0, 0.15 + 8.0 * min(u, 1.0 - u))
        for j in range(ROWS + 1):
            v = j / ROWS
            # uneven as a broken face is, in shallow hollows of many sizes
            ripple = v * sum(noise.noise(Vector((along * f, v * f * 0.09, ph))) * 0.05 / f for f in (6.0, 15.0, 37.0))
            q = top.lerp(low, min(v * 4.0, 1.0)) + side * (h * v / math.tan(dip) + ripple) + Vector((0, 0, -h * v))
            verts.append(q)
            uvs.append((along, v))
        # a few glints lie in the plane: small slivers of it turned full to the light
        if rng.random() < 0.14:
            v = rng.random() ** 2 * 0.6 + 0.04
            c = verts[-(ROWS + 1) + int(v * ROWS)]
            size = c.y / FOCAL * rng.uniform(1.2, 6.0)
            a_, b_ = Vector((rng.uniform(0.3, 1), 0, -rng.uniform(0.2, 1))).normalized(), Vector((0.4, 0, 0.9))
            lit = flat(f'glint{k}_{i}', (BASE + 0.1, rng.uniform(0.25, 0.9) * strength * (1 - v), 0.0))
            mesh(f'glint{k}_{i}', [c + a_ * size * 2, c + b_ * size * 0.3, c - a_ * size * 2, c - b_ * size * 0.3], [(0, 1, 2, 3)], lit)
        if i:
            a, b = (i - 1) * (ROWS + 1), i * (ROWS + 1)
            faces += [(a + j, a + j + 1, b + j + 1, b + j) for j in range(ROWS)]
    # normals toward the eye
    mesh(f'sheet{k}', verts, faces, mat, uvs)


def ribbon(name, line, widths, mat, lift):
    verts, faces = [], []
    for i, p in enumerate(line):
        t = line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]
        n = Vector((-t.y, t.x)).normalized() * widths[i] * 0.5
        verts += [ground(p.x + n.x, p.y + n.y, lift), ground(p.x - n.x, p.y - n.y, lift)]
        if i:
            faces.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    mesh(name, verts, faces, mat)


def surface_line(k, line, width, rng, mats):
    """The thin white line, broken in brightness, with short side branches and tiny chips."""
    level = 0.8
    run, widths, seg = [line[0]], [width], 0
    far = lambda p: min(max((p.y - HORIZON) / 700.0, 0.3), 1.1)
    for i, p in enumerate(line[1:], 1):
        run.append(p)
        widths.append(max(width * far(p) * rng.lognormvariate(-0.05, 0.22), 0.7))
        if len(run) > 4 or i == len(line) - 1:
            level = min(max(level + rng.uniform(-0.25, 0.25), 0.4), 1.0)
            ribbon(f'line{k}_{seg}', run, widths, mats(level * min(width / 2.4 + 0.15, 1.0)), 0.0006)
            seg += 1
            run, widths = [p], [widths[-1]]
        d = (p - line[i - 1]).normalized()
        if rng.random() < 0.055 * min(width / 2.0, 1.2):
            a = math.radians(rng.uniform(22, 65)) * rng.choice((1, -1))
            q = Vector((d.x * math.cos(a) - d.y * math.sin(a), d.x * math.sin(a) + d.y * math.cos(a)))
            if rng.random() < 0.5:
                q = -q
            length = rng.uniform(10, 70) * far(p)
            br = [p]
            for _ in range(5):
                q = (q + Vector((rng.gauss(0, 0.16), rng.gauss(0, 0.16)))).normalized()
                br.append(br[-1] + q * length / 5)
            ribbon(f'br{k}_{i}', br, [max(widths[-1] * 0.55 * (1 - j / 5), 0.35) for j in range(6)], mats(0.45), 0.0007)
        if rng.random() < 0.10:
            c = p + Vector((rng.gauss(0, width * 1.5), rng.gauss(0, width)))
            r = rng.uniform(0.8, 2.4) * far(p) * width / 2.4
            n = rng.randint(3, 5)
            pts = [ground(c.x + math.cos(j * math.tau / n) * r * rng.uniform(0.5, 1.8),
                          c.y + math.sin(j * math.tau / n) * r * rng.uniform(0.3, 1.0), 0.0008) for j in range(n)]
            mesh(f'chip{k}_{i}', pts, [tuple(range(n))], mats(rng.uniform(0.4, 1.0)))


def net(mats, rng):
    """The hairlines: long, nearly straight cracks across the whole face, laid on the ice itself so that they thin and
    close up toward the horizon."""
    screen = lambda q: Vector((540 + q.x * FOCAL / q.y, HORIZON + EYE * FOCAL / q.y))
    for k in range(105):
        d = min(1.6 / max(rng.random() ** 1.3, 0.035), 40.0)
        at = Vector((rng.uniform(-0.45, 0.45) * d, d))
        way = rng.choice((0.35, 1.25, 2.05, 2.75)) + rng.gauss(0, 0.16)
        length = rng.uniform(0.35, 1.3) * (0.5 + 0.22 * d)
        v = Vector((math.cos(way), math.sin(way)))
        pts = [at - v * length * 0.5]
        n = 40
        off = 0.0
        for i in range(n):
            off = off * 0.6 + rng.gauss(0, 0.0011 * (1 + d * 0.15)) * (4.0 if rng.random() < 0.03 else 1.0)
            pts.append(at - v * length * (0.5 - (i + 1) / n) + Vector((-v.y, v.x)) * off)
        pts = [screen(q) for q in pts if q.y > 1.25]
        if len(pts) < 8:
            continue
        level = rng.uniform(0.07, 0.20) * (1.0 if rng.random() < 0.87 else 2.2) * min(1.0, 14.0 / d)
        for i in range(0, len(pts) - 1, 5):
            run = pts[i:i + 6]
            tip = min(min(i + 2, len(pts) - i) / 10.0, 1.0)
            wide = [min(max(0.0016 * FOCAL / (FOCAL / max(p.y - HORIZON, 8.0)) * 1.0, 0.45), 1.6) * (0.4 + 0.6 * tip)
                    for p in run]
            if any(725 < p.x < 915 and 1285 < p.y < 1450 for p in run):
                continue                    # none runs behind Bloody
            ribbon(f'net{k}_{i}', run, wide, mats(level * rng.uniform(0.5, 1.4)), 0.0004)


def render():
    s = scene()
    mats = {}

    def lines(level):
        key = round(min(level, 1.0), 2)
        if key not in mats:
            mats[key] = flat(f'l{key}', (BASE + (1.0 - BASE) * key, 0.30 * key, 0.0))
        return mats[key]

    size = 60.0
    mesh('face', [(-size, -1.0, 0.0), (size, -1.0, 0.0), (size, 90.0, 0.0), (-size, 90.0, 0.0)], [(0, 1, 2, 3)], surface())
    grows = []
    for k, (points, deep, strength, width, creeps) in enumerate(CRACKS):
        rng = random.Random(70 + k)
        line = walk(points, rng)
        before = set(bpy.data.objects.keys())
        sheet(k, line, deep, strength, gap(k + 1, strength), rng)
        surface_line(k, line, width, rng, lines)
        if creeps:
            grows = [(o, line) for o in set(bpy.data.objects.keys()) - before]
    net(lines, random.Random(11))
    s.render.filepath = f'{BAKE}/cracks.png'
    bpy.ops.render.render(write_still=True)

    # how far along the growing one is, in blue: the same view, that crack alone, lit by its own place along itself
    line = grows[0][1]
    names = {n for n, _ in grows}
    for o in list(s.collection.objects):
        if o.type == 'MESH' and o.name != 'face' and o.name not in names:
            bpy.data.objects.remove(o)
    for name in names:
        o = bpy.data.objects[name]
        xs = [s_ for s_ in o.data.vertices]
        col = o.data.color_attributes.new('a', 'FLOAT_COLOR', 'POINT')
        for i, v in enumerate(xs):
            q = o.matrix_world @ v.co
            px = 540 + q.x * FOCAL / q.y
            py = HORIZON + EYE * FOCAL / q.y
            near = min(range(len(line)), key=lambda j: (line[j].x - px) ** 2 + (line[j].y - py) ** 2)
            col.data[i].color = (0, 0, max(near / (len(line) - 1), 0.02), 1)
        n = Nodes(f'along_{name}')
        att = n.new('ShaderNodeAttribute')
        att.attribute_name = 'a'
        em = n.new('ShaderNodeEmission', i0=att.outputs['Color'])
        o.data.materials.clear()
        o.data.materials.append(n.out(em.outputs[0]))
    s.cycles.samples = 16
    s.cycles.filter_width = 0.01
    s.render.filepath = f'{BAKE}/grow.png'
    bpy.ops.render.render(write_still=True)


render()
