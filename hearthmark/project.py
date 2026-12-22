"""Projects: one folder per job, with its designs, pictures and everything made from them.

    ~/Fdesigner/Projects/<name>/
        project.json        name, notes, machine format
        Designs/*.hmk
        Pictures/           pictures and drawings used by the designs
        Outputs/<date time>/  what "Make everything" produced, one folder per run

Make everything builds every design in the project for its craft (stitch file + thread sheet,
stamp or plate as STL and 3MF, drawings as SVG and PNG) and gathers every problem into one list.
"""
import datetime
import json
import os
import re
from dataclasses import dataclass, field

FORMAT = "hearthmark-project"
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".svg")


def projects_folder():
    p = __import__("hearthmark.paths", fromlist=["x"]).sub("Projects")
    os.makedirs(p, exist_ok=True)
    return p


def safe_name(name):
    name = re.sub(r'[/\\:*?"<>|]', "", name).strip().strip(".")
    return name or "Untitled project"


def create(name, notes=""):
    path = os.path.join(projects_folder(), safe_name(name))
    if os.path.exists(path):
        raise FileExistsError("A project called \u201c%s\u201d already exists." % safe_name(name))
    for sub in ("Designs", "Pictures", "Outputs"):
        os.makedirs(os.path.join(path, sub))
    write_info(path, {"name": safe_name(name), "notes": notes, "machine": "dst",
                      "created": datetime.date.today().isoformat()})
    return path


