"""Mills the cut of each figure out of a thick plate and path-traces its edge in Blender.

    nice -n 10 blender -b --factory-startup --python-exit-code 1 -P clockwork_rims.py -- DIR [--samples 96] [--only 0,10]

DIR holds field{0..10}.npy (clockwork_field.py). The plate is a mesh from the field: its flat face, a polished chamfer
with its nicks and wavering angle, then the wall going down, seen from a little below. Writes DIR/cut{n}.npy, four
planes of CUT_H x CUT_W: the edge's colour (3, toned, premultiplied), its coverage, the shadow and dark the plate leaves
on what lies below, and what a second lamp finds on the edge (the gleam that moves with a tilt).
"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clockwork_train import CUT_H, CUT_W, CUTS  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 96
ONLY = [int(a) for a in args[args.index('--only') + 1].split(',')] if '--only' in args else range(CUTS)

# Art pixels; one Blender unit is 100 of them.
WIDE = 13.5    # the chamfer, on the face
DEEP = 10.0    # how far it goes down
THICK = 62.0   # the plate
LEAN = 0.34    # how far down the screen a pixel of depth stands: the eye is a little below
FLOOR = 34.0   # under the plate, where the shadow is caught
SS = 2         # rendered at this many times the art's size

# The plate's lamp (clockwork_bake.py's dark set) and the room. A chamfer of 35 degrees mirrors what stands low round
# the watch (z about 0.34), so the boards hang there: a great one by the lamp, a lesser across from it, black between.
def low(azimuth, z=0.34):
    flat = math.sqrt(1 - z * z)
    return (flat * math.cos(math.radians(azimuth)), flat * math.sin(math.radians(azimuth)), z)


KEY = ((-0.68, 0.60, 0.40), 7, (1.0, 0.76, 0.52), 4.5)
LAMPS = [KEY, ((0.80, -0.45, 0.40), 9, (1.0, 0.72, 0.46), 1.1)]
BOARDS = [(low(140), 0.90, (1.0, 0.86, 0.66), 2.2), (low(108, 0.42), 0.975, (1.0, 0.94, 0.84), 3.0),
          (low(178, 0.28), 0.97, (1.0, 0.70, 0.42), 1.4), (low(-48), 0.93, (1.0, 0.72, 0.44), 1.1),
          (low(-78, 0.40), 0.985, (1.0, 0.92, 0.80), 2.4), (low(-12, 0.30), 0.975, (1.0, 0.68, 0.40), 0.55),
          (low(62, 0.36), 0.93, (0.90, 0.62, 0.42), 0.40),
          # higher up: what only the rounded corners turn to the eye, a hair of light along them
          (low(135, 0.84), 0.975, (1.0, 0.92, 0.80), 2.6), (low(-45, 0.84), 0.975, (1.0, 0.84, 0.62), 1.5),
          (low(182, 0.86), 0.98, (1.0, 0.78, 0.54), 1.1), (low(-2, 0.86), 0.985, (1.0, 0.76, 0.52), 0.8), ((0.0, 0.05, 1.0), 0.90, (1.0, 0.80, 0.58), 0.10)]
GLEAM = ((0.30, 0.66, 0.69), 34, (1.0, 1.0, 1.0), 6.0)


def noise(shape, cell, seed):
    """Smooth noise in -1..1, about `cell` samples across."""
    rng = np.random.default_rng(seed)
    h, w = shape
    grid = rng.uniform(-1, 1, (int(h / cell) + 3, int(w / cell) + 3)).astype(np.float32)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32) / cell
    xi, yi = x.astype(int), y.astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = grid[yi, xi] * (1 - fx) + grid[yi, xi + 1] * fx
    b = grid[yi + 1, xi] * (1 - fx) + grid[yi + 1, xi + 1] * fx
    return a * (1 - fy) + b * fy


def surface(field, seed):
    """Height (art pixels, 0 the face) over the field's grid, and which samples are plate."""
    shape = field.shape
    d = field + 0.03 * noise(shape, 16, seed) + 0.02 * noise(shape, 4, seed + 1)  # a cutter runs true
    # nicks: small bites out of the outer corner and the lip
    rng = np.random.default_rng(seed + 2)
    for at, count, size, bite in ((-WIDE, 7, 1.7, 1.8), (0.0, 5, 1.5, 1.5)):
        ys, xs = np.nonzero(np.abs(field - at) < 0.8)
        for k in rng.choice(len(ys), min(count, len(ys)), replace=False):
            y0, x0 = ys[k], xs[k]
            r = rng.uniform(0.5, 1.0) * size * SS
            y1, y2, x1, x2 = max(int(y0 - r), 0), int(y0 + r) + 1, max(int(x0 - r), 0), int(x0 + r) + 1
            gy, gx = np.mgrid[y1:min(y2, shape[0]), x1:min(x2, shape[1])]
            d[gy, gx] += bite * rng.uniform(0.4, 1.0) * np.clip(1 - np.hypot(gy - y0, gx - x0) / r, 0, 1)
    wide = WIDE
    deep = DEEP
    u = np.clip((d + wide) / wide, 0, 1)
    # a chamfer a little rounded across, its two corners broken by 1.5 px
    soft = 1.3 / wide
    ramp = np.where(u < soft, u * u / (2 * soft), u - soft / 2) / (1 - soft / 2)
    z = -deep * ramp  # one flat facet
    lip = np.clip((d + 1.6) / 3.8, 0, 1)
    z -= lip * lip * (THICK - deep)
    # the tool's marks: fine grooves that run along the edge, at every distance from it their own depth
    marks = np.random.default_rng(seed + 6).uniform(-1, 1, 256).astype(np.float32)
    at = np.clip((d + wide) / 1.8, 0, 254)
    low = at.astype(int)
    z += 0.11 * (marks[low] + (marks[low + 1] - marks[low]) * (at - low)) * ((u > soft) & (u < 1 - soft))
    return z.astype(np.float32), (d > -wide - 1.5) & (d < 3.0)


