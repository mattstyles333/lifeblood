"""Path-traces the Inside board (board.py) into flat layers, one .npy each, for pack.py.

    nice -n 10 blender -b --factory-startup -P bake.py -- OUT_DIR [--samples 40] [--only a,b] [--scale 1]

Layers: albedo (the surface's own colour), geo (height, normal x, normal y), seen (which pixels show a signal trace),
and for each mode three lights rendered white, so the shader can move and tint them: base (the soft room), a (the lamp
raking from the upper left), b (from the right). gold_* are the same three with the plating where the time stands.
Also writes traces.json: the signal traces, in art pixels.
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]


def arg(name, default):
    return args[args.index(name) + 1] if name in args else default


SAMPLES = int(arg('--samples', 40))
ONLY = arg('--only', '').split(',') if '--only' in args else None
SCALE = float(arg('--scale', 1))
os.makedirs(OUT, exist_ok=True)

DISTANCE = 220.0  # mm from the camera to the mask: a long macro lens, straight down

# (toward the light: x right, y up, z to the eye; angular size in degrees; strength)
LIGHTS = {
    'dark': {
        'base': ([((-0.45, 0.50, 0.74), 40, 0.30)], 0.008,
                 [((-0.30, 0.36, 0.88), 0.90, 0.80), ((0.45, -0.40, 0.80), 0.93, 0.18), ((0.1, 0.9, 0.42), 0.9, 0.45)]),
        'a': ([((-0.72, 0.62, 0.31), 4, 4.8)], 0.0, []),
        'b': ([((0.90, -0.12, 0.36), 4, 1.7)], 0.0, []),
    },
    'day': {
        'base': ([((-0.15, 0.55, 0.82), 70, 1.1)], 0.10,
                 [((-0.3, 0.45, 0.84), 0.84, 1.0), ((0.5, -0.35, 0.8), 0.92, 0.4), ((0.0, 0.95, 0.3), 0.8, 0.9)]),
        'a': ([((-0.55, 0.50, 0.66), 18, 2.8)], 0.0, []),
        'b': ([((0.80, 0.35, 0.50), 26, 2.2)], 0.0, []),
    },
}


def scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.render.threads_mode = 'FIXED'
    s.render.threads = 24
    s.render.film_transparent = True
    s.cycles.sample_clamp_indirect = 4.0
    s.cycles.max_bounces = 5
    s.render.resolution_x, s.render.resolution_y = int(board.ART_W * SCALE), int(board.ART_H * SCALE)
    s.world = bpy.data.worlds.new('w')
    s.world.use_nodes = True
    cam = bpy.data.cameras.new('c')
    cam.sensor_fit = 'VERTICAL'
    cam.sensor_height = board.ART_H / board.PX / board.ZOOM
    cam.lens = DISTANCE
    cam.clip_start, cam.clip_end = 10, 1000
    cam.dof.use_dof = True
    cam.dof.focus_distance = DISTANCE - 0.35
    cam.dof.aperture_fstop = DISTANCE / 1000 / (2 * 3.2)  # a 3.2 mm lens radius: tall parts just soft
    ob = bpy.data.objects.new('c', cam)
    s.collection.objects.link(ob)
    centre = board.mm(board.WIN[0] + board.ART_W / 2 / board.ZOOM, board.WIN[1] + board.ART_H / 2 / board.ZOOM)
    ob.location = (*centre, DISTANCE)
    s.camera = ob
    return s


def lights(s, mode, part):
    suns, room, boards = LIGHTS[mode][part]
    for toward, angle, strength in suns:
        sun = bpy.data.lights.new('s', 'SUN')
        sun.angle = math.radians(angle)
        sun.energy = strength
        ob = bpy.data.objects.new('s', sun)
        ob.rotation_euler = Vector(toward).normalized().to_track_quat('Z', 'Y').to_euler()
        s.collection.objects.link(ob)
    nt = s.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    geo = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 5.0
    noise.inputs['Detail'].default_value = 5
    nt.links.new(geo.outputs['Generated'], noise.inputs['Vector'])
    total = None
    for toward, edge, strength in boards:
        dot = nt.nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(geo.outputs['Generated'], dot.inputs[0])
        dot.inputs[1].default_value = Vector(toward).normalized()
        step = nt.nodes.new('ShaderNodeMapRange')
        step.interpolation_type = 'SMOOTHSTEP'
        step.inputs['From Min'].default_value = edge
        step.inputs['From Max'].default_value = min(edge + 0.09, 1.0)
        step.inputs['To Max'].default_value = strength
        nt.links.new(dot.outputs['Value'], step.inputs['Value'])
        add = nt.nodes.new('ShaderNodeMath')
        nt.links.new(step.outputs['Result'], add.inputs[0])
        if total is None:
            add.inputs[1].default_value = room
        else:
            nt.links.new(total, add.inputs[1])
        total = add.outputs[0]
    if total is None:
        bg.inputs['Color'].default_value = (room, room, room, 1)
    else:  # an uneven room, so flat metal mirrors something with shape
        mix = nt.nodes.new('ShaderNodeMath')
        mix.operation = 'MULTIPLY'
        span = nt.nodes.new('ShaderNodeMapRange')
        span.inputs['From Min'].default_value, span.inputs['From Max'].default_value = 0.3, 0.7
        span.inputs['To Min'].default_value, span.inputs['To Max'].default_value = 0.35, 1.5
        nt.links.new(noise.outputs['Fac'], span.inputs['Value'])
        nt.links.new(total, mix.inputs[0])
        nt.links.new(span.outputs['Result'], mix.inputs[1])
        nt.links.new(mix.outputs[0], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs['Surface'])


def override(kind):
    """Every material becomes an emission of the map asked for."""
    for mat in bpy.data.materials:
        nt = mat.node_tree
        p = nt.nodes.get('Principled BSDF') if nt else None
        if p is None:
            continue
        out = nt.nodes['Material Output']
        e = nt.nodes.new('ShaderNodeEmission')
        if kind == 'albedo':
            src = p.inputs['Base Color']
            if src.links:
                nt.links.new(src.links[0].from_socket, e.inputs['Color'])
            else:
                e.inputs['Color'].default_value = src.default_value
        elif kind == 'black':
            e.inputs['Color'].default_value = (0, 0, 0, 1)
        else:
            g = nt.nodes.new('ShaderNodeNewGeometry')
            normal = p.inputs['Normal'].links[0].from_socket if p.inputs['Normal'].links else g.outputs['Normal']
            n = nt.nodes.new('ShaderNodeSeparateXYZ')
            nt.links.new(normal, n.inputs[0])
            z = nt.nodes.new('ShaderNodeSeparateXYZ')
            nt.links.new(g.outputs['Position'], z.inputs[0])
            c = nt.nodes.new('ShaderNodeCombineXYZ')
            for i, (src, scale, add) in enumerate(((z.outputs['Z'], 0.25, 0.0), (n.outputs['X'], 0.5, 0.5),
                                                    (n.outputs['Y'], 0.5, 0.5))):
                m = nt.nodes.new('ShaderNodeMath')
                m.operation = 'MULTIPLY_ADD'
                nt.links.new(src, m.inputs[0])
                m.inputs[1].default_value, m.inputs[2].default_value = scale, add
                nt.links.new(m.outputs[0], c.inputs[i])
            nt.links.new(c.outputs[0], e.inputs['Color'])
        nt.links.new(e.outputs[0], out.inputs['Surface'])


def render(s, name, samples, denoise, crop=None):
    s.cycles.samples = samples
    s.cycles.use_denoising = denoise
    s.render.use_border = s.render.use_crop_to_border = crop is not None
    if crop:
        s.render.border_min_x, s.render.border_max_x = 0, 1
        s.render.border_min_y, s.render.border_max_y = 1 - crop[1] / board.ART_H, 1 - crop[0] / board.ART_H
    path = os.path.join(OUT, name + '.exr')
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
    np.save(os.path.join(OUT, name + '.npy'), px.astype(np.float16))


def wanted(name):
    return ONLY is None or any(name == o or name.startswith(o + '_') for o in ONLY)


def main():
    begun = time.time()

    def done(name):
        print('BAKED', name, round(time.time() - begun), flush=True)

    for name in ('albedo', 'geo', 'seen'):
        if not wanted(name):
            continue
        s = scene()
        b = board.build()
        s.world.node_tree.nodes['Background'].inputs['Color'].default_value = (0, 0, 0, 1)
        if name == 'seen':
            override('black')
            white = bpy.data.materials.new('white')
            white.use_nodes = True
            nt = white.node_tree
            e = nt.nodes.new('ShaderNodeEmission')
            nt.links.new(e.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
            for _, pts in b.signals:
                board.ribbon([(*board.mm(*p), 0) for p in pts], 4.6 / board.PX, 0.0135, white)
        else:
            override('albedo' if name == 'albedo' else 'geo')
        render(s, name, 24, False)
        done(name)
        with open(os.path.join(OUT, 'traces.json'), 'w') as f:
            json.dump(b.signals, f)
    for gold in (False, True):
        for mode in ('dark', 'day'):
            for part in ('base', 'a', 'b'):
                name = f'{"gold_" if gold else ""}{mode}_{part}'
                if not wanted(name):
                    continue
                s = scene()
                board.build(gold_time=gold)
                lights(s, mode, part)
                render(s, name, SAMPLES, True, board.GOLD_ROWS if gold else None)
                done(name)


main()
