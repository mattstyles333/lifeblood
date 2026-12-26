"""Puts Volcano in Cast's place in a scratch copy of the scene, so it runs on the real stage path before the shared
wiring (kind 14) goes in. Nothing in SCENE_DIR changes.

    python3 -P proof.py SCENE_DIR SCRATCH_DIR ART.bin
"""
import re
import shutil
import sys
from pathlib import Path

scene, scratch, art = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]).resolve()
shutil.copytree(scene, scratch, ignore=shutil.ignore_patterns('build', 'proto'), dirs_exist_ok=True)

text = (scene / 'volcano.blood').read_text()
text = re.sub(r'\bVolcano\b', 'Cast', text).replace('volcano_', 'cast_').replace('VOLCANO_', 'VOLCANO_PROOF_')
# What the rest of the scene says of Cast besides the hooks.
(scratch / 'cast.blood').write_text(text)

shaders = scratch / 'shaders'
for n in (0, 1):
    for stage in ('vert', 'frag'):
        shutil.copy(shaders / f'volcano_{n}.{stage}', shaders / f'cast_{n}.{stage}')
shutil.copy(art, scratch / 'host' / 'cast_art.bin')


def swap(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


host = scratch / 'host' / 'stage.c'
swap(host, '#include "digits_cast.h"\n', '''#include "digits_cast.h"
#include "digits_volcano.h"
''')
swap(host, '{ SHADERS_CAST, DIGITS_CAST, DIGITS_CAST_W, DIGITS_CAST_H },\n    { SHADERS_WORKSHOP',
     '{ SHADERS_CAST, DIGITS_VOLCANO, DIGITS_VOLCANO_W, DIGITS_VOLCANO_H },\n    { SHADERS_WORKSHOP')
swap(host, '// What the three share', '''// The loader of tools/clockwork_pack.py's format, as Clockwork's host has it.
#include <zlib.h>
#pragma clang diagnostic ignored "-Wc23-extensions"
static const uint8_t PROOF_ART[] = {
#embed "cast_art.bin"
};

static bool proof_art(uint8_t *to, const StagePlan *plan) {
    const size_t row = (size_t)plan->tex_w * 4;
    uint8_t *line = malloc(row);
    z_stream z = { .next_in = (Bytef *)PROOF_ART, .avail_in = sizeof(PROOF_ART) };
    bool ok = line && inflateInit(&z) == Z_OK;
    for (uint32_t y = 0; ok && y < plan->tex_h; y++) {
        z.next_out = line;
        z.avail_out = (uInt)row;
        const int got = inflate(&z, Z_SYNC_FLUSH);
        ok = (got == Z_OK || got == Z_STREAM_END) && z.avail_out == 0;
        for (size_t i = 4; ok && i < row; i++) line[i] = (uint8_t)(line[i] + line[i - 4]);
        if (ok) memcpy(to + y * row, line, row);
    }
    inflateEnd(&z);
    free(line);
    return ok;
}

// What the three share''')
swap(host, '    return !plan->tex_w || maps_late(g, kind)', '''    if (kind == SCENE_CAST) return proof_art(to + offsets[1], plan);
    return !plan->tex_w || maps_late(g, kind)''')
swap(scratch / 'package.blood', 'libs: ["dl", "m"]', 'libs: ["dl", "m", "z"]')
