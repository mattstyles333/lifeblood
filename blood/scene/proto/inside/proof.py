"""Puts Inside in Cast's place in a scratch copy of the scene, so it runs on the same host path as a real look.

    python3 -P proof.py SCENE_DIR SCRATCH_DIR PACK_DIR

Nothing in SCENE_DIR changes. The host reads the packed texture from $INSIDE_ATLAS.
"""
import shutil
import sys
from pathlib import Path

scene, scratch, packed = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
here = Path(__file__).resolve().parent
shutil.rmtree(scratch, ignore_errors=True)
shutil.copytree(scene, scratch, ignore=shutil.ignore_patterns('build', 'proto'))


def swap(path, start, end, new):
    text = path.read_text()
    assert text.count(start) == 1 and text.count(end) == 1, (path, start, end)
    a, b = text.index(start), text.index(end)
    path.write_text(text[:a] + new + text[b:])


shaders = scratch / 'shaders'
for name in ('cast_1.vert', 'cast_1.frag'):
    (shaders / name).unlink()
shutil.copy(here / 'inside.frag', shaders / 'cast_0.frag')
shutil.copy(here / 'inside.vert', shaders / 'cast_0.vert')
shutil.copy(packed / 'inside_paths.glsl', shaders / 'inside_paths.glsl')

# the pet's floor knows Inside as kind 8; here it stands in Cast's 4
pet = shaders / 'pet.frag'
assert pet.read_text().count('scene == 8') == 2
pet.write_text(pet.read_text().replace('scene == 8', 'scene == 4'))

light = scratch / 'pet_light.blood'
assert light.read_text().count('kind == 8') == 1
light.write_text(light.read_text().replace('kind == 8', 'kind == CAST'))

cast = scratch / 'cast.blood'
swap(cast, 'fn cast_plan(mut p: Plan) {', '/// Nothing to fill', '''fn cast_plan(mut p: Plan) {
    p.samples = 1
    p.tex_w = 2160
    p.tex_h = 4720
}

''')
swap(cast, "/// Unpacks `cast_data.blood`", "/// Where the fields' planes start", '''fn cast_bake(seed: u32, mut rgba: [u8]) {}

''')
text = cast.read_text()
a = text.index('/// Fills the kind\'s part of the frame')
cast.write_text(text[:a] + (here / 'frame.blood').read_text())

host = scratch / 'host' / 'stage.c'
text = host.read_text()
a = text.index('    return !plan->tex_w ||')
text = text[:a] + '''    const char *from = getenv("INSIDE_ATLAS");
    if (kind == SCENE_CAST && from) {
        FILE *file = fopen(from, "rb");
        const bool read = file && fread(to + offsets[1], 1, baked, file) == baked;
        if (file) fclose(file);
        return read;
    }
''' + text[a:]
host.write_text('#include <stdio.h>\n#include <stdlib.h>\n' + text)
