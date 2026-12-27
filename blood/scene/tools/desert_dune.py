"""Desert's dune, built as a height field with its wind ripples as true relief and path traced in Blender 5.3.

    blender -b --factory-startup --python-exit-code 1 -P tools/desert_dune.py -- OUT_DIR [--samples 32]
        [--only evening,morning,moon,ambient] [--scale 1.0]

Writes OUT_DIR/dune_<pass>.npy (linear, rows TOP..BOTTOM of the picture, RGBA with coverage). The sand is a plain
grey with its grain; its colour and the figures' shadows are the shader's."""
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desert_scene as S

args = sys.argv[sys.argv.index('--') + 1:]
out = Path(args[0])
out.mkdir(parents=True, exist_ok=True)
opt = dict(zip(args[1::2], args[2::2]))
SAMPLES = int(opt.get('--samples', 32))
SCALE = float(opt.get('--scale', 1.0))
ONLY = opt.get('--only', 'evening,morning,moon,ambient,depth').split(',')

RNG = np.random.default_rng(7)
TABLE = RNG.random((512, 512)).astype(np.float32)


def noise(x, y, seed=0):
    """Value noise, -1..1."""
    x = x + seed * 37.17
    y = y + seed * 11.93
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = TABLE[yi & 511, xi & 511], TABLE[yi & 511, (xi + 1) & 511]
    c, d = TABLE[(yi + 1) & 511, xi & 511], TABLE[(yi + 1) & 511, (xi + 1) & 511]
    return 2 * ((a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy) - 1


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def crest_distance(x, y):
    """Signed distance to the near crest, positive on the lit side."""
    line = [(S.CREST[0][0] - 2.0, S.CREST[0][1] + 14)] + S.CREST + [(S.CREST[-1][0] + 0.3, 2.0)]
    best = np.full(x.shape, 1e9, np.float32)
    side = np.ones(x.shape, np.float32)
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        dx, dy = bx - ax, by - ay
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
        d = np.hypot(x - ax - t * dx, y - ay - t * dy)
        # walking from far to near, the lit side is on the left hand: towards +x
        cross = dx * (y - ay) - dy * (x - ax)
        closer = d < best - 1e-6
        side = np.where(closer, np.where(cross > 0, 1.0, -1.0), side)
        best = np.minimum(best, d)
    return (best * side).astype(np.float32)


def ripples(x, y, s):
    """Wind ripples: long wavy crests that fork and join, a soft windward side and a steeper lee."""
    swing = 0.13
    length = 0.058
    # the lines wander slowly; nothing here varies faster than a few wavelengths, so they stay unbroken
    warp = 0.030 * noise(x * 2.6, y * 0.85, 1) + 0.007 * noise(x * 9, y * 2.6, 2) + 0.045 * noise(x * 0.8, y * 0.28, 4)
    warp = warp - 0.030 * np.exp(-np.abs(s) / 0.3)
    re = np.zeros(x.shape, np.float32)
    im = np.zeros(x.shape, np.float32)
    # two trains of slightly different pitch: where one takes over from the other, a crest forks
    for k, (turn, scale) in enumerate(((-0.014, 1.0), (0.020, 1.13))):
        a = swing + turn
        phase = (x * np.cos(a) + y * np.sin(a) + warp) / (length * scale) * 2 * math.pi
        weight = np.clip(0.5 + 1.3 * noise(x * 1.5, y * 0.55, 5 + k), 0.02, 1.0)
        re += weight * np.cos(phase)
        im += weight * np.sin(phase)
    phi = (np.arctan2(im, re) / (2 * math.pi)) % 1.0
    body = np.where(phi < 0.64, smooth(0, 0.64, phi), smooth(0, 0.36, 1 - phi))
    strength = np.clip(np.hypot(re, im) * 1.1, 0.0, 1.0)
    size = (1.0 + 0.35 * noise(x * 1.3, y * 0.6, 8)) * (0.15 + 0.85 * strength)
    calm = smooth(0.02, 0.25, s) * (1 - 0.6 * smooth(18.0, 21.0, y)) * (1 - 0.96 * np.exp(-((y - S.FIGURE_AWAY) / 1.3) ** 2))
    return (0.0034 * body * size * calm).astype(np.float32)


def banks(x, y):
    h = np.zeros(x.shape, np.float32)
    for px in S.SLOTS:
        h += S.mound(x - S.to_world(px, S.FIGURE_AWAY), y - S.FIGURE_AWAY).astype(np.float32)
    h += S.mound((x - S.to_world(S.COLON, S.FIGURE_AWAY)) * 1.1, y - S.FIGURE_AWAY, 0.7).astype(np.float32)
    return h


def ridge(x, y):
    """The height the figures' line adds to the ground."""
    col = x * S.FOCAL / S.FIGURE_AWAY + S.W / 2
    z = S.CAM_Z - (S.ridge_row(col) - S.HORIZON) * S.FIGURE_AWAY / S.FOCAL
    return (z * smooth(8.0, 19.0, y)).astype(np.float32)


def near_height(x, y):
    s = crest_distance(x, y)
    lit = 0.03 * np.maximum(s, 0)
    r = 0.025
    lee = 0.66 * (np.sqrt(np.minimum(s, 0) ** 2 + r * r) - r)
    swell = 0.008 * noise(x * 0.8, y * 0.28, 20) * smooth(0.1, 1.0, s) + 0.004 * noise(x * 3, y * 1.2, 21) * smooth(0.05, 0.4, s)
    swell *= 1 - 0.85 * np.exp(-((y - S.FIGURE_AWAY) / 1.2) ** 2)
    back = y - (S.FIGURE_AWAY + 0.55 + 0.25 * noise(x * 1.7, 0 * y, 22))
    drop = 0.22 * (back + np.sqrt(back ** 2 + 0.05))
    h = lit - lee - drop + swell + ripples(x, y, s) + banks(x, y) + ridge(x, y)
    return h.astype(np.float32)


def far_height(x, y):
    xs = np.linspace(-14, 14, 1200)
    px = np.array([S.to_world(a, d) for a, _, d in S.FAR])
    zs = np.interp(xs, px, [S.CAM_Z - (row - S.HORIZON) * d / S.FOCAL for _, row, d in S.FAR])
    ys = np.interp(xs, px, [d for _, _, d in S.FAR])
    kernel = np.hanning(121)
    kernel /= kernel.sum()
    zs, ys = (np.convolve(np.pad(v, 60, mode='edge'), kernel, 'valid') for v in (zs, ys))
    zc = np.interp(x, xs, zs) + 0.02 * noise(x * 0.9, 0 * y, 30) + 0.008 * noise(x * 5, 0 * y, 31)
    yc = np.interp(x, xs, ys) + 1.6 * noise(x * 0.45, 0 * y, 32) + 0.5 * noise(x * 1.4, 0 * y, 37)
    s = y - yc
    soft = np.sqrt(s ** 2 + 0.04)
    wave = 0.04 * noise(x * 0.5 + 0.2 * s, s * 0.35, 38) * np.minimum(-np.minimum(s, 0) / 2, 1)
    h = zc - np.where(s < 0, 0.17 * soft, 0.45 * soft) + wave
    floor = -0.40 + 0.14 * noise(x * 0.35, y * 0.2, 33) + 0.04 * noise(x * 1.5, y * 0.5, 34)
    k = 0.3
    mix = np.clip(0.5 + 0.5 * (h - floor) / k, 0, 1)
    rip = 0.004 * np.abs(noise(x * 7 + 2 * noise(x, y, 35), y * 1.4, 36))
    return (floor + (h - floor) * mix + k * mix * (1 - mix) + rip).astype(np.float32)


def far_shade(x, y):
    px = np.array([S.to_world(a, d) for a, _, d in S.FAR])
    yc = np.interp(x, px, [d for _, _, d in S.FAR]) + 1.6 * noise(x * 0.45, 0 * y, 32) + 0.5 * noise(x * 1.4, 0 * y, 37)
    s = y - yc
    # where the pixel stands on screen
    col = x * S.FOCAL / y + S.W / 2
    down = np.clip(-s / 9.0, 0, 1)
    arete = 560 - 620 * down + 190 * np.sin(down * 5.0) + 14 * noise(y * 0.6, x * 0.3, 40)
    flank = smooth(-6, 10, arete - col)
    fade = smooth(0, 650, arete - col)
    face = flank * (0.95 - 0.55 * fade) + 0.05
    face = np.maximum(face, smooth(-0.35, -0.02, s) * 0.9)
    face = np.where(s > 0.05, 0.08, face)
    near_ground = smooth(36.0, 30.0, y)
    return face + (1 - face) * near_ground


def grid(name, us, aways, height):
    U, D = np.meshgrid(us.astype(np.float32), aways.astype(np.float32))
    X, Y = U * D / S.FOCAL, D
    Z = height(X, Y)
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3).astype(np.float32)
    ny, nx = D.shape
    ids = np.arange(nx * ny).reshape(ny, nx)
    quads = np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]], -1).reshape(-1, 4).astype(np.int32)
    mesh = bpy.data.meshes.new(name)
    n = len(quads)
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set('co', verts.ravel())
    mesh.loops.add(n * 4)
    mesh.loops.foreach_set('vertex_index', quads.ravel())
    mesh.polygons.add(n)
    mesh.polygons.foreach_set('loop_start', np.arange(0, n * 4, 4, dtype=np.int32))
    mesh.polygons.foreach_set('use_smooth', np.ones(n, bool))
    mesh.update(calc_edges=True)
    lit = mesh.attributes.new('lit', 'FLOAT', 'POINT')
    lit.data.foreach_set('value', (smooth(-0.022, -0.002, crest_distance(X, Y)) if name == 'near' else far_shade(X, Y)).ravel().astype(np.float32))
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def sand():
    mat = bpy.data.materials.new('sand')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    bsdf = nt.nodes.new('ShaderNodeBsdfDiffuse')
    far = nt.nodes.new('ShaderNodeEmission')
    end = nt.nodes.new('ShaderNodeOutputMaterial')

    def noisy(scale, detail):
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        nt.links.new(geo.outputs['Position'], n.inputs['Vector'])
        return n.outputs['Fac']

    def math_(op, a, b):
        m = nt.nodes.new('ShaderNodeMath')
        m.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                nt.links.new(v, m.inputs[i])
        return m.outputs[0]

    # broad stains of darker mineral; the grain itself is the shader's, at the screen's own sharpness
    albedo = math_('ADD', 0.52, math_('MULTIPLY', math_('SUBTRACT', noisy(2.2, 3.0), 0.5), 0.20))
    albedo = math_('ADD', albedo, math_('MULTIPLY', math_('SUBTRACT', noisy(34.0, 2.0), 0.5), 0.08))
    attr = nt.nodes.new('ShaderNodeAttribute')
    attr.attribute_name = 'lit'
    albedo = math_('MULTIPLY', albedo, attr.outputs['Fac'])
    colour = nt.nodes.new('ShaderNodeCombineColor')
    for i in range(3):
        nt.links.new(albedo, colour.inputs[i])
    nt.links.new(colour.outputs[0], bsdf.inputs['Color'])
    nt.links.new(bsdf.outputs[0], end.inputs['Surface'])
    split = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(geo.outputs['Position'], split.inputs[0])
    nt.links.new(math_('DIVIDE', split.outputs['Y'], 60.0), far.inputs['Color'])
    return mat


