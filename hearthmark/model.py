"""The design document and the .hmk file format.

A .hmk file is a ZIP archive holding:
  manifest.json   format name and version, app version
  design.json     hoop, fabric, needles and shapes (all sizes in millimetres)
  preview.png     a small picture of the design, when one was made
  history/*.json  earlier saves of design.json (newest 20 kept)

Everything inside is plain JSON or PNG, so a design can be read without Fdesigner Studio.
"""
import datetime
import io
import json
import uuid
import zipfile
from dataclasses import dataclass, field, asdict

from shapely.geometry import Polygon, MultiPolygon, LineString, mapping, shape as shapely_shape
from shapely import affinity

from . import __version__, colors, fabrics, hoops

FORMAT = "hearthmark-design"
FORMAT_VERSION = 1
HISTORY_KEEP = 20

STITCH_KINDS = ("auto", "fill", "satin", "outline", "applique")


def new_id():
    return uuid.uuid4().hex[:10]


@dataclass
class Shape:
    """One piece of artwork: an area (polygons) or a line, with its color and stitch choice."""
    geometry: object                    # shapely Polygon / MultiPolygon / LineString / MultiLineString
    color: str = "#1b2a4a"
    stitch: str = "auto"                # auto, fill, satin, outline
    angle: float = 45.0                 # fill direction in degrees
    line_width: float = 0.0             # for lines: 0 = running stitch, >0 = satin column this wide
    name: str = ""
    id: str = field(default_factory=new_id)
    pattern: dict = None                # a seed pattern recipe used as the fill (see patterns.py)
    pattern_size: float = 25.0          # size of one pattern or material tile, mm
    material: dict = None               # {"key", "name", "credit"}: a material picture in Design.textures
    font: str = ""                      # for typed text: the font family it was made with

    @property
    def is_area(self):
        return self.geometry.geom_type in ("Polygon", "MultiPolygon")

    def to_json(self):
        return {"id": self.id, "name": self.name, "color": self.color, "stitch": self.stitch,
                "angle": self.angle, "line_width": self.line_width,
                "pattern": self.pattern, "pattern_size": self.pattern_size,
                "material": self.material,
                **({"font": self.font} if self.font else {}),
                "geometry": mapping(self.geometry)}

    @classmethod
    def from_json(cls, d):
        return cls(geometry=shapely_shape(d["geometry"]), color=d.get("color", "#000000"),
                   stitch=d.get("stitch", "auto"), angle=float(d.get("angle", 45.0)),
                   line_width=float(d.get("line_width", 0.0)), name=d.get("name", ""),
                   id=d.get("id") or new_id(), pattern=d.get("pattern"),
                   pattern_size=float(d.get("pattern_size", 25.0)), material=d.get("material"),
                   font=d.get("font", ""))

    def copy(self):
        return Shape.from_json(json.loads(json.dumps(self.to_json())))


