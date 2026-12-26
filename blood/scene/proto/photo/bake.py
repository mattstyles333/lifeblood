"""Models the proof's watch parts and bakes them with Cycles into one raw RGBA8 atlas.

    nice blender -b --factory-startup -P bake.py -- OUT_DIR [--samples 96] [--only NAME]

Everything is modelled here (profiles, spiral, textures): no scan, photograph or picture goes in.
The frame is ART_W x ART_H pixels, seen straight down; 1 Blender unit is 100 of its pixels.

Static layers are rendered whole, one for each mode (dark, day). Moving parts keep maps instead (colour, coverage,
normal, path-traced occlusion); photo.frag lights them live with the same lamps, listed in LAMPS here and there.
"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 48
ONLY = args[args.index('--only') + 1] if '--only' in args else None
os.makedirs(OUT, exist_ok=True)

ART_W, ART_H = 1080, 1320
ATLAS_W, ATLAS_H = 2160, 2 * ART_H + 540 + 590
BAL = (690, 370)  # centres in art pixels, y down; photo.frag and proof.py say the same
GEAR_A = (310, 830)
GEAR_B = (596, 790)
SPRITE_A, SPRITE_BW, SPRITE_BP, SPRITE_BAL = 540, 376, 128, 590

# Lamps: direction toward the light (x right, y up, z to the eye), angular size, colour, strength (sun units).
LAMPS = {
    'dark': [((-0.55, 0.62, 0.56), 10, (1.0, 0.78, 0.55), 3.2),
             ((0.86, -0.12, 0.50), 5, (0.85, 0.90, 1.0), 1.5),
             ((0.10, 0.20, 0.97), 60, (1.0, 0.86, 0.70), 0.10)],
    'day': [((-0.50, 0.58, 0.64), 26, (0.93, 0.96, 1.0), 3.4),
            ((0.80, -0.20, 0.56), 16, (1.0, 0.94, 0.85), 1.2),
            ((0.10, 0.20, 0.97), 90, (0.80, 0.87, 1.0), 0.45)],
}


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


def camera(centre, w, h):
    s = bpy.context.scene
    cam = bpy.data.cameras.new('c')
    cam.type = 'ORTHO'
    cam.ortho_scale = max(w, h) / 100
    ob = bpy.data.objects.new('c', cam)
    s.collection.objects.link(ob)
    x, y = at(*centre)
    ob.location = (x, y, 40)
    s.camera = ob
    s.render.resolution_x, s.render.resolution_y = w, h


def at(px, py):
    return ((px - ART_W / 2) / 100, (ART_H / 2 - py) / 100)


def lights(mode):
    """Suns for the lamps, and a dim room for metal to mirror: a black ground with two soft boards."""
    s = bpy.context.scene
    for toward, angle, colour, strength in LAMPS[mode]:
        sun = bpy.data.lights.new('s', 'SUN')
        sun.angle = math.radians(angle)
        sun.color = colour
        sun.energy = strength
        ob = bpy.data.objects.new('s', sun)
        ob.rotation_euler = Vector(toward).normalized().to_track_quat('Z', 'Y').to_euler()
        s.collection.objects.link(ob)
    nt = s.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    geo = nt.nodes.new('ShaderNodeTexCoord')
    total = None
    base = (0.012, 0.010, 0.009) if mode == 'dark' else (0.09, 0.10, 0.12)
    boards = [((-0.6, 0.55, 0.45), 0.90, (1.0, 0.80, 0.58), 1.6), ((0.9, -0.1, 0.35), 0.965, (0.8, 0.88, 1.0), 1.1),
              ((0.2, -0.75, 0.55), 0.86, (1.0, 0.72, 0.45), 0.22),
              ((-0.28, 0.30, 0.91), 0.955, (0.95, 0.95, 1.0), 0.55)]
    for toward, edge, colour, strength in boards:
        dot = nt.nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(geo.outputs['Generated'], dot.inputs[0])
        dot.inputs[1].default_value = Vector(toward).normalized()
        step = nt.nodes.new('ShaderNodeMapRange')
        step.interpolation_type = 'SMOOTHSTEP'
        step.inputs['From Min'].default_value = edge
        step.inputs['From Max'].default_value = min(edge + 0.07, 1.0)
        nt.links.new(dot.outputs['Value'], step.inputs['Value'])
        tint = nt.nodes.new('ShaderNodeVectorMath')
        tint.operation = 'SCALE'
        tint.inputs[0].default_value = [c * strength * (1.0 if mode == 'dark' else 1.4) for c in colour]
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


# ---- textures of our own (normal and roughness), in art space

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


def scratches(rng, count, length, w=ART_W, h=ART_H):
    """Hair lines as a height map: what handling leaves on a plate."""
    out = np.zeros((h, w), np.float32)
    for _ in range(count):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a = rng.uniform(0, math.pi)
        n = int(rng.uniform(0.2, 1.0) * length)
        t = np.arange(n)
        bend = rng.uniform(-0.002, 0.002)
        xs = (x + t * np.cos(a + bend * t)).astype(int)
        ys = (y + t * np.sin(a + bend * t)).astype(int)
        keep = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        out[ys[keep], xs[keep]] -= rng.uniform(0.15, 0.7)
    return out


def brushed(rng, angle, w=ART_W, h=ART_H):
    """Straight grain: noise drawn out along `angle`."""
    y, x = np.mgrid[0:h, 0:w]
    across = -x * math.sin(angle) + y * math.cos(angle)
    lines = rng.uniform(-1, 1, 4000).astype(np.float32)
    f = across * 0.9 + 2000
    i = f.astype(int) % 3999
    t = f - np.floor(f)
    return lines[i] * (1 - t) + lines[i + 1] * t


def perlage(rng, radius=46, step=56):
    """Overlapping spots of circular grain, laid in rows as a watchmaker's peg lays them."""
    height = np.zeros((ART_H, ART_W), np.float32)
    tilt = np.zeros((ART_H, ART_W), np.float32)
    row = 0
    for cy in range(-20, ART_H + radius, int(step * 0.87)):
        for cx in range(-20 + (row % 2) * step // 2, ART_W + radius, step):
            x0, x1 = max(cx - radius, 0), min(cx + radius, ART_W)
            y0, y1 = max(cy - radius, 0), min(cy + radius, ART_H)
            if x0 >= x1 or y0 >= y1:
                continue
            y, x = np.mgrid[y0:y1, x0:x1]
            r = np.hypot(x - cx, y - cy)
            rings = rng.uniform(-1, 1, 80).astype(np.float32)
            k = np.clip(r * 1.25, 0, 78)
            g = rings[k.astype(int)] * (1 - k % 1) + rings[k.astype(int) + 1] * (k % 1)
            inside = r < radius
            height[y0:y1, x0:x1][inside] = (g * 0.35)[inside]
            tilt[y0:y1, x0:x1][inside] = 1
        row += 1
    return height


def metal(name, colour, rough, aniso=0.0, grain=None, strength=1.0, tangent=None, vary=0.0):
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
    if vary:  # patches of duller and shinier metal: nothing handled is even
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 1.3
        noise.inputs['Detail'].default_value = 7
        coord = nt.nodes.new('ShaderNodeNewGeometry')
        nt.links.new(coord.outputs['Position'], noise.inputs['Vector'])
        span = nt.nodes.new('ShaderNodeMapRange')
        span.inputs['From Min'].default_value = 0.35
        span.inputs['From Max'].default_value = 0.68
        span.inputs['To Min'].default_value = rough
        span.inputs['To Max'].default_value = rough + vary
        nt.links.new(noise.outputs['Fac'], span.inputs['Value'])
        nt.links.new(span.outputs['Result'], p.inputs['Roughness'])
    if grain is not None:  # a normal map laid flat over the art frame, in world space
        coord = nt.nodes.new('ShaderNodeNewGeometry')
        place = nt.nodes.new('ShaderNodeMapping')
        place.inputs['Scale'].default_value = (100 / ART_W, 100 / ART_H, 1)
        place.inputs['Location'].default_value = (0.5, 0.5, 0)
        nt.links.new(coord.outputs['Position'], place.inputs['Vector'])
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
    p.inputs['Base Color'].default_value = (0.55, 0.008, 0.045, 1)
    p.inputs['Roughness'].default_value = 0.035
    p.inputs['IOR'].default_value = 1.77
    p.inputs['Transmission Weight'].default_value = 0.9
    p.inputs['Emission Color'].default_value = (0.35, 0.0, 0.025, 1)
    p.inputs['Emission Strength'].default_value = 0.06  # the light a stone gathers and gives back
    return m


def materials(rng):
    height = scratches(rng, 160, 130) * 0.45
    fine = image_of('plate', normals(brushed(rng, 0.35) * 0.09 + height + stripes(0.35) * 0.13, 1.0))
    pearl = image_of('perl', normals(perlage(rng) + scratches(rng, 200, 80) * 0.5, 0.55))
    marks = image_of('marks', normals(scratches(rng, 350, 50) * 0.4 + brushed(rng, 1.2) * 0.04, 0.6))
    return {
        'black': metal('black', (0.070, 0.062, 0.055), 0.34, grain=fine, vary=0.2),
        'bevel': metal('bevel', (0.80, 0.68, 0.50), 0.07),
        'gilt': metal('gilt', (0.52, 0.33, 0.13), 0.34, grain=pearl, vary=0.05),
        'brass': metal('brass', (0.80, 0.56, 0.24), 0.30, aniso=0.8, grain=marks, vary=0.1),
        'gold': metal('gold', (0.90, 0.62, 0.27), 0.10, vary=0.08),
        'steel': metal('steel', (0.55, 0.53, 0.50), 0.30, grain=marks, vary=0.12),
        'mirror': metal('mirror', (0.62, 0.60, 0.57), 0.06),
        'blued': metal('blued', (0.03, 0.10, 0.45), 0.16, grain=marks, strength=0.3),
        'bridge': metal('bridge', (0.33, 0.29, 0.23), 0.28, grain=fine, vary=0.08),
        'dark': metal('dark', (0.04, 0.03, 0.022), 0.5),
        'ruby': ruby(),
    }


def stripes(angle):
    """Cotes de Geneve: broad soft waves ground across a plate, as slopes."""
    y, x = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32)
    across = x * math.sin(angle * 2) + y * math.cos(angle * 2)
    part = (across % 120) / 120 - 0.5
    return (part * part * 60).astype(np.float32) * 0.9