def camera(scene):
    cam = bpy.data.cameras.new('cam')
    cam.sensor_fit = 'VERTICAL'
    cam.sensor_height = 36.0
    cam.lens = 36.0 * S.FOCAL / S.H
    cam.shift_y = -(S.H / 2 - S.HORIZON) / S.H
    cam.clip_end = 400.0
    ob = bpy.data.objects.new('cam', cam)
    ob.location = (0, 0, S.CAM_Z)
    ob.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(ob)
    scene.camera = ob


def settings(scene):
    r = scene.render
    r.engine = 'CYCLES'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.filter_width = 1.3
    r.resolution_x, r.resolution_y = int(S.W * SCALE), int(S.H * SCALE)
    r.use_border = r.use_crop_to_border = True
    r.border_min_x, r.border_max_x = 0.0, 1.0
    r.border_min_y, r.border_max_y = 1 - S.BOTTOM / S.H, 1 - S.TOP / S.H
    r.film_transparent = True
    r.threads_mode = 'FIXED'
    r.threads = 24
    r.use_persistent_data = True
    r.image_settings.file_format = 'OPEN_EXR'
    r.image_settings.color_mode = 'RGBA'
    r.image_settings.color_depth = '32'


def take(path):
    img = bpy.data.images.load(str(path))
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    path.unlink()
    return px.reshape(h, w, 4)[::-1].copy()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    camera(scene)
    settings(scene)
    mat = sand()
    # near: a fan seen from the camera, finer near by
    aways = 5.0 * (29.0 / 5.0) ** np.linspace(0, 1, 2500)
    near = grid('near', np.linspace(-800, 700, 1400), aways, near_height)
    near.data.materials.append(mat)

    def far_h(x, y):
        h = far_height(x, y)
        t = smooth(26.5, 29.0, y)
        return (near_height(x, y) * (1 - t) + h * t).astype(np.float32)

    far = grid('far', np.linspace(-1500, 1300, 900), np.concatenate([np.linspace(28.99, 34, 120), np.linspace(34.05, 56, 500), np.linspace(57, 200, 80)]), far_h)
    far.data.materials.append(mat)

    world = bpy.data.worlds.new('w')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    sun = bpy.data.lights.new('sun', 'SUN')
    sun.angle = math.radians(0.6)
    sun_ob = bpy.data.objects.new('sun', sun)
    scene.collection.objects.link(sun_ob)
    from mathutils import Vector
    for name in ONLY:
        if name == 'ambient':
            sun.energy = 0.0
            sun_ob.hide_render = True
            bg.inputs['Color'].default_value = (1, 1, 1, 1)
            bg.inputs['Strength'].default_value = 1.0
        elif name == 'depth':
            nt = mat.node_tree
            end = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
            nt.links.new(next(n for n in nt.nodes if n.type == 'EMISSION').outputs[0], end.inputs['Surface'])
            sun_ob.hide_render = True
            bg.inputs['Strength'].default_value = 0.0
            scene.cycles.samples = 8
        else:
            sun_ob.hide_render = False
            sun.energy = math.pi
            sun_ob.rotation_euler = Vector(S.DUNE_SUNS[name]).to_track_quat('Z', 'Y').to_euler()
            bg.inputs['Color'].default_value = (0, 0, 0, 1)
            bg.inputs['Strength'].default_value = 0.0
        scene.render.filepath = str(out / f'dune_{name}.exr')
        bpy.ops.render.render(write_still=True)
        np.save(out / f'dune_{name}.npy', take(out / f'dune_{name}.exr'))
        print('baked', name, flush=True)


main()
