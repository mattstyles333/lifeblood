"""The dry grass of Dew web, modelled here and path traced with a low sun behind it.
blender -b --factory-startup -P tools/web_grass.py -- OUT [--samples 64] [--scale 1.0]
writes OUT/front.png (what stands in the web's plane) and OUT/back.png (further off, out of focus), RGBA."""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web_layout as lay  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(args[0])
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 64
SCALE = float(args[args.index('--scale') + 1]) if '--scale' in args else 1.0
TALL = 1440
rng = random.Random(11)


def at(x, y, depth=0.0):
    """Art pixels to the scene: x across, z up, y away. Further things are drawn out from the middle, so that they
    keep their place in the picture."""
    k = (8.0 + depth) / 8.0
    return Vector(((x - 540.0) / 1000.0 * k, depth, (720.0 - y) / 1000.0 * k))


def material(name, colour, rough, through):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    mix = nt.nodes.new('ShaderNodeMixShader')
    skin = nt.nodes.new('ShaderNodeBsdfPrincipled')
    thin = nt.nodes.new('ShaderNodeBsdfTranslucent')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    coord = nt.nodes.new('ShaderNodeNewGeometry')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    noise.inputs['Scale'].default_value = 55.0
    noise.inputs['Detail'].default_value = 8.0
    nt.links.new(coord.outputs['Position'], noise.inputs['Vector'])
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (colour[0] * 0.35, colour[1] * 0.3, colour[2] * 0.3, 1)
    ramp.color_ramp.elements[1].position = 0.66
    ramp.color_ramp.elements[1].color = (*colour, 1)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], skin.inputs['Base Color'])
    nt.links.new(ramp.outputs['Color'], thin.inputs['Color'])
    skin.inputs['Roughness'].default_value = rough
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    bump.inputs['Distance'].default_value = 0.004
    fine = nt.nodes.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 420.0
    nt.links.new(coord.outputs['Position'], fine.inputs['Vector'])
    nt.links.new(fine.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], skin.inputs['Normal'])
    mix.inputs['Fac'].default_value = through
    nt.links.new(skin.outputs[0], mix.inputs[1])
    nt.links.new(thin.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return m


def mesh(name, verts, faces, mat, where):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    where.objects.link(ob)
    return ob


def tube(points, radii, mat, where, sides=8, grooves=0.0):
    verts, faces = [], []
    n = len(points)
    for i, p in enumerate(points):
        t = (points[min(i + 1, n - 1)] - points[max(i - 1, 0)]).normalized()
        u = t.orthogonal().normalized() if i == 0 else (u - t * u.dot(t)).normalized()  # noqa: F821
        v = t.cross(u)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            r = radii[i] * (1.0 - grooves * (k % 2))
            verts.append(p + (u * math.cos(a) + v * math.sin(a)) * r)
    for i in range(n - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    return mesh('stalk', verts, faces, mat, where)


def husk(base, heading, length, wide, mat, where, awn_mat):
    """One spikelet: a pointed, flattened husk, keeled, with its awn."""
    d = heading.normalized()
    u = d.orthogonal().normalized()
    u = Matrix.Rotation(rng.uniform(0, 6.3), 3, d) @ u
    v = d.cross(u)
    verts, faces = [], []
    rings, sides = 12, 14
    for i in range(rings + 1):
        t = i / rings
        r = wide * (math.sin(math.pi * min(t * 0.92 + 0.04, 1.0)) ** 0.8) * (1.0 - 0.45 * t)
        c = base + d * (length * t) + u * (math.sin(t * math.pi) * wide * 0.35)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            ridge = 1.0 + 0.09 * math.cos(a * 7)
            verts.append(c + (u * math.cos(a) * 0.55 + v * math.sin(a)) * r * ridge)
    for i in range(rings):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    mesh('husk', verts, faces, mat, where)
    tip = base + d * length
    bend = (u * rng.uniform(-0.3, 0.5) + v * rng.uniform(-0.3, 0.3))
    pts = [tip - d * length * 0.1 + (d * t + bend * t * t) * length * 1.5 for t in (0, 0.25, 0.5, 0.75, 1.0)]
    tube(pts, [wide * 0.13, wide * 0.09, wide * 0.07, wide * 0.045, wide * 0.02], awn_mat, where, 5)


def fuzz(run, radii, count, mat, where, length=0.010):
    for _ in range(count):
        i = rng.randrange(len(run) - 1)
        t = (run[i + 1] - run[i]).normalized()
        u = Matrix.Rotation(rng.uniform(0, 6.3), 3, t) @ t.orthogonal().normalized()
        p = run[i] + (run[i + 1] - run[i]) * rng.random() + u * radii[i] * 0.9
        q = p + (u + t * rng.uniform(0.5, 1.4)).normalized() * length * rng.uniform(0.5, 1.3)
        tube([p, q], [0.00075, 0.0002], mat, where, 3)


def stalk(run, depth, mat, where, sides=10):
    pts = [at(p[0], p[1], depth) for p in run]
    radii = [p[2] / 1000.0 for p in run]
    tube(pts, radii, mat, where, sides, 0.10)
    return pts, radii


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
front = bpy.data.collections.new('front')
back = bpy.data.collections.new('back')
for c in (front, back):
    scene.collection.children.link(c)

straw = material('straw', (0.40, 0.25, 0.095), 0.42, 0.28)
pale = material('pale', (0.52, 0.36, 0.15), 0.38, 0.38)
dark = material('dark', (0.22, 0.12, 0.05), 0.5, 0.2)

runs = [lay.catmull(points, 30) for points, _ in lay.STALKS]
for run, (_, depth) in zip(runs, lay.STALKS):
    where = front if depth == 0 else back
    pts, radii = stalk(run, depth, straw, where)
    fuzz(pts, radii, 260, pale, where)
    # nodes, where the leaves left the stem
    for share in (0.3, 0.68):
        i = int(share * (len(pts) - 2))
        tube([pts[i], (pts[i] + pts[i + 1]) / 2, pts[i + 1]], [radii[i], radii[i] * 1.7, radii[i] * 1.05], dark,
             where, 10)

for index, lo, hi, count, size in lay.HEADS:
    run = runs[index]
    depth = lay.STALKS[index][1]
    where = front if depth == 0 else back
    for k in range(count):
        share = lo + (hi - lo) * (k + rng.random() * 0.6) / count
        p, t = lay.along(run, min(share, 1.0))
        side = 1 if k % 2 else -1
        nx, ny = -t[1] * side, t[0] * side
        stem = rng.uniform(16, 46)
        sway = rng.uniform(-0.2, 0.5)
        root = at(p[0], p[1], depth)
        end = at(p[0] + (nx * 0.8 + t[0] * 0.4) * stem, p[1] + (ny * 0.8 + t[1] * 0.4) * stem + sway * stem, depth)
        end.y += rng.uniform(-0.03, 0.03)
        bow = root.lerp(end, 0.4) + Vector((0, 0, 0.016))
        pedicel = [root.lerp(bow, t).lerp(bow.lerp(end, t), t) for t in (i / 8 for i in range(9))]
        tube(pedicel, [0.0015] * 9, straw, where, 5)
        heading = Vector((nx * 0.35 + t[0], rng.uniform(-0.25, 0.25), -(ny * 0.35 + t[1] + sway * 0.7)))
        husk(end, heading, size / 1000.0 * rng.uniform(0.75, 1.2), size / 1000.0 * 0.15, pale, where, straw)

# the stalk Bloody stands on: a ripe ear lying over, its husks pressed along it
run = lay.catmull(lay.BRANCH, 30)
pts, radii = stalk(run, 0.0, straw, front, 14)
fuzz(pts, radii, 1100, pale, front, 0.014)
for k in range(58):
    share = 0.03 + 0.64 * k / 58 + rng.uniform(-0.006, 0.006)
    p, t = lay.along(run, share)
    side = 1 if k % 2 else -1
    nx, ny = -t[1] * side, t[0] * side
    r = p[2]
    base = at(p[0] + nx * r * 0.6, p[1] + ny * r * 0.6)
    base.y += rng.uniform(-0.012, 0.008)
    # husks point back down toward the tip of the ear, which is at the left
    heading = Vector((-t[0] + nx * rng.uniform(0.08, 0.42), rng.uniform(-0.3, 0.3),
                      -(-t[1] + ny * rng.uniform(0.08, 0.42))))
    size = (30 + 26 * math.sin(math.pi * min(share / 0.68, 1.0))) / 1000.0 * rng.uniform(0.8, 1.15)
    if ny < 0 and p[0] > 620:
        continue  # the top stays flat where they stand
    husk(base, heading, size, size * 0.17, pale if k % 3 else straw, front, straw)

# far grass: many thin blades, well out of focus
for k in range(26):
    depth = rng.uniform(1.4, 3.2)
    x0 = rng.choice([rng.uniform(-60, 420), rng.uniform(-60, 1140)])
    top = rng.uniform(850, 1250)
    lean = rng.uniform(-220, 260)
    run = lay.catmull([(x0, 1500, 5), (x0 + lean * 0.3, (1500 + top) / 2, 3.5), (x0 + lean, top, 1.2)], 14)
    pts, radii = stalk(run, depth, dark if k % 3 else straw, back, 6)
    if k % 4 == 0:
        for j in range(7):
            p, t = lay.along(run, 0.8 + 0.2 * j / 7)
            husk(at(p[0], p[1], depth), Vector((rng.uniform(-1, 1), 0, rng.uniform(0.0, 1.0))), 0.04, 0.007, straw,
                 back, straw)

cam_data = bpy.data.cameras.new('cam')
cam_data.lens = 36.0 * 8.0 / (TALL / 1000.0)
cam_data.sensor_width = 36.0
cam_data.sensor_fit = 'VERTICAL'
cam_data.sensor_height = 36.0
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = 8.0
cam_data.dof.aperture_fstop = 1.5
cam = bpy.data.objects.new('cam', cam_data)
cam.location = (0.0, -8.0, 0.0)
cam.rotation_euler = (math.radians(90), 0.0, 0.0)
scene.collection.objects.link(cam)
scene.camera = cam


def sun(name, strength, colour, toward, angle):
    light = bpy.data.lights.new(name, 'SUN')
    light.energy = strength
    light.color = colour
    light.angle = math.radians(angle)
    ob = bpy.data.objects.new(name, light)
    ob.rotation_euler = Vector(toward).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(ob)


# the light travels `toward`: from behind, left and a little above
sun('low', 24.0, (1.0, 0.62, 0.28), (0.75, -0.62, -0.28), 2.0)
sun('rim', 9.0, (1.0, 0.72, 0.42), (-0.35, -0.55, -0.75), 4.0)
sun('fill', 0.3, (1.0, 0.75, 0.55), (0.2, 1.0, -0.3), 30.0)

world = bpy.data.worlds.new('w')
scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.004, 0.003, 0.002, 1)

scene.render.engine = 'CYCLES'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.resolution_x = 1080
scene.render.resolution_y = TALL
scene.render.resolution_percentage = int(SCALE * 100)
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'Standard'
scene.render.threads_mode = 'FIXED'
scene.render.threads = 20

for name, coll, other in (('front', front, back), ('back', back, front)):
    coll.hide_render = False
    other.hide_render = True
    scene.render.filepath = str(OUT / f'{name}.png')
    bpy.ops.render.render(write_still=True)