# ---- shapes

def circle(cx, cy, r, n=96, reverse=False):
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
    if edge is not None:  # anglage: the chamfer is polished, the faces are not
        mesh.materials.append(edge)
        for p in mesh.polygons:
            if 0.05 < abs(p.normal.z) < 0.98:
                p.material_index = 1
    return out


def lathe(name, profile, centre, mat, n=96):
    """Turns a profile of (radius, height) round an upright axis."""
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


def engrave(text, centre, size, angle, z, mat):
    """Gilt lettering cut into a face, in Blender's own font."""
    cu = bpy.data.curves.new('text', 'FONT')
    cu.body, cu.size, cu.align_x, cu.align_y = text, size, 'CENTER', 'CENTER'
    cu.extrude, cu.space_character = 0.004, 1.15
    cu.materials.append(mat)
    ob = bpy.data.objects.new('text', cu)
    ob.location = (*centre, z + 0.003)
    ob.rotation_euler = (0, 0, angle)
    bpy.context.collection.objects.link(ob)


def screw(centre, r, z, slot_angle, mats, head='blued'):
    """A countersunk seat and a domed, chamfered head with a straight slot."""
    cx, cy = centre
    lathe('seat', [(r * 1.34, z + 0.002), (r * 1.22, z + 0.012), (r * 1.08, z - 0.05), (r * 1.02, z - 0.06), (0, z - 0.06)],
          centre, mats['mirror'])
    ob = lathe('head', [(r, z - 0.05), (r, z + r * 0.16), (r * 0.93, z + r * 0.27), (r * 0.8, z + r * 0.34),
                        (r * 0.45, z + r * 0.43), (0, z + r * 0.46)], centre, mats[head])
    c, s = math.cos(slot_angle), math.sin(slot_angle)
    half, long = r * 0.14, r * 1.3
    cut = [(cx + c * u - s * v, cy + s * u + c * v) for u, v in ((-long, -half), (long, -half), (long, half), (-long, half))]
    knife = slab('knife', [cut], z + r, r * 0.86, 0.006, mats['dark'])
    knife.hide_render = True
    mod = ob.modifiers.new('slot', 'BOOLEAN')
    mod.object, mod.operation, mod.solver = knife, 'DIFFERENCE', 'EXACT'


