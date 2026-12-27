"""Desert's standing stones: the figures 0-9 and the two boulders of the colon, as weathered sandstone with a scanned
rock surface (Poly Haven `rock_face_03` and `cliff_side`, CC0, see docs/sources.md), path traced in Blender 5.3.

    blender -b --factory-startup --python-exit-code 1 -P tools/desert_stones.py -- TEX_DIR OUT_DIR
        [--only 0,1,..,a,b] [--samples 48] [--scale 1.0] [--only-pass evening,morning,ambient]

Writes OUT_DIR/stone_<figure>_<pass>.npy (linear, SPRITE_H x SPRITE_W, RGBA with coverage). Colours are the scans'."""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desert_scene as S

args = sys.argv[sys.argv.index('--') + 1:]
tex, out = Path(args[0]), Path(args[1])
out.mkdir(parents=True, exist_ok=True)
opt = dict(zip(args[2::2], args[3::2]))
SAMPLES = int(opt.get('--samples', 48))
SCALE = float(opt.get('--scale', 1.0))
ONLY = opt.get('--only', '0,1,2,3,4,5,6,7,8,9,a,b').split(',')
PASSES = opt.get('--only-pass', 'evening,morning,ambient').split(',')

# Each figure as strokes through points (x across -0.31..0.31, z up 0..1) with a thickness at each.
T = 0.255


def ring(cx, cz, rx, rz, a0, a1, n, thick):
    out_ = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        # squarer than an ellipse: a quarried block, not a doughnut
        c, s = math.cos(a), math.sin(a)
        e = 0.78
        out_.append((cx + rx * math.copysign(abs(c) ** e, c), cz + rz * math.copysign(abs(s) ** e, s), thick))
    return out_


FIGURES = {
    '0': [ring(0, 0.5, 0.20, 0.39, 90, 450, 22, T)],
    '1': [[(-0.19, 0.74, 0.207), (0.04, 0.89, 0.232)], [(0.06, 0.89, T), (0.05, 0.04, 0.281)]],
    '2': [ring(0, 0.71, 0.19, 0.18, 170, -30, 10, T) + [(-0.19, 0.11, T)], [(-0.21, 0.10, 0.244), (0.22, 0.10, 0.244)]],
    '3': [[(-0.20, 0.80, 0.220)] + ring(-0.01, 0.71, 0.19, 0.18, 110, -90, 9, 0.232), ring(-0.02, 0.30, 0.21, 0.20, 90, -130, 11, T)],
    '4': [[(0.09, 0.95, 0.232), (-0.22, 0.32, 0.207)], [(-0.23, 0.31, 0.220), (0.25, 0.31, 0.220)], [(0.11, 0.93, T), (0.11, 0.04, T)]],
    '5': [[(0.21, 0.89, 0.232), (-0.17, 0.89, 0.232)], [(-0.16, 0.89, 0.232), (-0.19, 0.55, 0.232)], [(-0.19, 0.55, 0.220)] + ring(-0.01, 0.34, 0.21, 0.23, 105, -135, 13, T)],
    '6': [ring(0, 0.31, 0.20, 0.22, 90, 450, 16, T), [(-0.20, 0.34, T), (-0.19, 0.60, T), (-0.10, 0.80, 0.232), (0.05, 0.89, 0.220), (0.17, 0.87, 0.195)]],
    '7': [[(-0.22, 0.89, 0.232), (0.21, 0.89, 0.232)], [(0.20, 0.89, 0.232), (0.03, 0.50, T), (-0.04, 0.04, T)]],
    '8': [ring(0, 0.72, 0.17, 0.17, 90, 450, 14, 0.220), ring(0, 0.30, 0.20, 0.21, 90, 450, 16, 0.232)],
    '9': [ring(0, 0.69, 0.20, 0.22, 90, 450, 16, T), [(0.20, 0.66, T), (0.19, 0.40, T), (0.10, 0.20, 0.232), (-0.05, 0.11, 0.220), (-0.17, 0.13, 0.195)]],
}


