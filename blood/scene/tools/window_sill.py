"""blender -b --factory-startup -P tools/window_sill.py -- OUT [--samples N]

Window's sill: a dark oiled board under the pane, damp, with drops standing on it, and the frame's bottom rail. All ours,
path traced; writes OUT/night_sill.npy and OUT/day_sill.npy (linear RGBA, top row first) covering the 1080 x 2340 window
from (-90, SILL_TOP), 1260 x SILL_HIGH. The camera is the street's: level, horizon at row 440, focal 1484 px. The glass
stands 1 m off and the board comes 10 cm towards us."""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[0])
SAMPLES = int(ARGS[ARGS.index('--samples') + 1]) if '--samples' in ARGS else 128
LEFT, SILL_TOP, WIDE, SILL_HIGH = -90, 1056, 1260, 224
FOCAL, HORIZON = 1484.0, 440.0
GLASS, BACK_ROW, FRONT = 1.0, 1084.0, 0.862
DROP = -(BACK_ROW - HORIZON) / FOCAL  # the board's top face below the eye, at the glass
THICK = 0.032


def x_at(sx, d):
    return (sx - 540.0) / FOCAL * d


def material(name, colour, rough, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Specular IOR Level'].default_value = spec
    return m


def wood():
    """Dark oak: long uneven grain along the board, worn and oiled, wet in patches."""
    m = material('wood', (.02, .012, .007), .3, 0.45)
    t = m.node_tree
    b = t.nodes['Principled BSDF']
    at = t.nodes.new('ShaderNodeTexCoord')

    def noise(scale, stretch, detail=6.0, distort=0.0):
        mapped = t.nodes.new('ShaderNodeMapping')
        mapped.inputs['Scale'].default_value = stretch
        n = t.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Distortion'].default_value = distort
        t.links.new(at.outputs['Object'], mapped.inputs['Vector'])
        t.links.new(mapped.outputs['Vector'], n.inputs['Vector'])
        return n.outputs['Fac']

    def ramp(source, stops):
        r = t.nodes.new('ShaderNodeValToRGB')
        els = r.color_ramp.elements
        els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
        els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1)
        for p, c in stops[1:-1]:
            e = els.new(p)
            e.color = (*c, 1)
        t.links.new(source, r.inputs['Fac'])
        return r.outputs['Color']

    grain = noise(30.0, (0.09, 1.0, 1.6), 8.0, 0.6)
    t.links.new(ramp(grain, [(.34, (.006, .003, .002)), (.47, (.030, .016, .008)), (.56, (.012, .007, .004)),
                             (.68, (.040, .022, .011))]), b.inputs['Base Color'])
    wet = noise(14.0, (1.0, 1.0, 1.0), 4.0)
    t.links.new(ramp(wet, [(.40, (.05, .05, .05)), (.50, (.18, .18, .18)), (.60, (.5, .5, .5))]), b.inputs['Roughness'])
    pores = noise(160.0, (0.12, 1.0, 1.0), 4.0)
    bumped = t.nodes.new('ShaderNodeBump')
    bumped.inputs['Distance'].default_value = 0.0007
    bumped.inputs['Strength'].default_value = 0.7
    t.links.new(pores, bumped.inputs['Height'])
    t.links.new(bumped.outputs['Normal'], b.inputs['Normal'])
    return m


def box(x0, x1, y0, y1, z0, z1, m, bevel=0.0):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new('box')
    me.from_pydata(v, [], f)
    me.materials.append(m)
    o = bpy.data.objects.new('box', me)
    bpy.context.scene.collection.objects.link(o)
    if bevel:
        mod = o.modifiers.new('b', 'BEVEL')
        mod.width, mod.segments = bevel, 5
        for p in me.polygons:
            p.use_smooth = True
    return o


def area(at, towards, colour, energy, w, h):
    d = bpy.data.lights.new('a', 'AREA')
    d.shape = 'RECTANGLE'
    d.size, d.size_y = w, h
    d.color, d.energy = colour, energy
    o = bpy.data.objects.new('a', d)
    o.location = at
    o.rotation_euler = Vector([b - a for a, b in zip(at, towards)]).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.collection.objects.link(o)
    return o


