"""Laser engraving and cutting as G-code, for GRBL diode and CO2 lasers.

Works with LaserGRBL, LightBurn (open the .gcode or send it), xTool, Sculpfun, Ortur, Atomstack,
NEJE and other GRBL lasers. Areas are engraved with a back-and-forth fill, lines are traced, and in
cut mode every outline is cut (holes first, then the outside, so parts don't drop early).

Laser power uses M4 (dynamic power: less power when slowing down at corners) and S0..S1000 by
default ($30=1000 on most GRBL lasers). The settings below are starting points for a 5-10 W diode:
always test on a scrap of the same material first. A laser file never starts by itself.
"""
import math

from shapely.affinity import rotate
from shapely.geometry import LineString, MultiLineString, Polygon

from . import cutfile

# key: (title, engrave power %, engrave speed mm/min, cut power %, cut speed mm/min, cut passes, note)
MATERIALS = {
    "leather": ("Veg-tan leather 2-4 mm", 25, 3000, 90, 250, 2, "Engraves dark brown. Smells: ventilate."),
    "plywood": ("Birch plywood 3 mm", 40, 2500, 100, 200, 2, "Mask with painter's tape to keep it clean."),
    "wood": ("Solid wood (engrave only)", 45, 2000, 100, 150, 4, "Thick wood: engrave only on a diode laser."),
    "felt": ("Wool felt", 15, 4000, 60, 800, 1, "Cuts cleanly; synthetic felt melts at the edge."),
    "cotton": ("Cotton fabric (cut patches)", 10, 5000, 45, 1500, 1, "Cotton only: synthetics give off fumes and melt."),
    "card": ("Card and paper", 8, 5000, 35, 1200, 1, "Hold it flat with magnets; watch for flames."),
    "cork": ("Cork sheet", 20, 3000, 80, 400, 2, "Good for coasters."),
    "acrylic": ("Acrylic (coloured, CO2 or high-power diode)", 30, 2000, 100, 150, 3,
                "A diode laser cannot cut clear or blue acrylic."),
}
NEVER = "Never laser PVC, vinyl, faux leather or anything with chlorine: the fumes are toxic and rust the machine."


def material(key):
    t, ep, es, cp, cs, n, note = MATERIALS.get(key, MATERIALS["leather"])
    return {"title": t, "engrave_power": ep, "engrave_speed": es, "cut_power": cp, "cut_speed": cs,
            "passes": n, "note": note}


def _hatch(poly, interval, angle):
    """Back-and-forth fill lines for one polygon, as lists of points."""
    if angle:
        poly = rotate(poly, -angle, origin=(0, 0))
    x0, y0, x1, y1 = poly.bounds
    rows, y, flip = [], y0 + interval / 2, False
    while y < y1:
        cut = poly.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]))
        segs = [cut] if isinstance(cut, LineString) else list(getattr(cut, "geoms", []))
        segs = sorted((s for s in segs if isinstance(s, LineString) and s.length > 0.05), key=lambda s: s.bounds[0])
        if flip:
            segs = [LineString(list(s.coords)[::-1]) for s in segs[::-1]]
        rows.extend(segs)
        y += interval
        flip = not flip
    if angle:
        rows = [rotate(s, angle, origin=(0, 0)) for s in rows]
    return [list(s.coords) for s in rows]


def jobs(design, mode="engrave", interval=0.1, angle=0.0):
    """[(kind, points)] kind = 'fill', 'line' or 'cut'; points in mm, y down."""
    out = []
    if mode in ("engrave", "both"):
        for sh in design.shapes:
            g = sh.geometry
            if sh.is_area:
                polys = [g] if isinstance(g, Polygon) else list(getattr(g, "geoms", []))
                for p in polys:
                    out.extend(("fill", pts) for pts in _hatch(p, interval, angle))
            else:
                lines = [g] if isinstance(g, LineString) else list(g.geoms) if isinstance(g, MultiLineString) else []
                out.extend(("line", list(ln.coords)) for ln in lines)
    if mode in ("cut", "both"):
        paths = cutfile.cut_paths(design, "areas", cutfile.KERF["laser"])
        rings = [pts + pts[:1] for k, pts, _c in paths if k == "cut"]
        rings.sort(key=lambda r: Polygon(r).area)          # small (holes, details) first
        out.extend(("cut", r) for r in rings)
    return out


def gcode(design, mode="engrave", mat="leather", interval=0.1, angle=0.0, s_max=1000, power=None,
          speed=None, passes=None):
    """G-code text, and a summary dict (time in minutes, size)."""
    m = material(mat)
    js = jobs(design, mode, interval, angle)
    if not js:
        raise ValueError("Nothing to laser: draw an area or a line first.")
    ys = [y for _k, pts in js for _x, y in pts]
    xs = [x for _k, pts in js for x, _y in pts]
    x0, y1 = min(xs), max(ys)
    ep = int(s_max * (power or m["engrave_power"]) / 100)
    cp = int(s_max * (power or m["cut_power"]) / 100)
    es, cs = speed or m["engrave_speed"], speed or m["cut_speed"]
    n_cut = passes or m["passes"]
    lines = ["; %s laser file: %s" % ("Fdesigner Studio", design.name),
             "; Material: %s. %s" % (m["title"], m["note"]),
             "; %s" % NEVER,
             "; Size %.1f x %.1f mm. Origin (0,0) = bottom left of the design. Frame it before you fire."
             % (max(xs) - x0, y1 - min(ys)),
             "G21", "G90", "M4 S0", "G0 F6000"]
    dist, travel, pos = 0.0, 0.0, (0.0, 0.0)

    def xy(p):
        return (p[0] - x0, y1 - p[1])          # y up, bottom-left origin

    for kind, pts in js:
        reps = n_cut if kind == "cut" else 1
        s, f = (cp, cs) if kind == "cut" else (ep, es)
        for _r in range(reps):
            a = xy(pts[0])
            travel += math.dist(pos, a)
            lines.append("G0 X%.3f Y%.3f S0" % a)
            first = True
            for p in pts[1:]:
                b = xy(p)
                dist += math.dist(a, b) / f
                lines.append(("G1 X%.3f Y%.3f S%d F%d" % (b[0], b[1], s, f)) if first else "X%.3f Y%.3f" % b)
                first, a = False, b
            pos = a
    lines += ["M5", "G0 X0 Y0", "M2"]
    minutes = dist + travel / 6000
    return "\n".join(lines) + "\n", {"minutes": minutes, "width": max(xs) - x0, "height": y1 - min(ys),
                                     "material": m["title"], "moves": len(lines)}


def write(design, path, **kw):
    text, info = gcode(design, **kw)
    with open(path, "w", encoding="ascii", errors="replace") as f:
        f.write(text)
    return info
