"""Models the Clockwork movement and bakes it with Cycles into raw RGBA8 pictures.

    nice -n 10 blender -b --factory-startup --python-exit-code 1 -P clockwork_bake.py -- OUT_DIR [--samples 64]
        [--only back,front,plate,movers,barrel,...] [--mode dark|day]

Everything is modelled here: no scan, photograph or picture goes in. Art frame and numbers: clockwork_train.py. One
Blender unit is 100 art pixels, seen straight down.

Writes OUT_DIR/{back,front,plate}_{dark,day}.rgba and OUT_DIR/{barrel,...}.rgba (two maps side by side: colour and
coverage; normal x, y, occlusion, roughness). clockwork.frag lights the movers live with the lamps in LAMPS (keep both).
"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clockwork_train import *  # noqa: E402,F403

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 64
ONLY = set(args[args.index('--only') + 1].split(',')) if '--only' in args else None
MODES = [args[args.index('--mode') + 1]] if '--mode' in args else ['dark', 'day']
os.makedirs(OUT, exist_ok=True)

# Lamps: direction toward the light (x right, y up, z to the eye), angular size, colour, strength (sun units).
LAMPS = {
    'dark': [((-0.68, 0.60, 0.40), 5, (1.0, 0.70, 0.43), 4.6),  # one hard lamp, low, upper left: about 2700 K
             ((0.82, -0.30, 0.42), 8, (1.0, 0.78, 0.56), 0.55),
             ((0.10, 0.25, 0.96), 60, (1.0, 0.84, 0.66), 0.06)],
    'day': [((-0.80, 0.30, 0.45), 4, (1.0, 0.83, 0.58), 5.0),
            ((0.60, 0.35, 0.60), 30, (0.82, 0.88, 1.0), 0.9),
            ((0.10, 0.20, 0.97), 90, (0.85, 0.88, 0.95), 0.40)],
}
BOARDS = [((-0.62, 0.55, 0.50), 0.90, (1.0, 0.76, 0.50), 2.0), ((0.85, -0.30, 0.42), 0.955, (1.0, 0.85, 0.66), 1.0),
          ((0.2, -0.75, 0.55), 0.86, (1.0, 0.72, 0.45), 0.20), ((-0.25, 0.32, 0.91), 0.95, (1.0, 0.94, 0.86), 0.45)]


# ---- scene

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.use_denoising = True
    s.cycles.sample_clamp_indirect = 4.0
    s.render.threads_mode = 'FIXED'
    s.render.threads = 24
    s.render.film_transparent = True
    s.world = bpy.data.worlds.new('w')
    s.world.use_nodes = True
    return s


def camera(w, h):
    s = bpy.context.scene
    cam = bpy.data.cameras.new('c')
    cam.type = 'ORTHO'
    cam.ortho_scale = max(w, h) / 100
    ob = bpy.data.objects.new('c', cam)
    s.collection.objects.link(ob)
    ob.location = (0, 0, 60)
    s.camera = ob
    s.render.resolution_x, s.render.resolution_y = w, h


def at(px, py):
    return ((px - ART_W / 2) / 100, (ART_H / 2 - py) / 100)


def lights(mode):
    s = bpy.context.scene
    for toward_, angle, colour, strength in LAMPS[mode]:
        sun = bpy.data.lights.new('s', 'SUN')
        sun.angle = math.radians(angle)
        sun.color = colour
        sun.energy = strength
        ob = bpy.data.objects.new('s', sun)
        ob.rotation_euler = Vector(toward_).normalized().to_track_quat('Z', 'Y').to_euler()
        s.collection.objects.link(ob)
    nt = s.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    geo = nt.nodes.new('ShaderNodeTexCoord')
    total = None
    base = (0.010, 0.008, 0.007) if mode == 'dark' else (0.055, 0.045, 0.038)
    for toward_, edge, colour, strength in BOARDS:
        dot = nt.nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(geo.outputs['Generated'], dot.inputs[0])
        dot.inputs[1].default_value = Vector(toward_).normalized()
        step = nt.nodes.new('ShaderNodeMapRange')
        step.interpolation_type = 'SMOOTHSTEP'
        step.inputs['From Min'].default_value = edge
        step.inputs['From Max'].default_value = min(edge + 0.07, 1.0)
        nt.links.new(dot.outputs['Value'], step.inputs['Value'])
        tint = nt.nodes.new('ShaderNodeVectorMath')
        tint.operation = 'SCALE'
        tint.inputs[0].default_value = [c * strength * (1.0 if mode == 'dark' else 1.2) for c in colour]
        nt.links.new(step.outputs['Result'], tint.inputs['Scale'])
        add = nt.nodes.new('ShaderNodeVectorMath')
        if total is None:
            add.inputs[0].default_value = base
        else:
            nt.links.new(total, add.inputs[0])
        nt.links.new(tint.outputs[0], add.inputs[1])
        total = add.outputs[0]
    nt.links.new(total, bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs['Surface'])


# ---- surfaces of our own

def image_of(name, rgb):
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True)
    im.colorspace_settings.name = 'Non-Color'
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = rgb
    im.pixels.foreach_set(px[::-1].ravel())
    im.pack()
    return im


def normals(height, strength):
    gy, gx = np.gradient(height)
    n = np.stack([-gx * strength, gy * strength, np.ones_like(height)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return (n * 0.5 + 0.5).astype(np.float32)


def scratches(rng, count, length, depth=(0.1, 0.6)):
    """Hair lines as a height map: what handling leaves."""
    out = np.zeros((ART_H, ART_W), np.float32)
    for _ in range(count):
        x, y = rng.uniform(0, ART_W), rng.uniform(0, ART_H)
        a = rng.uniform(0, math.pi)
        n = int(rng.uniform(0.15, 1.0) * length)
        t = np.arange(n)
        bend = rng.uniform(-0.0007, 0.0007)
        xs = (x + t * np.cos(a + bend * t)).astype(int)
        ys = (y + t * np.sin(a + bend * t)).astype(int)
        keep = (xs >= 0) & (xs < ART_W) & (ys >= 0) & (ys < ART_H)
        out[ys[keep], xs[keep]] -= rng.uniform(*depth)
    return out


def brushed(rng, angle, fine=0.9):
    y, x = np.mgrid[0:ART_H, 0:ART_W]
    across = -x * math.sin(angle) + y * math.cos(angle)
    out = np.zeros((ART_H, ART_W), np.float32)
    for scale, amp in ((fine, 1.0), (fine * 0.23, 0.6)):
        lines = rng.uniform(-1, 1, 6000).astype(np.float32)
        f = across * scale + 3000
        i = f.astype(int) % 5999
        t = (f - np.floor(f)).astype(np.float32)
        out += amp * (lines[i] * (1 - t) + lines[i + 1] * t)
    return out


def metal(name, colour, rough, aniso=0.0, grain=None, strength=1.0, vary=0.0, tarnish=0.0, tone_scale=2.2):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*colour, 1)
    p.inputs['Metallic'].default_value = 1.0
    p.inputs['Roughness'].default_value = rough
    if aniso:
        p.inputs['Anisotropic'].default_value = aniso
        t = nt.nodes.new('ShaderNodeTangent')
        t.direction_type, t.axis = 'RADIAL', 'Z'
        nt.links.new(t.outputs[0], p.inputs['Tangent'])
    geo = nt.nodes.new('ShaderNodeNewGeometry')

    def noise(scale, lo, hi):
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = 8
        n.inputs['Roughness'].default_value = 0.65
        nt.links.new(geo.outputs['Position'], n.inputs['Vector'])
        span = nt.nodes.new('ShaderNodeMapRange')
        span.inputs['From Min'].default_value = 0.36
        span.inputs['From Max'].default_value = 0.66
        span.inputs['To Min'].default_value = lo
        span.inputs['To Max'].default_value = hi
        nt.links.new(n.outputs['Fac'], span.inputs['Value'])
        return span.outputs['Result']
    if vary:  # nothing handled is even
        nt.links.new(noise(1.7, rough, rough + vary), p.inputs['Roughness'])
    if tarnish:  # browner, darker blooms
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.inputs['A'].default_value = (*colour, 1)
        mix.inputs['B'].default_value = (colour[0] * 0.45, colour[1] * 0.36, colour[2] * 0.30, 1)
        nt.links.new(noise(tone_scale, -0.35, tarnish), mix.inputs['Factor'])
        nt.links.new(mix.outputs['Result'], p.inputs['Base Color'])
    if grain is not None:
        place = nt.nodes.new('ShaderNodeMapping')
        place.inputs['Scale'].default_value = (100 / ART_W, 100 / ART_H, 1)
        place.inputs['Location'].default_value = (0.5, 0.5, 0)
        nt.links.new(geo.outputs['Position'], place.inputs['Vector'])
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = grain
        tex.extension = 'MIRROR'
        nt.links.new(place.outputs['Vector'], tex.inputs['Vector'])
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.space = 'WORLD'
        nm.inputs['Strength'].default_value = strength
        nt.links.new(tex.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs[0], p.inputs['Normal'])
    return m


def ruby():
    m = bpy.data.materials.new('ruby')
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.11, 0.0, 0.014, 1)
    p.inputs['Roughness'].default_value = 0.03
    p.inputs['IOR'].default_value = 1.77
    p.inputs['Transmission Weight'].default_value = 0.85
    p.inputs['Emission Color'].default_value = (0.36, 0.0, 0.035, 1)
    p.inputs['Emission Strength'].default_value = 0.012
    return m


def materials(rng):
    fine = image_of('grain', normals(brushed(rng, 0.55) * 0.09 + scratches(rng, 260, 170) * 0.5
                                     + scratches(rng, 5, 160, (0.6, 1.0)), 0.8))
    # a bridge's finish: broad rounded stripes, finely brushed
    y, x = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32)
    band = ((x * 0.82 + y * 0.57) / 30.0) % 1.0
    stripes = image_of('stripes', normals(np.sqrt(np.clip(band * (1 - band), 0, 1)) * 1.7 + brushed(rng, 0.96) * 0.16
                                          + scratches(rng, 200, 90) * 0.4, 0.75))
    under = image_of('under', normals(brushed(rng, -0.3, 0.6) * 0.07 + scratches(rng, 300, 60) * 0.4, 0.8))
    marks = image_of('marks', normals(scratches(rng, 600, 45) * 0.35 + brushed(rng, 1.2) * 0.02, 0.7))
    # bead-blasted
    blast = image_of('blast', normals(noise_field(np.random.default_rng(8), 2) * 0.55, 0.8))
    return {
        # the plate: a neutral black coating
        'black': metal('black', (0.009, 0.010, 0.012), 0.42, grain=blast, strength=1.0, vary=0.06),
        'edge': metal('edge', (0.74, 0.52, 0.31), 0.13, grain=marks, strength=0.5, vary=0.16, tarnish=0.9),
        # the plate's own metal, where it is cut
        'rim': metal('rim', (0.36, 0.28, 0.20), 0.20, grain=marks, strength=0.8, vary=0.18, tarnish=1.0, tone_scale=5.0),
        'main': metal('main', (0.050, 0.033, 0.021), 0.34, grain=under, vary=0.14, tarnish=0.8, tone_scale=0.8),
        'brass': metal('brass', (0.80, 0.49, 0.21), 0.24, aniso=0.75, grain=marks, vary=0.14, tarnish=0.5),
        'gold': metal('gold', (0.86, 0.55, 0.25), 0.13, grain=marks, strength=0.4, vary=0.12, tarnish=0.35),
        'steel': metal('steel', (0.44, 0.40, 0.36), 0.28, grain=marks, vary=0.14, tarnish=0.5),
        'mirror': metal('mirror', (0.46, 0.43, 0.38), 0.08, grain=marks, strength=0.3, vary=0.1),
        # heat-blued steel: nearly black, blue only where a lamp is mirrored
        'blued': metal('blued', (0.012, 0.015, 0.032), 0.20, grain=marks, strength=0.5, vary=0.06),
        'bridge': metal('bridge', (0.25, 0.225, 0.19), 0.26, grain=stripes, strength=1.3, vary=0.14, tarnish=0.45, tone_scale=4.0),
        'angle': metal('angle', (0.90, 0.78, 0.58), 0.09, grain=marks, strength=0.25, vary=0.05),
        'dark': metal('dark', (0.030, 0.022, 0.015), 0.5),
        'ruby': ruby(),
    }


# ---- shapes

def circle(cx, cy, r, n=128, reverse=False):
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return pts[::-1] if reverse else pts


def slab(name, loops, z, thick, bevel, mat, edge=None, segments=2):
    """Outlines (the first outside, the rest holes) cut from a sheet, with a chamfered edge. `z` is the top face."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions, cu.fill_mode = '2D', 'BOTH'
    cu.extrude = max(thick / 2 - bevel, 0.0005)
    cu.bevel_depth, cu.bevel_resolution, cu.offset = bevel, segments - 1, -bevel
    for pts in loops:
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for p, (x, y) in zip(sp.points, pts):
            p.co = (x, y, 0, 1)
        sp.use_cyclic_u = True
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    ob.location.z = z - thick / 2
    mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    out = bpy.data.objects.new(name, mesh)
    out.location = ob.location
    bpy.data.objects.remove(ob)
    bpy.context.collection.objects.link(out)
    mesh.materials.clear()
    mesh.materials.append(mat)
    if edge is not None:  # anglage
        mesh.materials.append(edge)
        for p in mesh.polygons:
            if 0.05 < abs(p.normal.z) < 0.98:
                p.material_index = 1
    return out


