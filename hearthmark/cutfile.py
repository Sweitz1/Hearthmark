"""Cut files for vinyl cutters, laser cutters and fabric cutters from a design's shapes.

* SVG: cut lines as red hairlines, engraving as black fills (LightBurn, LaserGRBL, xTool,
  Glowforge, Cricut Design Space and Silhouette Studio all read it), true size in millimetres.
* DXF (R12): closed polylines in millimetres, layer CUT (and ENGRAVE for the fills).
* HP-GL (.plt): for vinyl and pattern cutters (Roland, Graphtec, USCutter and others), sent through
  My machines like a plotter.

`which` picks what to cut: every area's outline, only appliqué patches (to cut the fabric patches
before stitching), or the lines too. Leather and craft laser work uses the same file.
"""
import re

from shapely.geometry import LineString

from . import sewing

KERF = {"none": 0.0, "laser": 0.1, "blade": 0.0}       # mm to grow each cut (laser beam half-width)


def cut_paths(design, which="areas", offset=0.0):
    """[(kind, [(x, y), ...], closed)] in mm, y down. kind: "cut" or "engrave"."""
    out = []
    for sh in design.shapes:
        if which == "applique" and sh.stitch != "applique":
            continue
        g = sh.geometry
        if sh.is_area:
            if offset:
                g = g.buffer(offset, join_style=2)
            polys = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
            for p in polys:
                if p.is_empty:
                    continue
                for ring in (p.exterior, *p.interiors):
                    out.append(("cut", [tuple(c) for c in ring.coords][:-1], True))
        elif which == "all":
            lines = [g] if isinstance(g, LineString) else list(getattr(g, "geoms", []))
            for ln in lines:
                out.append(("engrave", [tuple(c) for c in ln.coords], False))
    return out


def _bounds(paths, margin=5.0):
    xs = [x for _k, pts, _c in paths for x, _y in pts]
    ys = [y for _k, pts, _c in paths for _x, y in pts]
    if not xs:
        return 0, 0, 10, 10
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin


def to_svg(paths):
    x0, y0, x1, y1 = _bounds(paths)
    w, h = x1 - x0, y1 - y0
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">' % (w, h, w, h)]
    for kind, pts, closed in paths:
        d = "M" + " L".join("%.3f,%.3f" % (x - x0, y - y0) for x, y in pts) + (" Z" if closed else "")
        if kind == "cut":
            out.append('<path d="%s" fill="none" stroke="#ff0000" stroke-width="0.01"/>' % d)
        else:
            out.append('<path d="%s" fill="none" stroke="#000000" stroke-width="0.2"/>' % d)
    out.append("</svg>")
    return "\n".join(out) + "\n"


def to_dxf(paths):
    x0, y0, _x1, y1 = _bounds(paths)
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for kind, pts, closed in paths:
        layer = "CUT" if kind == "cut" else "ENGRAVE"
        out += ["0", "POLYLINE", "8", layer, "66", "1", "70", "1" if closed else "0"]
        for x, y in pts:
            out += ["0", "VERTEX", "8", layer, "10", "%.3f" % (x - x0), "20", "%.3f" % (y1 - y)]
        out += ["0", "SEQEND", "8", layer]
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\r\n".join(out) + "\r\n"


def to_hpgl(paths):
    x0, y0, x1, y1 = _bounds(paths)
    d = sewing.Drawing(x1 - x0, y1 - y0)
    for kind, pts, closed in paths:
        if kind == "cut":
            d.paths.append(("cut", [(x - x0, y - y0) for x, y in pts], closed))
    return sewing.to_hpgl(d, cut_only=True)


def write(design, path, which="areas", tool="blade"):
    """Write SVG, DXF or PLT by the file's extension. Returns (path, number of cuts)."""
    paths = cut_paths(design, which, KERF.get(tool, 0.0))
    if not any(k == "cut" for k, _p, _c in paths):
        raise ValueError("Nothing to cut: draw an area first%s." % (
            ", and set its stitch to Appliqu\u00e9" if which == "applique" else ""))
    ext = re.sub(r".*\.", ".", path.lower())
    text = {".svg": to_svg, ".dxf": to_dxf, ".plt": to_hpgl, ".hpgl": to_hpgl}.get(ext)
    if not text:
        raise ValueError("Cut files are SVG, DXF or PLT.")
    with open(path, "w", encoding="ascii", errors="replace", newline="") as f:
        f.write(text(paths))
    return path, sum(1 for k, _p, _c in paths if k == "cut")
