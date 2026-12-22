"""GarmentCode sewing patterns in and out.

GarmentCode (MIT license, github.com/maria-korosteleva/GarmentCode, pypi.org/project/pygarment) is the
parametric pattern format used by research tools such as GarmentCodeData, AIpparel and ChatGarment.
A pattern is a JSON "specification" of panels: each panel has 2D vertices and edges (straight, or
quadratic, cubic or circular curves) and a 3D placement, and "stitches" say which edges sew together.

Importing makes a Fdesigner Studio sewing pattern (garment "imported") whose pieces print full size, tile,
plot and lay out like Fdesigner Studio's own. Exporting writes Fdesigner Studio's pieces as a GarmentCode
specification so those tools can read them.
"""
import json
import math
import os

import numpy as np

from . import sewing


def _rel_to_abs(start, end, rel):
    """A point given in the edge's own frame (along, across) to pattern coordinates."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    e = end - start
    perp = np.array([-e[1], e[0]])
    return start + rel[0] * e + rel[1] * perp


def _arc_points(p0, p1, r, large, sweep, n=16):
    """Points along an SVG-style circular arc from p0 to p1 (endpoint parameterisation)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = (p0 - p1) / 2
    r = max(abs(r), float(np.linalg.norm(d)) + 1e-9)
    root = math.sqrt(max(0.0, (r * r - d @ d) / max(d @ d, 1e-12)))
    if large == sweep:
        root = -root
    c_ = root * np.array([d[1], -d[0]])
    c = c_ + (p0 + p1) / 2
    a0 = math.atan2(*(p0 - c)[::-1])
    a1 = math.atan2(*(p1 - c)[::-1])
    da = a1 - a0
    if sweep and da < 0:
        da += 2 * math.pi
    elif not sweep and da > 0:
        da -= 2 * math.pi
    return [c + r * np.array([math.cos(a0 + da * k / n), math.sin(a0 + da * k / n)]) for k in range(1, n)]


def _edge_points(start, end, edge, n=16):
    """Points strictly between start and end, in image coordinates (y down), as GarmentCode draws them."""
    cv = edge.get("curvature")
    if not cv:
        return []
    flip = lambda p: [p[0], -p[1]]  # noqa: E731  (GarmentCode keeps curves in y-up edge frames)
    if isinstance(cv, list) or cv.get("type") == "quadratic":
        q = _rel_to_abs(start, end, flip(cv if isinstance(cv, list) else cv["params"][0]))
        t = np.linspace(0, 1, n + 1)[1:-1, None]
        return list((1 - t) ** 2 * start + 2 * (1 - t) * t * q + t * t * np.asarray(end))
    if cv.get("type") == "cubic":
        c1, c2 = (_rel_to_abs(start, end, flip(p)) for p in cv["params"][:2])
        t = np.linspace(0, 1, n + 1)[1:-1, None]
        return list((1 - t) ** 3 * start + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t * t * c2 +
                    t ** 3 * np.asarray(end))
    if cv.get("type") == "circle":
        radius, large, right = cv["params"]
        return _arc_points(start, end, radius, bool(large), not right, n)
    raise ValueError("Unknown curve type in this GarmentCode file: %s" % cv.get("type"))


