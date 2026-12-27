#!/usr/bin/env python3
"""Writes shaders/nixie_near.glsl from the figures' atlas (host/digits_nixie.h): for each 8 px cell about a tube's middle,
which of the ten wires can show there bare, at any tilt. nixie_0.frag reads the atlas only for those, so a cold figure
costs a pixel nothing where its wire is not. Run after tools/nixie_digits.py."""
import math
import pathlib
import re
import zlib

HERE = pathlib.Path(__file__).resolve().parent.parent
CELL, COLS, ROWS = 8, 19, 42
LEFT, TOP = -76, -168  # the grid's corner, art px from (the tube's middle, DIGIT_V)
# nixie_0.frag's: a wire shows bare within 2.3 px; the cathodes stand -40..37.4 deep and move with the lean (-1..1).
SHOWS, DIST_MOST, TILT_SIN = 2.3, 96.0, 0.12187
STACK = [3, 8, 9, 4, 0, 5, 7, 2, 6, 1]  # back to front; place k stands -40 + 8.6 * (9 - k) deep
LEAN_X, LEAN_Y = 0.075, 0.05

text = (HERE / 'host/digits_nixie.h').read_text()
wide, high = (int(re.search(rf'DIGITS_NIXIE_{k} (\d+)', text)[1]) for k in 'WH')
packed = bytes(int(v) for v in re.search(r'PACKED\[\] = \{(.*?)\};', text, re.S)[1].split(',') if v.strip())
flat = zlib.decompress(packed)
rows, above = [], [0] * wide
for y in range(high):
    above = [(a + b) & 255 for a, b in zip(above, flat[y * wide:(y + 1) * wide])]
    row, last = [], 0
    for v in above:
        last = (last + v) & 255
        row.append(last)
    rows.append(row)

cell_w, cell_h = wide // 10, high
# A bilinear read is never nearer than its four texels, so only these can show. One step of the byte to spare.
most = int(255 * math.sqrt(SHOWS / DIST_MOST)) + 1
grid = [0] * (COLS * ROWS)
for digit in range(10):
    # How far this figure's layer lies from the pixel's own offset: q = base + shift.
    deep = -40.0 + 8.6 * (9 - STACK.index(digit))
    shift_x = abs(deep) * LEAN_X
    shift_y = [deep * (TILT_SIN + s * LEAN_Y) for s in (-1, 1)]
    for y in range(cell_h):
        for x in range(cell_w):
            if rows[y][digit * cell_w + x] > most:
                continue
            # the q that read this texel, and from them the pixel offsets that can
            qx, qy = x - cell_w / 2, y - cell_h / 2
            x0, x1 = qx - 0.5 - shift_x, qx + 1.5 + shift_x
            y0, y1 = qy - 0.5 - max(shift_y), qy + 1.5 - min(shift_y)
            for j in range(max(0, int((y0 - TOP) // CELL)), min(ROWS - 1, int((y1 - TOP) // CELL)) + 1):
                for i in range(max(0, int((x0 - LEFT) // CELL)), min(COLS - 1, int((x1 - LEFT) // CELL)) + 1):
                    grid[j * COLS + i] |= 1 << digit

words = [sum(grid[i + k] << (10 * k) for k in range(3) if i + k < len(grid)) for i in range(0, len(grid), 3)]
# Four words a vector: Turnip compiles 67 vectors for less than 266 words.
words += [0] * (-len(words) % 4)
body = ',\n'.join(f'    uvec4({", ".join(f"{w}u" for w in words[i:i + 4])})' for i in range(0, len(words), 4))
(HERE / 'shaders/nixie_near.glsl').write_text(f'''// Made by tools/nixie_near.py. Do not edit.
const ivec2 NEAR_SIZE = ivec2({COLS}, {ROWS});
const vec2 NEAR_FROM = vec2({LEFT}.0, {TOP}.0);
const float NEAR_CELL = {CELL}.0;
// three cells a word, ten bits each, four words a vector: the figures whose wire can show there
uvec4 NEAR[{len(words) // 4}] = uvec4[](
{body});
''')
print(sum(bin(g).count('1') for g in grid) / len(grid), 'figures a cell on average')
