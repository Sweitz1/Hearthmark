"""Ready-made parts for the Parts palette: simple shapes a designer reaches for often."""
import math

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

from .model import Shape


def _star(r=20, points=5, inner=0.45):
    pts = []
    for i in range(points * 2):
        a = -math.pi / 2 + i * math.pi / points
        rr = r if i % 2 == 0 else r * inner
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    return Polygon(pts)


def _heart(r=20):
    pts = []
    for i in range(120):
        t = i / 120 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((x * r / 16, y * r / 16))
    return Polygon(pts)


def _leaf(r=20):
    a = Point(0, -r * 0.35).buffer(r * 0.8)
    b = Point(0, r * 0.35).buffer(r * 0.8)
    return affinity.rotate(a.intersection(b), 90, origin=(0, 0))


def _scallop(r=20, n=12):
    base = Point(0, 0).buffer(r * 0.82)
    bumps = [Point(r * 0.82 * math.cos(2 * math.pi * i / n), r * 0.82 * math.sin(2 * math.pi * i / n)).buffer(r * 0.22)
             for i in range(n)]
    g = base
    for b in bumps:
        g = g.union(b)
    return g


def _wave(r=20):
    return LineString([(x - r, math.sin(x / r * 2 * math.pi) * r * 0.25) for x in [i * r / 20 for i in range(41)]])


# key, label, category, maker(size_mm) -> (geometry, extra Shape fields)
PARTS = [
    ("circle", "Circle", "Shapes", lambda s: (Point(0, 0).buffer(s / 2, 64), {})),
    ("square", "Square", "Shapes", lambda s: (box(-s / 2, -s / 2, s / 2, s / 2), {})),
    ("rounded", "Rounded square", "Shapes", lambda s: (box(-s * 0.4, -s * 0.4, s * 0.4, s * 0.4).buffer(s * 0.1, 16), {})),
    ("ring", "Ring frame", "Frames", lambda s: (Point(0, 0).buffer(s / 2, 64).difference(Point(0, 0).buffer(s * 0.4, 64)), {})),
    ("square-frame", "Square frame", "Frames", lambda s: (box(-s / 2, -s / 2, s / 2, s / 2).difference(
        box(-s * 0.42, -s * 0.42, s * 0.42, s * 0.42)), {})),
    ("scallop", "Scalloped medallion", "Frames", lambda s: (_scallop(s / 2), {})),
    ("star", "Star", "Motifs", lambda s: (_star(s / 2), {})),
    ("heart", "Heart", "Motifs", lambda s: (_heart(s / 2), {})),
    ("leaf", "Leaf", "Motifs", lambda s: (_leaf(s / 2), {})),
    ("wave", "Wave line", "Lines", lambda s: (_wave(s / 2), {"line_width": 0.0})),
    ("satin-bar", "Satin bar", "Lines", lambda s: (LineString([(-s / 2, 0), (s / 2, 0)]), {"line_width": 4.0})),
]

CATEGORIES = ["Shapes", "Frames", "Motifs", "Lines"]


def make(key, size_mm=40.0, centre=(0, 0), color="#6d1a2a"):
    for k, label, cat, fn in PARTS:
        if k == key:
            geom, extra = fn(size_mm)
            geom = affinity.translate(geom, *centre)
            return Shape(geometry=geom, color=color, name=label, **extra)
    raise KeyError(key)


def find(word):
    word = word.lower().rstrip("s")
    for k, label, cat, fn in PARTS:
        if word in (k, label.lower()) or word in label.lower().split():
            return k
    return None