def lathe(name, profile, centre, mat, n=96):
    cx, cy = centre
    verts = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)
             for r, z in profile for i in range(n)]
    faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
             for k in range(len(profile) - 1) for i in range(n)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    me.polygons.foreach_set('use_smooth', [True] * len(faces))
    me.set_sharp_from_angle(angle=math.radians(35))
    ob = bpy.data.objects.new(name, me)
    ob.location = (cx, cy, 0)
    bpy.context.collection.objects.link(ob)
    return ob


def screw(centre, r, z, slot_angle, mats, head='blued'):
    """A countersunk seat and a flat-domed, chamfered head with a straight slot."""
    cx, cy = centre
    lathe('seat', [(r * 1.30, z + 0.002), (r * 1.20, z + 0.010), (r * 1.07, z - 0.05), (r * 1.02, z - 0.06),
                   (0, z - 0.06)], centre, mats['mirror'])
    ob = lathe('head', [(r, z - 0.05), (r, z + r * 0.10), (r * 0.82, z + r * 0.25), (r * 0.40, z + r * 0.265),
                        (0, z + r * 0.27)], centre, mats[head])
    c, s = math.cos(slot_angle), math.sin(slot_angle)
    half, long = r * 0.11, r * 1.3
    cut = [(cx + c * u - s * v, cy + s * u + c * v) for u, v in ((-long, -half), (long, -half), (long, half), (-long, half))]
    knife = slab('knife', [cut], z + r, r * 0.88, 0.006, mats['dark'])
    knife.hide_render = True
    mod = ob.modifiers.new('slot', 'BOOLEAN')
    mod.object, mod.operation, mod.solver = knife, 'DIFFERENCE', 'EXACT'


