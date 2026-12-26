"""Builds the workshop's meshes, bakes their light with Cycles, and writes host/workshop_mesh.h.

    ~/.local/opt/blender-5.3/blender -b --factory-startup -P tools/workshop_bake.py -- [--samples 256] [--preview OUT.png]

Each vertex keeps three lights: the sky and its bounce (colour), the sun and its bounce, and the lamps and theirs. The
scene blends them by the hour."""
import math
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from workshop_bake_geo import *  # noqa: E402,F401,F403
import workshop_bake_pieces as pieces  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 256
PREVIEW = args[args.index('--preview') + 1] if '--preview' in args else None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SUN_TOWARD = Vector((-0.50, 0.62, 0.60)).normalized()  # x right, y up, z to the eye
EYE_D = 3.2
EYE_Y = H * 0.98


def to_blender(x, y, z):
    return (x, -z, y)


def material(mat, emit=0.0):
    m = bpy.data.materials.new(f'm{mat}_{emit}')
    m.use_nodes = True
    nodes = m.node_tree.nodes
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    d = nodes.new('ShaderNodeBsdfDiffuse')
    d.inputs['Color'].default_value = (*ALBEDO[mat], 1.0)
    if emit:
        e = nodes.new('ShaderNodeEmission')
        e.inputs['Color'].default_value = (1.0, 0.72, 0.42, 1.0)
        e.inputs['Strength'].default_value = emit
        a = nodes.new('ShaderNodeAddShader')
        m.node_tree.links.new(d.outputs[0], a.inputs[0])
        m.node_tree.links.new(e.outputs[0], a.inputs[1])
        m.node_tree.links.new(a.outputs[0], out.inputs['Surface'])
    else:
        m.node_tree.links.new(d.outputs[0], out.inputs['Surface'])
    return m


def make_object(name, mesh, offset=(0.0, 0.0, 0.0), mats=None, tris=None):
    tris = mesh.tri if tris is None else tris
    me = bpy.data.meshes.new(name)
    verts = []
    for i in range(len(mesh.v)):
        p = mesh.pos(i)
        verts.append(to_blender(p[0] + offset[0], p[1] + offset[1], p[2] + offset[2]))
    me.from_pydata(verts, [], tris)
    used = sorted({v[9] for v in mesh.v})
    for mat in used:
        me.materials.append(mats[mat])
    index = {mat: k for k, mat in enumerate(used)}
    me.polygons.foreach_set('material_index', [index[mesh.v[t[0]][9]] for t in tris])
    me.polygons.foreach_set('use_smooth', [True] * len(tris))
    me.normals_split_custom_set_from_vertices([to_blender(*v[6:9]) for v in mesh.v])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


# The light map: the flat things that shadows fall on (walls and decks) keep their light in texels, not in corners.
LM_W = 512
WALL_DENSITY, DECK_DENSITY = 150, 176


def charts(mesh):
    """Picks the flat grids of `mesh`, lays each out in the light map, and says where each of its vertices is in it.
    Returns the triangles that are charted and those that are not, and the rectangles."""
    picked = []
    for g in mesh.grids:
        first, along, down, cols, rows, _ = g
        ids = [first + j * down + i * along for j in range(rows) for i in range(cols)]
        ns = [mesh.v[i][6:9] for i in ids]
        if all(n[1] > 0.99 for n in ns):
            axes, density = (0, 2), DECK_DENSITY
        elif all(n[2] > 0.99 for n in ns):
            axes, density = (0, 1), WALL_DENSITY
        else:
            continue
        pts = [mesh.pos(i) for i in ids]
        lo, hi = [], []
        for a, limit in zip(axes, ((-0.16, 1.16), (-0.45, 0.55) if axes[1] == 2 else (-0.1, H + 0.6))):
            lo.append(max(min(p[a] for p in pts), limit[0]))
            hi.append(min(max(p[a] for p in pts), limit[1]))
        if hi[0] - lo[0] < 0.03 or hi[1] - lo[1] < 0.012:
            continue
        w = max(4, int(math.ceil((hi[0] - lo[0]) * density)))
        h = max(4, int(math.ceil((hi[1] - lo[1]) * density)))
        picked.append((ids, axes, lo, hi, min(w, LM_W - 8), h, g))
    picked.sort(key=lambda c: -c[5])
    shelves, rects, top = [], [], 0
    for c in picked:
        w, h = c[4] + 6, c[5] + 6
        for s in shelves:
            if s[2] + w <= LM_W and h <= s[1]:
                rects.append((s[2] + 3, s[0] + 3))
                s[2] += w
                break
        else:
            shelves.append([top, h, w])
            rects.append((3, top + 3))
            top += h
    height = (top + 3) // 4 * 4
    charted = set()
    areas = []
    for (ids, axes, lo, hi, w, h, g), (x, y) in zip(picked, rects):
        for i in ids:
            p = mesh.pos(i)
            f = [min(max((p[a] - lo[k]) / (hi[k] - lo[k]), 0.0), 1.0) for k, a in enumerate(axes)]
            mesh.uv[i] = ((x + 0.5 + f[0] * (w - 1)) / LM_W, (y + 0.5 + f[1] * (h - 1)) / height)
        charted.update(ids)
        areas.append((x, y, w, h))
    inside = [t for t in mesh.tri if t[0] in charted]
    outside = [t for t in mesh.tri if t[0] not in charted]
    print(f'light map {LM_W}x{height}: {len(areas)} charts')
    return inside, outside, areas, height, charted


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_cycles():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.sample_clamp_indirect = 6.0
    scene.world = bpy.data.worlds.new('w')
    scene.world.use_nodes = True
    return scene