@dataclass
class Design:
    name: str = "Untitled design"
    hoop: str = hoops.DEFAULT_HOOP
    fabric: str = fabrics.DEFAULT_FABRIC
    shapes: list = field(default_factory=list)
    # needle number (1-8) -> thread color. Filled in from the shapes when stitches are made.
    needles: dict = field(default_factory=dict)
    density: float = 1.0      # >1 spaces stitches further apart (lighter), <1 closer (heavier)
    history: list = field(default_factory=list)     # earlier design.json texts, oldest first
    # A picture shown under the design as a guide to trace over. Placement lives in
    # design.json; the picture itself is stored once in the file as underlay.png/.jpg.
    underlay: dict = None                # {"key", "x", "y", "width", "opacity", "visible"} in mm
    underlay_image: bytes = None         # encoded picture (PNG or JPEG), never in design.json
    kind: str = "embroider"              # what it is for: embroider, draw or leather (picks the workspace)
    relief: dict = None                  # leather/relief settings, see relief.DEFAULTS
    textures: dict = field(default_factory=dict)   # material key -> JPEG tile, stored as textures/<key>.jpg
    sources: list = field(default_factory=list)    # [{"kind", "name"}]: pictures and files brought in (licence check)

    # ---- geometry helpers -------------------------------------------------
    def bounds(self):
        geoms = [s.geometry for s in self.shapes if not s.geometry.is_empty]
        if not geoms:
            return None
        xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in geoms))
        return min(xs0), min(ys0), max(xs1), max(ys1)

    def hoop_size(self):
        return hoops.size(self.hoop)

    def fit_to_hoop(self, margin=0.9):
        """Scale and centre the artwork so it fills `margin` of the hoop."""
        b = self.bounds()
        if not b:
            return
        hw, hh = self.hoop_size()
        w, h = b[2] - b[0], b[3] - b[1]
        k = min(hw * margin / max(w, 1e-6), hh * margin / max(h, 1e-6))
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for s in self.shapes:
            g = affinity.scale(s.geometry, k, k, origin=(cx, cy))
            s.geometry = affinity.translate(g, hw / 2 - cx, hh / 2 - cy)
            if s.line_width:
                s.line_width *= k

    def scale_to(self, longest_mm):
        """Resize the artwork so its longest side is `longest_mm`, centred in the hoop."""
        b = self.bounds()
        if not b:
            return
        hw, hh = self.hoop_size()
        k = longest_mm / max(b[2] - b[0], b[3] - b[1], 1e-6)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for s in self.shapes:
            g = affinity.scale(s.geometry, k, k, origin=(cx, cy))
            s.geometry = affinity.translate(g, hw / 2 - cx, hh / 2 - cy)
            if s.line_width:
                s.line_width *= k

    def colors_used(self):
        return list(dict.fromkeys(s.color.lower() for s in self.shapes))

    def assign_needles(self):
        """Give each color a needle, keeping needles the person already set."""
        used = self.colors_used()
        current = {int(k): v.lower() for k, v in self.needles.items()}
        result = {n: c for n, c in current.items() if c in used and 1 <= n <= colors.NEEDLES}
        free = [n for n in range(1, colors.NEEDLES + 1) if n not in result]
        for c in used:
            if c not in result.values() and free:
                result[free.pop(0)] = c
        self.needles = dict(sorted(result.items()))
        return self.needles

    def needle_for(self, color):
        for n, c in self.needles.items():
            if c.lower() == color.lower():
                return int(n)
        return None

    def merge_to_needles(self, limit=colors.NEEDLES):
        """Reduce the design to `limit` colors by merging the closest ones."""
        weights = {}
        for s in self.shapes:
            weights[s.color.lower()] = weights.get(s.color.lower(), 0) + max(s.geometry.area, s.geometry.length)
        mapping_ = colors.reduce_palette(self.colors_used(), weights, limit)
        for s in self.shapes:
            s.color = mapping_.get(s.color.lower(), s.color)
        self.assign_needles()

    # ---- fills made of pictures (seed patterns and materials) --------------
    def material_keys(self):
        return {s.material["key"] for s in self.shapes if s.material and s.material.get("key")}

    def has_tile(self, shape):
        if not shape.is_area:
            return False
        return bool(shape.pattern) or bool(shape.material and shape.material.get("key") in self.textures)

    def tile_image(self, shape, px):
        """One square tile (px x px PIL image) of the shape's material or seed pattern, or None."""
        if shape.material and shape.material.get("key") in self.textures:
            import io
            from PIL import Image
            img = Image.open(io.BytesIO(self.textures[shape.material["key"]])).convert("RGB")
            return img if img.size == (px, px) else img.resize((px, px), Image.LANCZOS)
        if shape.pattern:
            from . import patterns
            return patterns.image(shape.pattern, px)
        return None

    # ---- file format ------------------------------------------------------
    def to_json(self):
        return {"name": self.name, "hoop": self.hoop, "fabric": self.fabric,
                "needles": {str(k): v for k, v in self.needles.items()},
                "density": self.density,
                "underlay": self.underlay, "kind": self.kind, "relief": self.relief,
                **({"sources": self.sources} if self.sources else {}),
                "shapes": [s.to_json() for s in self.shapes]}

    @classmethod
    def from_json(cls, d):
        return cls(name=d.get("name", "Untitled design"), hoop=d.get("hoop", hoops.DEFAULT_HOOP),
                   fabric=d.get("fabric", fabrics.DEFAULT_FABRIC),
                   needles={int(k): v for k, v in d.get("needles", {}).items()},
                   density=float(d.get("density", 1.0)),
                   underlay=d.get("underlay"), kind=d.get("kind", "embroider"), relief=d.get("relief"),
                   sources=list(d.get("sources") or []),
                   shapes=[Shape.from_json(s) for s in d.get("shapes", [])])

    def save(self, path, preview_png=None):
        text = json.dumps(self.to_json(), indent=1)
        history = list(self.history)
        if history and history[-1] == text:
            history = history[:-1]
        manifest = {"format": FORMAT, "format_version": FORMAT_VERSION, "app": "Fdesigner Studio",
                    "app_version": __version__,
                    "saved": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
        tmp = str(path) + ".saving"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, indent=1))
            z.writestr("design.json", text)
            if preview_png:
                z.writestr("preview.png", preview_png)
            if self.underlay and self.underlay_image:
                ext = "jpg" if self.underlay_image[:3] == b"\xff\xd8\xff" else "png"
                z.writestr("underlay." + ext, self.underlay_image, compress_type=zipfile.ZIP_STORED)
            for key in sorted(self.material_keys()):
                if key in self.textures:
                    z.writestr("textures/%s.jpg" % key, self.textures[key], compress_type=zipfile.ZIP_STORED)
            for i, old in enumerate(history[-HISTORY_KEEP:]):
                z.writestr("history/%03d.json" % i, old)
        import os
        os.replace(tmp, path)
        self.history = (history + [text])[-HISTORY_KEEP:]

    @classmethod
    def load(cls, path):
        with zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            if manifest.get("format") != FORMAT:
                raise ValueError("This is not a Fdesigner Studio design file.")
            if int(manifest.get("format_version", 1)) > FORMAT_VERSION:
                raise ValueError("This design was saved by a newer Fdesigner Studio. Please update Fdesigner Studio.")
            text = z.read("design.json").decode("utf-8")
            d = cls.from_json(json.loads(text))
            for n in ("underlay.jpg", "underlay.png"):
                if n in z.namelist():
                    d.underlay_image = z.read(n)
            if d.underlay and not d.underlay_image:
                d.underlay = None
            for n in z.namelist():
                if n.startswith("textures/") and n.endswith(".jpg"):
                    d.textures[n[9:-4]] = z.read(n)
            for sh in d.shapes:
                if sh.material and sh.material.get("key") not in d.textures:
                    sh.material = None
            names = sorted(n for n in z.namelist() if n.startswith("history/"))
            d.history = [z.read(n).decode("utf-8") for n in names] + [text]
        return d

    def restore(self, index):
        """Return the design as it was at history entry `index` (0 = oldest)."""
        d = Design.from_json(json.loads(self.history[index]))
        d.history = list(self.history)
        d.textures = dict(self.textures)
        if d.underlay and self.underlay and d.underlay.get("key") == self.underlay.get("key"):
            d.underlay_image = self.underlay_image
        else:
            d.underlay = None
        return d