def jewel(centre, r, z, mats):
    """A ruby with its oil cup and hole, in a polished gold chaton."""
    lathe('chaton', [(r * 1.85, z - 0.03), (r * 1.82, z + 0.05), (r * 1.55, z + 0.075), (r * 1.22, z + 0.05),
                     (r * 1.08, z - 0.02), (r * 0.98, z - 0.06)], centre, mats['gold'])
    lathe('stone', [(r * 1.02, z - 0.07), (r, z + 0.02), (r * 0.86, z + r * 0.40), (r * 0.62, z + r * 0.52),
                    (r * 0.40, z + r * 0.42), (r * 0.22, z + r * 0.16), (r * 0.17, z - 0.07)], centre, mats['ruby'])
    lathe('well', [(r * 1.0, z - 0.075), (0, z - 0.08)], centre, mats['dark'])
    lathe('pivot', [(r * 0.15, z - 0.07), (r * 0.12, z + r * 0.10), (0, z + r * 0.14)], centre, mats['mirror'], 32)


def wheel_outline(teeth, module):
    """Cycloidal watch wheel (BS 978 shape): radial flanks under the pitch circle, ogive above it."""
    rp = teeth * module / 2
    thick = 1.41 * module  # at the pitch circle
    root, tip = rp - 1.55 * module, rp + 1.38 * module
    half = thick / 2 / rp
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        flank = [(root, -half * rp / root * 0.93), (root + 0.25 * module, -half), (rp, -half)]
        # the addendum: a pointed arch from the pitch circle to the tip
        add = []
        for i in range(1, 8):
            t = i / 7
            add.append((rp + (tip - rp) * math.sin(t * math.pi / 2), -half * math.cos(t * math.pi / 2) ** 0.9))
        side = flank + add
        profile = side + [(r, -d) for r, d in reversed(side[:-1])]
        pts += [(r * math.cos(a + d), r * math.sin(a + d)) for r, d in profile]
    return pts


