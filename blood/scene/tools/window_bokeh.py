"""Window's street as a lens focused on the pane sees it: nothing but light out of focus, so no edge and no bar can be
read in it. Three depths; every place is fixed here, in art pixels (1080 across, y down), so that the lamps stand clear of
the figures (which take rows 420..800) and no bright light crosses one. NumPy only. Linear light."""
import numpy as np

WARM, AMBER, PALE = (1.0, 0.78, 0.50), (1.0, 0.50, 0.14), (0.90, 0.93, 1.0)
# far up the street: x, y, radius, colour, light. Sizes one to four, few alike, some over one another; three are
# near lamps, really bright
FAR = [(118, 486, 15, AMBER, .34), (232, 724, 40, WARM, .07), (148, 700, 17, WARM, .22), (146, 768, 12, PALE, .05),
       (352, 548, 30, WARM, .19), (384, 578, 13, AMBER, .55), (420, 700, 46, AMBER, .045), (354, 752, 12, PALE, .10),
       (534, 540, 21, WARM, .07), (566, 716, 16, AMBER, .14),
       (668, 500, 36, AMBER, .11), (728, 640, 13, WARM, .42), (690, 728, 24, WARM, .06),
       (874, 560, 14, PALE, .20), (952, 640, 42, AMBER, .075), (890, 726, 12, WARM, .09),
       (62, 590, 13, PALE, .07), (1022, 494, 20, WARM, .12), (262, 424, 12, WARM, .08),
       (800, 424, 22, AMBER, .07), (470, 470, 11, PALE, .06), (500, 830, 26, AMBER, .08),
       (860, 884, 32, AMBER, .05), (706, 868, 12, WARM, .10)]
LAMPS = [(330, 646, 14, WARM, 2.0), (912, 522, 13, AMBER, 2.4), (716, 764, 11, PALE, .6)]


def disc(out, xs, ys, x, y, r, colour, light, soft):
    """A lens's disc: soft, brighter towards its rim, soft over `soft` pixels."""
    d = np.hypot(xs - x, ys - y)
    a = np.clip((r - d) / soft + 0.5, 0, 1)
    a = a * a * (3 - 2 * a)
    a *= 0.72 + 0.5 * np.clip(d / r, 0, 1) ** 3
    out += (a * light)[..., None] * np.array(colour, np.float32)


def morning(far, xs, ys, rng):
    """A wet street on a grey morning, far out of focus: a few large soft shapes and nothing else. One lighter gap of
    sky at the top, dark trees either side, the wet road giving the gap back in two broad smears."""
    def col(r, g, b):
        return np.array((r, g, b), np.float32)

    def soft(x, y, rx, ry, colour, alpha=1.0, edge=0.5):
        d = np.hypot((xs - x) / rx, (ys - y) / ry)
        m = np.clip((1 + edge - d) / (2 * edge), 0, 1)
        m = (m * m * (3 - 2 * m) * alpha)[..., None]
        far[:] = far * (1 - m) + m * colour

    up = np.clip((ys - 380) / 320, 0, 1)[..., None]
    far[:] = (1 - up) * col(0.060, 0.080, 0.118) + up * col(0.022, 0.030, 0.044)
    soft(560, 430, 420, 270, col(0.40, 0.50, 0.68))
    # dark trees: two heavy crowns and a smaller one, with their trunks
    bark = col(0.0030, 0.0055, 0.0060)
    soft(90, 540, 270, 250, bark, 0.95, 0.35)
    soft(1000, 500, 250, 290, bark, 0.95, 0.35)
    soft(350, 650, 140, 170, bark * 2.0, 0.9)
    soft(790, 660, 120, 130, bark * 2.5, 0.85)
    soft(110, 760, 55, 200, bark)
    soft(965, 750, 65, 210, bark)
    # the road, dark and wet
    road = np.clip((ys - 690) / 90, 0, 1)[..., None]
    far[:] = far * (1 - road) + road * col(0.010, 0.014, 0.022)
    soft(640, 800, 110, 200, col(0.20, 0.26, 0.37), 0.9)
    soft(210, 820, 75, 170, col(0.13, 0.17, 0.25), 0.85)
    soft(930, 830, 80, 160, col(0.11, 0.145, 0.215), 0.85)


def street(sky, left, top, wide, high, out_w, out_h):
    """(far, near): far HxWx3, near HxWx4 premultiplied by its cover, over the art rectangle left, top, wide, high."""
    xs = left + (np.arange(out_w, dtype=np.float32) + 0.5) * wide / out_w
    ys = top + (np.arange(out_h, dtype=np.float32) + 0.5) * high / out_h
    xs, ys = np.meshgrid(xs, ys)
    far = np.zeros((out_h, out_w, 3), np.float32)
    near = np.zeros((out_h, out_w, 4), np.float32)
    rng = np.random.default_rng(11)
    if sky == 'night':
        far += 0.0012 * np.array((0.85, 0.95, 1.15), np.float32)
        for x, y, r, colour, light in FAR:
            big = r >= 24
            disc(far, xs, ys, x, y, r, colour, light * (0.37 if big else 0.55), 3.0 + r * (0.75 if big else 0.32))
        for _ in range(90):   # pinpricks far off
            x, y = rng.uniform(-60, 1140), rng.uniform(150, 1000)
            disc(far, xs, ys, x, y, rng.uniform(4, 8), (WARM, AMBER, PALE)[rng.integers(3)], rng.uniform(.015, .06), 4.0)
        for x, y, r, colour, light in LAMPS:
            disc(far, xs, ys, x, y, r, colour, light, 8.0)
            # its light lying down the wet road
            road = np.exp(-((xs - x) / (r * 0.8)) ** 2) * np.clip((ys - y - r) / 60, 0, 1) * np.exp(-np.maximum(ys - y, 0) / 150)
            far += (road * light * 0.025)[..., None] * np.array(colour, np.float32)
    else:
        morning(far, xs, ys, rng)
    return far, near