def info(path):
    try:
        with open(os.path.join(path, "project.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault("name", os.path.basename(path))
    d.setdefault("notes", "")
    d.setdefault("machine", "dst")
    return d


def write_info(path, d):
    d = dict(d, format=FORMAT)
    tmp = os.path.join(path, "project.json.saving")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, os.path.join(path, "project.json"))


def list_projects():
    base = projects_folder()
    out = []
    for n in sorted(os.listdir(base), key=str.lower):
        p = os.path.join(base, n)
        if os.path.isfile(os.path.join(p, "project.json")):
            out.append(p)
    return out


def designs(path):
    d = os.path.join(path, "Designs")
    os.makedirs(d, exist_ok=True)
    return [os.path.join(d, f) for f in sorted(os.listdir(d), key=str.lower) if f.lower().endswith(".hmk")]


def patterns(path):
    """Sewing patterns (.hmp) in the project's Designs folder."""
    d = os.path.join(path, "Designs")
    os.makedirs(d, exist_ok=True)
    return [os.path.join(d, f) for f in sorted(os.listdir(d), key=str.lower) if f.lower().endswith(".hmp")]


def pattern_preview(pattern_path, px=150):
    """A small picture of a sewing pattern's pieces (PNG bytes), or None."""
    import io
    from . import sewing
    try:
        pat = sewing.load_pattern(pattern_path)
        pieces = sewing.pieces_for(pat)
        placed, used, _w = sewing.layout(pieces, 900, for_cutting=False)
        d = sewing.drawing_for(placed, 900, used)
        d.texts = []
        img = sewing.to_png(d, px / max(d.width, d.height))
    except Exception:  # noqa: BLE001
        return None
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def pictures(path):
    d = os.path.join(path, "Pictures")
    os.makedirs(d, exist_ok=True)
    return [os.path.join(d, f) for f in sorted(os.listdir(d), key=str.lower) if f.lower().endswith(PICTURE_TYPES)]


def output_runs(path):
    d = os.path.join(path, "Outputs")
    os.makedirs(d, exist_ok=True)
    return [os.path.join(d, f) for f in sorted(os.listdir(d), reverse=True) if os.path.isdir(os.path.join(d, f))]


def project_of(design_path):
    """The project folder a design file belongs to, or None."""
    if not design_path:
        return None
    p = os.path.dirname(os.path.dirname(os.path.abspath(design_path)))
    return p if os.path.isfile(os.path.join(p, "project.json")) else None


def add_file(path, src):
    """Copy a picture or a design into the project. Never overwrites: picks a new name instead."""
    import shutil
    sub = "Designs" if src.lower().endswith((".hmk", ".hmp")) else "Pictures"
    base, ext = os.path.splitext(os.path.basename(src))
    dest = os.path.join(path, sub, base + ext)
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(path, sub, "%s (%d)%s" % (base, n, ext))
        n += 1
    shutil.copy2(src, dest)
    return dest


def preview(design_path):
    """The small preview picture stored inside a design file, as bytes, or None."""
    import zipfile
    try:
        with zipfile.ZipFile(design_path) as z:
            return z.read("preview.png") if "preview.png" in z.namelist() else None
    except (OSError, zipfile.BadZipFile):
        return None


# ------------------------------------------------------------------ problems and building

@dataclass
class Item:
    """One design's result in a project check or build."""
    path: str
    name: str
    kind: str
    problems: list = field(default_factory=list)       # checks.Problem
    files: list = field(default_factory=list)          # outputs written
    error: str = ""


KIND_NAMES = {"embroider": "Embroidery", "leather": "Stamp or plate", "draw": "Drawing", "sew": "Sewing pattern"}


def _note(text, level="warn"):
    from .checks import Problem
    try:
        return Problem(level, text)
    except TypeError:
        return Problem(level=level, text=text)


def problems_for(design, plan=None):
    """Every problem of one design, for its craft."""
    from . import checks
    if design.kind == "leather":
        return checks.check_relief(design)
    if design.kind == "draw":
        return [] if design.shapes else [checks.Problem("warn", "The drawing is empty.")]
    if plan is None:
        from . import stitches
        plan = stitches.plan(design)
    return checks.check(design, plan)


def check_all(path, progress=None):
    from .model import Design
    out = []
    files = designs(path)
    for i, f in enumerate(files):
        if progress:
            progress(i, len(files), os.path.basename(f))
        try:
            d = Design.load(f)
            out.append(Item(f, d.name, d.kind, problems_for(d)))
        except Exception as e:  # noqa: BLE001
            out.append(Item(f, os.path.basename(f), "?", error=str(e)))
    from . import sewing
    for f in patterns(path):
        try:
            pat = sewing.load_pattern(f)
            probs = []
            if pat.get("source") == "profile":
                probs = [_note(w) for w in sewing.check_measures(sewing.measures_for(pat)[0])]
            out.append(Item(f, pat["name"], "sew", probs))
        except Exception as e:  # noqa: BLE001
            out.append(Item(f, os.path.basename(f), "sew", error=str(e)))
    return out


def build(path, progress=None, now=None):
    """Make everything: every design in the project, for its craft. Returns (run folder, [Item])."""
    from . import export, relief, render, stitches
    from .model import Design
    machine = info(path).get("machine", "dst")
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H%M")
    run = os.path.join(path, "Outputs", stamp)
    n = 2
    while os.path.exists(run):
        run = os.path.join(path, "Outputs", "%s (%d)" % (stamp, n))
        n += 1
    os.makedirs(run)
    items = []
    files = designs(path)
    for i, f in enumerate(files):
        base = os.path.splitext(os.path.basename(f))[0]
        if progress:
            progress(i, len(files), base)
        try:
            d = Design.load(f)
        except Exception as e:  # noqa: BLE001
            items.append(Item(f, base, "?", error="Could not open: %s" % e))
            continue
        it = Item(f, d.name, d.kind)
        items.append(it)
        if not d.shapes:
            it.error = "Empty design, nothing to make."
            continue
        try:
            if d.kind == "embroider":
                plan = stitches.plan(d)
                it.problems = problems_for(d, plan)
                if any(p.level == "stop" for p in it.problems):
                    it.error = "Not made: fix the problems marked \u201cMust fix\u201d first."
                    continue
                target = os.path.join(run, "%s.%s" % (base, machine))
                export.write_machine_file(plan, d, target)
                sheet = os.path.join(run, base + "-thread-sheet.pdf")
                export.thread_sheet_pdf(plan, d, sheet)
                pic = os.path.join(run, base + "-stitches.png")
                render.stitches_image(plan, d.hoop, px_per_mm=6).save(pic)
                it.files = [target, sheet, pic]
            elif d.kind == "leather":
                it.problems = problems_for(d)
                if any(p.level == "stop" for p in it.problems):
                    it.error = "Not made: fix the problems marked \u201cMust fix\u201d first."
                    continue
                stl = os.path.join(run, base + ".stl")
                relief.export(d, stl)
                tmf = os.path.join(run, base + ".3mf")
                relief.export(d, tmf)
                tool, leather = relief.leather_preview(d, 6)
                pic = os.path.join(run, base + "-preview.png")
                _side_by_side(tool, leather).save(pic)
                it.files = [stl, tmf, pic]
            else:
                svg = os.path.join(run, base + ".svg")
                with open(svg, "w", encoding="utf-8") as fh:
                    fh.write(export.design_svg(d))
                png = os.path.join(run, base + ".png")
                hw, hh = d.hoop_size()
                render.design_image(d, px_per_mm=render.px_per_mm_for(hw, hh, 1920)).save(png)
                it.files = [svg, png]
        except Exception as e:  # noqa: BLE001
            it.error = "Could not make it: %s" % e
    from . import sewing
    for f in patterns(path):
        base = os.path.splitext(os.path.basename(f))[0]
        it = Item(f, base, "sew")
        items.append(it)
        try:
            pat = sewing.load_pattern(f)
            it.name = pat["name"]
            it.files, report = sewing.outputs(pat, run, sewing._safe(base))
            if pat.get("source") == "profile":
                it.problems = [_note(w) for w in sewing.check_measures(sewing.measures_for(pat)[0])]
            it.problems += [_note(r, "info") for r in report]
        except Exception as e:  # noqa: BLE001
            it.error = "Could not make it: %s" % e
    _write_report(run, items)
    return run, items


def _side_by_side(a, b):
    from PIL import Image
    im = Image.new("RGB", (a.width + b.width + 12, max(a.height, b.height)), "white")
    im.paste(a, (0, 0))
    im.paste(b, (a.width + 12, 0))
    return im


def _write_report(run, items):
    lines = ["Fdesigner Studio: Make everything", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), ""]
    for it in items:
        lines.append("%s (%s)" % (it.name, KIND_NAMES.get(it.kind, it.kind)))
        if it.error:
            lines.append("  NOT MADE: " + it.error)
        for f in it.files:
            lines.append("  made " + os.path.basename(f))
        for p in it.problems:
            lines.append("  [%s] %s" % (p.level, p.message))
        lines.append("")
    with open(os.path.join(run, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
