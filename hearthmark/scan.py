"""Auto-measure from a 3D body scan.

Two ways in:
  * the measurement export of a body scanner or scanning app (CSV, TXT or JSON), such as the
    measurement download of Fit3D, Styku, ShapeScale, TrueToForm or Size Stream booths; names are
    matched to Fdesigner Studio's measurements, in cm, mm, m or inches;
  * the scan itself as a 3D file (OBJ, PLY or STL), taken standing in an A-pose (arms a little
    away from the body). Fdesigner Studio slices it like a tape measure: girths are taken around the
    body at each height (the tape bridges hollows, so the outline's convex hull is used), and the
    heights of the landmarks (crotch, hip, waist, underarm, neck) are found from the shape.

Measurements that a scan cannot give reliably (shoulder length, across front and back, bust point
span, sleeve length, wrist) are estimated from the nearest standard size and marked "estimated",
so they can be checked with a tape.
"""
import csv
import io
import json
import math
import os
import re
import struct

import numpy as np

from . import sewing

# ------------------------------------------------------------------ measurement exports

# Words in a scanner's column or row names -> Fdesigner Studio measurement. First match wins, so the
# more specific names come first.
ALIASES = [
    # Chinese labels, as on body scanners made in China (HOWBODY, Visbody and others)
    ("waist_to_floor", r"腰.*(地|底)|腰高"),
    ("back_length", r"背长|后背长"),
    ("sleeve_length", r"袖长|臂长"),
    ("upper_arm", r"上臂围|臂围"),
    ("wrist", r"腕围"),
    ("knee", r"膝围"),
    ("neck", r"颈围|领围"),
    ("bust", r"胸围"),
    ("waist", r"腰围"),
    ("hip", r"臀围"),
    ("height", r"身高"),
    ("waist_to_floor", r"waist.*(floor|ground)|outseam|waist height"),
    ("waist_to_knee", r"waist.*knee"),
    ("waist_to_hip", r"waist.*hip"),
    ("back_length", r"(nape|back neck|cervicale).*(waist)|back.*waist.*length|^back length"),
    ("front_length", r"(shoulder|neck).*(bust|over).*waist|front.*length"),
    ("armhole_depth", r"(nape|back neck).*(underarm|armpit)|armhole depth|scye depth"),
    ("across_back", r"across.*back|back width|cross back"),
    ("across_front", r"across.*(front|chest)|front width|cross front"),
    ("bust_span", r"bust.*(span|point|apex)|nipple.*nipple"),
    ("sleeve_length", r"sleeve|arm length|shoulder.*wrist"),
    ("upper_arm", r"(upper.?arm|bicep|biceps)"),
    ("wrist", r"wrist"),
    ("knee", r"knee.*(girth|circ)|^knee$|knee left|knee right"),
    ("rise", r"rise|crotch depth|body rise"),
    ("shoulder", r"shoulder.*(length|seam)|^shoulder$|shoulder left|shoulder right"),
    ("neck", r"neck.*(girth|circ|base)|^neck$|collar"),
    ("bust", r"bust|chest"),
    ("waist", r"waist"),
    ("hip", r"hip|seat"),
    ("height", r"height|stature"),
]
SKIP = (r"(under.?bust|high.?hip|low.?hip|thigh|calf|ankle|forearm|volume|weight|mass|fat|bmi|area|lean|percent|%|"
        r"abdomen|water|protein|mineral|visceral|metabol|impedance|posture|score|\bage\b|"
        r"体重|体脂|脂肪|肌肉|水分|蛋白|骨|内脏|代谢|阻抗|体态|评分|年龄|大腿|小腿|下胸)")


def match_name(name):
    n = re.sub(r"[_\-]+", " ", name.strip().lower())
    if re.search(SKIP, n) and not re.search(r"^(bust|waist|hip)$", n):
        return None
    for key, pat in ALIASES:
        if re.search(pat, n):
            return key
    return None


def _to_mm(value, unit):
    unit = (unit or "").lower()
    if unit in ("mm",):
        return value
    if unit in ("m", "meter", "metre", "meters", "metres"):
        return value * 1000
    if unit in ("in", "inch", "inches", '"'):
        return value * 25.4
    return value * 10      # cm is the usual unit