def encode_underlay(img, max_px=7680):
    """Prepare a picture for storing as an underlay: longest side at most max_px.

    Photos are stored as JPEG (small files); drawings with few colors as PNG (crisp edges).
    Returns (bytes, key, (width_px, height_px)).
    """
    import hashlib
    from PIL import Image
    if max(img.size) > max_px:
        k = max_px / max(img.size)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    buf = io.BytesIO()
    few = img.convert("RGB").getcolors(4096) is not None
    if few:
        img.convert("RGB").save(buf, "PNG")
    else:
        img.convert("RGB").save(buf, "JPEG", quality=90)
    data = buf.getvalue()
    return data, hashlib.sha1(data).hexdigest()[:12], img.size


def polygon_from_rings(rings):
    """Build an area from closed rings using the even-odd rule (holes in letters work)."""
    result = None
    for ring in rings:
        if len(ring) < 3:
            continue
        p = Polygon(ring).buffer(0)
        if p.is_empty:
            continue
        result = p if result is None else result.symmetric_difference(p)
    if result is None:
        return Polygon()
    if result.geom_type not in ("Polygon", "MultiPolygon"):
        polys = [g for g in getattr(result, "geoms", []) if g.geom_type == "Polygon"]
        result = MultiPolygon(polys) if polys else Polygon()
    return result


def line(points):
    return LineString(points)
