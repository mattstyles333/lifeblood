"""Renders Black ice's trapped air in Blender: flat lenses of milky white, run into one another, each seen through the
ones over it. Its light is worked out in the material (no lamps): frost mottling, a soft edge, a bright rim on the sun's
side only.

    nice -n 10 blender -b --factory-startup -t 24 -P tools/ice_figures.py -- BAKE

BAKE/bubbles.png: 48 lone discs, 8 x 6 cells of 160 (for the columns, the open ice and the minute's change).
BAKE/face_0..10.png: each figure and the colon as one body. Red is white light, green the sun's rim, alpha cover."""
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ice_layout import FACE_H, FACE_W, SQUASH, TALL, face

BAKE = sys.argv[sys.argv.index('--') + 1]
SUN = Vector((-0.86, 0.5)).normalized()     # in screen terms, y up


def fresh(w, h, width):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    cam = bpy.data.cameras.new('c')
    cam.type = 'ORTHO'
    cam.ortho_scale = width
    co = bpy.data.objects.new('c', cam)
    co.location = (0, 0, 100)
    s.collection.objects.link(co)
    s.camera = co
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = 48
    s.cycles.use_denoising = False
    s.cycles.transparent_max_bounces = 64
    s.cycles.filter_width = 1.4
    s.render.film_transparent = True
    s.render.dither_intensity = 0.0
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'
    s.view_settings.view_transform = 'Raw'
    return s