def pinion_outline(leaves, module):
    """Pinion leaves: radial flanks, rounded ends."""
    rp = leaves * module / 2
    half = 1.05 * module / 2
    root = rp - 1.65 * module
    pts = []
    for k in range(leaves):
        a = 2 * math.pi * k / leaves
        side = [(root * math.cos(-math.pi / leaves * 0.9), root * math.sin(-math.pi / leaves * 0.9)),
                (root + 0.3 * module, -half), (rp, -half)]
        for i in range(1, 12):
            t = -math.pi / 2 + math.pi * i / 12
            side.append((rp + half * 1.05 * math.cos(t), half * math.sin(t)))
        side += [(rp, half), (root + 0.3 * module, half)]
        c, s = math.cos(a), math.sin(a)
        pts += [(x * c - y * s, x * s + y * c) for x, y in side]
    return pts


def crossings(inner, hub, arms, width, turn=0.0):
    """The openings of a crossed-out wheel: between curved-filleted spokes."""
    holes = []
    for k in range(arms):
        a0 = turn + 2 * math.pi * k / arms
        a1 = turn + 2 * math.pi * (k + 1) / arms
        pts = []
        n = 24
        o0, o1 = a0 + width / 2 / inner, a1 - width / 2 / inner
        i0, i1 = a0 + width / 2 / hub, a1 - width / 2 / hub
        for i in range(n + 1):
            a = o0 + (o1 - o0) * i / n
            pts.append((inner * math.cos(a), inner * math.sin(a)))
        for i in range(n + 1):
            a = i1 + (i0 - i1) * i / n
            pts.append((hub * math.cos(a), hub * math.sin(a)))
        holes.append(soften(pts, 3))
    return holes


