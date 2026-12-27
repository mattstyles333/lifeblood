"""Packs Deep's art into host/deep_art.bin, in the packed form of tools/baked.py.

    python3 -P tools/deep_pack.py BAKE_DIR ROCK_DIR

BAKE_DIR holds arm0..3.png from tools/deep_bake.py, ROCK_DIR Poly Haven's dark_rock 1k maps (docs/sources.md).
The art is 1024 x 1600 and goes under the 576 rows `deep_bake` fills: four arms of 1024 x 256, then the rock's colour
and its normal, 512 square each, then the four arms again,
out of focus, 256 x 64 each, side by side: what is seen through the bell.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baked import BOTH, pack  # noqa: E402

bake, rock = Path(sys.argv[1]), Path(sys.argv[2])
tex = np.zeros((1600, 1024, 4), np.uint8)
for arm in range(4):
    a = np.asarray(Image.open(bake / f'arm{arm}.png').convert('RGBA'), np.float32) / 255
    # Premultiplied, so that filtering never bleeds the empty water's colour into a hem.
    a[..., :3] *= a[..., 3:]
    a = a.reshape(256, 2, 1024, 2, 4).mean((1, 3))
    # Five bits of light and six of cover: nothing shows, and it packs to half.
    out = np.round(a * 255)
    out[..., :3] = np.round(out[..., :3] / 4) * 4
    out[..., 3] = np.round(out[..., 3] / 4) * 4
    tex[arm * 256:(arm + 1) * 256] = np.clip(out, 0, 255).astype(np.uint8)
    soft = Image.fromarray(tex[arm * 256:(arm + 1) * 256], 'RGBa').resize((256, 64), Image.BOX)
    soft = np.stack([np.asarray(b.filter(ImageFilter.GaussianBlur(1.6))) for b in soft.split()], -1)
    tex[1536:, arm * 256:(arm + 1) * 256] = soft & 0xfc
for i, name in enumerate(('diff', 'nor_gl')):
    img = Image.open(rock / f'dark_rock_{name}_1k.jpg').convert('RGB').resize((512, 512), Image.LANCZOS)
    a = np.asarray(img, np.uint8) & 0xfc
    tex[1024:1536, i * 512:(i + 1) * 512, :3] = a
    tex[1024:1536, i * 512:(i + 1) * 512, 3] = 255

out = Path(__file__).resolve().parent.parent / 'host' / 'deep_art.bin'
print(out, pack([(BOTH, 0, tex)], out))
