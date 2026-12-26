"""Puts the proof in the place of Cast in a scratch copy of the scene, so it runs on the same host path as a real look.

    python3 -P proof.py SCENE_DIR SCRATCH_DIR

Nothing in SCENE_DIR changes. In the copy: Cast's two pipelines become photo.frag, its bake is empty, its frame says the
angles, and the host reads the atlas (bake.py) from $PHOTO_ATLAS.
"""
import shutil
import sys
from pathlib import Path

scene, scratch = Path(sys.argv[1]), Path(sys.argv[2])
here = Path(__file__).resolve().parent
shutil.rmtree(scratch, ignore_errors=True)
shutil.copytree(scene, scratch, ignore=shutil.ignore_patterns('build', 'proto'))


def swap(path, start, end, new):
    """Replaces from `start` up to `end` (kept); both must be there once."""
    text = path.read_text()
    assert text.count(start) == 1 and text.count(end) == 1, (path, start, end)
    a, b = text.index(start), text.index(end)
    path.write_text(text[:a] + new + text[b:])


shaders = scratch / 'shaders'
for name in ('cast_1.vert', 'cast_1.frag'):
    (shaders / name).unlink()
shutil.copy(here / 'photo.frag', shaders / 'cast_0.frag')

cast = scratch / 'cast.blood'
swap(cast, 'fn cast_plan(mut p: Plan) {', '/// Nothing to fill', '''fn cast_plan(mut p: Plan) {
    p.samples = 1
    p.tex_w = 2160
    p.tex_h = 3770
}

''')
swap(cast, "/// Unpacks `cast_data.blood`", "/// Where the fields' planes start", '''fn cast_bake(seed: u32, mut rgba: [u8]) {}

''')
text = cast.read_text()
a = text.index('/// Fills the kind\'s part of the frame')
cast.write_text(text[:a] + '''/// A balance of 1.25 Hz; the train moves a third of a tooth of the great wheel at each beat.
fn Cast.frame(k: Cast, state: State, b: Boards, pet: Actor, mut out: StageFrame) {
    let t = out.shared.screen.z + 0.11
    let turn = std.f32.TAU
    let hz: f32 = 1.25
    let amp: f32 = 1.9
    let swing = amp * std.f32.sin(turn * hz * t)
    let speed = amp * turn * hz * std.f32.cos(turn * hz * t)
    let beats = 2.0 * hz * t
    let whole = std.f32.floor(beats)
    let part = std.num.clamp((beats - whole) / 0.14, 0.0, 1.0)
    let a = 0.0 - (whole + part * part * (3.0 - 2.0 * part)) * turn / 192.0
    // Wheel B's pinion has 10 leaves to the great wheel's 64: a space meets each tooth on the line of centres.
    let line: f32 = 0.13893
    let wheel = line + 0.5 * turn + 0.05 * turn - 6.4 * (a - line)
    let day: f32 = if out.shared.who.w > 0.5 { 0.0 } else { 1.0 }
    out.own[0] = V4 { x: swing, y: speed, z: a, w: day }
    out.own[1] = V4 { x: wheel }
    out.clear = rgb(0x000000, 1.0)
    out.add(0, 0, 3, 1)
}
''')

host = scratch / 'host' / 'stage.c'
old = '    return !plan->tex_w || scene_world_stage_bake(kind, g->seed, to + offsets[1], baked);\n'
text = host.read_text()
assert text.count(old) == 1
host.write_text(text.replace(old, '''    const char *from = getenv("PHOTO_ATLAS");
    if (kind == SCENE_CAST && from) {
        FILE *file = fopen(from, "rb");
        const bool read = file && fread(to + offsets[1], 1, baked, file) == baked;
        if (file) fclose(file);
        return read;
    }
    return !plan->tex_w || scene_world_stage_bake(kind, g->seed, to + offsets[1], baked);
''').replace('#include <string.h>\n', '#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'))
print(scratch)