def soften(pts, times):
    """Chaikin's corner cutting: fillets."""
    for _ in range(times):
        out = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def placed(pts, centre):
    return [(x + centre[0], y + centre[1]) for x, y in pts]


def spline(points, n=12):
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


# ---- the parts. Moving ones are built at the origin.

def part_gear_a(m, c=(0, 0)):
    mod = 500 / 64 / 100
    rim = 250 / 100 - 4.2 * mod
    slab('wheel', [placed(wheel_outline(64, mod), c)] + [placed(h, c) for h in crossings(rim, 0.62, 5, 0.21)],
         0.10, 0.10, 0.014, m['brass'], m['gold'])
    slab('rim', [circle(*c, rim + 0.02), circle(*c, rim - 0.05)], 0.106, 0.012, 0.005, m['gold'])
    lathe('collet', [(0.50, 0.10), (0.49, 0.15), (0.44, 0.17), (0.30, 0.17), (0.29, 0.14)], c, m['gold'])
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.4
        screw((c[0] + 0.39 * math.cos(a), c[1] + 0.39 * math.sin(a)), 0.072, 0.17, a * 2.3, m)
    lathe('cap', [(0.24, 0.12), (0.23, 0.20), (0.17, 0.235), (0.08, 0.26), (0, 0.265)], c, m['mirror'])


def part_wheel_b(m, c=(0, 0)):
    mod = 340 / 48 / 100
    rim = 170 / 100 - 4.0 * mod
    slab('wheel', [placed(wheel_outline(48, mod), c)] + [placed(h, c) for h in crossings(rim, 0.44, 4, 0.17, 0.5)],
         0.08, 0.08, 0.012, m['brass'], m['gold'])
    lathe('hub', [(0.33, 0.08), (0.31, 0.12), (0.18, 0.13)], c, m['gold'])


def part_pinion(m, c=(0, 0)):
    mod = 500 / 64 / 100
    slab('pinion', [placed(pinion_outline(10, mod), c)], 0.20, 0.22, 0.012, m['steel'], m['mirror'])
    lathe('shoulder', [(0.23, 0.20), (0.22, 0.24), (0.19, 0.255), (0.10, 0.26)], c, m['mirror'])
    screw(c, 0.135, 0.27, 0.9, m)


def part_balance(m, c=(0, 0)):
    slab('rim', [circle(*c, 2.62, 160), circle(*c, 2.33, 160)], 0.12, 0.15, 0.03, m['brass'], m['gold'])
    for side in (0, math.pi):
        a = 0.25 + side
        u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        arm = [(0.18, -0.17), (0.7, -0.10), (2.0, -0.09), (2.40, -0.19), (2.40, 0.19), (2.0, 0.09), (0.7, 0.10), (0.18, 0.17)]
        slab('arm', [[(c[0] + u[0] * p + v[0] * q, c[1] + u[1] * p + v[1] * q) for p, q in arm]], 0.10, 0.09, 0.016,
             m['steel'], m['mirror'])
    for k in range(16):  # timing screws, set into the rim from outside
        a = 2 * math.pi * (k + 0.5) / 16
        u, v = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        long, fat = (0.20, 0.11) if k % 8 else (0.24, 0.13)
        ob = lathe('timing', [(0.0, 0), (fat * 0.55, 0), (fat * 0.55, long * 0.3), (fat, long * 0.32), (fat, long * 0.85),
                              (fat * 0.8, long), (0, long)], (0, 0), m['gold'], 24)
        ob.rotation_euler = u.to_track_quat('Z', 'Y').to_euler()
        ob.location = Vector((c[0], c[1], 0.045)) + u * 2.60
    lathe('hub', [(0.36, 0.09), (0.34, 0.14), (0.25, 0.15), (0.20, 0.19), (0.09, 0.20), (0, 0.20)], c, m['steel'])