def world_light(strength):
    bg = bpy.context.scene.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs['Strength'].default_value = strength


def area(name, at, toward, sx, sy, watts, colour=(1, 1, 1)):
    light = bpy.data.lights.new(name, 'AREA')
    light.shape = 'RECTANGLE'
    light.size, light.size_y = sx, sy
    light.energy = watts
    light.color = colour
    ob = bpy.data.objects.new(name, light)
    ob.location = to_blender(*at)
    ob.rotation_euler = Vector(to_blender(*toward)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)
    return ob


def point(name, at, watts, size=0.03):
    light = bpy.data.lights.new(name, 'POINT')
    light.energy = watts
    light.shadow_soft_size = size
    ob = bpy.data.objects.new(name, light)
    ob.location = to_blender(*at)
    bpy.context.collection.objects.link(ob)
    return ob


def sun(strength, angle=11.0):
    light = bpy.data.lights.new('sun', 'SUN')
    light.energy = strength
    light.angle = math.radians(angle)
    ob = bpy.data.objects.new('sun', light)
    ob.rotation_euler = Vector(to_blender(*SUN_TOWARD)).to_track_quat('Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)
    return ob


# The three lights. Each returns what it made so it can be taken away again.
def light_sky(lamps_at):
    # Little from everywhere, so that corners and undersides go dark; most from the window, the room in front and above.
    world_light(0.20)
    made = [area('fill', (-0.7, H * 0.85, 1.3), (0.6, -0.35, -0.7), 0.9, 1.0, 7.0),
            area('above', (0.35, H * 1.15, 0.55), (0.05, -1.0, -0.35), 0.8, 0.5, 5.0),
            area('window', (0.53, pieces.Y(F0T) + 0.34, -0.37), (0, -0.3, 1), 0.6, 0.5, 1.1)]
    return made


def light_sun(lamps_at):
    world_light(0.0)
    return [sun(3.4, 6.0)]


def light_lamps(lamps_at):
    world_light(0.0)
    return [point(f'l{i}', at, watts, 0.022) for i, (at, watts) in enumerate(lamps_at)]


def bake(obs, set_up, lamps_at, flat=None):
    """Bakes one of the three lights: into the corners of `obs`, and into the texels of `flat` if there is one."""
    scene = bpy.context.scene
    made = set_up(lamps_at)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in obs:
        attr = ob.data.color_attributes.new(set_up.__name__, 'FLOAT_COLOR', 'POINT')
        ob.data.color_attributes.active_color = attr
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    scene.render.bake.target = 'VERTEX_COLORS'
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'})
    texels = None
    if flat:
        ob, image = flat
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        scene.render.bake.target = 'IMAGE_TEXTURES'
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=3, use_clear=True)
        w, h = image.size
        pixels = np.empty(w * h * 4, np.float32)
        image.pixels.foreach_get(pixels)
        texels = pixels.reshape(h, w, 4)[:, :, :3].mean(axis=2).astype(np.float64)
    for ob in made:
        bpy.data.objects.remove(ob)
    out = []
    for ob in obs:
        data = ob.data.color_attributes[set_up.__name__].data
        flat_list = [0.0] * (len(data) * 4)
        data.foreach_get('color', flat_list)
        out.append([(flat_list[i], flat_list[i + 1], flat_list[i + 2]) for i in range(0, len(flat_list), 4)])
    return out, texels