def jewel(centre, r, z, mats):
    """A ruby with its oil cup and hole, in a gold chaton."""
    r *= 0.85
    lathe('chaton', [(r * 1.85, z - 0.03), (r * 1.82, z + 0.05), (r * 1.55, z + 0.075), (r * 1.22, z + 0.05),
                     (r * 1.08, z - 0.02), (r * 0.98, z - 0.06)], centre, mats['gold'])
    lathe('stone', [(r * 1.02, z - 0.07), (r, z + 0.02), (r * 0.86, z + r * 0.36), (r * 0.62, z + r * 0.46),
                    (r * 0.40, z + r * 0.36), (r * 0.22, z + r * 0.14), (r * 0.17, z - 0.07)], centre, mats['ruby'])
    lathe('well', [(r * 1.0, z - 0.075), (0, z - 0.08)], centre, mats['dark'])
    lathe('engraved', [(r * 2.42, z - 0.01), (r * 2.34, z + 0.018), (r * 2.24, z - 0.01)], centre, mats['mirror'])
    lathe('pivot', [(r * 0.15, z - 0.07), (r * 0.12, z + r * 0.10), (0, z + r * 0.14)], centre, mats['mirror'], 32)


def wheel_outline(teeth, module):
    """Cycloidal watch wheel: radial flanks under the pitch circle, ogive above it. A tooth stands at angle 0."""
    rp = teeth * module / 2
    thick = 1.41 * module
    root, tip = rp - 1.6 * module, rp + 1.35 * module
    half = thick / 2 / rp
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        flank = [(root, -half * rp / root * 0.93), (root + 0.25 * module, -half), (rp, -half)]
        add = []
        for i in range(1, 7):
            t = i / 6
            add.append((rp + (tip - rp) * math.sin(t * math.pi / 2), -half * math.cos(t * math.pi / 2) ** 0.9))
        side = flank + add
        profile = side + [(r, -d) for r, d in reversed(side[:-1])]
        pts += [(r * math.cos(a + d), r * math.sin(a + d)) for r, d in profile]
    return pts


def pinion_outline(leaves, module):
    """Pinion leaves: radial flanks, rounded ends. A leaf stands at angle 0."""
    rp = leaves * module / 2
    half = 1.0 * module / 2
    root = rp - 1.5 * module
    pts = []
    for k in range(leaves):
        a = 2 * math.pi * k / leaves
        side = [(root * math.cos(-math.pi / leaves * 0.85), root * math.sin(-math.pi / leaves * 0.85)),
                (root + 0.3 * module, -half), (rp, -half)]
        for i in range(1, 10):
            t = -math.pi / 2 + math.pi * i / 10
            side.append((rp + half * 1.05 * math.cos(t), half * math.sin(t)))
        side += [(rp, half), (root + 0.3 * module, half)]
        c, s = math.cos(a), math.sin(a)
        pts += [(x * c - y * s, x * s + y * c) for x, y in side]
    return pts


def soften(pts, times):
    for _ in range(times):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def crossings(inner, hub, arms, width, turn=0.0):
    holes = []
    for k in range(arms):
        a0 = turn + 2 * math.pi * k / arms
        a1 = turn + 2 * math.pi * (k + 1) / arms
        o0, o1 = a0 + width / 2 / inner, a1 - width / 2 / inner
        i0, i1 = a0 + width / 2 / hub, a1 - width / 2 / hub
        n = 24
        pts = [(inner * math.cos(o0 + (o1 - o0) * i / n), inner * math.sin(o0 + (o1 - o0) * i / n)) for i in range(n + 1)]
        pts += [(hub * math.cos(i1 + (i0 - i1) * i / n), hub * math.sin(i1 + (i0 - i1) * i / n)) for i in range(n + 1)]
        holes.append(soften(pts, 3))
    return holes


def placed(pts, centre):
    return [(x + centre[0], y + centre[1]) for x, y in pts]


def spline(points, n=14):
    out = []
    for i in range(len(points) - 1):
        p0, p1 = points[max(i - 1, 0)], points[i]
        p2, p3 = points[i + 1], points[min(i + 2, len(points) - 1)]
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                    + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in range(2)))
    out.append(points[-1])
    return out


def strip(spine, widths):
    """The outline of a bridge: a bar along `spine` (art places) with half-widths, rounded at both ends."""
    pts = spline(spine)
    n = len(pts)
    left, right = [], []
    for i, p in enumerate(pts):
        u = i / (n - 1) * (len(widths) - 1)
        k = min(int(u), len(widths) - 2)
        w = widths[k] + (widths[k + 1] - widths[k]) * (u - k)
        q, o = pts[min(i + 1, n - 1)], pts[max(i - 1, 0)]
        d = Vector((q[0] - o[0], q[1] - o[1])).normalized()
        left.append((p[0] - d.y * w, p[1] + d.x * w))
        right.append((p[0] + d.y * w, p[1] - d.x * w))

    def cap(end, before, w):
        a0 = math.atan2(end[1] - before[1], end[0] - before[0])
        return [(end[0] + w * math.cos(a0 + math.pi / 2 - math.pi * i / 16),
                 end[1] + w * math.sin(a0 + math.pi / 2 - math.pi * i / 16)) for i in range(1, 16)]
    out = left + cap(pts[-1], pts[-2], widths[-1]) + right[::-1] + cap(pts[0], pts[1], widths[0])
    return [at(*p) for p in out]


