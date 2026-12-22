"""Turning shapes into stitches.

The stitch methods follow well-known machine embroidery practice (the same
ideas Ink/Stitch documents): underlay first, then the top stitches, with pull
compensation, tie-in and tie-off stitches, and trims between distant pieces.

Coordinates are millimetres, x to the right and y down, with (0, 0) at the
hoop's top-left corner.
"""
import math
from dataclasses import dataclass, field, replace

from shapely.geometry import LineString, MultiLineString, Polygon, MultiPolygon
from shapely import affinity
from shapely.ops import substring

from . import fabrics

STITCH, JUMP, TRIM = "stitch", "jump", "trim"

SATIN_MAX_WIDTH = 7.0      # wider than this and a satin column gets split stitches
TRIM_DISTANCE = 3.0        # travel longer than this becomes a trim + jump
MIN_STITCH = 0.3           # shorter stitches are dropped


@dataclass
class Block:
    """All stitches of one color run, in sewing order."""
    color: str
    needle: int
    shape_id: str = ""
    points: list = field(default_factory=list)     # (x, y, command)
    stop: str = ""                                 # the machine stops after this block: why (appliqué steps)

    def stitch_count(self):
        return sum(1 for p in self.points if p[2] == STITCH)


@dataclass
class StitchPlan:
    blocks: list = field(default_factory=list)

    def stitch_count(self):
        return sum(b.stitch_count() for b in self.blocks)

    def trims(self):
        return sum(1 for b in self.blocks for p in b.points if p[2] == TRIM)

    def color_changes(self):
        n = 0
        for a, b in zip(self.blocks, self.blocks[1:]):
            n += a.needle != b.needle
        return n

    def bounds(self):
        pts = [(x, y) for b in self.blocks for x, y, c in b.points if c == STITCH]
        if not pts:
            return None
        xs, ys = zip(*pts)
        return min(xs), min(ys), max(xs), max(ys)

    def all_stitches(self):
        for b in self.blocks:
            for p in b.points:
                yield b, p

    def stops(self):
        return sum(1 for b in self.blocks if b.stop)

    def minutes(self, speed=800):
        """Rough sewing time at `speed` stitches per minute, plus 15 s per trim or color change and
        about 2 minutes at each appliqué stop (placing or trimming fabric)."""
        return self.stitch_count() / speed + (self.trims() + self.color_changes()) * 0.25 + self.stops() * 2.0


# ---------------------------------------------------------------- helpers

def _polys(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon" and not g.is_empty]


def _lines(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom]
    if geom.geom_type == "LinearRing":
        return [LineString(geom.coords)]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "LineString"]


def resample(line, step):
    """Points along a line, about `step` apart, including both ends."""
    if line.length <= 0:
        return list(line.coords)[:1]
    n = max(1, int(math.ceil(line.length / step)))
    return [line.interpolate(line.length * i / n).coords[0] for i in range(n + 1)]


def running(line, step, repeats=1):
    """A running stitch along a line. repeats=3 gives a 'triple' (bean) stitch."""
    pts = resample(line, step)
    if repeats == 3 and len(pts) > 1:
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            out += [b, a, b]
        return out
    return pts


def _scan_rows(poly, angle, spacing):
    """Cut the polygon with parallel lines at `angle`; returns rows of (x0, x1, y) in rotated space."""
    rot = affinity.rotate(poly, -angle, origin=(0, 0), use_radians=False)
    minx, miny, maxx, maxy = rot.bounds
    rows = []
    y = miny + spacing / 2
    while y < maxy:
        cut = rot.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
        segs = []
        for g in _lines(cut):
            xs = [c[0] for c in g.coords]
            if max(xs) - min(xs) > 0.2:
                segs.append((min(xs), max(xs)))
        segs.sort()
        rows.append((y, segs))
        y += spacing
    return rows


def _regions(rows):
    """Group row segments into regions that can be sewn back and forth without jumping."""
    regions = []          # each: list of (y, x0, x1)
    open_ = []            # (region index, last segment)
    for y, segs in rows:
        next_open = []
        used = set()
        for x0, x1 in segs:
            match = None
            for ri, (px0, px1) in open_:
                if ri in used:
                    continue
                if x0 < px1 and x1 > px0:
                    match = ri
                    break
            if match is None:
                regions.append([])
                match = len(regions) - 1
            used.add(match)
            regions[match].append((y, x0, x1))
            next_open.append((match, (x0, x1)))
        open_ = next_open
    return regions


def _unrotate(points, angle):
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    return [(x * ca - y * sa, x * sa + y * ca) for x, y in points]


def fill(poly, angle, spacing, stitch_len, stagger=True):
    """Tatami fill: rows at `angle`, stitches staggered so no lines show. Returns runs of points."""
    runs = []
    for region in _regions(_scan_rows(poly, angle, spacing)):
        pts = []
        for i, (y, x0, x1) in enumerate(region):
            forward = i % 2 == 0
            row = [x0]
            if x1 - x0 > stitch_len:
                offset = (i % 4) * stitch_len / 4 if stagger else 0
                x = x0 + offset if offset > MIN_STITCH else x0 + stitch_len
                while x < x1 - MIN_STITCH:
                    row.append(x)
                    x += stitch_len
            row.append(x1)
            if not forward:
                row.reverse()
            pts += [(x, y) for x in row]
        if pts:
            runs.append(_unrotate(pts, angle))
    return runs