def soften(texels, areas, turns=2):
    """Takes the grain out of each chart without letting one bleed into another."""
    for x, y, w, h in areas:
        part = texels[y - 3:y + h + 3, x - 3:x + w + 3]
        for _ in range(turns):
            a = np.pad(part, 1, mode='edge')
            a = (a[:-2] + 2 * a[1:-1] + a[2:]) / 4
            part[:] = (a[:, :-2] + 2 * a[:, 1:-1] + a[:, 2:]) / 4
    return texels


def squeeze(plane):
    """A plane of bytes as differences from the left (the first of a row: from above), with runs of none counted.
    `workshop.blood` undoes it."""
    q = (plane.astype(np.int32) + 1) // 2
    out = bytearray()
    run = 0

    def flush():
        nonlocal run
        while run:
            n = min(run, 128)
            out.append(64 if n == 1 else 126 + n)
            run -= n

    for y in range(q.shape[0]):
        for x in range(q.shape[1]):
            before = q[y, x - 1] if x else (q[y - 1, 0] if y else 0)
            d = int(q[y, x] - before)
            if d == 0:
                run += 1
                continue
            flush()
            if -64 <= d < 64:
                out.append(d + 64)
            else:
                out += bytes((255, int(q[y, x])))
    flush()
    return out


def smooth(mesh, light, turns):
    """Takes the grain out of the bake: each vertex leans towards its neighbours that face the same way."""
    near = [set() for _ in mesh.v]
    for t in mesh.tri:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            near[a].add(b)
            near[b].add(a)
    for _ in range(turns):
        out = []
        for i, c in enumerate(light):
            n = mesh.v[i][6:9]
            total, weight = [c[0] * 2, c[1] * 2, c[2] * 2], 2.0
            for j in near[i]:
                m = mesh.v[j][6:9]
                if n[0] * m[0] + n[1] * m[1] + n[2] * m[2] > 0.92:
                    for k in range(3):
                        total[k] += light[j][k]
                    weight += 1
            out.append(tuple(v / weight for v in total))
        light = out
    return light


def octahedral(n):
    x, y, z = n
    s = abs(x) + abs(y) + abs(z)
    x, y = x / s, y / s
    if z < 0:
        x, y = (1 - abs(y)) * math.copysign(1, x), (1 - abs(x)) * math.copysign(1, y)
    return int(round((x * 0.5 + 0.5) * 254)), int(round((y * 0.5 + 0.5) * 254))


def byte(v, top):
    return int(round(math.sqrt(min(max(v / top, 0.0), 1.0)) * 255))


SKY_TOP, SUN_TOP, LAMP_TOP = 1.6, 2.0, 2.0
TOPS = (SKY_TOP, SUN_TOP, LAMP_TOP)
# Where in the canonical layout the pieces drawn again stand while their light is baked.
FIXED = 8192


def pack(mesh, sky, sunl, lamp):
    """Twenty bytes a vertex; `workshop.blood` unpacks them."""
    out = bytearray()
    for i, v in enumerate(mesh.v):
        x, z, a, b, t, dy, nx, ny, nz, mat, part = v
        u, w = octahedral((nx, ny, nz))
        out += struct.pack('<3h10B', round(x * FIXED), round(z * FIXED), round(dy * FIXED), a | b << 4,
                           round(t * 255), mat | part << 4, u, w,
                           byte(sky[i][0], SKY_TOP), byte(sky[i][1], SKY_TOP), byte(sky[i][2], SKY_TOP),
                           byte(sum(sunl[i]) / 3, SUN_TOP), byte(sum(lamp[i]) / 3, LAMP_TOP))
        uv = mesh.uv.get(i)
        out += struct.pack('<2H', *((round(uv[0] * 65534), round(uv[1] * 65534)) if uv else (65535, 65535)))
    return bytes(out)


# Text a Blood literal holds as it is: no quote, no backslash, no dollar.
ALPHABET = ''.join(chr(c) for c in range(35, 123) if chr(c) not in '$\\"')[:85]


def base85(data):
    data += bytes(-len(data) % 4)
    out = []
    for i in range(0, len(data), 4):
        n = int.from_bytes(data[i:i + 4], 'little')
        for _ in range(5):
            out.append(ALPHABET[n % 85])
            n //= 85
    return ''.join(out)