def bridge(mats, name, spine, widths, z, thick=0.22, holes=()):
    slab(name, [strip(spine, widths)] + list(holes), z, thick, min(0.095, min(widths) / 160), mats['bridge'], mats['angle'], 4)


# ---- movers, built at the origin, z as in the movement

def pinion_part(m, leaves, mod, z):
    slab('pinion', [pinion_outline(leaves, mod / 100)], z, 0.16, 0.012, m['steel'], m['mirror'])


def wheel_part(m, name, z, pinion_z, arms, turn):
    _, teeth, mod, leaves, pmod = ARBORS[name]
    mod_u = mod / 100
    rp = teeth * mod_u / 2
    rim = rp - 4.6 * mod_u
    hub = rp * 0.20
    slab('wheel', [wheel_outline(teeth, mod_u)] + crossings(rim, hub + 0.06, arms, rp * 0.085, turn), z, 0.085, 0.012,
         m['brass'], m['gold'])
    pinion_part(m, leaves, pmod, pinion_z)
    lathe('collet', [(hub * 0.92, z), (hub * 0.88, z + 0.05), (hub * 0.55, z + 0.07), (hub * 0.50, z + 0.05)], (0, 0),
          m['gold'])
    lathe('arbor', [(0.15, z), (0.14, z + 0.10), (0.11, z + 0.13), (0.05, z + 0.14), (0.04, z + 0.19), (0, z + 0.20)],
          (0, 0), m['mirror'])


def part_barrel(m):
    """The barrel without its lid: toothed drum, its wall, and the arbor. The mainspring is drawn live."""
    _, teeth, mod, _, _ = ARBORS['barrel']
    mod_u = mod / 100
    rp = teeth * mod_u / 2
    slab('teeth', [wheel_outline(teeth, mod_u), circle(0, 0, rp - 0.30, 160, True)], -0.60, 0.16, 0.016, m['brass'], m['gold'])
    lathe('wall', [(rp - 0.29, -0.60), (rp - 0.31, -0.50), (rp - 0.40, -0.49), (rp - 0.43, -0.56), (rp - 0.46, -0.90)],
          (0, 0), m['gold'])
    lathe('hub', [(0.40, -0.85), (0.38, -0.55), (0.30, -0.52), (0, -0.52)], (0, 0), m['steel'])
    for k in range(4):  # what holds the lid
        a = k * math.pi / 2 + 0.5
        screw(((rp - 0.19) * math.cos(a), (rp - 0.19) * math.sin(a)), 0.085, -0.60, a * 1.7, m, 'steel')


def part_centre(m):
    wheel_part(m, 'centre', -0.42, -0.55, 4, 0.35)


def part_third(m):
    wheel_part(m, 'third', -0.24, -0.38, 5, 0.1)


def part_fourth(m):
    wheel_part(m, 'fourth', -0.12, -0.20, 4, 0.9)


def winding(m, teeth):
    """A wheel of the winding work: solid, with a sunk face and its screw. It turns while the watch is being wound."""
    rp = teeth * 0.075 / 2
    slab('wind', [wheel_outline(teeth, 0.075)], -0.55, 0.10, 0.014, m['brass'], m['gold'])
    for k, (r, mat) in enumerate(((0.74, 'edge'), (0.68, 'brass'), (0.34, 'gold'))):
        slab('face', [circle(0, 0, rp * r, 96)], -0.55 + 0.015 * (k + 1), 0.04, 0.008, m[mat])
    screw((0, 0), rp * 0.2, -0.49, 0.6, m, 'steel')


def part_wind36(m):
    winding(m, 24)


def part_wind24(m):
    winding(m, 16)


def part_big(m):
    """The great wheel over the mainspring: a crossed-out gold wheel, jewelled at its middle."""
    teeth, mod = 46, 0.068
    rp = teeth * mod / 2
    slab('wheel', [wheel_outline(teeth, mod)] + crossings(rp - 5.0 * mod, 0.36, 5, 0.15, 0.55), -0.30, 0.09, 0.016,
         m['gold'], m['gold'])
    lathe('collet', [(0.46, -0.30), (0.44, -0.24), (0.30, -0.22), (0.26, -0.25)], (0, 0), m['gold'])
    jewel((0, 0), 0.14, -0.22, m)


def part_escape(m):
    """Fifteen club teeth on a light, crossed-out steel wheel, turning clockwise from here."""
    r = ESCAPE_R / 100
    outline = []
    n = ESCAPE_TEETH
    for k in range(n - 1, -1, -1):
        a = 2 * math.pi * k / n
        for da, rr in ((0.30, 0.70), (0.12, 0.74), (0.02, 0.98), (-0.02, 1.02), (-0.10, 0.99), (-0.07, 0.93), (-0.04, 0.72)):
            outline.append((r * rr * math.cos(a + da), r * rr * math.sin(a + da)))
    slab('escape', [outline[::-1]] + crossings(r * 0.56, r * 0.2, 4, r * 0.11, 0.4), -0.05, 0.055, 0.008, m['steel'],
         m['steel'])
    pinion_part(m, ESCAPE_PINION[0], ESCAPE_PINION[1], -0.13)
    lathe('arbor', [(0.12, -0.05), (0.11, 0.03), (0.04, 0.05), (0, 0.10)], (0, 0), m['mirror'])


def part_pallet(m):
    """The pallet fork as it lies: two arms with ruby pallets to the escape wheel, a lever with horns to the balance."""
    to_bal = toward(PALLET, BALANCE)
    to_esc = toward(PALLET, ESCAPE)

    def turn(pts, a):
        c, s = math.cos(a), math.sin(a)
        return [(x * c - y * s, x * s + y * c) for x, y in pts]
    lever = [(0.0, -0.07), (0.62, -0.035), (0.70, -0.10), (0.90, -0.13), (0.88, -0.07), (0.76, -0.045), (0.76, 0.045),
             (0.88, 0.07), (0.90, 0.13), (0.70, 0.10), (0.62, 0.035), (0.0, 0.07)]
    slab('lever', [turn(lever, to_bal)], 0.02, 0.06, 0.008, m['steel'], m['mirror'])
    for side in (-1, 1):
        a = to_esc + side * 0.55
        arm = [(0.0, -0.08), (0.45, -0.075), (0.62, -0.05), (0.60, 0.07), (0.0, 0.08)]
        slab('arm', [turn(arm, a)], 0.015, 0.06, 0.008, m['steel'], m['mirror'])
        stone = [(0.55, -0.035), (0.78, -0.028 + side * 0.03), (0.77, 0.04 + side * 0.03), (0.55, 0.05)]
        slab('stone', [turn(stone, a)], 0.03, 0.07, 0.008, m['ruby'])
    lathe('boss', [(0.14, 0.02), (0.13, 0.08), (0.05, 0.09), (0.04, 0.13), (0, 0.13)], (0, 0), m['mirror'])


