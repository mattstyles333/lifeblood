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
from mathutils.geometry import tessellate_polygon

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

DEPTH = 0.25
# Each figure cut from one block: its outline and its holes, (x across -0.31..0.31, z up; 0.02 is where the sand lies).
FIGURES = {
    '0': ['-.15,1 .15,1 .29,.86 .29,.18 .15,.03 -.15,.03 -.29,.18 -.29,.86',
          '-.06,.81 .06,.81 .12,.74 .12,.29 .06,.22 -.06,.22 -.12,.29 -.12,.74'],
    '1': ['-.03,-.1 .18,-.1 .18,1 .01,1 -.23,.82 -.15,.66 -.03,.74'],
    '2': ['-.29,-.1 .29,-.1 .29,.22 -.01,.22 .22,.48 .29,.62 .29,.84 .14,1 -.14,1 -.29,.86 -.29,.68 -.11,.68 -.11,.77 '
          '-.06,.82 .06,.82 .11,.77 .11,.67 .06,.59 -.29,.22'],
    '3': ['-.29,.86 -.15,1 .14,1 .28,.86 .28,.65 .19,.54 .29,.43 .29,.18 .14,.03 -.14,.03 -.29,.17 -.29,.31 -.11,.31 '
          '-.06,.22 .06,.22 .11,.27 .11,.39 .06,.45 -.10,.45 -.10,.62 .05,.62 .10,.67 .10,.77 .05,.82 -.06,.82 -.11,.73 '
          '-.29,.73'],
    '4': ['.05,-.1 .25,-.1 .25,.23 .31,.23 .31,.41 .25,.41 .25,1 .07,1 -.31,.41 -.31,.23 .05,.23',
          '.05,.41 -.11,.41 .05,.67'],
    '5': ['-.26,1 .27,1 .27,.82 -.08,.82 -.09,.66 .13,.66 .29,.51 .29,.18 .14,.03 -.14,.03 -.29,.17 -.29,.31 -.11,.31 '
          '-.06,.22 .06,.22 .11,.27 .11,.43 .06,.48 -.28,.48'],
    '6': ['-.29,.18 -.29,.75 -.10,1 .18,1 .29,.91 .23,.78 .14,.82 -.01,.82 -.11,.66 -.11,.63 .14,.63 .29,.49 .29,.17 '
          '.14,.03 -.14,.03', '-.06,.45 .06,.45 .11,.39 .11,.27 .06,.22 -.06,.22 -.11,.27 -.11,.39'],
    '7': ['-.29,1 .29,1 .29,.83 .09,.42 .03,-.1 -.18,-.1 -.12,.44 .06,.82 -.29,.82'],
    '8': ['-.14,1 .14,1 .27,.87 .27,.65 .19,.54 .29,.43 .29,.17 .14,.03 -.14,.03 -.29,.17 -.29,.43 -.19,.54 -.27,.65 '
          '-.27,.87', '-.05,.83 .05,.83 .095,.79 .095,.68 .05,.63 -.05,.63 -.095,.68 -.095,.79',
          '-.06,.45 .06,.45 .11,.39 .11,.27 .06,.22 -.06,.22 -.11,.27 -.11,.39'],
}
FIGURES = {n: [[tuple(map(float, p.split(','))) for p in loop.split()] for loop in loops] for n, loops in FIGURES.items()}
FIGURES['9'] = [[(-x, 1.03 - z) for x, z in loop] for loop in FIGURES['6']]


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


def prism(bm, loops):
    """The outline and its holes, cut straight through a slab."""
    flat = [p for loop in loops for p in loop]
    tris = tessellate_polygon([[Vector((x, z, 0)) for x, z in loop] for loop in loops])
    front = [bm.verts.new((x, -DEPTH / 2, z)) for x, z in flat]
    back = [bm.verts.new((x, DEPTH / 2, z)) for x, z in flat]
    for t in tris:
        bm.faces.new([front[i] for i in t])
        bm.faces.new([back[i] for i in reversed(t)])
    at = 0
    for loop in loops:
        n = len(loop)
        for i in range(n):
            a, b = at + i, at + (i + 1) % n
            bm.faces.new((front[a], front[b], back[b], back[a]))
        at += n


