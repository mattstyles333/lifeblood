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
    if name == "strand":
        # The ribbon would cross the clock's last figure: the upper part moves aside, easing back to nothing by the pet.
        moved = picture.copy()
        for y in range(int(tall * 0.66)):
            t = min(max((0.66 - y / tall) / 0.3, 0.0), 1.0)
            dx = round(100 * t * t * (3 - 2 * t))
            if dx:
                row = picture.crop((0, y, wide, y + 1))
                moved.paste(row.crop((0, 0, 1, 1)).resize((dx, 1)), (0, y))
                moved.paste(row, (dx, y))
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


def red_by_the_glass(layer, mask):
    """Cast has no light of its own for the pet and he comes out magenta and flat (pet_light.blood). Here he is put
    back to his red, brighter from the glass below, with the side away from the window left dark."""
    box = mask.point(lambda v: 255 if v > 200 else 0).getbbox()
    pixels = layer.load()
    left, top, right, bottom = box
    for y in range(top, bottom):
        up = (y - top) / (bottom - top)
        for x in range(left, right):
            r, g, b = pixels[x, y]
            if r < 24 or r < g * 1.8 or r < b * 1.3:
                continue
            across = (x - left) / (right - left)
            light = (1.30 + 1.20 * up ** 2) * (1.15 - 0.62 * across ** 1.5)
            warm = 14 * up ** 3 * (1.0 - 0.6 * across)
            pixels[x, y] = (min(255, round(r * light)), min(255, round(g * light + warm)), min(255, round(g * light * 0.7)))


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
    if name.startswith("cast") and pet == "bloody":
        red_by_the_glass(with_pet, mask)
    layer = Image.new("RGB", with_pet.size)
    layer.paste(with_pet, mask=mask.point(lambda v: 255 if v else 0))
    layer.putalpha(mask.filter(ImageFilter.GaussianBlur(1)))
    save(layer, out, 46_000)