def _guess_unit(values):
    """Guess cm / in / mm / m from typical girth sizes when the export does not say."""
    girths = [v for k, v in values.items() if k in ("bust", "waist", "hip")]
    if not girths:
        return "cm"
    g = sum(girths) / len(girths)
    if g < 3:
        return "m"
    if g < 70:
        return "in"
    if g < 250:
        return "cm"
    return "mm"


def _xlsx_rows(path):
    """Cells of the first sheet of an Excel .xlsx file as text rows (no extra library needed)."""
    import zipfile
    from xml.etree import ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))
        root = ET.fromstring(z.read(sheets[0]))
    rows = []
    for r in root.iter("{%s}row" % ns["m"]):
        cells = []
        for c in r.findall("m:c", ns):
            v = c.find("m:v", ns)
            t = c.get("t")
            if t == "s" and v is not None:
                cells.append(shared[int(v.text)])
            elif t == "inlineStr":
                cells.append("".join(x.text or "" for x in c.iter("{%s}t" % ns["m"])))
            else:
                cells.append(v.text if v is not None else "")
        rows.append(cells)
    return rows


def _pdf_text(path):
    """Text of a PDF report (pdftotext from poppler-utils)."""
    import shutil
    import subprocess
    if not shutil.which("pdftotext"):
        raise ValueError("Reading PDF reports needs pdftotext: sudo apt install poppler-utils")
    return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=60).stdout


_LINE = re.compile(r"([^\d:：]{2,40}?)\s*[:：]?\s*(-?\d+(?:[.,]\d+)?)\s*(cm|mm|in|inch|inches|m)?\b")


def read_export(path):
    """Read a scanner's measurement file. Returns ({key: mm}, [names that were not used]).

    CSV, TXT, JSON, Excel .xlsx, or a PDF report (each "Name value unit" found on its lines)."""
    low = path.lower()
    rows = []        # (name, value, unit)
    if low.endswith(".xlsx"):
        text = "\n".join("\t".join(c.replace("\t", " ") for c in r) for r in _xlsx_rows(path))
    elif low.endswith(".pdf"):
        for line in _pdf_text(path).splitlines():
            for name, value, unit in _LINE.findall(line):
                rows.append((name.strip(" .-|"), value, unit or ""))
        text = None
    else:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    if text is None:
        pass
    elif low.endswith(".json"):
        def walk(obj, prefix=""):
            if isinstance(obj, dict):
                if "name" in obj and "value" in obj:
                    rows.append((str(obj["name"]), obj["value"], obj.get("unit", "")))
                    return
                for k, v in obj.items():
                    walk(v, k)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v, prefix)
            elif isinstance(obj, (int, float)) and prefix:
                rows.append((prefix, obj, ""))
        walk(json.loads(text))
    else:
        try:
            dialect = csv.excel_tab if low.endswith(".xlsx") else csv.Sniffer().sniff(text[:4000], delimiters=",;\t:")
        except csv.Error:
            dialect = csv.excel
        table = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
        if len(table) >= 2 and sum(1 for c in table[0] if match_name(c)) >= 3 and len(table[0]) > 3:
            header, values = table[0], table[-1]          # wide: names across, latest scan last
            for h, v in zip(header, values):
                rows.append((h, v, ""))
        else:                                             # tall: one measurement per row
            for r in table:
                if len(r) >= 2:
                    rows.append((r[0], r[1], r[2] if len(r) > 2 else ""))
    found, unused = {}, []
    units = {}
    for name, value, unit in rows:
        m = re.search(r"-?\d+(?:[.,]\d+)?", str(value))
        if not m:
            continue
        v = float(m.group(0).replace(",", "."))
        unit = unit or (re.search(r"\b(cm|mm|in|inch|inches|m)\b|\"", str(value) + " " + name.lower()) or [None])[0] or ""
        key = match_name(name)
        if key is None or key in found:
            unused.append(name)
            continue
        found[key] = v
        units[key] = unit
    guess = _guess_unit(found)
    out = {k: round(_to_mm(v, units[k] or guess), 1) for k, v in found.items()}
    return out, unused


# ------------------------------------------------------------------ 3D files

def load_mesh(path):
    """(vertices N x 3, faces M x 3) from OBJ, PLY (text or binary) or STL (text or binary)."""
    low = path.lower()
    if low.endswith(".obj"):
        return _obj(path)
    if low.endswith(".ply"):
        return _ply(path)
    if low.endswith(".stl"):
        return _stl(path)
    if low.endswith(ENGINE_FORMATS):
        return _with_trimesh(path)
    raise ValueError("Body scans are read from OBJ, PLY or STL files%s." % (
        "" if not engine_formats() else ", or " + ", ".join(e.upper().lstrip(".") for e in ENGINE_FORMATS)))