# ---- still layers

def build_back(m, rng):
    """The main plate under the train."""
    slab('main', [circle(*at(590, 830), 7.9, 200)], -1.0, 0.4, 0.05, m['main'], m['edge'])
    # sinks turned for each wheel, with a polished lip
    for name, (centre, teeth, mod, _, _) in ARBORS.items():
        r = teeth * mod / 200 + 0.24
        lathe('lip', [(r + 0.07, -0.995), (r + 0.02, -0.965), (r - 0.04, -0.995)], at(*centre), m['edge'], 160)
        jewel(at(*centre), 0.13, -0.99, m)
    lathe('bal_lip', [(2.14, -0.995), (2.07, -0.93), (1.98, -0.995)], at(*BALANCE), m['edge'], 160)
    jewel(at(*BALANCE), 0.20, -0.99, m)
    for (px, py), r in (((900, 640), 0.33), ((330, 940), 0.34), ((460, 300), 0.27)):
        screw(at(px, py), r, -0.99, px * 0.13, m, 'steel')
    # what the figures at the edges look in on
    bridge(m, 'side', [(1130, 560), (960, 650), (930, 790)], [70, 55, 44], -0.70, 0.3)
    screw(at(1005, 930), 0.20, -0.70, -0.5, m, 'steel')
    jewel(at(985, 640), 0.14, -0.68, m)
    # the winding wheels: a pair under the first figure, a pair under the last
    for (a, b) in (((96, 700), (146, 841)), ((968, 692), (928, 837))):
        way = toward(a, b)
        for (px, py), r in ((a, 0.45), (b, 0.30)):  # their sinks; the wheels themselves are movers
            lathe('lip', [(r + 0.07, -0.995), (r + 0.02, -0.965), (r - 0.04, -0.995)], at(px, py), m['edge'], 96)


def build_front(m, rng):
    """The bridges and cocks that hold the arbors, over the moving parts."""
    barrel, centre, third, fourth = (ARBORS[n][0] for n in ('barrel', 'centre', 'third', 'fourth'))
    # barrel bridge: a finger from the right edge to the arbor
    bridge(m, 'barrel_bridge', [(1150, 870), (930, 850), (800, 885), barrel], [80, 46, 36, 56], 0.06)
    jewel(at(*barrel), 0.22, 0.07, m)
    screw(at(985, 862), 0.30, 0.06, 0.4, m)
    screw(at(800, 885), 0.16, 0.06, 1.9, m, 'blued')
    # one bridge for centre and third, from the lower left
    bridge(m, 'train_bridge', [(-60, 700), (140, 640), third, (360, 690), centre], [60, 38, 40, 30, 42], 0.02)
    jewel(at(*third), 0.19, 0.03, m)
    jewel(at(*centre), 0.21, 0.03, m)
    screw(at(62, 668), 0.16, 0.02, -0.6, m, 'blued')
    screw(at(365, 700), 0.13, 0.02, 0.9, m, 'blued')
    # fourth and escape wheel
    bridge(m, 'escape_bridge', [(250, 270), (400, 420), fourth, (568, 470), ESCAPE], [44, 30, 24, 17, 20], 0.04, 0.18)
    jewel(at(*fourth), 0.17, 0.05, m)
    jewel(at(*ESCAPE), 0.10, 0.06, m)
    screw(at(352, 374), 0.22, 0.04, 2.3, m)
    # pallet cock
    bridge(m, 'pallet_cock', [(880, 470), (760, 440), PALLET], [22, 14, 13], 0.20, 0.14)
    jewel(at(*PALLET), 0.085, 0.21, m)
    screw(at(848, 462), 0.12, 0.20, 0.2, m, 'blued')
    # short bridges with their jewels, where the figures look in; under the 1 a jewel in its gold setting and a screw
    bridge(m, 'first', [(30, 1030), (105, 950), (150, 845)], [40, 40, 38], 0.10, 0.18)
    jewel(at(142, 868), 0.25, 0.11, m)
    screw(at(112, 955), 0.27, 0.10, 0.75, m, 'blued')
    bridge(m, 'second', [(235, 800), (340, 790), (430, 915)], [44, 46, 40], 0.12, 0.18)
    jewel(at(318, 790), 0.21, 0.13, m)
    jewel(at(420, 900), 0.19, 0.13, m)
    bridge(m, 'last', [(1100, 700), (985, 775), (890, 850)], [34, 28, 30], 0.10, 0.18)
    jewel(at(955, 795), 0.17, 0.11, m)
    # balance cock, with the regulator, its two pins and the hairspring's stud
    bx, by = BALANCE
    bridge(m, 'cock', [(1140, 150), (980, 186), (884, 236), BALANCE], [64, 44, 33, 40], 0.66, 0.24)
    lathe('plate', [(0.36, 0.60), (0.35, 0.68), (0.32, 0.70), (0, 0.70)], at(bx, by), m['mirror'])
    bridge(m, 'regulator', [(bx - 6, by - 2), (bx + 40, by - 62), (bx + 96, by - 104)], [13, 8, 6], 0.82, 0.07)
    jewel(at(bx, by), 0.17, 0.80, m)
    for dx, dy in ((-24, 22), (22, -26)):
        screw((at(bx, by)[0] + dx / 100, at(bx, by)[1] - dy / 100), 0.055, 0.77, dx * 0.2, m, 'mirror')
    screw(at(1000, 184), 0.36, 0.67, -0.8, m, 'steel')
    screw(at(897, 230), 0.19, 0.67, 1.1, m, 'blued')


def build_plate(m, rng):
    """The black plate over everything, with the balance's window; the time is cut out of it live."""
    cx, cy, r = PLATE
    window = circle(*at(*BALANCE), WINDOW_R / 100, 200, True)
    disc = circle(*at(cx, cy), r / 100, 360)
    slab('plate', [disc, window], 1.55, 0.30, 0.06, m['black'], m['rim'], 3)
    # the movement's rim beyond the plate, and its winding side
    slab('ring', [circle(*at(cx, cy), r / 100 + 0.34, 360), circle(*at(cx, cy), r / 100 + 0.05, 360, True)], 1.25, 0.5,
         0.14, m['brass'], m['edge'], 3)
    slab('ring2', [circle(*at(cx, cy), r / 100 + 0.56, 360), circle(*at(cx, cy), r / 100 + 0.36, 360, True)], 0.9, 0.4,
         0.08, m['steel'], m['mirror'], 3)
    lathe('lug', [(0.0, 0.9), (0.30, 0.9), (0.34, 1.2), (0.26, 1.45), (0, 1.46)], at(70, 345), m['edge'])
    for (px, py), sr, slot in PLATE_SCREWS:
        screw(at(px, py), sr / 100, 1.55, slot, m)


