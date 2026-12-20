"""Bringing artwork in: SVG drawings, pictures (traced to 8 colors or fewer), and embroidery files."""
import os

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from . import colors
from .model import Shape, polygon_from_rings

PX_TO_MM = 25.4 / 96.0

IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp")
VECTOR_TYPES = (".svg",)
STITCH_TYPES = (".dst", ".pes", ".jef", ".exp", ".vp3", ".xxx", ".u01", ".pec", ".hus", ".sew",
                ".shv", ".vip", ".csd", ".10o", ".100", ".dsz", ".dsb", ".tbf", ".pcs")


def _color_hex(c):
    try:
        if c is None or c.value is None:
            return None
        if getattr(c, "alpha", 255) == 0:
            return None
        return "#%02x%02x%02x" % (c.red, c.green, c.blue)
    except AttributeError:
        return None


def _sample_subpath(sub, tolerance=0.15):
    """Points along an svgelements sub-path, in px."""
    pts = []
    for seg in sub:
        name = type(seg).__name__
        if name == "Move":
            if seg.end is not None:
                pts.append((seg.end.x, seg.end.y))
            continue
        if name in ("Line", "Close"):
            if seg.end is not None:
                pts.append((seg.end.x, seg.end.y))
            continue
        try:
            length = seg.length(error=1e-3)
        except Exception:
            length = 10.0
        n = max(2, min(400, int(length * PX_TO_MM / tolerance)))
        for i in range(1, n + 1):
            p = seg.point(i / n)
            pts.append((p.x, p.y))
    return pts


def load_svg(path):
    """Read an SVG file into shapes. Filled areas become fills; strokes become lines."""
    from svgelements import SVG, Path, Shape as SvgShape, Text

    svg = SVG.parse(path, reify=True, ppi=96.0)
    shapes = []
    for el in svg.elements():
        if isinstance(el, Text) or not isinstance(el, SvgShape):
            continue
        if not el.values.get("visibility", "visible") == "visible":
            continue
        p = abs(Path(el))      # apply any remaining transform (rotations etc.)
        if len(p) == 0:
            continue
        subs = []
        for sub in p.as_subpaths():
            pts = [(x * PX_TO_MM, y * PX_TO_MM) for x, y in _sample_subpath(sub)]
            if len(pts) >= 2:
                subs.append(pts)
        fill = _color_hex(el.fill)
        stroke = _color_hex(el.stroke)
        name = el.values.get("id", "") or ""
        if fill:
            area = polygon_from_rings([s for s in subs if len(s) >= 3])
            if not area.is_empty and area.area > 0.2:
                shapes.append(Shape(geometry=area, color=fill, name=name))
        if stroke:
            width = (el.stroke_width or 1.0) * PX_TO_MM
            for s in subs:
                shapes.append(Shape(geometry=LineString(s), color=stroke, name=name,
                                    line_width=round(width, 2) if width >= 1.0 else 0.0))
    return shapes


