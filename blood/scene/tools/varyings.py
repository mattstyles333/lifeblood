#!/usr/bin/env python3
"""varyings.py [host/<kind>_spv.h]...   all of them without a name

Vulkan promises only 64 components between the vertex and the fragment stage, and a pipeline over a device's own limit
is invalid. A location takes four of them, so this counts, per compiled shader, the locations a vertex shader writes and
a fragment shader reads, and fails above 64 components."""
import glob
import os
import re
import sys

MOST = 64
VERTEX, FRAGMENT = 0, 4
INPUT, OUTPUT = 1, 3


def components(words):
    """The components up to the highest location the shader's interface uses."""
    types, consts, places, variables, stage = {}, {}, {}, [], None
    at = 5
    while at < len(words):
        size, op = words[at] >> 16, words[at] & 0xffff
        a = words[at + 1:at + size]
        at += size
        if op == 15:  # OpEntryPoint
            stage = a[0]
        elif op == 71 and a[1] == 30:  # OpDecorate Location
            places[a[0]] = a[2]
        elif op in (21, 22):  # int, float: (locations)
            types[a[0]] = 1
        elif op == 23:  # vector: a location, two for a wide 64-bit one (none here)
            types[a[0]] = 1
        elif op == 24:  # matrix: one a column
            types[a[0]] = a[2]
        elif op == 43:  # constant
            consts[a[1]] = a[2]
        elif op == 28:  # array
            types[a[0]] = types.get(a[1], 1) * consts[a[2]]
        elif op == 30:  # struct
            types[a[0]] = sum(types.get(m, 1) for m in a[1:])
        elif op == 32:  # pointer
            types[a[0]] = types.get(a[2], 1)
        elif op == 59:  # variable
            variables.append((a[1], a[0], a[2]))
    wanted = OUTPUT if stage == VERTEX else INPUT
    used = [places[v] + types[t] for v, t, kind in variables if kind == wanted and v in places]
    return stage, 4 * max(used, default=0)


def main(paths):
    here = os.path.dirname(os.path.abspath(__file__))
    over = []
    for path in paths or sorted(glob.glob(os.path.join(here, '..', 'host', '*_spv.h'))):
        text = open(path).read()
        for name, body in re.findall(r'(SPV_\w+)\[\] =\s*\{([^}]*)\}', text):
            stage, n = components([int(w, 0) for w in body.replace('\n', '').split(',') if w.strip()])
            if stage in (VERTEX, FRAGMENT) and n > MOST:
                over.append(f'{os.path.basename(path)}: {name} passes {n} components, over {MOST}')
    print('\n'.join(over) if over else f'varyings: every shader passes {MOST} components or fewer')
    return 1 if over else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