STILL = {'back': (build_back, 0.35), 'front': (build_front, 0.0), 'plate': (build_plate, 0.0)}
PARTS = {'barrel': part_barrel, 'centre': part_centre, 'third': part_third, 'fourth': part_fourth, 'escape': part_escape,
         'pallet': part_pallet, 'wind36': part_wind36, 'wind24': part_wind24, 'big': part_big}


# ---- rendering

def render(path, samples):
    s = bpy.context.scene
    s.cycles.samples = samples
    s.render.image_settings.file_format = 'OPEN_EXR'
    s.render.image_settings.color_mode = 'RGBA'
    s.render.image_settings.color_depth = '32'
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    os.remove(path)
    return px.reshape(h, w, 4)[::-1].copy()


def tone(c):
    """The same curve as `tone` in clockwork_0.frag: filmic, but leaning on the brightest channel, so that gold and
    brass stay red-gold and don't turn olive."""
    c = np.maximum(c, 0)
    curve = lambda v: np.clip((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0, 1)
    top = np.maximum(c.max(axis=-1, keepdims=True), 1e-6)
    return (0.3 * curve(c) + 0.7 * c * curve(top) / top) ** (1 / 2.2)


def byte(a):
    return np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)


def blur(img, sigma):
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        img = sum(w * np.roll(img, i - r, axis) for i, w in enumerate(k))
    return img


def noise_field(rng, scale):
    """Soft blobs, 0..1, about `scale` pixels across."""
    w, h = ART_W // scale + 3, ART_H // scale + 3
    grid = rng.random((h, w)).astype(np.float32)
    y, x = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32) / scale
    xi, yi = x.astype(int), y.astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = grid[yi, xi] * (1 - fx) + grid[yi, xi + 1] * fx
    b = grid[yi + 1, xi] * (1 - fx) + grid[yi + 1, xi + 1] * fx
    return a * (1 - fy) + b * fy


def dust(rng, rgb, alpha, mode, count):
    """Specks and a few fibres that the lamp catches, and dull film in patches."""
    film = noise_field(rng, 90) * noise_field(rng, 23)
    rgb *= (1.0 - 0.22 * film)[..., None]
    warm = np.array([1.0, 0.86, 0.66], np.float32)
    for k in range(count):
        x, y = rng.uniform(2, ART_W - 8), rng.uniform(2, ART_H - 8)
        level = rng.uniform(0.05, 0.45) ** 1.0 * (1.0 if mode == 'dark' else 0.8)
        if k % 17 == 0:  # a fibre
            a, bend = rng.uniform(0, 6.3), rng.uniform(-0.12, 0.12)
            for t in range(int(rng.uniform(6, 26))):
                xi, yi = int(x), int(y)
                if 0 <= xi < ART_W and 0 <= yi < ART_H:
                    rgb[yi, xi] += warm * level * 0.6 * alpha[yi, xi]
                x += math.cos(a + bend * t)
                y += math.sin(a + bend * t)
        else:
            xi, yi = int(x), int(y)
            size = 1 if rng.random() < 0.85 else 2
            rgb[yi:yi + size, xi:xi + size] += (warm * level * alpha[yi:yi + size, xi:xi + size, None])
    return rgb


def strokes(rng, count, length, width, level, lamp=None, place=None):
    """Fine lines drawn smooth (at twice the size). With `lamp` (an angle, y down) a line shines by how squarely it lies
    across the light, as a scratch does."""
    im = np.zeros((ART_H * 2, ART_W * 2), np.float32)
    for _ in range(count):
        x, y = (rng.uniform(0, ART_W), rng.uniform(0, ART_H)) if place is None else place(rng)
        a = rng.uniform(0, math.pi)
        n = rng.uniform(0.15, 1.0) ** 2 * length
        v = rng.uniform(*level)
        if lamp is not None:
            v *= 0.12 + abs(math.sin(a - lamp)) ** 5
        t = np.linspace(0, 1, int(n * 2.5) + 2)
        turn = a + rng.uniform(-0.25, 0.25) * t
        px, py = 2 * (x + np.cos(turn) * n * t), 2 * (y + np.sin(turn) * n * t)
        ink = (v * np.clip(np.minimum(t, 1 - t) * 5 + 0.25, 0, 1)).astype(np.float32)  # thin at both ends
        for k in range(width):
            xi = np.round(px - math.sin(a) * (k - (width - 1) / 2)).astype(int)
            yi = np.round(py + math.cos(a) * (k - (width - 1) / 2)).astype(int)
            keep = (xi >= 0) & (xi < ART_W * 2) & (yi >= 0) & (yi < ART_H * 2)
            np.maximum.at(im, (yi[keep], xi[keep]), ink[keep])
    return im.reshape(ART_H, 2, ART_W, 2).mean(axis=(1, 3))


def bare_of(rgb, xx, yy, level):
    """Where the plate is its own flat face: not a chamfer, a ring or a screw."""
    bare = np.clip(1 - np.abs(rgb).max(axis=-1) * level, 0, 1)
    for (px, py), sr, _ in PLATE_SCREWS:
        bare *= np.clip((np.hypot(xx - px, yy - py) - sr * 1.3) / 2.0, 0, 1)
    bare *= np.clip((np.hypot(xx - BALANCE[0], yy - BALANCE[1]) - WINDOW_R - 4) / 2.0, 0, 1)
    cx, cy, r = PLATE
    return bare * np.clip((r - 10 - np.hypot(xx - cx, yy - cy)) / 2.0, 0, 1)


