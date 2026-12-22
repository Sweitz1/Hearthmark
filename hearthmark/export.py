"""Sending designs out: machine embroidery files, the thread sheet PDF, SVG and PNG."""
import datetime
import io
import math
import os

from . import __version__, colors, fabrics, hoops, inventory, render
from .stitches import STITCH, JUMP, TRIM

# Who the file is for -> file type. The first one is the safe default for multi-needle machines.
MACHINES = [
    ("dst", "Most multi-needle machines (Tajima .dst)", ".dst"),
    ("pes", "Brother or Baby Lock (.pes)", ".pes"),
    ("jef", "Janome, Elna or Kenmore (.jef)", ".jef"),
    ("exp", "Melco or Bernina (.exp)", ".exp"),
    ("vp3", "Husqvarna Viking or Pfaff (.vp3)", ".vp3"),
    ("xxx", "Singer or Compucon (.xxx)", ".xxx"),
    ("u01", "Barudan (.u01)", ".u01"),
]
MACHINE_EXTS = tuple(m[2] for m in MACHINES)


def to_pattern(plan, design):
    """Build a pyembroidery pattern, centred on the hoop (machines sew from the hoop centre)."""
    import pyembroidery
    hw, hh = hoops.size(design.hoop)
    cx, cy = hw / 2, hh / 2
    p = pyembroidery.EmbPattern()
    p.extras["name"] = design.name[:16]
    first = True
    prev = None
    for block in plan.blocks:
        same_thread = prev is not None and prev.stop and prev.needle == block.needle
        if not same_thread:
            t = pyembroidery.EmbThread()
            t.set_hex_color(block.color)
            t.description = "%s (needle %d)" % (colors.thread_name(block.color), block.needle)
            t.catalog_number = str(block.needle)
            p.add_thread(t)
        if not first:
            # an appliqué stop on the same needle is a STOP; anything else is a colour change
            p.add_command(pyembroidery.STOP if prev.stop and prev.needle == block.needle else pyembroidery.COLOR_CHANGE)
        first = False
        prev = block
        for x, y, cmd in block.points:
            X, Y = (x - cx) * 10.0, (y - cy) * 10.0
            if cmd == STITCH:
                p.add_stitch_absolute(pyembroidery.STITCH, X, Y)
            elif cmd == JUMP:
                p.add_stitch_absolute(pyembroidery.JUMP, X, Y)
            elif cmd == TRIM:
                p.add_command(pyembroidery.TRIM)
    p.add_command(pyembroidery.END)
    return p


def write_machine_file(plan, design, path):
    import pyembroidery
    ext = os.path.splitext(path)[1].lower()
    if ext not in MACHINE_EXTS:
        raise ValueError("Unknown machine file type: %s" % ext)
    pattern = to_pattern(plan, design)
    tmp = path + ".part" + ext
    pyembroidery.write(pattern, tmp, {"max_stitch": 12.1 * 10, "max_jump": 12.1 * 10})
    os.replace(tmp, path)
    return path