def satin_area(poly, spacing, max_width=SATIN_MAX_WIDTH):
    """Satin for a narrow area: long stitches straight across its short side.

    Stitches wider than `max_width` are split so they lie flat and don't snag.
    """
    rect = poly.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    edges = [(coords[i], coords[i + 1]) for i in range(4)]
    long_edge = max(edges, key=lambda e: math.dist(*e))
    (x0, y0), (x1, y1) = long_edge
    along = math.degrees(math.atan2(y1 - y0, x1 - x0))
    angle = along + 90            # stitches run across the shape
    runs = []
    for region in _regions(_scan_rows(poly, angle, spacing)):
        pts = []
        for i, (y, a, b) in enumerate(region):
            n = max(1, int(math.ceil((b - a) / max_width)))
            xs = [a + (b - a) * k / n for k in range(n + 1)]
            if i % 2:
                xs.reverse()
            pts += [(x, y) for x in xs]
        if pts:
            runs.append(_unrotate(pts, angle))
    return runs


def satin_line(line, width, spacing):
    """A satin column of `width` following a line (zig-zag from side to side)."""
    pts = []
    n = max(2, int(line.length / spacing))
    for i in range(n + 1):
        d = line.length * i / n
        p = line.interpolate(d)
        q = line.interpolate(min(line.length, d + 0.1))
        r = line.interpolate(max(0.0, d - 0.1))
        dx, dy = q.x - r.x, q.y - r.y
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        side = 1 if i % 2 == 0 else -1
        pts.append((p.x + nx * side * width / 2, p.y + ny * side * width / 2))
    return pts


def _is_narrow(poly):
    """True when an area is thin enough to look best in satin."""
    rect = poly.minimum_rotated_rectangle
    c = list(rect.exterior.coords)
    w = min(math.dist(c[0], c[1]), math.dist(c[1], c[2]))
    return w <= SATIN_MAX_WIDTH and poly.area / max(rect.area, 1e-6) > 0.5


# ---------------------------------------------------------------- the planner

def _tie(points, at_start=True):
    """Three tiny back-and-forth stitches so the thread can't pull out."""
    if len(points) < 2:
        return points
    a, b = (points[0], points[1]) if at_start else (points[-1], points[-2])
    d = math.dist(a, b) or 1.0
    k = min(0.6, d) / d
    m = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    tie = [a, m, a, m, a]
    return tie + points[1:] if at_start else points[:-1] + tie[::-1]


def shape_runs(shape, fab, covered=None):
    """All stitch runs for one shape, underlay first.

    `covered` is the area that later shapes will sew on top of. It is left out
    of fills (a 'knockout'), keeping 0.5 mm of overlap so no fabric peeks through.
    """
    runs = []
    geom = shape.geometry
    if covered is not None and shape.is_area and shape.stitch in ("auto", "fill"):
        cut = covered.buffer(-0.5)
        if not cut.is_empty:
            geom = geom.difference(cut)
    kind = shape.stitch
    if shape.is_area:
        for poly in _polys(geom):
            if poly.area < 0.5:
                continue
            k = kind
            if k == "auto":
                k = "satin" if _is_narrow(poly) else "fill"
            if k == "outline":
                for ring in [poly.exterior, *poly.interiors]:
                    runs.append(running(LineString(ring.coords), fab.run_stitch))
                continue
            top = poly.buffer(fab.pull_comp, join_style=2) if fab.pull_comp else poly
            if fab.edge_underlay:
                inner = poly.buffer(-0.5, join_style=2)
                for p in _polys(inner):
                    runs.append(running(LineString(p.exterior.coords), fab.run_stitch))
            if k == "satin":
                runs += satin_area(top, fab.satin_spacing)
            else:
                if fab.fill_underlay:
                    for p in _polys(poly.buffer(-0.6, join_style=2)):
                        runs += fill(p, shape.angle + 90, fab.fill_underlay, fab.fill_stitch, stagger=False)
                runs += fill(top, shape.angle, fab.fill_spacing, fab.fill_stitch)
    else:
        for ln in _lines(geom):
            if ln.length < 0.5:
                continue
            if shape.line_width and shape.line_width >= 1.0 and kind != "outline":
                runs.append(running(ln, fab.run_stitch))            # centre underlay
                runs.append(satin_line(ln, shape.line_width + 2 * fab.pull_comp, fab.satin_spacing))
            else:
                runs.append(running(ln, fab.run_stitch, repeats=3 if shape.line_width >= 0.6 else 1))
    return runs