def black_plate(rgb, xx, yy):
    """The dark plate under one hard low lamp from the upper left: its grain, the hairs that catch the light, specks,
    and the fall to black on the right and below."""
    rng = np.random.default_rng(5)
    bare = bare_of(rgb, xx, yy, 5)
    near = np.hypot(xx - 30, (yy - 370) * 0.9)
    lit = np.exp(-(near / 500.0) ** 2)
    # neutral: the coating is black, not brown; only the bloom is warm
    grey = rgb @ np.array([0.3, 0.55, 0.15], np.float32)
    rgb = rgb * (1 - 0.8 * bare[..., None]) + (0.8 * bare * grey)[..., None] * np.array([0.98, 0.99, 1.02], np.float32)
    # the case rim where the lamp strikes it
    hot = np.exp(-((xx - 40) ** 2 + (yy - 270) ** 2) / 300.0 ** 2)
    rgb = rgb * (1 + 2.6 * hot * np.clip(1 - bare, 0, 1))[..., None]
    fall = np.clip(1.25 - ((xx - 60) * 0.72 + (yy - 330) * 0.55) / 1000.0, 0.06, 1.25)
    rgb = rgb * (0.35 + 0.65 * fall)[..., None]
    # bead grain lit from the side: each grain has a bright and a dark flank
    grain = noise_field(np.random.default_rng(3), 2) * 0.65 + noise_field(np.random.default_rng(4), 5) * 0.35
    flank = grain - np.roll(np.roll(grain, 2, 0), 2, 1)
    face = bare * (lit ** 2.0 * 0.085 + 0.0005) * fall
    face *= np.clip(1.0 + 0.6 * flank, 0.6, 1.5) * (0.7 + 0.6 * noise_field(np.random.default_rng(6), 60))
    face += bare * np.clip(noise_field(np.random.default_rng(7), 2) - 0.80, 0, 1) * (lit ** 1.5 * 0.55 + 0.003) * fall
    glint = strokes(np.random.default_rng(14), 2600, 5, 2, (0.2, 1.0)) ** 2  # specks and pits that flash under the lamp
    face += glint * bare * lit ** 1.5 * 1.3 * fall
    lamp = math.atan2(0.66, 0.75)
    hairs = (strokes(rng, 1500, 70, 1, (0.2, 1.0), lamp) * 0.9 + strokes(rng, 110, 330, 2, (0.3, 1.0), lamp) * 0.8
             + strokes(rng, 14, 420, 3, (0.7, 1.2), lamp))
    grooves = strokes(rng, 40, 260, 3, (0.3, 0.8))
    face *= 1.0 - 0.6 * grooves
    face += hairs * bare * (lit ** 1.8 * 0.75 + 0.0022) * fall
    warm = np.clip(lit ** 1.5, 0, 1)[..., None]
    tint = np.array([0.94, 0.95, 0.98], np.float32) * (1 - warm) + np.array([1.0, 0.74, 0.47], np.float32) * warm
    return rgb + face[..., None] * tint


def steel_plate(rgb, xx, yy):
    """By day: brushed steel by a window. Very fine straight brushing, the window lying soft in it, still deep."""
    bare = bare_of(rgb, xx, yy, 3)
    a = 0.07
    along = xx * math.cos(a) + yy * math.sin(a)
    across = -xx * math.sin(a) + yy * math.cos(a)
    rng = np.random.default_rng(9)

    def lines(pitch, run):
        rows = rng.random((int(1800 / pitch), int(1800 / run))).astype(np.float32)
        r, c = (across + 300) / pitch, (along + 300) / run
        ri, ci = r.astype(int) % (rows.shape[0] - 1), c.astype(int) % (rows.shape[1] - 1)
        fr, fc = (r - np.floor(r)).astype(np.float32), (c - np.floor(c)).astype(np.float32)
        top = rows[ri, ci] * (1 - fc) + rows[ri, ci + 1] * fc
        low = rows[ri + 1, ci] * (1 - fc) + rows[ri + 1, ci + 1] * fc
        return top * (1 - fr) + low * fr
    brush = (lines(1.2, 11) - 0.5) * 0.55 + (lines(2.2, 27) - 0.5) * 0.30 + (noise_field(np.random.default_rng(10), 2) - 0.5) * 0.22
    soft = lambda d: np.clip(0.5 - d / 130.0, 0, 1)
    # the window, mirrored: two panes, a glazing bar between them, leaning with the sun
    u = (xx - 330) * 0.93 + (yy - 420) * 0.36
    v = -(xx - 330) * 0.36 + (yy - 420) * 0.93
    pane = lambda c: soft(np.abs(u - c) - 105) * soft(np.abs(v) - 330)
    window = pane(-150) + pane(130) * 0.75
    streak = np.exp(-((across - 560) / 150.0) ** 2) * np.exp(-((along - 300) / 520.0) ** 2)
    level = 0.016 + 0.070 * window + 0.022 * streak
    level *= np.clip(1.0 + 1.25 * brush, 0.25, 2.0)
    level += strokes(np.random.default_rng(12), 500, 60, 1, (0.2, 1.0), math.atan2(0.3, 0.9)) * (0.004 + 0.07 * window)
    tint = np.array([0.99, 0.95, 0.90], np.float32) * (1 - window[..., None]) + np.array([1.0, 0.82, 0.58], np.float32) * window[..., None]
    plate = level[..., None] * tint
    return rgb * (1.0 + 0.8 * window[..., None]) * (1 - bare[..., None]) + plate * bare[..., None]


def layer(name, mode):
    build, soft = STILL[name]
    reset()
    rng = np.random.default_rng({'back': 11, 'front': 23, 'plate': 31}[name])
    build(materials(rng), rng)
    lights(mode)
    camera(ART_W, ART_H)
    img = render(os.path.join(OUT, f'{name}_{mode}.exr'), SAMPLES)
    if soft:
        img = blur(img, soft)  # what lies deeper than the lens holds sharp
    a = img[..., 3].copy()
    rgb = img[..., :3] / np.maximum(a, 1e-4)[..., None]
    yy, xx = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32)
    if mode == 'dark' and name != 'plate':  # inside the case: brightest under the lamp's side, black in its corners
        d = np.hypot(xx - 150, (yy - 480) * 0.85) / 1000
        rgb *= np.clip(1.30 - d * d * 0.6, 0.55, 1.25)[..., None] * (0.7 if name == 'back' else 0.85)
    if name == 'back':  # the balance swings over the dark
        r = np.hypot(xx - BALANCE[0], yy - BALANCE[1])
        rgb *= (0.16 + 0.84 * np.clip((r - 200) / 70.0, 0, 1))[..., None]
    if name == 'plate':
        rgb = black_plate(rgb, xx, yy) if mode == 'dark' else steel_plate(rgb, xx, yy)
    elif mode == 'day':
        d = np.hypot(xx - 150, (yy - 480) * 0.85) / 1000
        rgb = (rgb * 0.72 + 0.003) * np.clip(1.15 - d * d * 0.4, 0.6, 1.1)[..., None]
    out = tone(rgb * {'back': 2.0, 'front': 2.2, 'plate': 1.35}[name])
    if name == 'plate':  # the lamp's image in each screw's domed head, broken by its slot
        for (px, py), sr, slot in PLATE_SCREWS:
            u, v = (xx - px) / sr, (yy - py) / sr
            across = np.abs(u * math.sin(slot) + v * math.cos(slot))  # off the slot's middle, in radii
            solid = np.clip((across - 0.15) * sr / 1.5, 0, 1) * np.clip((0.93 - np.hypot(u, v)) * sr / 1.5, 0, 1)
            rr = np.hypot(u, v)
            toward_lamp = np.clip(-(u * 0.66 + v * 0.75), 0, 1)
            rim = np.exp(-((rr - 0.86) / 0.06) ** 2) * (toward_lamp * 2.0 + 0.22)  # one bright run on the chamfer
            sheen = np.exp(-((u * 0.66 + v * 0.75 + 0.38) / 0.16) ** 2) * (rr < 0.8) + 0.35 * np.exp(-((u * 0.66 + v * 0.75 - 0.45) / 0.22) ** 2) * (rr < 0.8)  # the lamp's blue across the face
            light = (rim[..., None] * np.array([0.80, 0.78, 0.76]) + sheen[..., None] * np.array([0.09, 0.15, 0.34]))
            spot = np.exp(-((u + 0.34) ** 2 + (v + 0.40) ** 2) / 0.012)
            light = light + spot[..., None] * np.array([1.1, 1.0, 0.9])
            sink = np.exp(-((rr - 1.17) / 0.06) ** 2) * (0.12 + 0.75 * np.clip(u * 0.66 + v * 0.75, 0, 1) + 0.4 * toward_lamp)
            out += sink[..., None] * np.array([0.62, 0.52, 0.40])
            if (px, py) == SEAT_SCREW:  # the screw Bloody stands on is painted whole, below
                out = blued(out, u, v, rr, sr)
            else:
                out += light * solid[..., None] * float(np.clip(1.55 - math.hypot(px - 40, py - 420) / 1500, 0.8, 1.3))
            out *= (1.0 - 0.75 * np.clip((0.15 - across) * sr / 1.5, 0, 1) * (np.hypot(u, v) < 0.93))[..., None]
    out = dust(np.random.default_rng(41 + len(name)), out, a, mode, {'back': 250, 'front': 200, 'plate': 700}[name])
    fade = 1 - np.clip((yy - (1105 if name == 'plate' else 1050)) / 170, 0, 1) ** 1.3  # into true black above the words
    fade *= np.clip((yy - 20) / 130, 0, 1)
    if name == 'plate':
        fade = np.maximum(fade, np.clip((SEAT_R * 1.35 - np.hypot(xx - SEAT_SCREW[0], yy - SEAT_SCREW[1])) / 10, 0, 1))
    out = np.clip(out, 0, 1) * fade[..., None]
    out[a < 0.004] = 0
    if name == 'back':
        out *= a[..., None]
        a = np.ones_like(a)
    byte(np.dstack([out, a])).tofile(os.path.join(OUT, f'{name}_{mode}.rgba'))