def chips(ob, loops, rng):
    """A few big flakes knocked off the edges: flat facets."""
    corners = [p for loop in loops for p in loop if p[1] > 0.1]
    for i in rng.choice(len(corners), min(8, len(corners)), replace=False):
        x, z = corners[i]
        cut = bmesh.new()
        bmesh.ops.create_icosphere(cut, subdivisions=1, radius=1.0)
        r = 0.042 + 0.045 * rng.random()
        side = -1 if rng.random() < 0.8 else 1
        for v in cut.verts:
            v.co = Vector((v.co.x * r, v.co.y * r * 1.3, v.co.z * r * (0.8 + rng.random() * 0.5)))
            v.co += Vector((x, side * (DEPTH / 2 + 0.012), z))
        mesh = bpy.data.meshes.new('chip')
        cut.to_mesh(mesh)
        cut.free()
        tool = bpy.data.objects.new('chip', mesh)
        bpy.context.collection.objects.link(tool)
        m = ob.modifiers.new('b', 'BOOLEAN')
        m.object, m.operation, m.solver = tool, 'DIFFERENCE', 'EXACT'
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier='b')
        bpy.data.objects.remove(tool)


def shape(name):
    rng = np.random.default_rng(100 + ord(name[0]))
    bm = bmesh.new()
    if name in FIGURES:
        prism(bm, FIGURES[name])
    else:
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        r, z = (0.118, 0.17) if name == 'a' else (0.108, 0.57)
        for v in bm.verts:
            c = v.co.copy()
            # a cube worn nearly round
            v.co = Vector([math.copysign(abs(k) ** 0.78, k) for k in c]) * r * (0.95 + 0.1 * rng.random())
            v.co.z = v.co.z * 0.9 + z
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    if name in FIGURES:
        chips(ob, FIGURES[name], rng)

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

    remesh(0.007)
    # the corners worn soft
    smooth_(14, 0.65)
    seed = ord(name[0])

    def weather(p, nor):
        # the cut is not quite true: a slow lean in and out of every face
        d = 0.015 * noise3(p * 5.0, seed + 13) + 0.006 * noise3(p * 13.0, seed + 14)
        big, gap = cells((p + 0.04 * np.stack([noise3(p * 8, seed + k) for k in (1, 2, 3)], 1)) * np.array((5.0, 4.0, 4.0)), seed)
        d += 0.016 * (big - 0.5)
        d -= 0.013 * np.clip(1 - gap / 0.05, 0, 1) * np.clip(noise3(p * 4, seed + 7) * 2.5 - 0.5, 0, 1)
        # two or three thin beds eaten back
        z = p[:, 2] * 6.0 + 0.9 * noise3(p * np.array((3.0, 3.0, 2.0)), seed + 9)
        bed = np.clip(1 - np.abs(z % 1 - 0.5) / 0.055, 0, 1) * np.clip(noise3(p * 3, seed + 11) * 2 + 0.3, 0, 1)
        d -= 0.013 * bed * np.clip(1 - np.abs(nor[:, 2]), 0, 1)
        d += 0.0022 * noise3(p * 48.0, seed + 15) + 0.0012 * noise3(p * 110.0, seed + 16)
        return d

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
    bump.inputs['Distance'].default_value = 0.035
    nt.links.new(height, bump.inputs['Height'])
    bump2 = nt.nodes.new('ShaderNodeBump')
    bump2.inputs['Strength'].default_value = 0.5
    bump2.inputs['Distance'].default_value = 0.016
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

    # the sand banked against the foot, the same as the dune's: it cuts the stone off where it goes under
    xs, ys = np.meshgrid(np.linspace(-0.8, 0.8, 481), np.linspace(-3.0, 0.9, 391))
    zs = S.mound(xs, ys)
    ids = np.arange(xs.size).reshape(xs.shape)
    faces = np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]], -1).reshape(-1, 4)
    gm = bpy.data.meshes.new('g')
    gm.from_pydata(np.stack([xs, ys, zs], -1).reshape(-1, 3).tolist(), [], faces.tolist())
    ground = bpy.data.objects.new('g', gm)
    scene.collection.objects.link(ground)
    ground.is_holdout = True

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
                sun.energy = 6.0
                rim.energy = 26.0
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
