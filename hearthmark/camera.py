"""Camera assist: use a photo (from a webcam or your phone) at true size.

* Measure: click both ends of something of known length in the photo (a ruler, the hoop's inside,
  a bank card, a sheet of paper) and the photo becomes a guide picture at real size, so a design can
  be placed exactly on a garment, a pocket or a hooped piece of fabric.
* Fabric colour: click on the fabric to read its colour and the nearest thread.

Photos taken at an angle stretch things: hold the camera straight above, as square on as you can.
"""
import math

from . import colors

REFERENCES = [
    ("ruler", "A ruler or tape: type the length", None),
    ("card", "A bank or ID card, long side (85.6 mm)", 85.6),
    ("a4", "A4 paper, long side (297 mm)", 297.0),
    ("letter", "US Letter paper, long side (279.4 mm)", 279.4),
    ("hoop", "The hoop's inside width", "hoop"),
]


def mm_per_px(p1, p2, real_mm):
    d = math.dist(p1, p2)
    if d < 5:
        raise ValueError("The two points are too close together: click both ends of the reference.")
    if not real_mm or real_mm <= 0:
        raise ValueError("Type the real length in millimetres.")
    return real_mm / d


def placement(img_size, scale, hoop_size, key):
    """Underlay placement (mm) for a photo at true size, centred in the hoop."""
    w, h = img_size[0] * scale, img_size[1] * scale
    return {"key": key, "width": w, "x": (hoop_size[0] - w) / 2, "y": (hoop_size[1] - h) / 2,
            "opacity": 0.5, "visible": True, "true_size": True}


def swatch(img, x, y, r=6):
    """(hex, thread name) of the average colour in a small circle around (x, y)."""
    im = img.convert("RGB")
    box = (max(0, int(x - r)), max(0, int(y - r)), min(im.width, int(x + r) + 1), min(im.height, int(y + r) + 1))
    px = list(im.crop(box).getdata())
    if not px:
        raise ValueError("Click inside the photo.")
    rgb = tuple(round(sum(p[i] for p in px) / len(px)) for i in range(3))
    hx = colors.rgb_to_hex(rgb)
    return hx, colors.thread_name(hx)