def grid_mesh(name, z, keep, mat):
    h, w = z.shape
    used = keep[:-1, :-1] | keep[1:, :-1] | keep[:-1, 1:] | keep[1:, 1:]
    jj, ii = np.nonzero(used)
    corners = np.stack([jj * w + ii, (jj + 1) * w + ii, (jj + 1) * w + ii + 1, jj * w + ii + 1], axis=1)
    verts, faces = np.unique(corners, return_inverse=True)
    y, x = verts // w, verts % w
    zz = z.ravel()[verts]
    co = np.stack([((x + 0.5) / SS - CUT_W / 2) / 100, (CUT_H / 2 - (y + 0.5) / SS + LEAN * zz) / 100, zz / 100], axis=1)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], faces.reshape(-1, 4).tolist())
    me.materials.append(mat)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(50))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def rim_metal():
    """The plate's own metal where it is cut: warm, polished, stained, finely scored."""
    m = bpy.data.materials.new('rim')
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Metallic'].default_value = 1.0
    geo = nt.nodes.new('ShaderNodeNewGeometry')

    def field(scale, lo, hi, a=0.36, b=0.66, stretch=None):
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = 7
        n.inputs['Roughness'].default_value = 0.65
        src = geo.outputs['Position']
        if stretch:
            to = nt.nodes.new('ShaderNodeMapping')
            to.inputs['Rotation'].default_value = (0, 0, 0.7)
            turned = nt.nodes.new('ShaderNodeMapping')
            turned.inputs['Scale'].default_value = stretch
            nt.links.new(src, to.inputs['Vector'])
            nt.links.new(to.outputs[0], turned.inputs['Vector'])
            src = turned.outputs[0]
        nt.links.new(src, n.inputs['Vector'])
        span = nt.nodes.new('ShaderNodeMapRange')
        span.inputs['From Min'].default_value = a
        span.inputs['From Max'].default_value = b
        span.inputs['To Min'].default_value = lo
        span.inputs['To Max'].default_value = hi
        nt.links.new(n.outputs['Fac'], span.inputs['Value'])
        return span.outputs['Result']
    nt.links.new(field(2.0, 0.15, 0.22), p.inputs['Roughness'])
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['A'].default_value = (0.82, 0.68, 0.50, 1)
    mix.inputs['B'].default_value = (0.22, 0.13, 0.065, 1)
    nt.links.new(field(2.2, -0.1, 0.35, 0.40, 0.66), mix.inputs['Factor'])
    spots = nt.nodes.new('ShaderNodeMix')
    spots.data_type = 'RGBA'
    spots.inputs['B'].default_value = (0.05, 0.035, 0.022, 1)
    nt.links.new(mix.outputs['Result'], spots.inputs['A'])
    nt.links.new(field(19.0, 0.0, 0.3, 0.64, 0.72), spots.inputs['Factor'])
    nt.links.new(spots.outputs['Result'], p.inputs['Base Color'])
    # scored: hair lines one way, and the fine tooth of the cutter
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = 0.004
    bump.inputs['Strength'].default_value = 0.025
    nt.links.new(field(1.0, 0.0, 1.0, 0.3, 0.7, (4.0, 130.0, 20.0)), bump.inputs['Height'])
    fine = nt.nodes.new('ShaderNodeBump')
    fine.inputs['Distance'].default_value = 0.006
    fine.inputs['Strength'].default_value = 0.008
    nt.links.new(field(30.0, 0.0, 1.0), fine.inputs['Height'])
    nt.links.new(bump.outputs[0], fine.inputs['Normal'])
    nt.links.new(fine.outputs[0], p.inputs['Normal'])
    return m