def material():
    """One material for all: each disc hands it uv = (white, rim) and vertex cover."""
    mat = bpy.data.materials.new('air')
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    att = N('ShaderNodeAttribute')
    att.attribute_name = 'lit'
    col = N('ShaderNodeCombineColor')
    sep = N('ShaderNodeSeparateColor')
    L(att.outputs['Color'], sep.inputs[0])
    geo = N('ShaderNodeNewGeometry')

    def tex(scale, lo, hi):
        n = N('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = 4
        L(geo.outputs['Position'], n.inputs['Vector'])
        m = N('ShaderNodeMapRange')
        L(n.outputs['Fac'], m.inputs['Value'])
        m.inputs['From Min'].default_value = 0.3
        m.inputs['From Max'].default_value = 0.7
        m.inputs['To Min'].default_value = lo
        m.inputs['To Max'].default_value = hi
        return m.outputs[0]

    def times(a, b):
        n = N('ShaderNodeMath')
        n.operation = 'MULTIPLY'
        L(a, n.inputs[0])
        L(b, n.inputs[1])
        return n.outputs[0]

    L(times(times(sep.outputs['Red'], tex(0.09, 0.78, 1.18)), tex(0.33, 0.82, 1.16)), col.inputs[0])
    L(sep.outputs['Green'], col.inputs[1])
    em = N('ShaderNodeEmission')
    L(col.outputs[0], em.inputs['Color'])
    clear = N('ShaderNodeBsdfTransparent')
    mix = N('ShaderNodeMixShader')
    L(times(sep.outputs['Blue'], tex(0.11, 0.62, 1.15)), mix.inputs[0])
    L(clear.outputs[0], mix.inputs[1])
    L(em.outputs[0], mix.inputs[2])
    out = N('ShaderNodeOutputMaterial')
    L(mix.outputs[0], out.inputs['Surface'])
    return mat


def disc(s, mat, name, x, y, z, r, milky, seed, squash=SQUASH):
    """A flat irregular disc at screen (x, y up); sometimes two or three run together."""
    rng = random.Random(seed)
    lobes = [(0.0, 0.0, 1.0)]
    if rng.random() < (0.75 if name[0] == 'd' else 0.3) and r > 5:
        for _ in range(rng.choice((1, 1, 2))):
            a, d = rng.uniform(0, math.tau), rng.uniform(0.5, 0.75)
            lobes.append((math.cos(a) * d, math.sin(a) * d, rng.uniform(0.45, 0.65)))
    off = Vector((rng.uniform(-50, 50), rng.uniform(-50, 50), 0))
    wobble = rng.uniform(0.04, 0.13 if name[0] == 'd' else 0.07)

    def edge(th):
        c, q = math.cos(th), math.sin(th)
        far = 0.0
        for lx, ly, lr in lobes:
            along = lx * c + ly * q
            miss = lx * lx + ly * ly - along * along
            if miss < lr * lr:
                far = max(far, along + math.sqrt(lr * lr - miss))
        return far * (1.0 + wobble * 2.0 * noise.noise(off + Vector((c * 1.8, q * 1.8, 0))))

    rings = (0.0, 0.45, 0.72, 0.84, 0.91, 0.96, 1.0)
    # across the disc: (white, cover), then the rim on the sun's side and the thin far edge
    body = {0.0: (0.66, 0.92), 0.45: (0.68, 0.95), 0.72: (0.72, 1.0), 0.84: (0.76, 1.0), 0.91: (0.82, 1.0),
            0.96: (0.82, 0.85), 1.0: (0.7, 0.0)}
    hl = rng.uniform(0, math.tau)
    n = 56
    verts, faces, lit = [(x, y, z)], [], []

    def shade(rho, th):
        white, cover = body[rho]
        toward = math.cos(th) * SUN.x + math.sin(th) * SUN.y
        rim = max(toward, 0.0) ** 2 if rho >= 0.84 else 0.0
        white *= 1.0 + 0.10 * toward * rho + 0.07 * math.cos(th - hl) * rho
        if rho >= 0.91:
            white += 0.28 * rim + 0.05 * max(-toward, 0.0)
        return (min(white * (0.82 + 0.28 * milky), 1.0), rim * (0.9 if rho >= 0.91 else 0.35),
                min(cover * (milky + 0.25 * rim), 1.0), 1.0)

    lit.append(shade(0.0, 0.0))
    for rho in rings[1:]:
        for k in range(n):
            th = math.tau * k / n
            e = edge(th) * rho * r
            verts.append((x + math.cos(th) * e, y + math.sin(th) * e * squash, z))
            lit.append(shade(rho, th))
    for k in range(n):
        faces.append((0, 1 + k, 1 + (k + 1) % n))
    for j in range(len(rings) - 2):
        a, b = 1 + j * n, 1 + (j + 1) * n
        for k in range(n):
            faces.append((a + k, b + k, b + (k + 1) % n, a + (k + 1) % n))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    layer = me.color_attributes.new('lit', 'FLOAT_COLOR', 'POINT')
    for i, c in enumerate(lit):
        layer.data[i].color = c
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    s.collection.objects.link(o)


# ---- the lone discs
CELL, SPAN = 160, 2.5
s = fresh(CELL * 8, CELL * 6, 8 * CELL)
mat = material()
R = CELL / SPAN
for i in range(48):
    rng = random.Random(900 + i)
    disc(s, mat, f'd{i}', (i % 8 - 3.5) * CELL, (2.5 - i // 8) * CELL, 0, R * rng.uniform(0.85, 1.0),
         rng.uniform(0.5, 0.85), 500 + i)
    for j in range(rng.randint(0, 2)):
        disc(s, mat, f'e{i}_{j}', (i % 8 - 3.5) * CELL + rng.uniform(-22, 22), (2.5 - i // 8) * CELL + rng.uniform(-10, 10),
             1 + j, R * rng.uniform(0.15, 0.35), rng.uniform(0.3, 0.6), 700 + i * 3 + j)
s.render.filepath = f'{BAKE}/bubbles.png'
bpy.ops.render.render(write_still=True)

# ---- each figure as one body
for n in range(11):
    s = fresh(FACE_W, FACE_H, max(FACE_W, FACE_H))
    mat = material()
    for k, (x, y, r, milky) in enumerate(face(n)):
        disc(s, mat, f'b{k}', x, -y, k * 0.02, r, milky, n * 2000 + k)
    s.render.filepath = f'{BAKE}/face_{n}.png'
    bpy.ops.render.render(write_still=True)
