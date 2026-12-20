"""Pictures of designs and stitches (for previews, the thread sheet and checks). Uses Pillow only."""
import io

from PIL import Image, ImageDraw

from . import colors, hoops
from .stitches import STITCH


def _shade(hex_color, k):
    r, g, b = colors.hex_to_rgb(hex_color)
    return tuple(max(0, min(255, int(c * k))) for c in (r, g, b))


def stitches_image(plan, hoop_key, px_per_mm=4.0, background=(250, 248, 243), fabric_texture=True,
                   upto=None, show_hoop=True):
    """Draw the stitches as thread: each stitch a thick line with a lighter highlight down its middle."""
    hw, hh = hoops.size(hoop_key)
    # draw larger then shrink, for smooth thread; less oversampling for 4K and 8K pictures
    s = max(1, min(4, int(12000 // max(hw * px_per_mm, hh * px_per_mm, 1))))
    W, H = int(hw * px_per_mm * s), int(hh * px_per_mm * s)
    img = Image.new("RGB", (W, H), background)
    d = ImageDraw.Draw(img)
    if fabric_texture:
        step = int(1.0 * px_per_mm * s)
        tone = tuple(max(0, c - 8) for c in background)
        for x in range(0, W, max(2, step)):
            d.line([(x, 0), (x, H)], fill=tone, width=1)
    if show_hoop:
        d.rectangle([2, 2, W - 3, H - 3], outline=(170, 160, 140), width=max(2, s))
    k = px_per_mm * s
    thread_w = max(2, int(0.4 * k))
    count = 0
    for block in plan.blocks:
        dark, light = _shade(block.color, 0.8), _shade(block.color, 1.25)
        prev = None
        for x, y, cmd in block.points:
            if upto is not None and count >= upto:
                break
            if cmd == STITCH:
                if prev is not None:
                    a, b = (prev[0] * k, prev[1] * k), (x * k, y * k)
                    d.line([a, b], fill=dark, width=thread_w)
                    d.line([a, b], fill=light, width=max(1, thread_w // 3))
                prev = (x, y)
                count += 1
            else:
                prev = (x, y) if cmd != "trim" else None
                if cmd == "jump":
                    prev = (x, y)
    return img.resize((W // s, H // s), Image.LANCZOS)


def design_image(design, px_per_mm=4.0, background=(255, 255, 255)):
    """Flat picture of the artwork (before stitches)."""
    hw, hh = hoops.size(design.hoop)
    W, H = int(hw * px_per_mm), int(hh * px_per_mm)
    img = Image.new("RGB", (W, H), background)
    d = ImageDraw.Draw(img)
    k = px_per_mm
    for sh in design.shapes:
        g = sh.geometry
        polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
        if design.has_tile(sh) and polys:
            from . import patterns
            mask = Image.new("L", (W, H), 0)
            md = ImageDraw.Draw(mask)
            for p in polys:
                md.polygon([(x * k, y * k) for x, y in p.exterior.coords], fill=255)
                for hole in p.interiors:
                    md.polygon([(x * k, y * k) for x, y in hole.coords], fill=0)
            tile = max(4, int(sh.pattern_size * k))
            if tile <= 2048:
                fill = patterns.tile_fill(design.tile_image(sh, tile), W, H)
            else:
                fill = design.tile_image(sh, 2048).resize((tile, tile)).crop((0, 0, W, H))
            img.paste(fill, (0, 0), mask)
            continue
        for p in polys:
            d.polygon([(x * k, y * k) for x, y in p.exterior.coords], fill=colors.hex_to_rgb(sh.color))
            for hole in p.interiors:
                d.polygon([(x * k, y * k) for x, y in hole.coords], fill=background)
        lines = [g] if g.geom_type == "LineString" else [p for p in getattr(g, "geoms", []) if p.geom_type == "LineString"]
        for ln in lines:
            d.line([(x * k, y * k) for x, y in ln.coords], fill=colors.hex_to_rgb(sh.color),
                   width=max(1, int((sh.line_width or 0.4) * k)))
    return img


SIZES = [("hd", "HD (1920 pixels across)", 1920), ("4k", "4K (3840 pixels across)", 3840),
         ("8k", "8K (7680 pixels across)", 7680)]


def px_per_mm_for(width_mm, height_mm, longest_px):
    return longest_px / max(width_mm, height_mm, 1e-6)


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def cutout(draw):
    """RGBA picture from a function that draws on a given background colour: drawn twice, on black
    and on white, so soft edges keep their true transparency."""
    import numpy as np
    a = np.asarray(draw((0, 0, 0)), np.float32)
    b = np.asarray(draw((255, 255, 255)), np.float32)
    alpha = np.clip(255 - (b - a).mean(axis=2), 0, 255)
    safe = np.where(alpha > 0, alpha, 1)[..., None]
    rgb = np.clip(a * 255 / safe, 0, 255)
    out = np.dstack([rgb, alpha]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _font(size):
    from PIL import ImageFont
    for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def blueprint_image(design, px_per_mm=4.0, selected=()):
    """The design as a technical drawing: outlines on blueprint blue, a 10 mm grid and the sizes."""
    hw, hh = hoops.size(design.hoop)
    k = px_per_mm
    pad = int(14 * k)
    W, H = int(hw * k) + 2 * pad, int(hh * k) + 2 * pad
    img = Image.new("RGB", (W, H), (14, 52, 96))
    d = ImageDraw.Draw(img)
    for i in range(0, int(hw) + 1, 10):
        d.line([(pad + i * k, pad), (pad + i * k, pad + hh * k)], fill=(32, 78, 128) if i % 50 else (52, 104, 158))
    for j in range(0, int(hh) + 1, 10):
        d.line([(pad, pad + j * k), (pad + hw * k, pad + j * k)], fill=(32, 78, 128) if j % 50 else (52, 104, 158))
    d.rectangle([pad, pad, pad + hw * k, pad + hh * k], outline=(140, 190, 235), width=2)
    line_w = max(1, int(k / 2))

    def P(x, y):
        return (pad + x * k, pad + y * k)
    for sh in design.shapes:
        col = (255, 214, 102) if sh.id in selected else (190, 235, 255)
        g = sh.geometry
        rings = []
        if sh.is_area:
            for p in ([g] if g.geom_type == "Polygon" else list(g.geoms)):
                rings += [list(p.exterior.coords)] + [list(r.coords) for r in p.interiors]
        else:
            rings = [list(l.coords) for l in ([g] if g.geom_type == "LineString" else list(getattr(g, "geoms", [])))]
        for r in rings:
            if len(r) > 1:
                d.line([P(*c) for c in r], fill=col, width=line_w)
    f = _font(max(10, int(3.2 * k)))
    b = design.bounds()
    if b:
        x0, y0, x1, y1 = b
        dim = (255, 214, 102)
        y = pad + y1 * k + 5 * k
        d.line([P(x0, y1 + 5), P(x1, y1 + 5)], fill=dim, width=1)
        for x in (x0, x1):
            d.line([P(x, y1 + 3), P(x, y1 + 7)], fill=dim, width=1)
        d.text(((pad + (x0 + x1) / 2 * k), y + 2), "%.1f mm" % (x1 - x0), fill=dim, font=f, anchor="mt")
        x = pad + x1 * k + 5 * k
        d.line([P(x1 + 5, y0), P(x1 + 5, y1)], fill=dim, width=1)
        for yy in (y0, y1):
            d.line([P(x1 + 3, yy), P(x1 + 7, yy)], fill=dim, width=1)
        d.text((x + 4, pad + (y0 + y1) / 2 * k), "%.1f mm" % (y1 - y0), fill=dim, font=f, anchor="lm")
    d.text((pad, pad - 4 * k), "%s  ·  %s  ·  %d x %d mm" % (design.name, hoops.get(design.hoop)[1].split(",")[0],
                                                                    hw, hh), fill=(190, 235, 255), font=f, anchor="lb")
    return img
