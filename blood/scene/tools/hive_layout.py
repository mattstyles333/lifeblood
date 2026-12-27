"""Where Honeycomb's cells are (art pixels, 1080 wide, y down), for tools/hive_scene.py and hive_pack.py. The comb is a
Voronoi diagram of seeds, so the grid can bend: each figure's strokes are chains of cells along curves, with flanking and
filler cells about them, and a fixed column of seeds between figures so that any figure fits beside any other."""
import math
import random

W, H = 1080, 1400                  # the art's window on the screen
PITCH = 60.0                       # between cell centres
MIDDLE = 700.0                     # the figures' middle row
SLOTS = (122.0, 345.0, 735.0, 958.0)
HALF = 111.5                       # a slot's half width: patches tile edge to edge
PATCH_TOP, PATCH_H = 440, 520      # rows of a figure's patch
INSIDE = 236.0                     # half height of what a figure replaces
COLON = ((540.0, 636.0), (540.0, 768.0))

# Strokes as control points from the figure's middle; a Catmull-Rom curve runs through each.
STROKES = {
    0: [[(0, -186), (50, -160), (66, -96), (68, 0), (66, 96), (50, 160), (0, 188), (-50, 160), (-66, 96), (-68, 0),
         (-66, -96), (-50, -160), (0, -186)]],
    1: [[(-58, -108), (-18, -148), (20, -186)], [(20, -186), (20, 0), (20, 186)]],
    2: [[(-62, -128), (-40, -176), (6, -190), (54, -168), (68, -112), (50, -52), (6, -2), (-42, 58), (-66, 122),
         (-68, 186)], [(-68, 186), (0, 186), (72, 186)]],
    3: [[(-62, -164), (-8, -190), (48, -172), (66, -112), (48, -46), (-10, -12)],
        [(-10, -12), (48, 14), (70, 88), (52, 160), (-2, 190), (-64, 164)]],
    4: [[(52, -186), (-87, 95)], [(-87, 95), (86, 95)], [(52, -186), (52, 0), (52, 186)]],
    5: [[(62, -186), (-48, -186)], [(-48, -186), (-56, -100), (-60, -20)],
        [(-60, -20), (-4, -44), (52, -16), (70, 68), (54, 150), (0, 190), (-64, 166)]],
    6: [[(50, -178), (-4, -172), (-46, -114), (-64, -24), (-64, 74), (-46, 154), (4, 190), (52, 162), (68, 96),
         (52, 32), (2, 6), (-58, 46)]],
    7: [[(-70, -186), (0, -186), (70, -186)], [(70, -186), (30, -72), (-4, 56), (-18, 186)]],
    8: [[(0, -188), (48, -166), (60, -108), (40, -48), (0, -18), (-40, -48), (-60, -108), (-48, -166), (0, -188)],
        [(0, -18), (50, 14), (70, 90), (50, 162), (0, 190), (-50, 162), (-70, 90), (-50, 14), (0, -18)]],
}
STROKES[9] = [[(-x, -y) for x, y in s] for s in STROKES[6]]
# Figures stand narrower than drawn, for their strokes are fat; the 4 keeps the room for its dark triangle.
STROKES = {d: [[(x * 0.85, y) for x, y in s] for s in strokes] for d, strokes in STROKES.items()}
# Where a figure must stay dark though it is narrow there.
DARK = {4: [(10, 45)], 0: [(0, -96), (0, -32), (0, 32), (0, 96)], 6: [(0, 96)], 8: [(0, -96), (0, 96)],
        9: [(0, -96)]}


def curve(pts, step=2.0):
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
        n = max(2, int(math.dist(p1, p2) / step))
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * p1[a] + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t * t
                                     + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t ** 3) for a in range(2)))
    out.append(pts[-1])
    return out


def chain(path, have, pitch=59.0):
    """Points about `pitch` apart along the path, its ends included, none close to one already there."""
    length = [0.0]
    for a, b in zip(path, path[1:]):
        length.append(length[-1] + math.dist(a, b))
    n = max(1, round(length[-1] / pitch))
    at = 0
    for i in range(n + 1):
        s = length[-1] * i / n
        while at < len(path) - 2 and length[at + 1] < s:
            at += 1
        seg = length[at + 1] - length[at]
        t = (s - length[at]) / seg if seg else 0.0
        p = tuple(path[at][a] + (path[at + 1][a] - path[at][a]) * t for a in range(2))
        if all(math.dist(p, q) > 39.0 for q in have):
            have.append(p)


def honey_of(digit):
    have = []
    for s in STROKES[digit]:
        chain(curve(s), have)
    return have


def lattice():
    """The comb's own grid, rows a pitch apart along x, jittered."""
    rng = random.Random(41)
    rows = PITCH * math.sqrt(3) / 2
    out = []
    for j in range(-3, int(H / rows) + 4):
        for i in range(-3, int(W / PITCH) + 4):
            out.append((i * PITCH + (j % 2) * PITCH / 2 + rng.uniform(-4.5, 4.5), j * rows + rng.uniform(-4.5, 4.5)))
    return out


def in_slot(p, cx):
    return abs(p[0] - cx) < HALF + 14 and abs(p[1] - MIDDLE) < INSIDE


