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
    """A wet street on a grey morning, out of focus: pale sky above, bare and leafy crowns dark against it, house
    fronts, and the road giving the sky back in long smears."""
    def col(r, g, b):
        return np.array((r, g, b), np.float32)

    def lay(mask, colour):
        far[:] = far * (1 - mask[..., None]) + mask[..., None] * colour

    def dab(x, y, rx, ry, colour, alpha=1.0, soft=5.0):
        d = (np.hypot((xs - x) / rx, (ys - y) / ry) - 1) * min(rx, ry)
        lay(np.clip(0.5 - d / soft, 0, 1) * alpha, colour)

    up = np.clip((ys - 300) / 380, 0, 1)[..., None]
    far[:] = (1 - up) * col(0.42, 0.50, 0.64) + up * col(0.17, 0.21, 0.27)
    # house fronts along the far side, unequal, a few pale windows
    x = -90.0
    while x < 1180:
        w, top = rng.uniform(90, 220), rng.uniform(560, 660)
        lay(np.clip((xs - x) / 8, 0, 1) * np.clip((x + w - xs) / 8, 0, 1) * np.clip((ys - top) / 8, 0, 1),
            col(0.045, 0.055, 0.072) * rng.uniform(0.6, 1.7))
        for _ in range(int(w / 40)):
            dab(x + rng.uniform(10, w - 10), top + rng.uniform(24, 120), rng.uniform(6, 11), rng.uniform(10, 18),
                col(0.20, 0.25, 0.30), 0.7, 8.0)
        x += w
    # the road, dark and wet, lighter where it takes the sky far off
    road = np.clip((ys - 726) / 14, 0, 1)
    far_off = np.exp(-np.maximum(ys - 726, 0) / 90)[..., None]
    wet = col(0.030, 0.042, 0.060) + far_off * col(0.17, 0.21, 0.27)
    far[:] = far * (1 - road[..., None]) + road[..., None] * wet
    for _ in range(40):   # the sky and the fronts, smeared down it
        x, w = rng.uniform(-40, 1120), rng.uniform(6, 26)
        m = np.exp(-((xs - x) / w) ** 2) * np.clip((ys - 740) / 30, 0, 1) * np.exp(-np.maximum(ys - 740, 0) / rng.uniform(60, 260))
        lay(np.clip(m * rng.uniform(0.3, 0.9), 0, 1), col(0.24, 0.30, 0.38) if rng.random() < .5 else col(0.015, 0.02, 0.03))
    # trees: a trunk, limbs, and a crown of many small dabs with the sky between them
    for tx, ty, size in ((40, 500, 140), (172, 520, 120), (300, 468, 140), (455, 540, 110), (640, 462, 150), (760, 540, 100), (880, 490, 130), (1040, 470, 150)):
        bark = col(0.016, 0.020, 0.026)
        dab(tx, 690, 9, 120, bark, 1.0, 6.0)
        for _ in range(9):
            a, long = rng.uniform(-2.7, -0.45), rng.uniform(.5, 1.0) * size
            for k in np.linspace(0, 1, 9):
                dab(tx + np.cos(a) * long * k + rng.uniform(-4, 4), 610 + np.sin(a) * long * k, 7 - 4 * k, 12 - 6 * k, bark, .95, 4.0)
        for _ in range(int(size * 1.8)):
            r, a = np.sqrt(rng.random()) * size, rng.uniform(0, 6.28)
            dab(tx + r * np.cos(a), ty + 40 + r * np.sin(a) * 0.85, rng.uniform(7, 19), rng.uniform(6, 16),
                bark * rng.uniform(0.7, 2.2), rng.uniform(.6, 1.0), 6.0)
    # parked things and the kerb, one dark band
    for _ in range(9):
        dab(rng.uniform(0, 1080), rng.uniform(712, 740), rng.uniform(40, 100), rng.uniform(16, 34), col(0.012, 0.018, 0.028), .9, 10.0)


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
