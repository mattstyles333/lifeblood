"""blender -b --factory-startup -P tools/window_street.py -- OUT [--samples N] [--percent P]

The street seen from Window's sill, at night and on an overcast morning: wet asphalt, a far pavement with lamp posts and
bare trees, houses with a few lit windows. All of it is modelled here; nothing is downloaded. Writes linear RGBA arrays
(OUT/<sky>_<layer>.npy, top row first) for tools/window_pack.py, which blurs them as a lens would.

The camera is level, 5 m up, its picture shifted so the horizon lies at screen row HORIZON of a 1080 x 2340 window; the
render covers the window from (LEFT, TOP), WIDE x HIGH."""
import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[0])
SAMPLES = int(ARGS[ARGS.index('--samples') + 1]) if '--samples' in ARGS else 64
PERCENT = int(ARGS[ARGS.index('--percent') + 1]) if '--percent' in ARGS else 100

LEFT, TOP, WIDE, HIGH = -90, -90, 1260, 1350
FOCAL, HORIZON, EYE = 1484.0, 440.0, 5.0
SODIUM = (1.0, 0.50, 0.17)
WARM = (1.0, 0.62, 0.30)

rng = random.Random(7)
DARK = []  # the dark panes across the street, screen rects: rooms an agent can light


def x_at(sx, far):
    """World x of screen column `sx` at distance `far`."""
    return (sx - 540.0) / FOCAL * far


def z_at(sy, far):
    return EYE - (sy - HORIZON) / FOCAL * far


