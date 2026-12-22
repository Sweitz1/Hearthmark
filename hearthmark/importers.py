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


# Pictures up to 8K (7680 x 4320) and well beyond are fine; this only guards against broken files.
MAX_PIXELS = 400_000_000

DETAIL_LEVELS = [("low", "Low (fast, bold shapes)", 300), ("medium", "Medium", 700),
                 ("high", "High", 1400), ("very-high", "Very high (slow on a Pi, for 4K and 8K pictures)", 2400)]


def open_picture(path_or_image, max_px=None):
    """Open a picture as RGB, turned the right way up, optionally shrunk so its longest side is max_px.

    Large JPEGs are decoded at reduced size straight away, which keeps 8K photos
    quick and light on memory.
    """
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    img = path_or_image if hasattr(path_or_image, "mode") else Image.open(path_or_image)
    if max_px and getattr(img, "format", None) == "JPEG":
        img.draft("RGB", (max_px, max_px))
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("RGB")
    if max_px and max(img.size) > max_px:
        k = max_px / max(img.size)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    return img


def _mask_polygons(mask, mm, min_area=2.0, smooth=0.6):
    """Turn a boolean pixel mask (rows of bools) into smoothed polygons in millimetres."""
    from shapely.geometry import MultiPolygon
    boxes = []
    for y, row in enumerate(mask):
        x, w = 0, len(row)
        while x < w:
            if row[x]:
                x0 = x
                while x < w and row[x]:
                    x += 1
                boxes.append(box(x0 * mm, y * mm, x * mm, (y + 1) * mm))
            else:
                x += 1
    if not boxes:
        return None
    area = unary_union(boxes).buffer(mm * 0.3).buffer(-mm * 0.3).simplify(mm * smooth)
    polys = [g for g in getattr(area, "geoms", [area]) if g.geom_type == "Polygon" and g.area > min_area]
    if not polys:
        return None
    return polys[0] if len(polys) == 1 else MultiPolygon(polys)


def trace_image(path, max_colors=colors.NEEDLES, width_mm=90.0, drop_background=True, detail=700):
    """Extract flat color areas from a picture, at most `max_colors` of them.

    `detail` is how many pixels across the picture is worked at: more detail
    keeps finer shapes but takes longer. Good for logos, clip art, paintings and
    bold drawings; photos give a poster-like result.
    """
    import numpy as np
    from PIL import Image

    img = open_picture(path, max_px=detail)
    keep = max_colors + (1 if drop_background else 0)
    q = img.quantize(colors=min(256, keep * 2), method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()
    idx = np.asarray(q)
    h, w = idx.shape
    counts = {int(i): int(c) for i, c in zip(*np.unique(idx, return_counts=True))}
    hexes = {i: colors.rgb_to_hex(pal[i * 3:i * 3 + 3]) for i in counts}
    # merge near-identical shades (anti-aliased edges), most common first
    rep = {}
    for i in sorted(counts, key=lambda k: -counts[k]):
        for r in sorted(set(rep.values())):
            if colors.distance(hexes[i], hexes[r]) < 14:
                rep[i] = r
                break
        else:
            rep[i] = i
    reps = sorted(set(rep.values()), key=lambda k: -sum(counts[i] for i in rep if rep[i] == k))
    if len(reps) > keep:
        weights = {hexes[r]: sum(counts[i] for i in rep if rep[i] == r) for r in reps}
        merged = colors.reduce_palette([hexes[r] for r in reps], weights, keep)
        back = {hexes[r]: r for r in reps}
        rep = {i: back[merged[hexes[rep[i]]]] for i in rep}
    lut = np.zeros(256, dtype=np.int32)
    for i, r in rep.items():
        lut[i] = r
    lab = lut[idx]
    # the background is the most common color along the border
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, cnt = np.unique(border, return_counts=True)
    background = int(vals[np.argmax(cnt)]) if drop_background else None
    mm = width_mm / w
    shapes = []
    for c in sorted(set(int(v) for v in np.unique(lab)), key=lambda k: -int((lab == k).sum())):
        if c == background:
            continue
        geom = _mask_polygons((lab == c).tolist(), mm, min_area=max(2.0, mm * mm * 4))
        if geom is None:
            continue
        hexc = hexes[c]
        shapes.append(Shape(geometry=geom, color=hexc, name=colors.thread_name(hexc)))
    shapes.sort(key=lambda s: -s.geometry.area)     # larger areas first, details sew on top
    return shapes[:max_colors * 6]


def _thin(mask):
    """Zhang-Suen thinning: shrink strokes to 1-pixel-wide centre lines."""
    import numpy as np
    img = np.pad(mask.astype(np.uint8), 1)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            P = img
            p2, p3, p4 = P[:-2, 1:-1], P[:-2, 2:], P[1:-1, 2:]
            p5, p6, p7 = P[2:, 2:], P[2:, 1:-1], P[2:, :-2]
            p8, p9 = P[1:-1, :-2], P[:-2, :-2]
            c = P[1:-1, 1:-1]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            B = sum(n.astype(np.int32) for n in nb)
            seq = nb + [p2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.int32) for i in range(8))
            if step == 0:
                m = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                m = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            kill = (c == 1) & (B >= 2) & (B <= 6) & (A == 1) & m
            if kill.any():
                changed = True
                img[1:-1, 1:-1][kill] = 0
    return img[1:-1, 1:-1].astype(bool)