def plate_edge():
    top = [(-60, 1130), (190, 1112), (370, 1062), (520, 985), (700, 935), (820, 850), (880, 720), (980, 640), (1140, 600)]
    pts = [at(*p) for p in spline(top)]
    return pts + [at(1140, 1400), at(-60, 1400)]


def build_front(m, rng):
    """What stands over the moving parts: the plate with its screw and jewel, the balance cock."""
    holes = [circle(*at(930, 1000), 0.82), circle(*at(700, 1085), 0.70), circle(*at(230, 1235), 0.40, reverse=True)]
    slab('plate', [plate_edge()] + holes, 0.95, 0.34, 0.085, m['black'], m['bevel'])
    slab('floor', [circle(*at(930, 1000), 0.84)], 0.78, 0.05, 0.004, m['mirror'])
    slab('floor2', [circle(*at(700, 1085), 0.72)], 0.80, 0.05, 0.004, m['mirror'])
    screw(at(930, 1000), 0.60, 0.95, 0.62, m)
    jewel(at(700, 1085), 0.33, 0.93, m)
    screw(at(230, 1235), 0.26, 0.93, -0.3, m, 'steel')
    # the cock: a bridge from the rim down to the balance's axis
    spine = [(1150, 70), (990, 150), (860, 235), (BAL[0], BAL[1])]
    wide = [150, 112, 62, 70]
    left, right = [], []
    for i, p in enumerate(spine):
        q = spine[min(i + 1, len(spine) - 1)]
        o = spine[max(i - 1, 0)]
        d = Vector((q[0] - o[0], q[1] - o[1])).normalized()
        nrm = Vector((-d.y, d.x)) * wide[i]
        left.append((p[0] + nrm.x, p[1] + nrm.y))
        right.append((p[0] - nrm.x, p[1] - nrm.y))
    d = math.atan2(spine[-1][1] - spine[-2][1], spine[-1][0] - spine[-2][0])
    cap = [(BAL[0] + wide[-1] * math.cos(d + a), BAL[1] + wide[-1] * math.sin(d + a))
           for a in [math.pi / 2 - math.pi * i / 16 for i in range(17)]]
    lf, rt = spline(left), spline(right)
    outline = lf[:-1] + (cap if math.dist(lf[-1], cap[0]) < math.dist(lf[-1], cap[-1]) else cap[::-1]) + rt[::-1][1:]
    slab('cock', [[at(*p) for p in outline]], 1.25, 0.28, 0.075, m['black'], m['bevel'])
    jewel(at(*BAL), 0.24, 1.25, m)
    screw(at(985, 155), 0.40, 1.25, -0.8, m)
    screw(at(866, 232), 0.13, 1.25, 1.1, m, 'steel')
    engrave('LIFEBLOOD', at(400, 1132), 0.34, 0.17, 0.95, m['gold'])
    engrave('SEVENTEEN  17  JEWELS', at(425, 1180), 0.20, 0.17, 0.95, m['gold'])
    engrave('F    S', at(918, 196), 0.20, 0.62, 1.25, m['gold'])
    lathe('stud', [(0.11, 0.55), (0.11, 1.02), (0, 1.02)], at(787, 300), m['mirror'], 32)