def build(day):
    rng = random.Random(11)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    board = wood()
    box(-1.2, 1.2, FRONT, GLASS + .002, DROP - THICK, DROP, board, 0.006)
    rail = material('rail', (.010, .008, .007), .32, 0.4)
    box(-1.2, 1.2, GLASS - .004, GLASS + .03, DROP - .002, DROP + .010, rail, 0.003)
    # the wall under the board takes almost nothing
    box(-1.2, 1.2, FRONT + .018, FRONT + .03, DROP - .5, DROP - THICK, material('wall', (.004, .0035, .003), .9, 0.1))

    water = material('water', (1, 1, 1), 0.02)
    b = water.node_tree.nodes['Principled BSDF']
    b.inputs['Transmission Weight'].default_value = 1.0
    b.inputs['IOR'].default_value = 1.333
    for i in range(140):
        sx = rng.uniform(-60, 1140)
        d = rng.uniform(FRONT + .007, GLASS - .012)
        r = 0.0006 + 0.0028 * rng.random() ** 3.0
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=r, location=(x_at(sx, d), d, DROP))
        o = bpy.context.object
        o.scale = (rng.uniform(.9, 1.5), rng.uniform(.8, 1.2), rng.uniform(.34, .55))
        o.data.materials.append(water)
        for p in o.data.polygons:
            p.use_smooth = True

    # light comes through the pane, low, from the street's lamps: bright bars the wet wood mirrors
    warm = (0.72, 0.82, 1.0) if day else (1.0, 0.56, 0.24)
    k = 5.0 if day else 1.0
    # round, unequal lamps at unequal heights, so that the wet wood gives soft broken patches and never a box
    # the same lamps as shaders/window.glsl's and tools/window_bokeh.py's, each where it stands and in its own colour
    amber, pale = (1.0, 0.42, 0.10), (1.0, 0.72, 0.46)
    for sx, z, power, size, tint in ((62, .045, .075, .035, warm), (170, .13, .030, .09, warm), (132, .07, .006, .02, warm),
                                     (330, .06, .030, .022, warm), (384, .10, .008, .014, amber), (716, .055, .012, .016, pale),
                                     (912, .075, .034, .022, amber), (940, .13, .016, .08, pale), (728, .09, .005, .012, warm)):
        tint = warm if day else tint
        o = area((x_at(sx, 1.0), GLASS - .001, DROP + z), (x_at(sx, .9), FRONT, DROP), tint, power * k, size, size * 1.6)
        o.data.shape = 'ELLIPSE'
    area((-.3, .5, DROP + .25), (0, FRONT, DROP - .02), (0.55, 0.62, 0.75), .05, .5, .3)
    area((0, GLASS - .002, DROP + .25), (0, FRONT, DROP), warm, (.9 if day else .045), 1.4, .3)
    world = bpy.data.worlds.new('w')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.0, .0, .0, 1)
    bpy.context.scene.world = world

    cam = bpy.data.cameras.new('cam')
    cam.sensor_fit = 'HORIZONTAL'
    cam.sensor_width = 36
    cam.lens = 36 * FOCAL / WIDE
    cam.shift_x = (LEFT + WIDE / 2 - 540.0) / WIDE
    cam.shift_y = (HORIZON - (SILL_TOP + SILL_HIGH / 2)) / WIDE
    o = bpy.data.objects.new('cam', cam)
    o.rotation_euler = (math.pi / 2, 0, 0)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.scene.camera = o


def render(name):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = SAMPLES
    s.cycles.use_denoising = True
    s.cycles.sample_clamp_indirect = 3.0
    s.render.threads_mode = 'FIXED'
    s.render.threads = 24
    s.render.resolution_x, s.render.resolution_y = WIDE, SILL_HIGH
    s.render.film_transparent = True
    s.view_settings.view_transform = 'Raw'
    s.render.image_settings.file_format = 'OPEN_EXR'
    s.render.image_settings.color_mode = 'RGBA'
    s.render.image_settings.color_depth = '32'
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
    build(day)
    render(f'{sky}_sill')