SLIM = {'4': 0.74, '6': 0.86, '8': 0.84, '9': 0.9}
FIGURES = {n: [[(x, z, w * SLIM.get(n, 1.0)) for x, z, w in st] for st in strokes] for n, strokes in FIGURES.items()}


def noise3(p, seed=0):
    """Value noise on (n, 3) points, -1..1."""
    q = p + seed * 17.31
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)

    def h(dx, dy, dz):
        n = (i[:, 0] + dx) * 73856093 ^ (i[:, 1] + dy) * 19349663 ^ (i[:, 2] + dz) * 83492791
        n = (n ^ (n >> 13)) * 1274126177
        return ((n ^ (n >> 16)) & 0xffff).astype(np.float64) / 65535.0

    a = h(0, 0, 0) * (1 - f[:, 0]) + h(1, 0, 0) * f[:, 0]
    b = h(0, 1, 0) * (1 - f[:, 0]) + h(1, 1, 0) * f[:, 0]
    c = h(0, 0, 1) * (1 - f[:, 0]) + h(1, 0, 1) * f[:, 0]
    d = h(0, 1, 1) * (1 - f[:, 0]) + h(1, 1, 1) * f[:, 0]
    return 2 * ((a * (1 - f[:, 1]) + b * f[:, 1]) * (1 - f[:, 2]) + (c * (1 - f[:, 1]) + d * f[:, 1]) * f[:, 2]) - 1


def cells(p, seed=0):
    """Worley: a random value of the nearest feature point's cell, and the gap to the second (0 on a boundary)."""
    q = p + seed * 5.7
    i = np.floor(q).astype(np.int64)
    best = np.full(len(q), 9.0)
    second = np.full(len(q), 9.0)
    value = np.zeros(len(q))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = i + np.array((dx, dy, dz))
                n = c[:, 0] * 73856093 ^ c[:, 1] * 19349663 ^ c[:, 2] * 83492791
                n = (n ^ (n >> 13)) * 1274126177
                n ^= n >> 16
                point = c + np.stack([(n & 1023), (n >> 10) & 1023, (n >> 20) & 1023], 1) / 1023.0
                d = np.linalg.norm(q - point, axis=1)
                closer = d < best
                second = np.where(closer, best, np.minimum(second, d))
                value = np.where(closer, ((n >> 3) & 255) / 255.0, value)
                best = np.minimum(best, d)
    return value, second - best


def block(bm, a, b, wa, wb, depth, rng):
    """A rough hewn bar from a to b (x, z), its corners out of true."""
    a, b = Vector((a[0], 0, a[1])), Vector((b[0], 0, b[1]))
    along = (b - a).normalized()
    side = Vector((-along.z, 0, along.x))
    ends = []
    for p, w, way in ((a, wa, -1), (b, wb, 1)):
        p = p + along * way * w * 0.22
        ring_ = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            jitter = lambda: 1.0 + (rng.random() - 0.5) * 0.16
            ring_.append(bm.verts.new(p + side * sx * w * 0.5 * jitter() + Vector((0, sy * depth * 0.5 * jitter(), 0))))
        ends.append(ring_)
    for i in range(4):
        bm.faces.new((ends[0][i], ends[0][(i + 1) % 4], ends[1][(i + 1) % 4], ends[1][i]))
    bm.faces.new(tuple(reversed(ends[0])))
    bm.faces.new(tuple(ends[1]))


