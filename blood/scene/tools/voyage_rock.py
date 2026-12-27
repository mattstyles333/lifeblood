"""Voyage's ten figures as blocks of moon rock, path traced once: host/art/rock.jpg (the slopes of the surface in red
and green, its tone with the hollows in blue) and host/art/rock_a.jpg (how far outside the block, 0.5 at the edge).

    ~/.local/opt/blender-5.3/blender -b -noaudio -P tools/voyage_rock.py -- <folder of sources>

The shapes are tools/voyage_glyphs.json (hard cut block letters on a grid 124 wide and 112 tall); the rock's tone is
NASA's LRO moon mosaic, the same sources as voyage_art.py.
"""
import json, math, pathlib, random, sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(sys.argv[sys.argv.index("--") + 1])
OUT = HERE.parent / "host/art"
# A figure's cell as shaders/voyage_1 reads it, in cell pixels; drawn at 3/4 of that.
CELL = (384, 376)
SHEET = (1440, 564)
GLYPH = (2.75, 34.0, 7.0)
DEPTH = 62.0
BACK = (-0.36, -0.933)
G = json.loads((HERE / "voyage_glyphs.json").read_text())


def prism(points, z0, z1, name):
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x, y, z0)) for x, y in points])
    up = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=(0, 0, z1 - z0), verts=[v for v in up["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def apply(ob, mod):
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)


def outline(part):
    a, b = G["PART_FIRST"][part], G["PART_FIRST"][part + 1]
    s, ox, oy = GLYPH
    pts = [(G["GLYPH_POINTS"][i * 2] * s + ox, -(G["GLYPH_POINTS"][i * 2 + 1] * s + oy)) for i in range(a, b)]
    return [p for i, p in enumerate(pts) if p != pts[i - 1]]


def inside(polys, x, y):
    def odd(pts):
        hit = False
        for (ax, ay), (bx, by) in zip(pts, pts[-1:] + pts[:-1]):
            if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
                hit = not hit
        return hit
    return any(odd(p) for p, cut in polys if not cut) and not any(odd(p) for p, cut in polys if cut)


def figure(n):
    random.seed(4100 + n)
    polys = [(outline(p), G["PART_CUT"][p]) for p in range(G["GLYPH_PART"][n], G["GLYPH_PART"][n + 1])]
    adds = [prism(p, -DEPTH, 0.0, f"add{n}") for p, cut in polys if not cut]
    bpy.ops.object.select_all(action="DESELECT")
    for ob in adds:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = adds[0]
    if len(adds) > 1:
        bpy.ops.object.join()
    ob = adds[0]

    def remesh(size):
        m = ob.modifiers.new("r", "REMESH")
        m.mode, m.voxel_size = "VOXEL", size
        apply(ob, m)

    remesh(2.5)
    for p, cut in polys:
        if cut:
            knife = prism(p, -DEPTH - 20, 20, "cut")
            m = ob.modifiers.new("b", "BOOLEAN")
            m.operation, m.object, m.solver = "DIFFERENCE", knife, "EXACT"
            apply(ob, m)
            bpy.data.objects.remove(knife)
    remesh(1.5)

    # Craters on the face: a few large, many small, each a bowl with a raised lip.
    craters = []
    for _ in range(4000):
        if len(craters) >= 46:
            break
        few = random.random()
        r = 20 + 16 * few if len(craters) < 3 else 3.5 + 13 * few ** 3
        x, y = random.uniform(30, 355), -random.uniform(10, 360)
        if not all(inside(polys, x + dx * r * 0.9, y + dy * r * 0.9) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0, 0))):
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < (r + q) ** 2 for a, b, q in craters):
            continue
        craters.append((x, y, r))

    mesh = ob.data
    count = len(mesh.vertices)
    co = np.empty(count * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    nrm = np.array([v.normal[:] for v in mesh.vertices])
    move = np.empty(count)
    off = Vector((n * 7.31, n * 3.77, 1.3))
    for i in range(count):
        p = Vector(co[i])
        big = noise.fractal(p / 62.0 + off, 0.9, 2.0, 3)
        mid = noise.fractal(p / 17.0 + off, 0.8, 2.1, 4)
        fine = noise.fractal(p / 4.5 + off, 0.7, 2.1, 2)
        # Broken facets, and bites out of the edges.
        cells = noise.voronoi(p / 27.0 + off)[0]
        facet = (cells[1] - cells[0])
        bite = max(noise.noise(p / 24.0 + off * 2.0) - 0.16, 0.0)
        rim = 1.0 - abs(nrm[i][2]) ** 4
        move[i] = big * 5.5 + mid * 2.6 + fine * 0.8 + min(facet, 0.35) * 5.0 - bite * (7.0 + 17.0 * rim)
    for x, y, r in craters:
        near = np.nonzero((co[:, 2] > -8.0) & (np.abs(co[:, 0] - x) < r * 1.7) & (np.abs(co[:, 1] - y) < r * 1.7))[0]
        d = np.hypot(co[near, 0] - x, co[near, 1] - y) / r
        deep = min(r * 0.42, 11.0)
        move[near] += np.where(d < 1.0, (d * d - 1.0) * deep, 0.0) + np.exp(-(d - 1.0) ** 2 / 0.05) * deep * 0.42
    co += nrm * move[:, None]
    # The sides lie down and to the left of the face.
    back = np.clip(-co[:, 2], 0.0, None)
    co[:, 0] += BACK[0] * back * 0.9
    co[:, 1] += BACK[1] * back * 0.9
    co[:, 0] += (n % 5) * CELL[0]
    co[:, 1] -= (n // 5) * CELL[1]
    mesh.vertices.foreach_set("co", co.astype(np.float32).ravel())
    mesh.update()
    return ob


def moon_image():
    tiles = [[SRC / "moon" / f"{r}_{c}.jpg" for c in range(3, 7)] for r in range(1, 5)]
    sheet = np.zeros((1024, 1024, 4), np.float32)
    for r, row in enumerate(tiles):
        for c, path in enumerate(row):
            tile = bpy.data.images.load(str(path))
            px = np.empty(256 * 256 * 4, np.float32)
            tile.pixels.foreach_get(px)
            sheet[(3 - r) * 256:(4 - r) * 256, c * 256:(c + 1) * 256] = px.reshape(256, 256, 4)
    im = bpy.data.images.new("moon", 1024, 1024, alpha=True, float_buffer=False)
    im.pixels.foreach_set(sheet.ravel())
    im.pack()
    return im


def rock():
    mat = bpy.data.materials.new("rock")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    node = t.nodes.new
    link = t.links.new

    def math_(op, a, b):
        m = node("ShaderNodeMath")
        m.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                link(v, m.inputs[i])
        return m.outputs[0]

    geo = node("ShaderNodeNewGeometry")
    scale = node("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = 1.0 / 620.0
    link(geo.outputs["Position"], scale.inputs[0])
    moon = node("ShaderNodeTexImage")
    moon.image, moon.projection, moon.projection_blend = moon_image(), "BOX", 0.25
    link(scale.outputs[0], moon.inputs["Vector"])
    grain = node("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 0.16
    grain.inputs["Detail"].default_value = 6.0
    grain.inputs["Roughness"].default_value = 0.72
    link(geo.outputs["Position"], grain.inputs["Vector"])
    ao = node("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 16.0
    ao.samples = 8
    sep = node("ShaderNodeSeparateColor")
    link(moon.outputs["Color"], sep.inputs[0])
    tone = math_("ADD", math_("MULTIPLY", sep.outputs[0], 1.15), 0.16)
    tone = math_("MULTIPLY", tone, math_("ADD", math_("MULTIPLY", grain.outputs["Fac"], 1.3), 0.34))
    tone = math_("MULTIPLY", tone, math_("POWER", ao.outputs["AO"], 1.4))
    xyz = node("ShaderNodeSeparateXYZ")
    link(geo.outputs["Normal"], xyz.inputs[0])
    join = node("ShaderNodeCombineColor")
    link(math_("ADD", math_("MULTIPLY", xyz.outputs[0], 0.5), 0.5), join.inputs[0])
    link(math_("ADD", math_("MULTIPLY", xyz.outputs[1], 0.5), 0.5), join.inputs[1])
    link(tone, join.inputs[2])
    emit = node("ShaderNodeEmission")
    link(join.outputs[0], emit.inputs["Color"])
    end = node("ShaderNodeOutputMaterial")
    link(emit.outputs[0], end.inputs["Surface"])
    return mat


def outside(mask, reach=18):
    """Signed distance in sheet pixels, outside above nothing, as far as `reach`."""
    def spread(m):
        d = np.where(m, 0.0, float(reach))
        for _ in range(reach):
            for dy, dx, step in ((0, 1, 1.0), (0, -1, 1.0), (1, 0, 1.0), (-1, 0, 1.0), (1, 1, 1.414), (-1, -1, 1.414), (1, -1, 1.414), (-1, 1, 1.414)):
                d = np.minimum(d, np.roll(d, (dy, dx), (0, 1)) + step)
        return d
    return np.where(mask, -spread(~mask) + 0.5, spread(mask) - 0.5)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mat = rock()
    for n in range(10):
        ob = figure(n)
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        print("figure", n, len(ob.data.vertices), flush=True)
    wide, tall = CELL[0] * 5, CELL[1] * 2
    cam = bpy.data.cameras.new("c")
    cam.type, cam.ortho_scale = "ORTHO", wide
    cam.clip_end = 4000
    at = bpy.data.objects.new("c", cam)
    at.location = (wide / 2, -tall / 2, 1000)
    scene.collection.objects.link(at)
    scene.camera = at
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.render.resolution_x, scene.render.resolution_y = SHEET
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Raw"
    scene.render.dither_intensity = 0.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    raw = "/tmp/opencode/voyage_rock.png"
    scene.render.filepath = raw
    bpy.ops.render.render(write_still=True)

    got = bpy.data.images.load(raw)
    got.colorspace_settings.name = "Non-Color"
    px = np.empty(SHEET[0] * SHEET[1] * 4, np.float32)
    got.pixels.foreach_get(px)
    px = px.reshape(SHEET[1], SHEET[0], 4)[::-1]
    cover = px[..., 3]
    far = outside(cover > 0.5)
    # Cell pixels, and the edge's own softness from the render.
    far = np.where((cover > 0.02) & (cover < 0.98), 0.5 - cover, far) / 0.75
    colour = px[..., :3].copy()
    # Carry the colour a little outwards so that the edge has something to read.
    have = cover > 0.5
    for _ in range(4):
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            take = ~have & np.roll(have, (dy, dx), (0, 1))
            colour[take] = np.roll(colour, (dy, dx), (0, 1))[take]
            have = have | take
    colour[~have] = (0.5, 0.5, 0.0)
    alpha = np.clip(0.5 - far / 48.0, 0.0, 1.0)

    def write(a, name, mode, quality):
        im = bpy.data.images.new(name, SHEET[0], SHEET[1], alpha=False)
        im.colorspace_settings.name = "Non-Color"
        full = np.ones((SHEET[1], SHEET[0], 4), np.float32)
        full[..., :3] = a if a.ndim == 3 else a[..., None]
        im.pixels.foreach_set(full[::-1].ravel())
        s = scene.render.image_settings
        s.file_format, s.color_mode, s.quality = "JPEG", mode, quality
        im.save_render(str(OUT / name), scene=scene)

    write(colour, "rock.jpg", "RGB", 93)
    write(alpha, "rock_a.jpg", "BW", 90)


main()