def coated():
    """The plate's black face, where it shows outside the chamfer."""
    m = bpy.data.materials.new('face')
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Metallic'].default_value = 1.0
    p.inputs['Base Color'].default_value = (0.012, 0.012, 0.013, 1)
    p.inputs['Roughness'].default_value = 0.42
    return m


def sun(spec):
    toward, angle, colour, strength = spec
    light = bpy.data.lights.new('s', 'SUN')
    light.angle, light.color, light.energy = math.radians(angle), colour, strength
    ob = bpy.data.objects.new('s', light)
    ob.rotation_euler = Vector(toward).normalized().to_track_quat('Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)


def room(boards, base):
    world = bpy.context.scene.world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    geo = nt.nodes.new('ShaderNodeTexCoord')
    total = None
    for toward, edge, colour, strength in boards:
        dot = nt.nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(geo.outputs['Generated'], dot.inputs[0])
        dot.inputs[1].default_value = Vector(toward).normalized()
        step = nt.nodes.new('ShaderNodeMapRange')
        step.interpolation_type = 'SMOOTHSTEP'
        step.inputs['From Min'].default_value = edge
        step.inputs['From Max'].default_value = min(edge + 0.05, 1.0)
        nt.links.new(dot.outputs['Value'], step.inputs['Value'])
        tint = nt.nodes.new('ShaderNodeVectorMath')
        tint.operation = 'SCALE'
        tint.inputs[0].default_value = [c * strength for c in colour]
        nt.links.new(step.outputs['Result'], tint.inputs['Scale'])
        add = nt.nodes.new('ShaderNodeVectorMath')
        if total is None:
            add.inputs[0].default_value = base
        else:
            nt.links.new(total, add.inputs[0])
        nt.links.new(tint.outputs[0], add.inputs[1])
        total = add.outputs[0]
    if total is None:
        bg.inputs['Color'].default_value = (*base, 1)
    else:
        nt.links.new(total, bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs['Surface'])


def scene(field, seed):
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
    cam = bpy.data.cameras.new('c')
    cam.type = 'ORTHO'
    cam.ortho_scale = CUT_H / 100
    ob = bpy.data.objects.new('c', cam)
    ob.location = (0, 0, 20)
    s.collection.objects.link(ob)
    s.camera = ob
    s.render.resolution_x, s.render.resolution_y = CUT_W * SS, CUT_H * SS
    z, keep = surface(field, seed)
    face = grid_mesh('edge', z, keep & (field > -WIDE - 1.0), rim_metal())
    # the face beyond the chamfer: unseen by the camera, but it shades and is mirrored
    rest = grid_mesh('face', z, field <= -WIDE - 0.5, coated())
    return face, rest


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
    px = px.reshape(h, w, 4)[::-1]
    return px.reshape(h // SS, SS, w // SS, SS, 4).mean(axis=(1, 3))


def tone(c):
    """clockwork_bake.py's curve."""
    c = np.maximum(c, 0)
    curve = lambda v: np.clip((v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14), 0, 1)
    top = np.maximum(c.max(axis=-1, keepdims=True), 1e-6)
    return (0.3 * curve(c) + 0.7 * c * curve(top) / top) ** (1 / 2.2)


def cut(n):
    field = np.load(os.path.join(OUT, f'field{n}.npy'))
    exr = os.path.join(OUT, f'cut{n}.exr')
    edge, rest = scene(field, 100 + 7 * n)
    rest.visible_camera = False
    for lamp in LAMPS:
        sun(lamp)
    room(BOARDS, (0.020, 0.013, 0.008))
    beauty = render(exr, SAMPLES)
    cover = beauty[..., 3]
    colour = tone(beauty[..., :3] / np.maximum(cover, 1e-4)[..., None] * 1.5) * cover[..., None]

    art = field.reshape(CUT_H, 2, CUT_W, 2).mean(axis=(1, 3))
    reach = noise(art.shape, 80, 300 + n) + 0.5 * noise(art.shape, 37, 400 + n)
    colour *= np.clip(1.0 + 0.45 * reach, 0.45, 1.5)[..., None]
    gy, gx = np.gradient(art)
    faces = (gx * -0.75 - gy * 0.66) / np.maximum(np.hypot(gx, gy), 1e-3)  # +1 where the corner turns to the lamp
    line = np.exp(-((art + WIDE - 0.8) / 0.9) ** 2) * (0.34 + 0.66 * np.abs(faces) ** 2)
    line = np.maximum(line, 0.55 * np.exp(-((art - 0.1) / 0.7) ** 2) * np.clip(0.3 + faces, 0, 1))
    line *= np.clip(0.8 + 0.7 * noise(art.shape, 55, 500 + n), 0.15, 1.0)
    colour = colour + (np.array([1.0, 0.90, 0.70]) - colour) * line[..., None]
    cover = np.maximum(cover, line)

    # the gleam: the same edge under a second lamp alone
    for ob in list(bpy.context.scene.collection.all_objects):
        if ob.type == 'LIGHT':
            bpy.data.objects.remove(ob)
    sun(GLEAM)
    room([], (0.0, 0.0, 0.0))
    two = render(exr, max(SAMPLES // 4, 16))
    gleam = tone(two[..., :3] / np.maximum(two[..., 3], 1e-4)[..., None] * 0.8).max(axis=-1) * cover

    # what falls on a white floor under the plate, against what would with no plate
    for ob in list(bpy.context.scene.collection.all_objects):
        if ob.type == 'LIGHT':
            bpy.data.objects.remove(ob)
    edge.visible_camera = False
    white = bpy.data.materials.new('white')
    white.use_nodes = True
    p = white.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.8, 0.8, 0.8, 1)
    p.inputs['Roughness'].default_value = 1.0
    p.inputs['Specular IOR Level'].default_value = 0.0
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -(THICK + FLOOR) / 100))
    bpy.context.object.data.materials.append(white)
    sun((KEY[0], 22, (1, 1, 1), 2.4))
    room([], (0.55, 0.55, 0.55))
    under = render(exr, max(SAMPLES // 2, 32))[..., 0]
    bpy.context.scene.collection.objects.unlink(edge)
    bpy.context.scene.collection.objects.unlink(rest)
    clear = render(exr, 16)[..., 0]
    shade = 1 - np.clip(under / np.maximum(clear, 1e-4), 0, 1)
    shade *= np.clip((field.reshape(CUT_H, 2, CUT_W, 2).mean(axis=(1, 3)) + WIDE) / 6.0, 0, 1)  # only in the cut
    np.save(os.path.join(OUT, f'cut{n}.npy'),
            np.dstack([colour, cover, shade, gleam]).astype(np.float32))


begun = time.time()
for n in ONLY:
    cut(n)
    print('MILLED', n, round(time.time() - begun), flush=True)