def thread_sheet_pdf(plan, design, path):
    """A one-page sheet to keep beside the machine: preview, needles, order, fabric notes."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    fab = fabrics.get(design.fabric)
    _, hoop_label, hw, hh = hoops.get(design.hoop)
    c = canvas.Canvas(path, pagesize=letter)
    W, H = letter
    m = 0.6 * inch
    y = H - m
    c.setFont("Helvetica-Bold", 18)
    c.drawString(m, y, design.name)
    y -= 18
    c.setFont("Helvetica", 9)
    c.drawString(m, y, "Fdesigner Studio %s  ·  %s" % (__version__, datetime.date.today().isoformat()))
    y -= 22
    b = plan.bounds()
    size = "%.0f x %.0f mm (%.2f x %.2f in)" % ((b[2] - b[0]), (b[3] - b[1]), (b[2] - b[0]) / 25.4,
                                                 (b[3] - b[1]) / 25.4) if b else "empty"
    facts = [("Design size", size), ("Hoop", hoop_label), ("Fabric", fab.name),
             ("Stitches", "{:,}".format(plan.stitch_count())), ("Color changes", str(plan.color_changes())),
             ("Trims", str(plan.trims())), ("Appliqu\u00e9 stops", str(plan.stops())), ("Sewing time", "about %d minutes" %
                                            max(1, round(plan.minutes())))]
    c.setFont("Helvetica", 10)
    for k, v in facts:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(m, y, k)
        c.setFont("Helvetica", 10)
        c.drawString(m + 1.3 * inch, y, v)
        y -= 14
    # preview on the right
    img = render.stitches_image(plan, design.hoop, px_per_mm=3.0)
    pw = W / 2 - m
    ph = pw * img.height / img.width
    if ph > 3.6 * inch:
        ph = 3.6 * inch
        pw = ph * img.width / img.height
    c.drawImage(ImageReader(img), W - m - pw, H - m - ph, pw, ph)
    # needles
    y = min(y, H - m - ph) - 24
    c.setFont("Helvetica-Bold", 13)
    c.drawString(m, y, "Needles")
    y -= 18
    used = {}
    for blk in plan.blocks:
        used[blk.needle] = used.get(blk.needle, 0) + blk.stitch_count()
    use = inventory.thread_use(plan)
    for n in range(1, colors.NEEDLES + 1):
        col = design.needles.get(n)
        c.setFont("Helvetica", 10)
        c.drawString(m, y, "Needle %d" % n)
        if col:
            r, g, bb = colors.hex_to_rgb(col)
            c.setFillColorRGB(r / 255, g / 255, bb / 255)
            c.rect(m + 0.8 * inch, y - 3, 0.35 * inch, 12, fill=1, stroke=1)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(m + 1.25 * inch, y, "%s  %s  ·  %s stitches  ·  about %d m" % (
                colors.thread_name(col), col, "{:,}".format(used.get(n, 0)), math.ceil(use.get(n, (0, 0, 0))[1])))
        else:
            c.setFillColorRGB(0.5, 0.5, 0.5)
            c.drawString(m + 0.8 * inch, y, "not used")
            c.setFillColorRGB(0, 0, 0)
        y -= 16
    # order
    y -= 8
    c.setFont("Helvetica-Bold", 13)
    c.drawString(m, y, "Sewing order")
    y -= 16
    c.setFont("Helvetica", 10)
    order = []
    for blk in plan.blocks:
        if not order or order[-1] != blk.needle:
            order.append(blk.needle)
    line = "  →  ".join("needle %d" % n for n in order)
    for chunk in _wrap(line, 95):
        c.drawString(m, y, chunk)
        y -= 13
    # fabric notes
    y -= 8
    c.setFont("Helvetica-Bold", 13)
    c.drawString(m, y, "Before you stitch")
    y -= 16
    c.setFont("Helvetica", 10)
    total, _rows = inventory.embroidery_cost(plan)
    stops = [b.stop for b in plan.blocks if b.stop]
    if stops:
        stops = ["Appliqu\u00e9: cut the patch fabric a little bigger than the shape, and keep curved scissors near."] + \
            ["Machine stop %d: %s" % (i, t) for i, t in enumerate(stops, 1)]
    checks = [t for ok, t in inventory.check(plan) if not ok]
    cost = ("Thread and stabilizer for one sewing: about %s (your prices in My prices)." % inventory.money(total),)
    for note in tuple(stops) + tuple(checks) + cost + fab.notes + ("Stitch a test on a scrap of the same fabric first.",):
        for i, chunk in enumerate(_wrap(note, 100)):
            c.drawString(m, y, ("•  " if i == 0 else "    ") + chunk)
            y -= 13
    c.showPage()
    c.save()
    return path


def _wrap(text, width):
    words, line, out = text.split(), "", []
    for w in words:
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        out.append(line)
    return out


def design_svg(design):
    """The artwork as an SVG in millimetres: opens in Inkscape, Illustrator, CorelDRAW, Affinity and Ink/Stitch."""
    hw, hh = hoops.size(design.hoop)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%smm" height="%smm" viewBox="0 0 %s %s">' % (hw, hh, hw, hh),
           '<title>%s</title>' % _esc(design.name)]
    defs = []
    for s in design.shapes:
        if design.has_tile(s):
            import base64
            if s.material:
                mime, data = "image/jpeg", design.textures[s.material["key"]]
            else:
                from . import patterns, render
                mime, data = "image/png", render.png_bytes(patterns.image(s.pattern, 256))
            defs.append('<pattern id="pat-%s" patternUnits="userSpaceOnUse" width="%.3f" height="%.3f">'
                        '<image href="data:%s;base64,%s" width="%.3f" height="%.3f"/></pattern>' % (
                            s.id, s.pattern_size, s.pattern_size, mime, base64.b64encode(data).decode(),
                            s.pattern_size, s.pattern_size))
    if defs:
        out.append("<defs>" + "".join(defs) + "</defs>")
    for s in design.shapes:
        g = s.geometry
        if s.is_area:
            d = []
            for p in ([g] if g.geom_type == "Polygon" else list(g.geoms)):
                for ring in [p.exterior, *p.interiors]:
                    pts = list(ring.coords)
                    d.append("M" + " L".join("%.3f %.3f" % pt for pt in pts) + " Z")
            fill = "url(#pat-%s)" % s.id if design.has_tile(s) else s.color
            out.append('<path id="%s" fill="%s" fill-rule="evenodd" d="%s"/>' % (s.id, fill, " ".join(d)))
        else:
            lines = [g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))
            for i, ln in enumerate(lines):
                pts = list(ln.coords)
                out.append('<path id="%s-%d" fill="none" stroke="%s" stroke-width="%.2f" d="M%s"/>' % (
                    s.id, i, s.color, s.line_width or 0.4, " L".join("%.3f %.3f" % pt for pt in pts)))
    out.append("</svg>")
    return "\n".join(out)


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def usb_folders():
    """Mounted USB sticks and cards, so the export can offer them first."""
    found = []
    user = os.environ.get("USER") or ""
    for base in ("/media/%s" % user, "/run/media/%s" % user, "/media"):
        if os.path.isdir(base):
            for name in sorted(os.listdir(base)):
                p = os.path.join(base, name)
                if os.path.ismount(p) and os.access(p, os.W_OK) and p not in found:
                    found.append(p)
    return found