def _skeleton_paths(sk):
    """Follow a 1-pixel skeleton into polylines (lists of (x, y) pixel centres)."""
    import numpy as np
    ys, xs = np.nonzero(sk)
    pts = set(zip(xs.tolist(), ys.tolist()))
    nbrs = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]

    def around(p):
        out = []
        for dx, dy in nbrs:
            q = (p[0] + dx, p[1] + dy)
            if q not in pts:
                continue
            # a diagonal step that can also be made through a side pixel is not a separate branch
            if dx and dy and ((p[0] + dx, p[1]) in pts or (p[0], p[1] + dy) in pts):
                continue
            out.append(q)
        return out

    deg = {p: len(around(p)) for p in pts}
    used = set()
    paths = []

    def edge_key(a, b):
        return (a, b) if a <= b else (b, a)

    def walk(start, nxt):
        path = [start, nxt]
        used.add(edge_key(start, nxt))
        prev, cur = start, nxt
        while deg.get(cur, 0) == 2:
            options = [q for q in around(cur) if q != prev and edge_key(cur, q) not in used]
            if not options:
                break
            prev, cur = cur, options[0]
            used.add(edge_key(prev, cur))
            path.append(cur)
        return path

    nodes = [p for p in pts if deg[p] != 2]
    for n in sorted(nodes):
        for q in around(n):
            if edge_key(n, q) not in used:
                paths.append(walk(n, q))
    for p in sorted(pts):      # closed loops with no ends
        for q in around(p):
            if edge_key(p, q) not in used:
                paths.append(walk(p, q))
    return paths


def trace_lines(path, width_mm=90.0, detail=700, color="#1b2a4a", darkness=None):
    """Extract a line drawing (a sketch, an outline, a coloring page) as stitch lines.

    Dark strokes are thinned to their centre lines and become running-stitch
    lines, the classic 'redwork' look.
    """
    import numpy as np
    img = open_picture(path, max_px=detail).convert("L")
    a = np.asarray(img, dtype=np.uint8)
    if darkness is None:        # Otsu's threshold between ink and paper
        hist = np.bincount(a.ravel(), minlength=256).astype(float)
        total = a.size
        sum_all = (hist * np.arange(256)).sum()
        best, wb, sb, darkness = -1.0, 0.0, 0.0, 128
        for t in range(256):
            wb += hist[t]
            if wb == 0 or wb == total:
                continue
            sb += t * hist[t]
            mb, mf = sb / wb, (sum_all - sb) / (total - wb)
            between = wb * (total - wb) * (mb - mf) ** 2
            if between > best:
                best, darkness = between, t
    ink = a <= darkness
    if ink.mean() > 0.5:        # light lines on a dark background
        ink = ~ink
    sk = _thin(ink)
    mm = width_mm / a.shape[1]
    from shapely.geometry import MultiLineString
    from shapely.ops import linemerge
    raw = [LineString([((x + 0.5) * mm, (y + 0.5) * mm) for x, y in p]) for p in _skeleton_paths(sk) if len(p) >= 2]
    if not raw:
        return []
    merged = linemerge(MultiLineString(raw))
    parts = [g for g in getattr(merged, "geoms", [merged])]
    keep = [g.simplify(mm * 0.8) for g in parts if g.length >= max(1.5, mm * 3)]
    if not keep:
        return []
    geom = keep[0] if len(keep) == 1 else MultiLineString(keep)
    return [Shape(geometry=geom, color=color, name="Line drawing", stitch="auto")]


def load_stitch_file(path):
    """Read a machine embroidery file for viewing, playing and converting.

    Returns a list of (color, segments) per thread color, where each segment is
    a list of (x, y) in millimetres sewn without a jump. Stitch files keep the
    stitches but not the editable shapes.
    """
    import pyembroidery
    pattern = pyembroidery.read(path)
    if pattern is None:
        raise ValueError("Fdesigner Studio could not read this embroidery file.")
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
    raise ValueError("Fdesigner Studio can't open %s files as artwork yet." % ext)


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
    from PySide6.QtGui import QFontInfo
    return [Shape(geometry=geom, color=color, name="Text: %s" % text, font=QFontInfo(font).family())]
