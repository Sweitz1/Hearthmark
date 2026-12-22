"""Templates: ready starting points for common home-studio jobs.

Sewing templates are patterns with sensible options; design templates are small designs built from
shapes (and lettering when Qt's font engine is there). Each makes a new file in the project.
"""
import math

from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon, box

from . import sewing
from .model import Design, Shape

SEWING = [
    ("a-line-skirt", "A-line skirt", "Knee length, 8 cm flare each side, with a hem chain for swing",
     "skirt", {"flare": 80}, {"fabric": {"key": "crepe"}, "hem": {"kind": "chain", "grams_per_m": 10,
                                                                  "grams_each": 1, "spacing_cm": 10}}),
    ("full-skirt", "Full twirl skirt", "20 cm flare each side in silk charmeuse", "skirt", {"flare": 200},
     {"fabric": {"key": "charmeuse"}}),
    ("fitted-top", "Fitted top with long sleeves", "Bodice and sleeve, 8 cm ease at the bust", "bodice", {},
     {"fabric": {"key": "linen"}}),
    ("sleeveless-shell", "Sleeveless shell top", "Bodice only, for layering", "bodice", {"sleeves": False},
     {"fabric": {"key": "crepe"}}),
    ("wide-trousers", "Wide-leg trousers", "Easy hip, wide hem", "trousers", {"leg_width": 560},
     {"fabric": {"key": "crepe"}}),
    ("velvet-drapes", "Lined velvet drapes", "Pencil pleat, 2x fullness, with weights in the hem", "drapes", {},
     {"fabric": {"key": "drapery-velvet"}, "hem": {"kind": "weights", "grams_per_m": 10, "grams_each": 20,
                                                    "spacing_cm": 15}}),
]


def _heart(cx, cy, size):
    pts = []
    for k in range(64):
        t = 2 * math.pi * k / 64
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * size / 34, cy - y * size / 34))
    return Polygon(pts)


def _monogram(d, letter="A"):
    d.shapes.append(Shape(Point(50, 50).buffer(40).difference(Point(50, 50).buffer(36)), color="#c9a24a",
                          stitch="satin", name="Ring"))
    try:
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.instance() is None:          # no window (command line): use the heart instead
            raise RuntimeError
        from .importers import text_shapes
        for sh in text_shapes(letter, "Serif", 40, "#1d2440", bold=True):
            sh.geometry = translate(sh.geometry, 50 - sh.geometry.centroid.x, 50 - sh.geometry.centroid.y)
            sh.name = "Letter"
            d.shapes.append(sh)
    except Exception:  # noqa: BLE001
        d.shapes.append(Shape(_heart(50, 52, 40), color="#1d2440", name="Heart"))


def _napkin(d):
    d.shapes.append(Shape(_heart(50, 50, 30), color="#8a1c2b", stitch="applique", name="Heart patch"))
    d.shapes.append(Shape(LineString([(20, 85), (80, 85)]), color="#c9a24a", line_width=1.2, name="Line"))


def _tieback(d):
    for i in range(5):
        a = 2 * math.pi * i / 5
        d.shapes.append(Shape(Point(65 + 35 * math.cos(a), 90 + 35 * math.sin(a)).buffer(12), color="#c9a24a",
                              name="Petal"))
    d.shapes.append(Shape(Point(65, 90).buffer(14), color="#6d1a2a", name="Centre"))


def _coaster(d):
    d.shapes.append(Shape(Point(50, 50).buffer(45).difference(Point(50, 50).buffer(41)), color="#3b2a1a",
                          name="Border"))
    d.shapes.append(Shape(_heart(50, 52, 36), color="#3b2a1a", name="Heart"))


def _belt(d):
    d.shapes.append(Shape(box(10, 10, 190, 90).difference(box(14, 14, 186, 86)), color="#3b2a1a", name="Border"))
    for k in range(6):
        d.shapes.append(Shape(Point(30 + 28 * k, 50).buffer(9), color="#3b2a1a", name="Dot"))


DESIGNS = [
    ("monogram", "Monogram in a ring", "Letter A in navy in a gold satin ring, 4 x 4 hoop, for velvet",
     "embroider", "4x4", "velvet", _monogram),
    ("napkin-heart", "Napkin with an appliqu\u00e9 heart", "Appliqu\u00e9 heart and a satin line, 4 x 4 hoop",
     "embroider", "4x4", "cotton", _napkin),
    ("tieback-flower", "Drape tie-back flower", "Five-petal flower for velvet drape tie-backs, 5 x 7 hoop",
     "embroider", "5x7", "velvet", _tieback),
    ("leather-coaster", "Leather coaster stamp", "Heart with a border, 100 mm plate", "leather", "plate-100",
     "leather", _coaster),
    ("belt-panel", "Belt or wallet panel", "Border with a row of dots, 200 x 100 mm plate", "leather",
     "plate-200x100", "leather", _belt),
]


def all_templates():
    """[(key, title, description, kind)] for the dialog: sewing ("sew") and designs."""
    from . import plugins
    return ([(k, t, d, "sew") for k, t, d, *_ in SEWING] + [(k, t, d, kind) for k, t, d, kind, *_ in DESIGNS] +
            [(k, t, d, kind) for k, t, d, kind, _f in plugins.templates()])


def make(key, name=None):
    """("sew", pattern dict) or (kind, Design) for a template."""
    if key.startswith("plugin:"):
        from . import plugins
        for k, title, _d, kind, func in plugins.templates():
            if k == key:
                obj = func()
                if kind == "sew":
                    obj["name"] = name or obj.get("name") or title
                else:
                    obj.name = name or obj.name or title
                    obj.kind = kind
                return kind, obj
        raise KeyError(key)
    for k, title, _d, garment, opts, motion in SEWING:
        if k == key:
            pat = sewing.new_pattern(name or title, garment)
            pat["options"].update(opts)
            pat["motion"] = dict(motion)
            return "sew", pat
    for k, title, _d, kind, hoop, fabric, build in DESIGNS:
        if k == key:
            d = Design(name=name or title)
            d.kind, d.hoop, d.fabric = kind, hoop, fabric
            build(d)
            return kind, d
    raise KeyError(key)
