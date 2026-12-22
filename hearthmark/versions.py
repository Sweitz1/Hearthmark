"""Compare a design with one of its earlier versions (each save keeps the previous 20)."""
import json

from PIL import Image, ImageChops, ImageDraw

from . import colors, render, stitches
from .model import Design


def versions(design):
    """[(index, label)] of the earlier versions, newest first. The last history entry is the saved file."""
    out = []
    hist = design.history[:-1] if design.history else []
    for i in range(len(hist) - 1, -1, -1):
        try:
            d = json.loads(hist[i])
            n = len(d.get("shapes", []))
        except ValueError:
            n = 0
        out.append((i, "Version %d (%d shape%s)" % (i + 1, n, "" if n == 1 else "s")))
    return out


def summary(design):
    plan = stitches.plan(design) if design.shapes else None
    b = plan.bounds() if plan else None
    return {"shapes": len(design.shapes),
            "colours": len({s.color.lower() for s in design.shapes}),
            "size": ("%.0f x %.0f mm" % (b[2] - b[0], b[3] - b[1])) if b else "empty",
            "stitches": plan.stitch_count() if plan else 0,
            "minutes": round(plan.minutes()) if plan else 0,
            "fabric": design.fabric}


def differences(old, new):
    """Plain lines saying what changed from `old` to `new`."""
    a, b = summary(old), summary(new)
    lines = []
    for key, label in (("shapes", "Shapes"), ("colours", "Colours"), ("size", "Size"), ("stitches", "Stitches"),
                       ("minutes", "Sewing time, minutes"), ("fabric", "Fabric")):
        if a[key] != b[key]:
            if isinstance(a[key], int) and isinstance(b[key], int):
                lines.append("%s: %s \u2192 %s (%+d)" % (label, "{:,}".format(a[key]), "{:,}".format(b[key]), b[key] - a[key]))
            else:
                lines.append("%s: %s \u2192 %s" % (label, a[key], b[key]))
    old_ids = {s.id: s for s in old.shapes}
    new_ids = {s.id: s for s in new.shapes}
    added = [s for k, s in new_ids.items() if k not in old_ids]
    removed = [s for k, s in old_ids.items() if k not in new_ids]
    changed = [s for k, s in new_ids.items() if k in old_ids and
               (s.to_json() != old_ids[k].to_json())]
    for what, group in (("Added", added), ("Removed", removed), ("Changed", changed)):
        if group:
            lines.append("%s: %s" % (what, ", ".join(s.name or colors.thread_name(s.color) for s in group[:8]) +
                                     (" and %d more" % (len(group) - 8) if len(group) > 8 else "")))
    return lines or ["No differences."]


def side_by_side(old, new, px=360):
    """Old and new pictures next to each other, and a third with what changed in red."""
    ims = []
    for d in (old, new):
        ims.append(render.design_image(d, px_per_mm=px / max(1.0, max(_extent(old), _extent(new)))).convert("RGB"))
    w = max(i.width for i in ims)
    h = max(i.height for i in ims)
    ims = [_pad(i, w, h) for i in ims]
    diff = ImageChops.difference(ims[0], ims[1]).convert("L").point(lambda v: 255 if v > 24 else 0)
    hi = Image.blend(ims[1], Image.new("RGB", (w, h), "white"), 0.6)
    hi.paste(Image.new("RGB", (w, h), (220, 30, 40)), (0, 0), diff)
    out = Image.new("RGB", (3 * w + 40, h + 30), "white")
    dr = ImageDraw.Draw(out)
    for k, (im, label) in enumerate(zip((ims[0], ims[1], hi), ("Earlier", "Now", "What changed"))):
        out.paste(im, (10 + k * (w + 10), 26))
        dr.text((10 + k * (w + 10), 6), label, fill=(60, 60, 60), font=render._font(14))
    return out


def _extent(d):
    from . import hoops
    w, h = hoops.size(d.hoop)
    return max(w, h)


def _pad(im, w, h):
    if im.size == (w, h):
        return im
    out = Image.new("RGB", (w, h), "white")
    out.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return out


def restore(design, index):
    return Design.restore(design, index)