def build_back(m, rng):
    """The main plate under everything: perlage, sinks, holes and what a caliber keeps down there."""
    disc = circle(*at(590, 760), 7.55, 200)
    well = circle(*at(*BAL), 3.0, 128, reverse=True)
    slab('main', [disc, well], -0.45, 0.4, 0.05, m['gilt'], m['bevel'])
    slab('wellfloor', [circle(*at(*BAL), 3.05, 128)], -1.05, 0.2, 0.01, m['gilt'])
    slab('lip', [circle(*at(590, 760), 8.05, 200), circle(*at(590, 760), 7.68, 200)], -0.30, 0.5, 0.11, m['steel'], m['mirror'])
    for px, py, r in ((120, 520, 0.30), (965, 640, 0.27), (100, 1000, 0.24), (545, 110, 0.27)):
        screw(at(px, py), r, -0.45, px * 0.11, m, 'steel')
    for px, py, r in ((*GEAR_A, 0.2), (*GEAR_B, 0.16), (175, 610, 0.14), (850, 660, 0.15)):
        jewel(at(px, py), r, -0.43, m)
    jewel(at(*BAL), 0.22, -1.03, m)
    slab('bridge', [[at(*p) for p in spline([(440, 660), (640, 700), (900, 560), (1140, 500)])]
                    + [at(*p) for p in spline([(1140, 640), (930, 690), (660, 830), (430, 740), (440, 660)])]],
         -0.22, 0.2, 0.05, m['bridge'], m['bevel'])
    screw(at(880, 640), 0.25, -0.22, 0.4, m)
    screw(at(500, 705), 0.19, -0.22, 2.0, m)
    engrave('ADJUSTED  FIVE  POSITIONS', at(760, 668), 0.19, 0.30, -0.22, m['gold'])
    lathe('barrel', [(2.35, -0.45), (2.33, -0.30), (2.28, -0.29), (2.10, -0.29), (2.08, -0.34), (2.02, -0.29), (0.72, -0.29),
                     (0.68, -0.22), (0.5, -0.21), (0, -0.21)], at(-10, 300), m['bridge'])
    screw(at(-10, 300), 0.62, -0.20, 0.5, m, 'mirror')
    for k in range(3):
        a = k * 2.1 + 0.3
        screw((at(-10, 300)[0] + 1.35 * math.cos(a), at(-10, 300)[1] + 1.35 * math.sin(a)), 0.17, -0.21, a * 1.7, m)
    slab('barrelteeth', [placed(wheel_outline(80, 0.062), at(-10, 300))], -0.34, 0.09, 0.012, m['brass'], m['gold'])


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
    return px.reshape(h, w, 4)[::-1].copy()


def tone(c):
    """The same curve as `tone` in photo.frag: linear light to what the screen holds (filmic, black stays black)."""
    c = np.maximum(c, 0)
    v = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14)
    return np.clip(v, 0, 1) ** (1 / 2.2)


def byte(a):
    return np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)


def blur(img, sigma):
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        img = sum(w * np.roll(img, i - r, axis) for i, w in enumerate(k))
    return img


def emit_override(kind):
    """Every material becomes a plain emission of its normal or its colour: the maps the live light needs."""
    for mat in bpy.data.materials:
        nt = mat.node_tree
        p = nt.nodes.get('Principled BSDF')
        if p is None:
            continue
        colour = tuple(p.inputs['Base Color'].default_value)
        out = nt.nodes['Material Output']
        e = nt.nodes.new('ShaderNodeEmission')
        if kind == 'normal':
            g = nt.nodes.new('ShaderNodeNewGeometry')
            src = p.inputs['Normal'].links[0].from_socket if p.inputs['Normal'].links else g.outputs['Normal']
            half = nt.nodes.new('ShaderNodeVectorMath')
            half.operation = 'MULTIPLY_ADD'
            nt.links.new(src, half.inputs[0])
            half.inputs[1].default_value = (0.5, 0.5, 0.5)
            half.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(half.outputs[0], e.inputs['Color'])
        else:
            rough = p.inputs['Roughness'].default_value
            e.inputs['Color'].default_value = colour
            if kind == 'rough':
                e.inputs['Color'].default_value = (rough, rough, rough, 1)
        nt.links.new(e.outputs[0], out.inputs['Surface'])