ENGINE_FORMATS = (".glb", ".gltf", ".3mf", ".off", ".dae")


def engine_formats():
    """True when the Studio engines (trimesh) can open more scan formats."""
    from . import stack
    return stack.engine_ok("trimesh")


def _with_trimesh(path):
    from . import stack
    stack.enable_engines()
    try:
        import trimesh
    except ImportError:
        raise ValueError("GLB, glTF, 3MF, OFF and DAE scans open with the Studio engines: run fdesigner setup "
                         "--edition studio, or export the scan as OBJ, PLY or STL.") from None
    m = trimesh.load(path, force="mesh", process=True)
    try:                                   # one closed body measures best; manifold3d fixes small holes
        if not m.is_watertight:
            m.fill_holes()
    except Exception:  # noqa: BLE001
        pass
    return np.asarray(m.vertices, float), np.asarray(m.faces, int)


def _obj(path):
    v, f = [], []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                v.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                idx = [i - 1 if i > 0 else len(v) + i for i in idx]
                for k in range(1, len(idx) - 1):
                    f.append((idx[0], idx[k], idx[k + 1]))
    return np.array(v, float), np.array(f, int)


_PLY_TYPES = {"char": "i1", "uchar": "u1", "int8": "i1", "uint8": "u1", "short": "i2", "ushort": "u2",
              "int16": "i2", "uint16": "u2", "int": "i4", "uint": "u4", "int32": "i4", "uint32": "u4",
              "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}


def _ply(path):
    with open(path, "rb") as fh:
        data = fh.read()
    end = data.index(b"end_header") + len(b"end_header")
    while data[end:end + 1] in (b"\r", b"\n"):
        end += 1
        if data[end - 1:end] == b"\n":
            break
    header = data[:end].decode("ascii", "replace").splitlines()
    fmt = "ascii"
    elements = []
    for line in header:
        p = line.split()
        if not p:
            continue
        if p[0] == "format":
            fmt = p[1]
        elif p[0] == "element":
            elements.append([p[1], int(p[2]), []])
        elif p[0] == "property":
            elements[-1][2].append(p[1:])
    body = data[end:]
    verts, faces = None, []
    if fmt == "ascii":
        toks = body.decode("ascii", "replace").split()
        pos = 0
        for name, n, props in elements:
            if name == "vertex":
                k = len(props)
                arr = np.array(toks[pos:pos + n * k], float).reshape(n, k)
                names = [pp[-1] for pp in props]
                verts = arr[:, [names.index("x"), names.index("y"), names.index("z")]]
                pos += n * k
            elif name == "face":
                for _ in range(n):
                    c = int(toks[pos])
                    idx = [int(t) for t in toks[pos + 1:pos + 1 + c]]
                    pos += 1 + c
                    for j in range(1, c - 1):
                        faces.append((idx[0], idx[j], idx[j + 1]))
            else:
                pos += n * len(props)
        return verts, np.array(faces, int)
    end_ch = "<" if fmt == "binary_little_endian" else ">"
    pos = 0
    for name, n, props in elements:
        if name == "vertex" or all(pp[0] != "list" for pp in props):
            dt = np.dtype([(pp[-1], end_ch + _PLY_TYPES[pp[0]]) for pp in props])
            arr = np.frombuffer(body, dt, n, pos)
            pos += n * dt.itemsize
            if name == "vertex":
                verts = np.stack([arr["x"], arr["y"], arr["z"]], 1).astype(float)
        else:
            lp = [pp for pp in props if pp[0] == "list"][0]
            ct, it = end_ch + _PLY_TYPES[lp[1]], end_ch + _PLY_TYPES[lp[2]]
            cs, isz = np.dtype(ct).itemsize, np.dtype(it).itemsize
            for _ in range(n):
                c = int(np.frombuffer(body, ct, 1, pos)[0])
                pos += cs
                idx = np.frombuffer(body, it, c, pos)
                pos += c * isz
                for j in range(1, c - 1):
                    faces.append((int(idx[0]), int(idx[j]), int(idx[j + 1])))
    return verts, np.array(faces, int)


def _stl(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:5] == b"solid" and b"facet" in data[:1000]:
        nums = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
        v = np.array(nums, float)
    else:
        n = struct.unpack("<I", data[80:84])[0]
        arr = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)
        v = arr["v"].reshape(-1, 3).astype(float)
    return v, np.arange(len(v)).reshape(-1, 3)


