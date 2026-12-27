"""The drops of Dew web: real water (IOR 1.333) path traced, hanging on their thread, each in a slightly different
pendant shape and each seeing a slightly different morning. Written as one 1024 x 384 sheet (8 x 3 cells of 128) a
layer, straight alpha:
    body.png      what a drop shows of the dark field round it            body_day.png   the same against mist
    glint0..2.png the low sun alone, from three angles (tilt moves the light between them)
blender -b --factory-startup -P tools/web_drops.py -- OUT [--samples 96]
Variant v (0..23): thread angle bin v % 6, shape v // 6."""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(args[0])
OUT.mkdir(parents=True, exist_ok=True)
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 128
CELL, COLS, ROWS = 128, 8, 3
# The cell is this many drop radii wide: the shader's quad must match.
SPAN = 2.6
# Thread directions, degrees from level (y up), one per bin.
ANGLES = [0.0, 30.0, 60.0, 90.0, 120.0, 150.0]


# ---- the morning, as an equirectangular picture ------------------------------------------------------------------
# Directions: x right, y away from the camera (behind the web), z up.

def vec(az, el):
    """az: 0 straight ahead (behind the drop), positive to the right; el up. Degrees."""
    a, e = math.radians(az), math.radians(el)
    return np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])


W, H = 1024, 512
_u = (np.arange(W) + 0.5) / W
_v = (np.arange(H) + 0.5) / H
_U, _V = np.meshgrid(_u, _v)
# Blender's equirectangular: u = -atan2(y, x) / 2pi + 0.5, v (from the foot) = asin(z) / pi + 0.5
_phi = (0.5 - _U) * 2 * math.pi
_el = (0.5 - _V) * math.pi  # row 0 is the top
DIRS = np.stack([np.cos(_el) * np.cos(_phi), np.cos(_el) * np.sin(_phi), np.sin(_el)], -1)