def mover(name, build, size, rng_seed):
    """Two maps of a part: (colour, coverage) and (normal x, normal y, occlusion, roughness)."""
    maps = {}
    for kind, samples in (('albedo', 24), ('normal', 24), ('rough', 8), ('occlusion', SAMPLES)):
        s = reset()
        rng = np.random.default_rng(rng_seed)
        m = materials(rng)
        build(m)
        camera((ART_W / 2, ART_H / 2), size, size)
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
    for _ in range(3):
        have = (~empty).astype(np.float32)
        near = [(np.roll(albedo * have[..., None], d, (0, 1)), np.roll(have, d, (0, 1)))
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        got = sum(n[1] for n in near)
        fill = empty & (got > 0)
        albedo[fill] = (sum(n[0] for n in near)[fill] / got[fill][:, None])
        empty = empty & ~fill
    albedo[empty] = 0
    n[empty] = (0, 0, 1)
    first = np.dstack([byte(np.sqrt(np.clip(albedo, 0, 1))), byte(a)])
    second = byte(np.dstack([n[..., 0] * 0.5 + 0.5, n[..., 1] * 0.5 + 0.5, occ, rough]))
    return first, second


def layer(name, build, mode, soft=0.0):
    s = reset()
    rng = np.random.default_rng(11 if name == 'back' else 23)
    build(materials(rng), rng)
    lights(mode)
    camera((ART_W / 2, ART_H / 2), ART_W, ART_H)
    img = render(os.path.join(OUT, f'{name}_{mode}.exr'), SAMPLES)
    if soft:
        img = blur(img, soft)  # what lies deeper than the lens holds sharp
    a = img[..., 3]
    rgb = img[..., :3] / np.maximum(a, 1e-4)[..., None]
    y = np.arange(ART_H, dtype=np.float32)[:, None, None]
    fade = 1 - np.clip((y - 1120) / 190, 0, 1) ** 1.5  # into true black under the words
    if name == 'back':
        yy, xx = np.mgrid[0:ART_H, 0:ART_W].astype(np.float32)
        d = np.hypot(xx - 420, yy - 420) / 1000
        # one pool of light, as a lamp on a bench gives: the far plate falls to black
        rgb *= (np.clip(1.15 - d * d * 1.35, 0.06, 1) * (0.55 if mode == 'dark' else 0.52))[..., None]
    out = tone(rgb * fade)
    out[a < 0.004] = 0
    if name == 'back':
        out *= a[..., None]
        a = np.ones_like(a)
    return byte(np.dstack([out, a]))


def put(atlas, x, y, img):
    atlas[y:y + img.shape[0], x:x + img.shape[1]] = img


def main():
    atlas_path = os.path.join(OUT, 'atlas.rgba')
    atlas = (np.fromfile(atlas_path, np.uint8).reshape(ATLAS_H, ATLAS_W, 4).copy() if ONLY and os.path.exists(atlas_path)
             else np.zeros((ATLAS_H, ATLAS_W, 4), np.uint8))
    begun = time.time()
    for row, (name, build, soft) in enumerate((('back', build_back, 1.3), ('front', build_front, 0.0))):
        for col, mode in enumerate(('dark', 'day')):
            if ONLY and ONLY not in (name, f'{name}_{mode}'):
                continue
            put(atlas, col * ART_W, row * ART_H, layer(name, build, mode, soft))
            print('BAKED', name, mode, round(time.time() - begun), flush=True)
    y3 = 2 * ART_H
    for name, build, size, x, y in (('gear_a', part_gear_a, SPRITE_A, 0, y3),
                                    ('wheel_b', part_wheel_b, SPRITE_BW, 2 * SPRITE_A, y3),
                                    ('pinion', part_pinion, SPRITE_BP, 2 * SPRITE_A + 2 * SPRITE_BW, y3),
                                    ('balance', part_balance, SPRITE_BAL, 0, y3 + SPRITE_A)):
        if ONLY and ONLY not in (name, 'movers'):
            continue
        first, second = mover(name, build, size, 37)
        put(atlas, x, y, first)
        if name == 'pinion':  # no room beside: its second map stands under its first
            put(atlas, x, y + size, second)
        else:
            put(atlas, x + size, y, second)
        print('BAKED', name, round(time.time() - begun), flush=True)
    atlas.tofile(atlas_path)


main()