# ------------------------------------------------------------------ measuring the body

class Body:
    """A scan turned upright, in millimetres, feet at height 0."""

    def __init__(self, verts, faces):
        v = np.asarray(verts, float)
        ext = v.max(0) - v.min(0)
        up = int(np.argmax(ext))
        h = ext[up]
        # units: a person is 0.9 to 2.3 m tall
        if h < 3:
            k = 1000.0          # metres
        elif h <= 90:
            k = 25.4            # inches
        elif h < 300:
            k = 10.0            # centimetres
        else:
            k = 1.0             # millimetres
        v = v * k
        others = [i for i in range(3) if i != up]
        z = v[:, up] - v[:, up].min()
        self.v = np.stack([v[:, others[0]], v[:, others[1]], z], 1)
        self.f = np.asarray(faces, int)
        self.height = float(z.max())
        # head up or down? Near the feet a slice cuts two legs; near the head, one head.
        if len(self.components(0.04 * self.height)) < len(self.components(0.96 * self.height)):
            self.v[:, 2] = self.height - self.v[:, 2]
        mid = self.v[(self.v[:, 2] > 0.5 * self.height) & (self.v[:, 2] < 0.6 * self.height)]
        self.axis = mid[:, :2].mean(0) if len(mid) else self.v[:, :2].mean(0)

    def section(self, z):
        """Line segments where a level plane at height z cuts the surface. Each crossing point is
        computed from its edge with the lower vertex number first, so neighbouring triangles
        share exactly the same point and the outline closes."""
        f = self.f
        zs = self.v[f][:, :, 2]
        above = zs > z
        n_above = above.sum(1)
        hit = (n_above == 1) | (n_above == 2)
        f, above = f[hit], above[hit]
        segs = []
        for tri, ab in zip(f, above):
            pts = []
            for i, j in ((0, 1), (1, 2), (2, 0)):
                if ab[i] != ab[j]:
                    ia, ib = sorted((int(tri[i]), int(tri[j])))
                    pa, pb = self.v[ia], self.v[ib]
                    s = (z - pa[2]) / (pb[2] - pa[2])
                    pts.append((round(pa[0] + (pb[0] - pa[0]) * s, 6), round(pa[1] + (pb[1] - pa[1]) * s, 6)))
            if len(pts) == 2 and pts[0] != pts[1]:
                segs.append(pts)
        return segs

    def components(self, z):
        """The separate outlines at height z, as shapely polygons (largest first)."""
        from shapely.geometry import MultiLineString
        from shapely.ops import polygonize, unary_union
        segs = self.section(z)
        if not segs:
            return []
        polys = list(polygonize(unary_union(MultiLineString(segs))))
        if not polys:
            return []
        merged = unary_union(polys)
        geoms = list(merged.geoms) if merged.geom_type == "MultiPolygon" else [merged]
        geoms = [g for g in geoms if g.area > 200]       # ignore crumbs smaller than 2 cm2
        return sorted(geoms, key=lambda g: -g.area)

    def torso(self, z):
        from shapely.geometry import Point
        comps = self.components(z)
        if not comps:
            return None
        p = Point(*self.axis)
        inside = [c for c in comps if c.contains(p)]
        return inside[0] if inside else min(comps, key=lambda c: c.distance(p))

    def girth(self, z):
        t = self.torso(z)
        return t.convex_hull.length if t is not None else 0.0

    def scan_range(self, lo, hi, steps=24, fn=None):
        fn = fn or self.girth
        zs = np.linspace(lo * self.height, hi * self.height, steps)
        return [(float(z), fn(z)) for z in zs]