def bake_group(groups, lamps_at, extra=(), mapped=None):
    """`groups` are meshes lit together; `extra` are (mesh, offset) that only cast and bounce. `mapped` is the one of
    `groups` whose flat parts go into the light map."""
    clear()
    setup_cycles()
    mats = {}
    for mat in ALBEDO:
        mats[mat] = material(mat, 1.0 if mat == M_BULB else 0.0)
    obs, flat, areas, texels_of = [], None, None, []
    for i, (m, offset) in enumerate(groups):
        if i == mapped:
            inside, outside, areas, height, _ = charts(m)
            image = bpy.data.images.new('lm', LM_W, height, alpha=True, float_buffer=True)
            own = {}
            for mat in ALBEDO:
                own[mat] = material(mat, 0.0)
                nodes = own[mat].node_tree.nodes
                node = nodes.new('ShaderNodeTexImage')
                node.image = image
                nodes.active = node
            ob = make_object(f'flat{i}', m, offset, own, inside)
            layer = ob.data.uv_layers.new(name='lm')
            uvs = [m.uv.get(v, (0.0, 0.0)) for t in inside for v in t]
            layer.data.foreach_set('uv', [c for uv in uvs for c in uv])
            flat = (ob, image)
            obs.append(make_object(f'p{i}', m, offset, mats, outside))
        else:
            obs.append(make_object(f'p{i}', m, offset, mats))
    for i, (m, offset) in enumerate(extra):
        make_object(f'x{i}', m, offset, mats)
    lights = []
    for k, f in enumerate((light_sky, light_sun, light_lamps)):
        corners, texels = bake(obs, f, lamps_at, flat)
        lights.append(corners)
        if texels is not None:
            texels = soften(texels, areas, 2 if k else 3)
            texels_of.append(np.rint(np.sqrt(np.clip(texels / TOPS[k], 0.0, 1.0)) * 255))
    out = []
    for i, (m, _) in enumerate(groups):
        sky, sunl, lamp = (smooth(m, lights[k][i], 2) for k in range(3))
        out.append((m, sky, sunl, lamp))
    return out, texels_of


def camera(width, height, eye_y):
    cam = bpy.data.cameras.new('c')
    ob = bpy.data.objects.new('c', cam)
    bpy.context.collection.objects.link(ob)
    ob.location = to_blender(0.5, eye_y, EYE_D)
    ob.rotation_euler = (math.pi / 2, 0, 0)
    cam.sensor_fit = 'VERTICAL'
    cam.sensor_height = 32
    cam.lens = 32 * EYE_D / H
    cam.shift_y = (H / 2 - eye_y) / H
    cam.shift_x = 0.0
    bpy.context.scene.camera = ob
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = width, height


def preview(path, lamps_at):
    """A path-traced picture of the model itself, to judge it before the phone's shader does."""
    for f in (light_sky, light_sun):
        f(lamps_at)
    world_light(0.62)
    for i, (at, w) in enumerate(lamps_at):
        point(f'p{i}', at, w * 0.35)
    camera(810, 1755, EYE_Y)
    scene = bpy.context.scene
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'Standard'
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def moved(mesh, x, y, z):
    """The same mesh standing somewhere else, for casting light and shadow there."""
    return (mesh, (x, y, z))


def stand(y, half=0.6):
    """A floor and a wall to bake a drawn-again piece against."""
    m = Mesh()
    rows = [[m.vert(-half + 2 * half * i / 2, y, -0.2 + 0.7 * j / 2, (0, 1, 0), M_DECK) for i in range(3)]
            for j in range(3)]
    m.grid(rows, flip=True)
    return m


def backdrop(x0, x1, y0, y1, z):
    m = Mesh()
    rows = [[m.vert(x0 + (x1 - x0) * i, y0 + (y1 - y0) * j, z, (0, 0, 1), M_WALL) for i in range(2)]
            for j in range(2)]
    m.grid(rows)
    return m


# The pieces, in the order of `workshop.blood`'s constants.
NAMES = ['home', 'front', 'gears', 'drum', 'shelf', 'niche']