def trace_image(path, max_colors=colors.NEEDLES, width_mm=90.0, drop_background=True, detail=160):
    """Trace a picture into flat color areas, at most `max_colors` of them.

    The picture is shrunk to `detail` pixels across, reduced to a few colors,
    and each color's pixels become smoothed areas. Good for logos, clip art and
    bold drawings; photos give a poster-like result.
    """
    from PIL import Image

    img = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    img = Image.alpha_composite(bg, img).convert("RGB")
    scale = detail / max(img.width, img.height)
    if scale < 1:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    keep = max_colors + (1 if drop_background else 0)
    q = img.quantize(colors=keep * 2, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()
    w, h = q.size
    px = q.load()
    counts = {}
    for y in range(h):
        for x in range(w):
            counts[px[x, y]] = counts.get(px[x, y], 0) + 1
    hexes = {i: colors.rgb_to_hex(pal[i * 3:i * 3 + 3]) for i in counts}
    # merge near-identical shades (anti-aliased edges), most common first
    rep = {}
    for i in sorted(counts, key=lambda k: -counts[k]):
        for r in set(rep.values()):
            if colors.distance(hexes[i], hexes[r]) < 14:
                rep[i] = r
                break
        else:
            rep[i] = i
    # then down to the color limit
    reps = sorted(set(rep.values()), key=lambda k: -sum(counts[i] for i in rep if rep[i] == k))
    if len(reps) > keep:
        weights = {hexes[r]: sum(counts[i] for i in rep if rep[i] == r) for r in reps}
        merged = colors.reduce_palette([hexes[r] for r in reps], weights, keep)
        back = {hexes[r]: r for r in reps}
        rep = {i: back[merged[hexes[rep[i]]]] for i in rep}
    # the background is the most common color along the border
    border = {}
    for x in range(w):
        for y in (0, h - 1):
            border[rep[px[x, y]]] = border.get(rep[px[x, y]], 0) + 1
    for y in range(h):
        for x in (0, w - 1):
            border[rep[px[x, y]]] = border.get(rep[px[x, y]], 0) + 1
    background = max(border, key=border.get) if (drop_background and border) else None
    mm = width_mm / w
    by_color = {}
    for y in range(h):
        x = 0
        while x < w:
            c = rep[px[x, y]]
            x0 = x
            while x < w and rep[px[x, y]] == c:
                x += 1
            if c != background:
                by_color.setdefault(c, []).append(box(x0 * mm, y * mm, x * mm, (y + 1) * mm))
    shapes = []
    for c, boxes in sorted(by_color.items(), key=lambda kv: -len(kv[1])):
        area = unary_union(boxes).buffer(mm * 0.3).buffer(-mm * 0.3).simplify(mm * 0.6)
        polys = [g for g in getattr(area, "geoms", [area]) if g.geom_type == "Polygon" and g.area > 2.0]
        if not polys:
            continue
        from shapely.geometry import MultiPolygon
        geom = polys[0] if len(polys) == 1 else MultiPolygon(polys)
        hexc = hexes[c]
        shapes.append(Shape(geometry=geom, color=hexc, name=colors.thread_name(hexc)))
    # larger areas first, so small details sew on top
    shapes.sort(key=lambda s: -s.geometry.area)
    return shapes[:max_colors * 6]


def load_stitch_file(path):
    """Read a machine embroidery file for viewing, playing and converting.

    Returns a list of (color, segments) per thread color, where each segment is
    a list of (x, y) in millimetres sewn without a jump. Stitch files keep the
    stitches but not the editable shapes.
    """
    import pyembroidery
    pattern = pyembroidery.read(path)
    if pattern is None:
        raise ValueError("Hearthmark could not read this embroidery file.")
    blocks = []
    for block, thread in pattern.get_as_colorblocks():
        segs, cur = [], []
        for x, y, cmd in block:
            if (cmd & pyembroidery.COMMAND_MASK) == pyembroidery.STITCH:
                cur.append((x / 10.0, y / 10.0))
            else:
                if len(cur) >= 2:
                    segs.append(cur)
                cur = []
        if len(cur) >= 2:
            segs.append(cur)
        color = "#%06x" % (thread.color & 0xFFFFFF) if thread is not None else "#000000"
        if segs:
            blocks.append((color, segs))
    return blocks


def load_any(path, **kw):
    ext = os.path.splitext(path)[1].lower()
    if ext in VECTOR_TYPES:
        return load_svg(path)
    if ext in IMAGE_TYPES:
        return trace_image(path, **kw)
    raise ValueError("Hearthmark can't open %s files as artwork yet." % ext)


def text_shapes(text, font_family="Serif", height_mm=30.0, color="#1b2a4a", bold=False, italic=False):
    """Turn typed text (a monogram, a name) into filled shapes. Needs Qt's font engine."""
    from PySide6.QtGui import QFont, QPainterPath, QGuiApplication
    if QGuiApplication.instance() is None:
        import sys
        QGuiApplication(sys.argv[:1] or ["hearthmark"])
    font = QFont(font_family)
    font.setPointSizeF(100.0)
    font.setBold(bold)
    font.setItalic(italic)
    path = QPainterPath()
    path.addText(0, 0, font, text)
    r = path.boundingRect()
    if r.height() <= 0:
        return []
    k = height_mm / r.height()
    rings = []
    for poly in path.toSubpathPolygons():
        pts = [((p.x() - r.left()) * k, (p.y() - r.top()) * k) for p in poly]
        if len(pts) >= 3:
            rings.append(pts)
    geom = polygon_from_rings(rings)
    if geom.is_empty:
        return []
    return [Shape(geometry=geom, color=color, name="Text: %s" % text)]