def measure_mesh(verts, faces, chart=None):
    """Measurements in mm from a body scan. Returns (measures, measured keys, estimated keys)."""
    b = Body(verts, faces)
    H = b.height
    measured = {"height": round(H, 1)}
    # crotch: going up from the knees, the two legs join into one outline
    from shapely.geometry import Point
    centre = Point(*b.axis)
    crotch = 0.47 * H
    for z in np.linspace(0.30 * H, 0.56 * H, 40):
        t = b.torso(z)
        if t is not None and t.contains(centre):
            crotch = float(z)
            break
    # underarm: going down from the shoulders, the arms come away from the body
    armpit = 0.73 * H
    for z in np.linspace(0.80 * H, 0.62 * H, 40):
        if len(b.components(z)) >= 3:
            armpit = float(z)
            break
    hip_z, hip = max(b.scan_range((crotch + 0.01 * H) / H, (crotch + 0.12 * H) / H), key=lambda t: t[1])
    waist_z, waist = min(b.scan_range((hip_z + 0.06 * H) / H, (armpit - 0.06 * H) / H), key=lambda t: t[1])
    bust_z, bust = max(b.scan_range((armpit - 0.09 * H) / H, (armpit - 0.01 * H) / H), key=lambda t: t[1])
    neck_z, neck = min(b.scan_range((armpit + 0.06 * H) / H, min(0.90, (armpit + 0.13 * H) / H)), key=lambda t: t[1])
    nape = neck_z - 0.01 * H
    knee_z = 0.285 * H
    measured.update(hip=hip, waist=waist, bust=bust, neck=neck)
    measured["waist_to_floor"] = waist_z
    measured["waist_to_hip"] = waist_z - hip_z
    measured["waist_to_knee"] = waist_z - knee_z
    measured["rise"] = waist_z - crotch
    measured["back_length"] = nape - waist_z
    measured["armhole_depth"] = nape - armpit + 0.02 * H
    # one leg at the knee, one arm below the underarm
    legs = [c for c in b.components(knee_z)]
    if legs:
        measured["knee"] = legs[0].convex_hull.length
    torso_now = b.torso(armpit - 0.03 * H)
    arms = [c for c in b.components(armpit - 0.03 * H) if torso_now is None or not c.equals(torso_now)]
    if arms:
        measured["upper_arm"] = max(a.convex_hull.length for a in arms[:2])
    measured = {k: round(float(v), 1) for k, v in measured.items() if v and v > 0}
    # the rest from the nearest standard size, scaled to this person
    chart = chart or "women"
    size = sewing.nearest_size({k: measured.get(k, 0) for k in ("bust", "waist", "hip")}, chart)
    std = sewing.standard_size(chart, size)
    k_len = H / std["height"]
    k_wid = measured.get("bust", std["bust"]) / std["bust"]
    est = {}
    for key in sewing.MEASURE_KEYS:
        if key in measured:
            continue
        if key in ("shoulder", "across_back", "across_front", "bust_span", "wrist"):
            est[key] = round(std[key] * k_wid, 1)
        else:
            est[key] = round(std[key] * k_len, 1)
    if "front_length" in est:
        est["front_length"] = round(measured.get("back_length", std["back_length"]) + 20 +
                                    max(0, (measured.get("bust", 0) - measured.get("waist", 0)) * 0.12), 1)
    out = dict(est)
    out.update(measured)
    return out, sorted(measured), sorted(est)


def measure_file(path, chart=None):
    """Auto-measure from a scan file or a scanner's measurement export.
    Returns (measures in mm, measured keys, estimated keys, notes)."""
    low = path.lower()
    if low.endswith((".obj", ".ply", ".stl") + ENGINE_FORMATS):
        v, f = load_mesh(path)
        if len(f) < 100:
            raise ValueError("This 3D file has too few faces to be a body scan.")
        m, got, est = measure_mesh(v, f, chart)
        return m, got, est, ["Measured from the 3D scan (%d faces)." % len(f)]
    found, unused = read_export(path)
    if len(found) < 3:
        raise ValueError("No body measurements found in this file. Export the measurements as Excel, CSV, JSON or a PDF report "
                         "from the scanner's app or website.")
    chart = chart or "women"
    size = sewing.nearest_size({k: found.get(k, sewing.standard_size(chart, "12")[k]) for k in ("bust", "waist", "hip")}, chart)
    std = sewing.standard_size(chart, size)
    est = {k: std[k] for k in sewing.MEASURE_KEYS if k not in found}
    out = dict(est)
    out.update(found)
    notes = ["Read %d measurements from %s." % (len(found), os.path.basename(path))]
    if unused:
        notes.append("Not used: %s." % ", ".join(unused[:12]) + (" ..." if len(unused) > 12 else ""))
    return out, sorted(found), sorted(est), notes