def shape(name):
    rng = np.random.default_rng(100 + ord(name[0]))
    bm = bmesh.new()
    if name in FIGURES:
        for k, stroke in enumerate(FIGURES[name]):
            for i in range(len(stroke) - 1):
                (x0, z0, w0), (x1, z1, w1) = stroke[i], stroke[i + 1]
                block(bm, (x0, z0), (x1, z1), w0, w1, 0.34 + 0.004 * ((i + k) % 3), rng)
        # the foot, under the sand
        low = [p for st in FIGURES[name] for p in st if p[1] < 0.16]
        xs = [p[0] for p in low] or [0]
        block(bm, ((min(xs) + max(xs)) / 2, -0.08), ((min(xs) + max(xs)) / 2 + 0.005, 0.12), max(xs) - min(xs) + 0.2, max(xs) - min(xs) + 0.17, 0.29, rng)
    else:
        z = 0.22 if name == 'a' else 0.56
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.125 if name == 'a' else 0.118)
        for v in bm.verts:
            v.co *= 0.86 + 0.28 * rng.random()
            v.co.z = v.co.z * 0.92 + z
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)

    def remesh(voxel):
        m = ob.modifiers.new('r', 'REMESH')
        m.mode = 'VOXEL'
        m.voxel_size = voxel
        bpy.ops.object.modifier_apply(modifier='r')

    def smooth_(n, factor):
        m = ob.modifiers.new('s', 'SMOOTH')
        m.iterations, m.factor = n, factor
        bpy.ops.object.modifier_apply(modifier='s')

    def displace(f):
        me = ob.data
        n = len(me.vertices)
        co, nor = np.empty(n * 3), np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        me.vertices.foreach_get('normal', nor)
        co, nor = co.reshape(n, 3), nor.reshape(n, 3)
        me.vertices.foreach_set('co', (co + nor * f(co, nor)[:, None]).ravel())
        me.update()

    remesh(0.012)
    smooth_(6, 0.6)
    seed = ord(name[0])

    def weather(p, nor):
        warp = p + 0.05 * np.stack([noise3(p * 7, seed + k) for k in (1, 2, 3)], 1)
        # broken faces: whole facets standing proud or gone
        big, gap = cells(warp * np.array((6.5, 5.0, 5.5)), seed)
        d = 0.040 * (big - 0.55)
        small, gap2 = cells(warp * 17.0, seed + 4)
        d += 0.004 * (small - 0.5)
        # cracks along some of the boundaries
        d -= 0.017 * np.clip(1 - gap / 0.09, 0, 1) * np.clip(noise3(p * 5, seed + 7) * 2 + 0.4, 0, 1)
        d -= 0.005 * np.clip(1 - gap2 / 0.1, 0, 1)
        # sandstone's beds: soft layers eaten back, hard ones left as ledges
        z = p[:, 2] * 15.0 + 1.6 * noise3(p * np.array((2.0, 2.0, 5.0)), seed + 9) + 0.25 * p[:, 0] * 6
        bed = noise3(np.stack([z, z * 0 + 0.5, z * 0 + 0.5], 1), seed + 11)
        sideways = np.clip(1 - np.abs(nor[:, 2]), 0, 1)
        d += sideways * (0.012 * bed - 0.009 * np.clip(1 - np.abs((z * 0.9) % 1 - 0.5) / 0.09, 0, 1) * (bed < 0.2))
        d += 0.022 * noise3(p * 4.0, seed + 13) + 0.002 * noise3(p * 45.0, seed + 15) + 0.001 * noise3(p * 110.0, seed + 16)
        return d

    remesh(0.0065)
    displace(weather)
    remesh(0.0055)
    ob.data.polygons.foreach_set('use_smooth', np.zeros(len(ob.data.polygons), bool))
    return ob