def read_spec(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    if "pattern" not in spec or "panels" not in spec["pattern"]:
        raise ValueError("This is not a GarmentCode pattern (no panels found).")
    return spec


def panels_from_spec(spec):
    """[{name, outline (mm, y down, from 0,0), notches, stitched edges}] from a specification."""
    props = spec.get("properties", {})
    to_mm = 1000.0 / float(props.get("units_in_meter", 100) or 100)
    stitched = {}
    for st in spec["pattern"].get("stitches", []):
        for side in st:
            if isinstance(side, dict) and "panel" in side:
                stitched.setdefault(side["panel"], set()).add(int(side["edge"]))
    out = []
    for name, panel in spec["pattern"]["panels"].items():
        v = np.array(panel["vertices"], float)
        v[:, 1] *= -1                                     # image coordinates, like GarmentCode's SVG
        pts, notches = [], []
        for k, e in enumerate(panel["edges"]):
            a, b = v[e["endpoints"][0]], v[e["endpoints"][1]]
            mid = _edge_points(a, b, e)
            pts.append(a)
            pts += mid
            if k in stitched.get(name, ()):
                notches.append(mid[len(mid) // 2] if mid else (a + b) / 2)
        P = np.array(pts) * to_mm
        N = np.array(notches) * to_mm if notches else np.zeros((0, 2))
        lo = P.min(0)
        P, N = P - lo, (N - lo if len(N) else N)
        area = 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])
        outline = [(round(float(x), 2), round(float(y), 2)) for x, y in P]
        if area < 0:                                      # keep Hearthmark's winding
            outline.reverse()
        out.append({"name": name, "outline": outline,
                    "notches": [(round(float(x), 2), round(float(y), 2)) for x, y in N],
                    "stitched": sorted(stitched.get(name, ()))})
    return out


def import_file(path, name=None):
    """A Fdesigner Studio sewing pattern (dict) from a GarmentCode specification file."""
    spec = read_spec(path)
    panels = panels_from_spec(spec)
    if not panels:
        raise ValueError("This GarmentCode pattern has no panels.")
    pat = sewing.new_pattern(name or os.path.splitext(os.path.basename(path))[0].replace("_specification", ""),
                             "imported")
    pat["options"] = {"_panels": panels, "_source": os.path.basename(path),
                      "_stitches": len(spec["pattern"].get("stitches", []))}
    pat["sizes"] = [pat["size"]]
    return pat


def pieces(measures, o):
    """Pieces of an imported pattern (the drafting function of the "imported" garment)."""
    out = []
    for p in o.get("_panels", []):
        xs = [q[0] for q in p["outline"]]
        ys = [q[1] for q in p["outline"]]
        cx = (min(xs) + max(xs)) / 2
        h = max(ys) - min(ys)
        out.append(sewing.Piece(p["name"].replace("_", " ").capitalize(), [tuple(q) for q in p["outline"]],
                                grain=((cx, min(ys) + 0.2 * h), (cx, min(ys) + 0.8 * h)),
                                notches=[tuple(q) for q in p.get("notches", [])],
                                note="From GarmentCode (%s). Seams to match: %d." % (
                                    o.get("_source", "file"), len(p.get("stitched", [])))))
    return out


def export_spec(pat, path, size=None):
    """Write the pattern's pieces (seam lines) as a GarmentCode specification. Returns the path."""
    panels = {}
    for i, p in enumerate(sewing.pieces_for(pat, size)):
        pts = p.closed_outline()
        if p.on_fold:                                     # GarmentCode panels are whole: open the fold
            pts = [(-x, y) for x, y in reversed(pts)] + list(pts)
            dedup = []
            for q in pts:
                if not dedup or (abs(q[0] - dedup[-1][0]) > 1e-6 or abs(q[1] - dedup[-1][1]) > 1e-6):
                    dedup.append(q)
            pts = dedup
        verts = [[round(x / 10.0, 3), round(-y / 10.0, 3)] for x, y in pts]   # cm, y up
        n = len(verts)
        key = "".join(c if c.isalnum() else "_" for c in p.name.lower()).strip("_") or "panel"
        while key in panels:
            key += "_%d" % i
        panels[key] = {"translation": [0, 0, 0], "rotation": [0, 0, 0], "vertices": verts,
                       "edges": [{"endpoints": [k, (k + 1) % n]} for k in range(n)]}
    spec = {"pattern": {"panels": panels, "stitches": []},
            "parameters": {}, "parameter_order": [],
            "properties": {"curvature_coords": "relative", "normalize_panel_translation": False,
                           "normalized_edge_loops": True, "units_in_meter": 100,
                           "created_by": "Fdesigner Studio", "garment": pat["garment"]}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    return path