def _join_runs(runs):
    """Sew runs one after another, travelling to the nearest start; far travel becomes a trim."""
    out = []
    pending = [r for r in runs if len(r) >= 2]
    cur = None
    while pending:
        if cur is None:
            nxt = pending.pop(0)
        else:
            i = min(range(len(pending)), key=lambda j: min(math.dist(cur, pending[j][0]),
                                                           math.dist(cur, pending[j][-1])))
            nxt = pending.pop(i)
            if math.dist(cur, nxt[-1]) < math.dist(cur, nxt[0]):
                nxt = nxt[::-1]
        if cur is not None and math.dist(cur, nxt[0]) > TRIM_DISTANCE:
            out.append(None)          # trim marker
        out.append(nxt)
        cur = nxt[-1]
    return out


APPLIQUE_BORDER = 3.0     # mm wide satin over the raw edge


def applique_steps(shape, fab):
    """The three runs of an appliqué: placement line, tack-down, satin cover. Each is (runs, stop note)."""
    polys = [p for p in _polys(shape.geometry) if p.area >= 1.0]
    rings = [LineString(r.coords) for p in polys for r in (p.exterior, *p.interiors)]
    place = [running(r, fab.run_stitch) for r in rings]
    tack = []
    for p in polys:
        for q in _polys(p.buffer(-0.8, join_style=2)):
            tack.append(running(LineString(q.exterior.coords), fab.run_stitch))
        tack.append(running(LineString(p.exterior.coords), 2.0))
    cover = []
    for r in rings:
        cover.append(running(r, fab.run_stitch))                         # underlay for the border
        cover.append(satin_line(r, APPLIQUE_BORDER + 2 * fab.pull_comp, fab.satin_spacing))
    return [(place, "Place the appliqu\u00e9 fabric over the stitched outline (spray or pins), then continue."),
            (tack, "Trim the appliqu\u00e9 fabric close to the stitching (curved scissors), then continue."),
            (cover, "")]


def plan(design):
    """Make the full stitch plan for a design."""
    fab = fabrics.get(design.fabric)
    if design.density != 1.0:
        k = design.density
        fab = replace(fab, fill_spacing=fab.fill_spacing * k, satin_spacing=fab.satin_spacing * k)
    design.assign_needles()
    result = StitchPlan()
    # what each shape will be covered by (areas sewn later, on top of it)
    covers = [None] * len(design.shapes)
    acc = None
    for i in range(len(design.shapes) - 1, -1, -1):
        covers[i] = acc
        sh = design.shapes[i]
        if sh.is_area and sh.stitch != "outline":
            acc = sh.geometry if acc is None else acc.union(sh.geometry)
    for shape, covered in zip(design.shapes, covers):
        if shape.stitch == "applique" and shape.is_area:
            needle = design.needle_for(shape.color) or 1
            for runs, stop in applique_steps(shape, fab):
                block = Block(color=shape.color, needle=needle, shape_id=shape.id, stop=stop)
                result.blocks.append(block)
                _add_groups(block, _join_runs(runs))
            continue
        runs = _join_runs(shape_runs(shape, fab, covered))
        # split into groups that are sewn without a trim
        groups, cur = [], []
        for run in runs:
            if run is None:
                if cur:
                    groups.append(cur)
                cur = []
            else:
                cur = cur + run if cur else list(run)
        if cur:
            groups.append(cur)
        if not groups:
            continue
        needle = design.needle_for(shape.color) or 1
        if result.blocks and result.blocks[-1].color.lower() == shape.color.lower() and not result.blocks[-1].stop:
            block = result.blocks[-1]
        else:
            block = Block(color=shape.color, needle=needle, shape_id=shape.id)
            result.blocks.append(block)
        for pts in groups:
            pts = _tie(_tie(pts, True), False)
            if block.points:
                last = block.points[-1]
                block.points.append((last[0], last[1], TRIM))
            block.points.append((pts[0][0], pts[0][1], JUMP))
            prev = pts[0]
            block.points.append((prev[0], prev[1], STITCH))
            for x, y in pts[1:]:
                if math.dist(prev, (x, y)) < MIN_STITCH and not _is_tie(prev, (x, y)):
                    continue
                block.points.append((x, y, STITCH))
                prev = (x, y)
    return result


def _add_groups(block, runs):
    groups, cur = [], []
    for run in runs:
        if run is None:
            if cur:
                groups.append(cur)
            cur = []
        else:
            cur = cur + run if cur else list(run)
    if cur:
        groups.append(cur)
    for pts in groups:
        pts = _tie(_tie(pts, True), False)
        if block.points:
            last = block.points[-1]
            block.points.append((last[0], last[1], TRIM))
        block.points.append((pts[0][0], pts[0][1], JUMP))
        prev = pts[0]
        block.points.append((prev[0], prev[1], STITCH))
        for x, y in pts[1:]:
            if math.dist(prev, (x, y)) < MIN_STITCH and not _is_tie(prev, (x, y)):
                continue
            block.points.append((x, y, STITCH))
            prev = (x, y)


def _is_tie(a, b):
    """Tie stitches are deliberately tiny; keep them."""
    return 0.05 < math.dist(a, b) <= 0.6
