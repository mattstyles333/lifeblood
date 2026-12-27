"""What the candles' modeller and packer share. World units are art pixels at the tray's middle: x across, y away, z up.
The art is a 1080 x 2340 window, rows down; a long lens looks down on the tray by ELEV."""
import math

ELEV = math.radians(45.0)
FAR = 5000.0
CX, CY = 540.0, 690.0          # where the tray's middle shows
TRAY_R = 600.0
RIM_H = 72.0

PLACES = [158.0, 372.0, 708.0, 922.0]   # the four digits' middles across, at the tray's middle
COLON_X = 540.0
COLS, ROWS = 5, 7
COL_STEP = 38.0
ROW_STEP = 68.0                # world depth between rows: about 48 px on screen
CANDLE_R = 16.0

# One glyph a digit: rows back to front, '#' a candle.
GLYPHS = [
    ('.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'),
    ('..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'),
    ('.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'),
    ('####.', '....#', '....#', '.###.', '....#', '....#', '####.'),
    ('...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'),
    ('#####', '#....', '####.', '....#', '....#', '#...#', '.###.'),
    ('.###.', '#....', '#....', '####.', '#...#', '#...#', '.###.'),
    ('#####', '....#', '...#.', '...#.', '..#..', '..#..', '..#..'),
    ('.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'),
    ('.###.', '#...#', '#...#', '.####', '....#', '....#', '.###.'),
]

# A sprite: a digit's cell of the art, about its place's middle.
CELL_W, CELL_H = 360, 460
CELL_TOP = 400                 # its first art row
BG_H = 1300                    # the tray is baked for art rows 0..BG_H

# The colon's two pairs, world (x, y).
COLON = [(COLON_X - 17, 68.0), (COLON_X + 17, 68.0), (COLON_X - 17, -68.0), (COLON_X + 17, -68.0)]
# The colon's candles are the battery: they stand this tall when empty and full, baked at four heights.
COLON_H = (20.0, 56.0)


def colon_high(k, i):
    """The height of the colon's candle i in bake k of 0..3."""
    return COLON_H[0] + (COLON_H[1] - COLON_H[0]) * k / 3 + (0.0, 4.0, 2.0, -3.0)[i]


# The glass cups of working agents, on the far side of the tray, and the red one for an ask, near the front.
AGENTS = [(540.0 + dx, y) for dx, y in ((0.0, 420.0), (-112.0, 405.0), (112.0, 405.0), (-224.0, 385.0), (224.0, 385.0))]
ASK = (540.0, -392.0)
SMALL_W, SMALL_H = 180, 240


def jitter(k):
    """A steady pseudo-random 0..1 for the number k."""
    s = math.sin(k * 127.1 + 311.7) * 43758.5453
    return s - math.floor(s)


def candle(i):
    """Grid position i (row * COLS + col): offset across, depth, height. The same in all four places."""
    row, col = divmod(i, COLS)
    x = (col - (COLS - 1) / 2) * COL_STEP + 3.0 * (jitter(i * 3 + 1) - 0.5)
    y = ((ROWS - 1) / 2 - row) * ROW_STEP + 5.0 * (jitter(i * 3 + 2) - 0.5)
    h = 42.0 + 12.0 * jitter(i * 3 + 3)
    return x, y, h


def cells(d):
    return [r * COLS + c for r, line in enumerate(GLYPHS[d]) for c, ch in enumerate(line) if ch == '#']


def group(i):
    """Which of the three flickers candle i belongs to."""
    row, col = divmod(i, COLS)
    return (row * 2 + col) % 3


def screen(x, y, z):
    """World point to art pixel (x with 540 the middle, row) and the scale there."""
    rx = x - 540.0
    depth = FAR + y * math.cos(ELEV) - z * math.sin(ELEV)
    v = y * math.sin(ELEV) + z * math.cos(ELEV)
    s = FAR / depth
    return CX + rx * s, CY - v * s, s