def lobe(az, el, wide, tall=None, roll=0.0):
    """A soft spot, `wide` x `tall` degrees, turned by `roll`."""
    d = vec(az, el)
    tall = tall or wide
    right = np.cross(d, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    a = np.degrees(np.arctan2(DIRS @ right, DIRS @ d))
    b = np.degrees(np.arcsin(np.clip(DIRS @ up, -1, 1)))
    c, n = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    a, b = a * c - b * n, a * n + b * c
    return np.exp(-((a / wide) ** 2 + (b / tall) ** 2))


def save_hdr(path, rgb):
    """Radiance RGBE, no run lengths."""
    m = np.maximum(rgb.max(-1), 1e-32)
    e = np.floor(np.log2(m)).astype(int) + 1
    scale = 256.0 / np.exp2(e)
    out = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.clip(rgb * scale[..., None], 0, 255)
    out[..., 3] = np.where(m > 1e-31, e + 128, 0)
    with open(path, 'wb') as f:
        f.write(b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n' + f'-Y {rgb.shape[0]} +X {rgb.shape[1]}\n'.encode())
        f.write(out.tobytes())


def morning(seed, day):
    g = random.Random(seed)
    if day:
        # a misty grey-green: pale above, deep below
        up = np.clip(DIRS[..., 2] * 0.9 + 0.5, 0, 1)[..., None]
        env = np.array([0.010, 0.018, 0.013]) * (1 - up) + np.array([0.16, 0.215, 0.19]) * up
    else:
        env = np.ones((H, W, 3)) * np.array([0.0030, 0.0022, 0.0016])
    env = env.copy()
    add = lambda az, el, w, t, c, roll=0.0: env.__iadd__(lobe(az, el, w, t, roll)[..., None] * np.array(c))
    # the warm field behind and above, which a drop stands on its head: the amber glow low inside it
    add(g.uniform(-22, -8), g.uniform(24, 34), 20, 11, np.array([1.0, 0.46, 0.10]) * g.uniform(0.2, 1.15))
    add(g.uniform(-30, 25), g.uniform(8, 18), 9, 5, np.array([1.0, 0.55, 0.16]) * g.uniform(0.2, 0.9))
    # lit straw: thin strands every which way, mostly below and behind
    for _ in range(26):
        az, el = g.gauss(0, 50), g.gauss(-6, 30)
        tone = g.choice([(1.0, 0.50, 0.13), (1.0, 0.66, 0.28), (0.55, 0.28, 0.07)])
        add(az, el, g.uniform(1.4, 3.2), g.uniform(7, 18), np.array(tone) * g.uniform(0.06, 0.45), g.uniform(-80, 80))
    # far dew
    for _ in range(4):
        add(g.gauss(0, 55), g.gauss(8, 30), 2.4, 2.4, np.array((0.9, 0.82, 0.62)) * g.uniform(0.2, 0.8))
    # the faint sky, broken: it lies along the top behind and in front
    sky = np.array([0.20, 0.25, 0.34]) if not day else np.array([0.5, 0.58, 0.55])
    add(g.uniform(-40, 40), g.uniform(-48, -36), 40, 14, sky * 0.55)  # seen through, it lands at the drop's top
    add(g.uniform(-55, -25), g.uniform(48, 62), 26, 12, sky * 1.2)   # mirrored on the skin
    return env


def sun_only(kind):
    """The low sun behind and to the left, and what of it a drop throws back. Three places for three tilts."""
    shift = (-14.0, 0.0, 14.0)[kind]
    env = np.zeros((H, W, 3))
    warm = np.array([1.0, 0.62, 0.24])
    # far round to the left and a little behind: the bright rim on the sun's side
    env += lobe(-128 + shift, 12 - shift * 0.4, 20, 34)[..., None] * warm * 5.0
    # beside and above the lens, left: the one tiny hard glint on the skin
    env += lobe(-118 + shift * 1.6, 46 + shift * 0.5, 3.2)[..., None] * np.array([1.0, 0.9, 0.72]) * 180.0
    # through the drop: comes out low, gathered
    env += lobe(-30 + shift, 38 + shift * 0.3, 5.5)[..., None] * warm * 26.0
    return env


# ---- the drop -----------------------------------------------------------------------------------------------------

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def water_material():
    m = bpy.data.materials.new('water')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    glass = nt.nodes.new('ShaderNodeBsdfGlass')
    glass.inputs['IOR'].default_value = 1.333
    glass.inputs['Roughness'].default_value = 0.0
    glass.inputs['Color'].default_value = (1, 1, 1, 1)
    nt.links.new(glass.outputs[0], out.inputs['Surface'])
    return m


def silk_material():
    m = bpy.data.materials.new('silk')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (1.0, 0.72, 0.44, 1)
    e.inputs['Strength'].default_value = 0.18
    nt.links.new(e.outputs[0], out.inputs['Surface'])
    return m


water, silk = water_material(), silk_material()


def make_drop(shape, rng):
    """A drop of radius about 1: small ones round, heavier ones drawn down, never quite regular."""
    heavy = (0.03, 0.12, 0.24, 0.38)[shape] * rng.uniform(0.8, 1.15)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=1.0)
    ob = bpy.context.object
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    x, y, z = co[:, 0].copy(), co[:, 1].copy(), co[:, 2].copy()
    low = np.clip(-z, 0, 1)
    z = z - heavy * low ** 2 * 0.9          # sags
    wide = 1.0 - heavy * 0.55 * np.clip(z, 0, 1) ** 1.5 + heavy * 0.18 * low
    x, y = x * wide, y * wide
    p1, p2 = rng.uniform(0, 6.3), rng.uniform(0, 6.3)
    a = np.arctan2(z, x)
    bump = 1.0 + 0.018 * np.sin(2 * a + p1) + 0.010 * np.sin(3 * a + p2)
    x, z = x * bump * rng.uniform(0.96, 1.03), z * bump
    co = np.stack([x, y, z], 1)
    # kept the same height in its cell
    co[:, 2] += heavy * 0.35
    co /= 1.0 + heavy * 0.25
    me.vertices.foreach_set('co', co.ravel())
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(water)
    return ob


def make_thread(angle, rng):
    a = math.radians(angle)
    d = Vector((math.cos(a), 0, math.sin(a)))
    lift = Vector((0, 0, rng.uniform(0.2, 0.42))) if abs(math.cos(a)) > 0.4 else Vector((rng.uniform(-0.2, 0.2), 0, 0))
    curve = bpy.data.curves.new('t', 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = 0.016
    sp = curve.splines.new('POLY')
    sp.points.add(2)
    for i, p in enumerate((lift - d * 2.4 - Vector((0, 0, 0.05)), lift, lift + d * 2.4 - Vector((0, 0, 0.05)))):
        sp.points[i].co = (*p, 1)
    ob = bpy.data.objects.new('thread', curve)
    ob.data.materials.append(silk)
    scene.collection.objects.link(ob)
    return ob


cam_data = bpy.data.cameras.new('cam')
cam_data.type = 'ORTHO'
cam_data.ortho_scale = SPAN
cam = bpy.data.objects.new('cam', cam_data)
cam.location = (0.0, -10.0, 0.0)
cam.rotation_euler = (math.radians(90), 0.0, 0.0)
scene.collection.objects.link(cam)
scene.camera = cam

world = bpy.data.worlds.new('w')
scene.world = world
world.use_nodes = True
tex = world.node_tree.nodes.new('ShaderNodeTexEnvironment')
world.node_tree.links.new(tex.outputs['Color'], world.node_tree.nodes['Background'].inputs['Color'])

scene.render.engine = 'CYCLES'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.cycles.filter_width = 1.2
scene.cycles.sample_clamp_indirect = 0.0
scene.cycles.max_bounces = 10
scene.cycles.transmission_bounces = 10
scene.cycles.glossy_bounces = 8
scene.render.film_transparent = True
scene.cycles.film_transparent_glass = False
scene.render.resolution_x = scene.render.resolution_y = CELL
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'Standard'
scene.render.threads_mode = 'FIXED'
scene.render.threads = 16

LAYERS = ['body', 'body_day', 'glint0', 'glint1', 'glint2']
sheets = {n: np.zeros((ROWS * CELL, COLS * CELL, 4), np.float32) for n in LAYERS}
suns = [sun_only(k) for k in range(3)]
tmp = OUT / 'cell'
for v in range(COLS * ROWS):
    rng = random.Random(500 + v)
    # sizes are mixed over the angle bins: four shapes for each of six angles
    ob = make_drop(v // 6, rng)
    th = make_thread(ANGLES[v % 6] + rng.uniform(-6, 6), rng)
    for name in LAYERS:
        if name.startswith('body'):
            env = morning(40 + v, name.endswith('day'))
            th.hide_render = False
        else:
            env = suns[int(name[-1])]
            th.hide_render = True
        save_hdr(tmp.with_suffix('.hdr'), env)
        img = bpy.data.images.load(str(tmp.with_suffix('.hdr')))
        tex.image = img
        scene.render.filepath = str(tmp.with_suffix('.png'))
        bpy.ops.render.render(write_still=True)
        out = bpy.data.images.load(str(tmp.with_suffix('.png')))
        px = np.empty(CELL * CELL * 4, np.float32)
        out.pixels.foreach_get(px)
        px = px.reshape(CELL, CELL, 4)[::-1]
        r, c = v // COLS, v % COLS
        sheets[name][r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = px
        bpy.data.images.remove(out)
        bpy.data.images.remove(img)
    bpy.data.objects.remove(ob)
    bpy.data.objects.remove(th)
    print('drop', v, flush=True)

for name, sheet in sheets.items():
    img = bpy.data.images.new(name, COLS * CELL, ROWS * CELL, alpha=True)
    img.pixels.foreach_set(sheet[::-1].ravel())
    img.filepath_raw = str(OUT / f'{name}.png')
    img.file_format = 'PNG'
    img.save()