def material(name, colour, rough=0.6, spec=0.5, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Specular IOR Level'].default_value = spec
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = strength
    return m


def noisy(m, socket, scale, low, high, stretch=(1, 1, 1), detail=4.0):
    """Drives an input of the material's BSDF with noise between `low` and `high` (numbers or colours)."""
    t = m.node_tree
    at = t.nodes.new('ShaderNodeTexCoord')
    mapped = t.nodes.new('ShaderNodeMapping')
    mapped.inputs['Scale'].default_value = stretch
    noise = t.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = detail
    ramp = t.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.40
    ramp.color_ramp.elements[1].position = 0.62
    for e, v in zip(ramp.color_ramp.elements, (low, high)):
        e.color = (*v, 1) if isinstance(v, tuple) else (v, v, v, 1)
    t.links.new(at.outputs['Object'], mapped.inputs['Vector'])
    t.links.new(mapped.outputs['Vector'], noise.inputs['Vector'])
    t.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    t.links.new(ramp.outputs['Color'], t.nodes['Principled BSDF'].inputs[socket])


def bump(m, scale, distance, strength=0.6):
    t = m.node_tree
    at = t.nodes.new('ShaderNodeTexCoord')
    noise = t.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = 6.0
    b = t.nodes.new('ShaderNodeBump')
    b.inputs['Distance'].default_value = distance
    b.inputs['Strength'].default_value = strength
    t.links.new(at.outputs['Object'], noise.inputs['Vector'])
    t.links.new(noise.outputs['Fac'], b.inputs['Height'])
    t.links.new(b.outputs['Normal'], t.nodes['Principled BSDF'].inputs['Normal'])


def mesh(name, verts, faces, m, into):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    into.objects.link(o)
    return o


def box(name, x, y, z, w, d, h, m, into):
    """Centred on x, y; standing on z."""
    a, b, c, e = x - w / 2, x + w / 2, y - d / 2, y + d / 2
    v = [(a, c, z), (b, c, z), (b, e, z), (a, e, z), (a, c, z + h), (b, c, z + h), (b, e, z + h), (a, e, z + h)]
    f = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return mesh(name, v, f, m, into)


def tube(points, radii, m, into, sides=4):
    cu = bpy.data.curves.new('tube', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 1.0
    cu.bevel_resolution = sides
    cu.use_fill_caps = True
    s = cu.splines.new('POLY')
    s.points.add(len(points) - 1)
    for p, at, r in zip(s.points, points, radii):
        p.co = (*at, 1)
        p.radius = r
    cu.materials.append(m)
    o = bpy.data.objects.new('tube', cu)
    into.objects.link(o)
    return o


def branch(at, way, length, radius, depth, m, into):
    """A limb that wanders, thins and forks. Winter trees: many fine twigs, none alike."""
    points, radii = [at], [radius]
    steps = 5
    p, d = Vector(at), Vector(way).normalized()
    for i in range(1, steps + 1):
        d = (d + Vector((rng.uniform(-.28, .28), rng.uniform(-.2, .2), rng.uniform(-.16, .26)))).normalized()
        p = p + d * (length / steps)
        r = radius * (1.0 - 0.45 * i / steps)
        points.append(tuple(p))
        radii.append(r)
        if depth > 0 and i >= 2 and rng.random() < 0.55:
            side = Vector((rng.uniform(-1, 1), rng.uniform(-.6, .6), rng.uniform(-.2, .9))).normalized()
            branch(tuple(p), (d * 0.5 + side).normalized(), length * rng.uniform(.45, .68), r * rng.uniform(.45, .62),
                   depth - 1, m, into)
    tube(points, radii, m, into, sides=2 if radius < 0.03 else 4)
    if depth > 0:
        for _ in range(2):
            side = Vector((rng.uniform(-1, 1), rng.uniform(-.6, .6), rng.uniform(-.1, .8))).normalized()
            branch(tuple(p), (d * 0.7 + side * 0.8).normalized(), length * rng.uniform(.6, .76), radii[-1] * 0.75,
                   depth - 1, m, into)


def tree(x, y, fork, thick, into, m, depth=5):
    base = (x, y, 0)
    top = (x + rng.uniform(-.2, .2), y, fork)
    tube([base, ((x + top[0]) / 2 + rng.uniform(-.08, .08), y, fork / 2), top], [thick * 1.25, thick, thick * .9], m, into)
    for k in range(3):
        branch(top, (rng.uniform(-.9, .9), rng.uniform(-.4, .4), rng.uniform(.5, 1.2)), rng.uniform(1.7, 2.5),
               thick * rng.uniform(.42, .6), depth - 1, m, into)


def light(kind, at, colour, energy, into, size=0.15, shape=None):
    d = bpy.data.lights.new('light', kind)
    d.color = colour
    d.energy = energy
    if kind == 'POINT':
        d.shadow_soft_size = size
    if kind == 'AREA':
        d.size = size
    o = bpy.data.objects.new('light', d)
    o.location = at
    into.objects.link(o)
    return o


def lamp(sx, sy, far, watts, into, lights, iron):
    """A post with a lantern whose glow shows at screen (sx, sy)."""
    x, z = x_at(sx, far), z_at(sy, far)
    tube([(x, far + .12, 0), (x, far + .12, z + .28)], [.075, .055], iron, into)
    box('cap', x, far + .1, z + .16, .46, .46, .1, iron, into)
    glass = material('lamp', (0, 0, 0), 1.0, 0.0, SODIUM, 55.0 * LAMPS)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=.13, location=(x, far - .02, z))
    ball = bpy.context.object
    ball.data.materials.append(glass)
    for c in ball.users_collection:
        c.objects.unlink(ball)
    into.objects.link(ball)
    ball.visible_shadow = False
    light('POINT', (x, far - .35, z - .05), SODIUM, watts * LAMPS, lights, .12)


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def build(day):
    global LAMPS
    rng.seed(7)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    far_things, near_things, lights = collection('far'), collection('near'), collection('lights')
    LAMPS = 0.0 if day else 1.0

    asphalt = material('asphalt', (.012, .012, .013), .2, 0.5)
    noisy(asphalt, 'Roughness', 0.9, 0.03, 0.34, (0.6, 1.4, 1))
    bump(asphalt, 9.0, 0.012)
    paving = material('paving', (.03, .028, .026), .3, 0.5)
    noisy(paving, 'Roughness', 1.6, 0.05, 0.45)
    bump(paving, 14.0, 0.008)
    kerb = material('kerb', (.06, .058, .055), .35)
    iron = material('iron', (.012, .012, .012), .45, 0.4)
    bark = material('bark', (.016, .013, .011), .8, 0.25)
    brick = material('brick', (.045, .022, .014), .85, 0.2)
    noisy(brick, 'Base Color', 7.0, (.030, .016, .011), (.070, .034, .022))
    render_wall = material('render', (.085, .078, .066), .85, 0.2)
    slate = material('slate', (.014, .015, .018), .35, 0.5)
    stone = material('stone', (.12, .11, .095), .7, 0.3)
    paint = material('paint', (.13, .125, .115), .5, 0.4)
    dark_glass = material('dark_glass', (.004, .005, .007), .08, 0.6)

    mesh('road', [(-60, -5, 0), (60, -5, 0), (60, 140, 0), (-60, 140, 0)], [(0, 1, 2, 3)], asphalt, far_things)
    box('kerb', 0, 24.6, 0, 120, .3, .14, kerb, far_things)
    box('pavement', 0, 28.0, 0, 120, 6.6, .12, paving, far_things)
    box('wall', 0, 30.9, 0, 120, .25, .85, brick, far_things)
    box('coping', 0, 30.9, .85, 120, .36, .09, stone, far_things)

    # Houses across the street: a terrace, its fronts at HOUSE, uneven in height and colour.
    HOUSE = 34.0
    x = -26.0
    i = 0
    while x < 26.0:
        w = rng.uniform(4.6, 6.4)
        h = rng.uniform(5.4, 6.8)
        wall = render_wall if i % 3 == 1 else brick
        cx = x + w / 2
        box('house', cx, HOUSE + 3, 0, w - .06, 6, h, wall, far_things)
        # roof: two slopes and a chimney
        a, b = x, x + w
        mesh('roof', [(a, HOUSE - .3, h), (b, HOUSE - .3, h), (b, HOUSE + 3, h + 2.1), (a, HOUSE + 3, h + 2.1),
                      (a, HOUSE + 6.3, h), (b, HOUSE + 6.3, h)], [(0, 1, 2, 3), (3, 2, 5, 4)], slate, far_things)
        box('chimney', x + .5, HOUSE + 2.6, h, .7, .9, 2.9, brick, far_things)
        for k in range(2):
            box('pot', x + .32 + .36 * k, HOUSE + 2.6, h + 2.9, .18, .18, .4, brick, far_things)
        box('gutter', cx, HOUSE - .28, h - .08, w - .06, .12, .12, iron, far_things)
        tube([(a + .12, HOUSE - .08, h), (a + .12, HOUSE - .08, 0)], [.05, .05], iron, far_things)
        for row, z in enumerate((1.0, 3.6)):
            for k in range(2):
                wx = x + w * (.27 + .46 * k)
                if row == 0 and k == (i % 2):
                    box('door', wx, HOUSE - .02, 0, 1.0, .1, 2.2, material('door', (.02, .016, .014), .4), far_things)
                    continue
                sx, sw = 540 + (wx - .57) * FOCAL / (HOUSE - .13), 1.14 * FOCAL / (HOUSE - .13)
                sy = HORIZON + (EYE - z - 1.42) * FOCAL / (HOUSE - .13)
                if not day and 0 < sx < 1080 - sw:
                    DARK.append((round(sx, 1), round(sy, 1), round(sw, 1), round(1.34 * FOCAL / (HOUSE - .13), 1)))
                box('frame', wx, HOUSE - .03, z, 1.3, .12, 1.5, paint, far_things)
                box('sill', wx, HOUSE - .1, z - .1, 1.45, .22, .1, stone, far_things)
                box('pane', wx, HOUSE - .1, z + .08, 1.14, .06, 1.34, dark_glass, far_things)
                box('mullion', wx, HOUSE - .14, z + .08, .07, .04, 1.34, paint, far_things)
                box('transom', wx, HOUSE - .14, z + .98, 1.14, .04, .07, paint, far_things)
        x += w
        i += 1
    # Lit rooms: few, dim, not alike. (screen column, floor, strength)
    for sx, row, strength in ((236, 1, .7), (872, 1, .45), (1020, 0, .55), (40, 0, .25), (410, 0, .4), (640, 1, .22), (770, 0, .65)):
        if day:
            break
        wx = x_at(sx, HOUSE)
        z = (1.0, 3.6)[row]
        lit = material('lit', (0, 0, 0), 1.0, 0.0, WARM, strength)
        noisy(lit, 'Emission Strength', 1.7, strength * .25, strength * 1.3, detail=1.0)
        box('room', wx, HOUSE - .16, z + .1, 1.08, .02, 1.3, lit, far_things)
        box('curtain', wx - .34, HOUSE - .18, z + .1, .36, .02, 1.3, material('curtain', (.05, .02, .01), .9, 0, WARM, strength * .12), far_things)
        box('bar', wx, HOUSE - .2, z + .1, .07, .02, 1.3, iron, far_things)
        box('bar', wx, HOUSE - .2, z + .98, 1.08, .02, .08, iron, far_things)

    # A parked car on the far side, dark, with what the lamps pick out of it.
    body = material('car', (.012, .013, .016), .18, 0.6)
    cx, cy = x_at(330, 23.0), 23.0
    for part, z, w, h, d in (('low', .34, 4.1, .56, 1.7), ('cabin', .9, 2.2, .5, 1.55)):
        o = box(part, cx - (.2 if part == 'cabin' else 0), cy, z, w, d, h, body if part == 'low' else dark_glass, far_things)
        bevel = o.modifiers.new('b', 'BEVEL')
        bevel.width = .28 if part == 'low' else .34
        bevel.segments = 4
        for p in o.data.polygons:
            p.use_smooth = True
    for side in (-1.35, 1.35):
        tube([(cx + side, cy - .9, .34), (cx + side, cy - .66, .34)], [.34, .34], iron, far_things, sides=8)

    # Far trees behind the wall and down the street.
    for sx, far in ((60, 32.5), (500, 33.0), (760, 32.4), (1100, 33.0)):
        tree(x_at(sx, far), far, rng.uniform(2.0, 2.8), .13, far_things, bark, 4)
    # Railings on the low wall.
    px = -18.0
    while px < 18.0:
        tube([(px, 30.9, .9), (px, 30.9, 1.45)], [.018, .018], iron, far_things, sides=1)
        px += .16
    tube([(-18, 30.9, 1.4), (18, 30.9, 1.4)], [.028, .028], iron, far_things, sides=1)

    # Near layer: the pavement's trees and lamps.
    tree(x_at(70, 26.0), 26.0, 2.9, .2, near_things, bark, 5)
    tree(x_at(800, 27.5), 27.5, 3.3, .17, near_things, bark, 5)
    lamp(398, 462, 26.0, 520.0, near_things, lights, iron)
    lamp(942, 392, 27.0, 420.0, near_things, lights, iron)
    # Lamps further off, along the side of the houses, and one out of the picture that rims the trees.
    for sx, sy, far, watts in ((664, 548, 58.0, 500.0), (168, 556, 32.0, 90.0), (1120, 500, 33.0, 200.0),
                              (306, 640, 31.8, 40.0), (712, 668, 31.6, 30.0), (556, 596, 33.0, 45.0)):
        lamp(sx, sy, far, watts, far_things, lights, iron)

    world = bpy.data.worlds.new('sky')
    world.use_nodes = True
    t = world.node_tree
    bg = t.nodes['Background']
    at = t.nodes.new('ShaderNodeTexCoord')
    mapped = t.nodes.new('ShaderNodeMapping')
    mapped.inputs['Scale'].default_value = (1.2, 1.2, 4.0)
    noise = t.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1.6
    noise.inputs['Detail'].default_value = 7.0
    ramp = t.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.36
    ramp.color_ramp.elements[1].position = 0.68
    # night: cloud with the town's glow under it, barely; day: a low grey-blue overcast
    low, high = ((.20, .27, .37), (.55, .66, .80)) if day else ((.0022, .0020, .0019), (.0085, .0068, .0055))
    ramp.color_ramp.elements[0].color = (*low, 1)
    ramp.color_ramp.elements[1].color = (*high, 1)
    t.links.new(at.outputs['Generated'], mapped.inputs['Vector'])
    t.links.new(mapped.outputs['Vector'], noise.inputs['Vector'])
    t.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    t.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bpy.context.scene.world = world

    cam = bpy.data.cameras.new('cam')
    cam.sensor_fit = 'HORIZONTAL'
    cam.sensor_width = 36
    cam.lens = 36 * FOCAL / WIDE
    cam.shift_x = (LEFT + WIDE / 2 - 540.0) / WIDE
    cam.shift_y = (HORIZON - (TOP + HIGH / 2)) / WIDE
    o = bpy.data.objects.new('cam', cam)
    o.location = (0, 0, EYE)
    o.rotation_euler = (math.pi / 2, 0, 0)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.scene.camera = o


def render(name, hidden):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = SAMPLES
    s.cycles.use_denoising = True
    s.cycles.sample_clamp_indirect = 4.0
    s.cycles.max_bounces = 5
    s.render.threads_mode = 'FIXED'
    s.render.threads = 24
    s.render.resolution_x, s.render.resolution_y = WIDE, HIGH
    s.render.resolution_percentage = PERCENT
    s.render.film_transparent = name.endswith('near')
    s.view_settings.view_transform = 'Raw'
    s.render.image_settings.file_format = 'OPEN_EXR'
    s.render.image_settings.color_mode = 'RGBA'
    s.render.image_settings.color_depth = '32'
    for c in s.collection.children:
        c.hide_render = c.name in hidden
    path = OUT / f'{name}.exr'
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(path))
    img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    np.save(OUT / f'{name}.npy', px.reshape(h, w, 4)[::-1])
    bpy.data.images.remove(img)
    path.unlink()


OUT.mkdir(parents=True, exist_ok=True)
for day, sky in ((False, 'night'), (True, 'day')):
    if '--night-only' in ARGS and day:
        continue
    build(day)
    render(f'{sky}_far', {'near'})
    render(f'{sky}_near', {'far'})
(OUT / 'windows.json').write_text(json.dumps(DARK))