def rock():
    mat = bpy.data.materials.new('rock')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    end = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    coord = nt.nodes.new('ShaderNodeTexCoord')

    def scan(name, scale, colour):
        mapping = nt.nodes.new('ShaderNodeMapping')
        mapping.inputs['Scale'].default_value = (scale, scale, scale)
        nt.links.new(coord.outputs['Object'], mapping.inputs['Vector'])
        node = nt.nodes.new('ShaderNodeTexImage')
        node.image = bpy.data.images.load(str(tex / name))
        node.projection = 'BOX'
        node.projection_blend = 0.3
        if not colour:
            node.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(mapping.outputs['Vector'], node.inputs['Vector'])
        return node.outputs['Color']

    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.7
    nt.links.new(scan('rock_face_03_diff_2k.jpg', 1.3, True), mix.inputs[6])
    gain = nt.nodes.new('ShaderNodeBrightContrast')
    gain.inputs['Bright'].default_value = 0.22
    gain.inputs['Contrast'].default_value = 0.45
    nt.links.new(scan('cliff_side_diff_2k.jpg', 2.1, True), gain.inputs['Color'])
    nt.links.new(gain.outputs['Color'], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs['Base Color'])
    height = scan('rock_face_03_disp_2k.jpg', 1.3, False)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 1.0
    bump.inputs['Distance'].default_value = 0.05
    nt.links.new(height, bump.inputs['Height'])
    bump2 = nt.nodes.new('ShaderNodeBump')
    bump2.inputs['Strength'].default_value = 0.5
    bump2.inputs['Distance'].default_value = 0.022
    nt.links.new(scan('cliff_side_disp_2k.jpg', 3.1, False), bump2.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bump2.inputs['Normal'])
    nt.links.new(bump2.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.82
    bsdf.inputs['Specular IOR Level'].default_value = 0.25
    nt.links.new(bsdf.outputs[0], end.inputs['Surface'])
    return mat


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    r = scene.render
    r.engine = 'CYCLES'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 3
    r.resolution_x, r.resolution_y = int(S.SPRITE_W * SCALE), int(S.SPRITE_H * SCALE)
    r.film_transparent = True
    r.threads_mode = 'FIXED'
    r.threads = 24
    r.image_settings.file_format = 'OPEN_EXR'
    r.image_settings.color_mode = 'RGBA'
    r.image_settings.color_depth = '32'

    cam = bpy.data.cameras.new('cam')
    cam.sensor_fit = 'VERTICAL'
    cam.sensor_height = 36.0
    cam.lens = 36.0 * S.FOCAL / S.SPRITE_H
    horizon = S.SPRITE_FOOT - (S.CAM_Z * S.FOCAL / S.FIGURE_AWAY)
    cam.shift_y = -(S.SPRITE_H / 2 - horizon) / S.SPRITE_H
    cob = bpy.data.objects.new('cam', cam)
    cob.location = (0, -S.FIGURE_AWAY, S.CAM_Z)
    cob.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(cob)
    scene.camera = cob

    # the sand: it stops the light from below and throws a little of it back up
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, -0.012))
    ground = bpy.context.object
    gm = bpy.data.materials.new('g')
    gm.use_nodes = True
    gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.45, 0.19, 0.05, 1)
    ground.data.materials.append(gm)
    ground.visible_camera = False

    world = bpy.data.worlds.new('w')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    sun = bpy.data.lights.new('sun', 'SUN')
    sun.angle = math.radians(1.0)
    sob = bpy.data.objects.new('sun', sun)
    scene.collection.objects.link(sob)
    rim = bpy.data.lights.new('rim', 'SUN')
    rim.angle = math.radians(1.0)
    rob = bpy.data.objects.new('rim', rim)
    scene.collection.objects.link(rob)
    mat = rock()
    for name in ONLY:
        ob = shape(name)
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        for p in PASSES:
            if p == 'ambient':
                sob.hide_render = rob.hide_render = True
                bg.inputs['Color'].default_value = (0.8, 0.85, 1, 1)
                bg.inputs['Strength'].default_value = 1.0
            else:
                sob.hide_render = rob.hide_render = False
                sun.energy = 8.0
                rim.energy = 22.0
                rob.rotation_euler = Vector(S.STONE_RIMS[p]).to_track_quat('Z', 'Y').to_euler()
                sob.rotation_euler = Vector(S.STONE_SUNS[p]).to_track_quat('Z', 'Y').to_euler()
                bg.inputs['Strength'].default_value = 0.0
            r.filepath = str(out / 'tmp.exr')
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(r.filepath)
            w, h = img.size
            px = np.empty(w * h * 4, np.float32)
            img.pixels.foreach_get(px)
            bpy.data.images.remove(img)
            (out / 'tmp.exr').unlink()
            np.save(out / f'stone_{name}_{p}.npy', px.reshape(h, w, 4)[::-1])
        bpy.data.objects.remove(ob)
        print('baked', name, flush=True)


main()