def main():
    far, near = pieces.home()
    lamps_at = [((0.905, pieces.Y(F0T) + 0.128, -0.10), 0.75), ((0.150, pieces.Y(F2T) + 0.255, -0.150), 0.60),
                ((0.40, pieces.Y(F2T) + 0.315, -0.17), 0.55)]
    gears, drum = pieces.gears_machine(), pieces.drum_machine()
    f1 = pieces.Y(F1T)
    shown = [(far, (0, 0, 0)), (near, (0, 0, 0))]
    machines = [(gears, (0.19, f1, -0.15)), (drum, (0.56, f1, -0.15))]
    if PREVIEW and '--look' in args:
        clear()
        setup_cycles()
        mats = {mat: material(mat, 1.0 if mat == M_BULB else 0.0) for mat in ALBEDO}
        for i, (m, offset) in enumerate(shown + machines):
            make_object(f'p{i}', m, offset, mats)
        preview(PREVIEW, lamps_at)
        return
    home, lightmap = bake_group(shown, lamps_at, mapped=0)
    ms = []
    for m in (gears, drum):
        baked, _ = bake_group([(m, (0.5, 0.7, -0.15))], [((0.55, 0.79, -0.07), 0.02)],
                              [(stand(0.7), (0, 0, 0)), (backdrop(-0.1, 1.1, 0.6, 1.4, -0.40), (0, 0, 0))])
        ms += baked
    shelf = pieces.shelf()
    CANON[HI] = 0.10
    baked, _ = bake_group([(shelf, (0, 0.7, 0))], lamps_at[:0] + [((0.9, 1.0, -0.1), 0.2)],
                          [(backdrop(-0.3, 1.3, 0.4, 1.4, -0.19), (0, 0, 0))])
    ms += baked
    niche = pieces.niche()
    baked, _ = bake_group([(niche, (0, 0.8, 0))], [((0.5, 1.2, 0.3), 0.5)],
                          [(niche, (0, 0.55, 0)), (backdrop(-0.3, 1.3, 0.4, 1.4, -0.09), (0, 0, 0))])
    ms += baked
    write(list(zip(NAMES, home + ms)), lightmap)


def write(parts, lightmap):
    blob, grids, loose, table = bytearray(), bytearray(), bytearray(), []
    base = triangles = 0
    for name, (mesh, sky, sunl, lamp) in parts:
        first_grid, first_loose = len(grids) // 16, len(loose) // 12
        for g in mesh.grids:
            grids += struct.pack('<IHHHHI', g[0] + base, g[1], g[2], g[3], g[4], g[5])
        for t in mesh.loose:
            loose += struct.pack('<III', *(base + i for i in t))
        count = sum((g[3] - 1) * (g[4] - 1) * 2 for g in mesh.grids) + len(mesh.loose)
        assert count == len(mesh.tri), name
        table.append((name, first_grid, len(grids) // 16, first_loose, len(loose) // 12, triangles, count))
        triangles += count
        blob += pack(mesh, sky, sunl, lamp)
        base += len(mesh.v)
    lines = ["/// The workshop's own geometry and its baked light, made by `tools/workshop_bake.py`. Do not edit.",
             'namespace scene', '', f'const WORKSHOP_VERTICES: u32 = {base}',
             f'const WORKSHOP_INDICES: u32 = {triangles * 3}', f'const WORKSHOP_GRIDS: u64 = {len(grids) // 16}',
             f'const WORKSHOP_LOOSE: u64 = {len(loose) // 12}']
    for name, _, _, _, _, first, count in table:
        lines.append(f'const AT_{name.upper()}: u32 = {first * 3}')
        lines.append(f'const LEN_{name.upper()}: u32 = {count * 3}')
    ends = [t[2] for t in table]
    totals, total = [], 0
    for _, (mesh, *_rest) in parts:
        total += len(mesh.v)
        totals.append(total)
    lines.append(f'const WORKSHOP_VERTEX_END: [u64; {len(table)}] = [{", ".join(str(t) for t in totals)}]')
    lines.append('/// The grid after each piece\'s last, and the loose triangle after its last.')
    lines.append(f'const WORKSHOP_GRID_END: [u64; {len(table)}] = [{", ".join(str(e) for e in ends)}]')
    lines.append(f'const WORKSHOP_LOOSE_END: [u64; {len(table)}] = [{", ".join(str(t[4]) for t in table)}]')
    height, width = lightmap[0].shape
    packed = bytearray()
    for plane in lightmap:
        packed += squeeze(plane)
    lines.append('/// The light map: sky, sun and lamps, one after another, squeezed (`workshop_bake`).')
    lines.append(f'const WORKSHOP_LIGHT_W: u32 = {width}')
    lines.append(f'const WORKSHOP_LIGHT_H: u32 = {height}')
    print(f'light map {width}x{height}: {len(packed) / 1e3:.0f} KB squeezed')
    for label, data in (('VERTEX', blob), ('GRID', grids), ('TRI', loose), ('LIGHT', packed)):
        lines.append(f'const WORKSHOP_{label}: str = r"{base85(bytes(data))}"')
    path = os.path.join(ROOT, 'workshop_data.blood')
    with open(path, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'wrote {path}: {base} vertices, {triangles} triangles, {os.path.getsize(path) / 1e6:.2f} MB; '
          + ', '.join(f'{t[0]} {t[6]}' for t in table))


main()
