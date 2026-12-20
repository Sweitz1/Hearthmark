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
    s = 4  # draw at 4x then shrink, for smooth thread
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


def design_image(design, px_per_mm=4.0):
    """Flat picture of the artwork (before stitches)."""
    hw, hh = hoops.size(design.hoop)
    W, H = int(hw * px_per_mm), int(hh * px_per_mm)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    k = px_per_mm
    for sh in design.shapes:
        g = sh.geometry
        polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
        for p in polys:
            d.polygon([(x * k, y * k) for x, y in p.exterior.coords], fill=colors.hex_to_rgb(sh.color))
            for hole in p.interiors:
                d.polygon([(x * k, y * k) for x, y in hole.coords], fill=(255, 255, 255))
        lines = [g] if g.geom_type == "LineString" else [p for p in getattr(g, "geoms", []) if p.geom_type == "LineString"]
        for ln in lines:
            d.line([(x * k, y * k) for x, y in ln.coords], fill=colors.hex_to_rgb(sh.color),
                   width=max(1, int((sh.line_width or 0.4) * k)))
    return img


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
