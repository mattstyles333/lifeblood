"""The lock screen's pictures from renders of the scene (look_stills.sh --lock):

lock_still.py NAME bare.png OUT.webp                  the scene with no pet
lock_still.py NAME bare.png OUT.webp pet.png PET      one pet's layer over it: clear wherever the pet changed nothing
"""
import io
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter


def framed(name, path):
    """A render as the phone gets it, moved clear of the phone's clock."""
    picture = Image.open(path).convert("RGB")
    wide, tall = picture.size
    if name == "glass":
        # Its gem sits where the clock goes. The ground is black, so it all moves down; the pet is rendered higher.
        moved = Image.new("RGB", picture.size)
        moved.paste(picture, (0, 300))
        return moved
    if name in ("inside", "deep", "city"):
        # The board and the jellyfish hang where the clock goes: move them down, coming up out of black at the top.
        down, soft = {"inside": (780, 480), "deep": (600, 260), "city": (600, 300)}[name]
        shade = Image.new("L", picture.size, 255)
        shade.paste(Image.linear_gradient("L").resize((wide, soft)), (0, 0))
        moved = Image.new("RGB", picture.size)
        moved.paste(Image.composite(picture, moved, shade), (0, down))
        # The board's darkest grain, too faint to see, goes to true black.
        return moved.point(lambda v: max(0, v - 3)) if name == "inside" else moved
    if name == "hive":
        # The colon is baked into the comb: dark comb from the first figure's place covers it, so no part of a clock
        # stands on the lock screen. The comb comes down, clear of the phone's clock.
        patch = picture.crop((64, 629, 224, 869))
        soft = Image.new("L", patch.size, 0)
        ImageDraw.Draw(soft).rounded_rectangle((18, 18, 142, 222), 56, fill=255)
        picture.paste(patch, (460, 631), soft.filter(ImageFilter.GaussianBlur(9)))
        moved = Image.new("RGB", picture.size)
        moved.paste(picture, (0, 420))
        return moved
    if name == "world":
        return picture.crop((0, tall - 2340, 1080, tall))
    return picture


def parts(mask, step=4):
    """The mask's separate pieces, as lists of cells a quarter the size."""
    small = mask.resize((mask.width // step, mask.height // step), Image.BOX)
    wide, tall = small.size
    left = {(i % wide, i // wide) for i, v in enumerate(small.tobytes()) if v > 40}
    while left:
        piece = [left.pop()]
        for x, y in piece:
            for near in [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if near in left:
                    left.remove(near)
                    piece.append(near)
        yield piece


def unsnored(mask):
    """Takes the "Zz" out of a sleeper's layer: small pieces up beside its head. Closed eyes say it."""
    pieces = sorted(parts(mask), key=len, reverse=True)
    body = [y for _, y in pieces[0]]
    head = min(body) + (max(body) - min(body)) * 0.4
    draw = ImageDraw.Draw(mask)
    for piece in pieces[1:]:
        if len(piece) < len(pieces[0]) / 8 and max(y for _, y in piece) < head:
            for x, y in piece:
                draw.rectangle((x * 4 - 6, y * 4 - 6, x * 4 + 9, y * 4 + 9), fill=0)


def save(picture, out, most):
    for quality in range(92, 30, -4):
        data = io.BytesIO()
        picture.save(data, "WEBP", quality=quality, method=6, alpha_quality=90)
        if data.tell() <= most:
            break
    open(out, "wb").write(data.getvalue())


name, source, out, *rest = sys.argv[1:]
bare = framed(name, source)
if not rest:
    save(bare, out, 150_000)
else:
    with_pet, pet = framed(name, rest[0]), rest[1]
    if name == "strand":
        # The ribbon bends round the pet, so a layer would cover much of the page and its edges would show as lines
        # on the paper: these are whole pictures, which the phone lays over the bare one all the same.
        save(with_pet, out, 90_000)
        sys.exit()
    r, g, b = ImageChops.difference(bare, with_pet).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: min(255, max(0, v - 1) * 60))
    mask = mask.filter(ImageFilter.MaxFilter(5))
    if name == "cast-night":
        unsnored(mask)
    layer = Image.new("RGB", with_pet.size)
    kept = mask.point(lambda v: 255 if v else 0)
    if name in ("inside", "clockwork", "deep", "desert"):
        # Colour a little past the clear edge, or the soft edge takes in black and draws a line round them.
        kept = kept.filter(ImageFilter.MaxFilter(17))
    layer.paste(with_pet, mask=kept)
    layer.putalpha(mask.filter(ImageFilter.GaussianBlur(1)))
    save(layer, out, 46_000)