def blued(out, u, v, rr, sr):
    """Heat-blued steel: dark blue, running to violet and brown at the edge where the heat stayed longer, a slow fall
    of light across the dome and one sharp highlight."""
    def ramp(a, b, x):
        t = np.clip((x - a) / (b - a), 0, 1)
        return t * t * (3 - 2 * t)

    violet, brown = ramp(0.50, 0.80, rr)[..., None], ramp(0.76, 0.96, rr)[..., None]
    face = np.array([0.035, 0.085, 0.270]) * (1 - violet) + np.array([0.175, 0.090, 0.225]) * violet
    face = face * (1 - brown) + np.array([0.260, 0.140, 0.090]) * brown
    lean = u * 0.66 + v * 0.75  # towards the lamp is negative
    face = face * np.clip(1.05 - 0.75 * lean, 0.35, 1.8)[..., None]
    face += (np.exp(-((lean + 0.42) / 0.30) ** 2) * (1 - rr * rr).clip(0))[..., None] * np.array([0.05, 0.13, 0.36])
    face += np.exp(-((u + 0.62) ** 2 + (v - 0.06) ** 2) / 0.006)[..., None] * np.array([0.95, 0.93, 0.90])
    on = np.clip((0.97 - rr) * sr / 1.5, 0, 1)[..., None]
    return out * (1 - on) + face * on


def emit_override(kind):
    for mat in bpy.data.materials:
        nt = mat.node_tree
        p = nt.nodes.get('Principled BSDF')
        if p is None:
            continue
        out = nt.nodes['Material Output']
        e = nt.nodes.new('ShaderNodeEmission')
        if kind == 'normal':
            src = p.inputs['Normal'].links[0].from_socket if p.inputs['Normal'].links \
                else nt.nodes.new('ShaderNodeNewGeometry').outputs['Normal']
            half = nt.nodes.new('ShaderNodeVectorMath')
            half.operation = 'MULTIPLY_ADD'
            nt.links.new(src, half.inputs[0])
            half.inputs[1].default_value = (0.5, 0.5, 0.5)
            half.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(half.outputs[0], e.inputs['Color'])
        else:
            key = 'Base Color' if kind == 'albedo' else 'Roughness'
            sock = p.inputs[key]
            if sock.links:
                nt.links.new(sock.links[0].from_socket, e.inputs['Color'])
            else:
                v = sock.default_value
                e.inputs['Color'].default_value = tuple(v) if kind == 'albedo' else (v, v, v, 1)
        nt.links.new(e.outputs[0], out.inputs['Surface'])


def mover(name):
    size = SPRITE[name]
    maps = {}
    for kind, samples in (('albedo', 16), ('normal', 16), ('rough', 8), ('occlusion', SAMPLES)):
        s = reset()
        PARTS[name](materials(np.random.default_rng(37)))
        camera(size, size)
        if kind == 'occlusion':
            white = bpy.data.materials.new('white')
            white.use_nodes = True
            p = white.node_tree.nodes['Principled BSDF']
            p.inputs['Base Color'].default_value = (0.7, 0.7, 0.7, 1)
            p.inputs['Roughness'].default_value = 1.0
            p.inputs['Specular IOR Level'].default_value = 0.0
            for ob in s.collection.all_objects:
                if ob.type == 'MESH' and ob.data.materials:
                    for i in range(len(ob.data.materials)):
                        ob.data.materials[i] = white
            s.world.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1)
        else:
            s.cycles.use_denoising = False
            emit_override(kind)
        maps[kind] = render(os.path.join(OUT, f'{name}_{kind}.exr'), samples)
    a = maps['albedo'][..., 3]
    cover = np.maximum(a, 1e-4)[..., None]
    albedo = maps['albedo'][..., :3] / cover
    n = maps['normal'][..., :3] / cover * 2 - 1
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-4)
    occ = np.clip(maps['occlusion'][..., 0] / cover[..., 0] / 0.7, 0, 1)
    rough = maps['rough'][..., 0] / cover[..., 0]
    empty = a < 0.004
    albedo[empty] = 0
    n[empty] = (0, 0, 1)
    occ[empty] = 0
    rough[empty] = 0
    first = np.dstack([byte(np.sqrt(np.clip(albedo, 0, 1))), byte(a)])
    second = byte(np.dstack([n[..., 0] * 0.5 + 0.5, n[..., 1] * 0.5 + 0.5, occ, rough]))
    np.concatenate([first, second], axis=1).tofile(os.path.join(OUT, f'{name}.rgba'))


def main():
    begun = time.time()
    for name in STILL:
        if ONLY and name not in ONLY:
            continue
        for mode in MODES:
            layer(name, mode)
            print('BAKED', name, mode, round(time.time() - begun), flush=True)
    for name in PARTS:
        if ONLY and name not in ONLY and 'movers' not in ONLY:
            continue
        mover(name)
        print('BAKED', name, round(time.time() - begun), flush=True)


main()
