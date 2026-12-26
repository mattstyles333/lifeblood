"""One lock screen picture from a render of the scene: lock_still.py NAME render.png OUT.webp (look_stills.sh --lock)."""
import io
import sys

from PIL import Image

name, source, out = sys.argv[1:4]
picture = Image.open(source).convert("RGB")
if name == "glass":
    # Its gem sits where the phone's clock goes. The ground is black, so the whole picture moves down; the pet was
    # rendered that much higher.
    moved = Image.new("RGB", picture.size)
    moved.paste(picture, (0, 300))
    picture = moved
elif name == "strand":
    # The ribbon would cross the clock's last figure: the upper part moves aside, easing back to nothing by the pet.
    wide, tall = picture.size
    moved = picture.copy()
    for y in range(int(tall * 0.66)):
        t = min(max((0.66 - y / tall) / 0.3, 0.0), 1.0)
        dx = round(100 * t * t * (3 - 2 * t))
        if dx:
            row = picture.crop((0, y, wide, y + 1))
            moved.paste(row.crop((0, 0, 1, 1)).resize((dx, 1)), (0, y))
            moved.paste(row, (dx, y))
    picture = moved
elif name == "world":
    picture = picture.crop((0, picture.height - 2340, 1080, picture.height))
for quality in range(92, 30, -4):
    data = io.BytesIO()
    picture.save(data, "WEBP", quality=quality, method=6)
    if data.tell() <= 200_000:
        break
open(out, "wb").write(data.getvalue())
print(f"{name}: {data.tell()} bytes, quality {quality}")