def gap_seeds():
    """The fixed columns between the figures and beside the colon."""
    rng = random.Random(7)
    out = []
    for x in (SLOTS[0] - HALF, SLOTS[0] + HALF, SLOTS[1] + HALF, SLOTS[2] - HALF, SLOTS[2] + HALF, SLOTS[3] + HALF):
        for k in range(-4, 5):
            out.append((x + rng.uniform(-3, 3), MIDDLE + k * 56 + (28 if int(x) % 2 else 0) + rng.uniform(-3, 3)))
    return out


def slot_seeds(cx, digit):
    """(honey seeds, empty seeds) for one figure in the slot at `cx`; `digit` None leaves it all empty grid."""
    if digit is None:
        return [], [p for p in lattice() if in_slot(p, cx) and abs(p[0] - cx) < HALF - 28]
    local = honey_of(digit)
    honey = [(cx + x, MIDDLE + y) for x, y in local]
    flank = [(cx + x, MIDDLE + y) for x, y in DARK.get(digit, ())]
    taken = honey + flank
    # Flanking cells sit halfway between the stroke's own, so the comb stays six-sided along it.
    for s in STROKES[digit]:
        own = []
        chain(curve(s), own)
        for a, b in zip(own, own[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1.0
            for side in (-1, 1):
                p = (cx + (a[0] + b[0]) / 2 - side * dy / n * 68, MIDDLE + (a[1] + b[1]) / 2 + side * dx / n * 68)
                if abs(p[0] - cx) < HALF - 26 and abs(p[1] - MIDDLE) < INSIDE and all(math.dist(p, q) > 63 for q in taken):
                    taken.append(p)
                    flank.append(p)
    for p in lattice():
        if abs(p[0] - cx) < HALF - 26 and abs(p[1] - MIDDLE) < INSIDE and all(math.dist(p, q) > 56 for q in taken):
            taken.append(p)
            flank.append(p)
    return honey, relax(cx, honey, flank)


def relax(cx, honey, empty):
    """Evens out the empty cells about a figure (Lloyd's rounds), the honey and the columns beside it staying put."""
    import numpy as np
    fixed = honey + [p for p in gap_seeds() + lattice() if abs(p[0] - cx) < HALF + 90 and abs(p[1] - MIDDLE) < INSIDE + 90
                     and not (abs(p[0] - cx) < HALF - 26 and abs(p[1] - MIDDLE) < INSIDE)]
    x, y = np.meshgrid(np.arange(cx - HALF + 4, cx + HALF - 3, 5.0), np.arange(MIDDLE - INSIDE - 20, MIDDLE + INSIDE + 21, 5.0))
    pts = np.stack([x.ravel(), y.ravel()], 1)
    move = np.array(empty, float)
    for _ in range(3):
        seeds = np.concatenate([move, np.array(fixed, float)])
        near = ((pts[:, None, :] - seeds[None, :, :]) ** 2).sum(2).argmin(1)
        for i in range(len(move)):
            mine = pts[near == i]
            if len(mine):
                move[i] = mine.mean(0)
        move[:, 0] = np.clip(move[:, 0], cx - HALF + 24, cx + HALF - 24)
        move[:, 1] = np.clip(move[:, 1], MIDDLE - INSIDE, MIDDLE + INSIDE)
    return [tuple(p) for p in move]


def fixed_seeds():
    """Everything outside the figures' slots, and the gap columns and the colon: (empty seeds, colon seeds)."""
    gaps = gap_seeds()
    # Six cells about each of the colon's, so it stands round.
    ring = [(x + 66 * math.cos(a * math.pi / 3 + 0.5236), y + 66 * math.sin(a * math.pi / 3 + 0.5236))
            for x, y in COLON for a in range(6)]
    ring = [p for i, p in enumerate(ring) if all(math.dist(p, q) > 50 for q in ring[:i] + list(COLON))]
    near = gaps + list(COLON) + ring
    out = [p for p in lattice() if not any(in_slot(p, cx) for cx in SLOTS) and all(math.dist(p, q) > 46 for q in near)]
    # Gap seeds only within the figures' band; the colon's cells keep their room.
    out += [p for p in gaps if abs(p[1] - MIDDLE) < INSIDE and all(math.dist(p, q) > 48 for q in list(COLON) + ring)]
    out += ring
    return out, list(COLON)


# The torn piece's outline.
OUTLINE = [(-60, -30), (70, -20), (150, 40), (262, 66), (298, 142), (430, 196), (520, 190), (600, 262), (720, 330),
           (850, 322), (905, 376), (1000, 372), (1140, 450),
           (1140, 1090), (1040, 1085), (930, 1088), (885, 1100), (868, 1215), (842, 1112), (790, 1098), (740, 1150),
           (700, 1100), (652, 1135), (600, 1158), (530, 1156), (486, 1120), (452, 1122), (424, 1238), (398, 1128),
           (340, 1100), (286, 1158), (240, 1094), (196, 1062), (160, 1140), (132, 1052), (70, 1046), (34, 1096),
           (10, 1012), (-60, 1000)]
# Where Bloody's feet are, and where drops hang.
FEET = (988.0, 1050.0)
DRIP = (566.0, 1150.0)
# Cells at the comb's edge that fill with the battery, the emptiest first.
BATTERY = [(62, 250), (122, 300), (64, 356), (122, 404), (62, 460), (64, 960), (130, 1000), (195, 990), (255, 1010),
           (325, 1000), (385, 1030), (450, 1012)]
ASK = (800, 1012)
