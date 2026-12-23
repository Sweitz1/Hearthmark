"""Colorways and tech packs for a sewing pattern.

A colorway is one set of colours for a garment: main fabric, lining, contrast and thread. A pattern
can hold several (pat["colorways"]); one is active (pat["colorway"]).

A tech pack is the document a designer hands to a sewist or a small factory: a cover with the
flat sketch and colorways, the spec sheet (points of measure for every size, with tolerances), the
bill of materials (fabric meterage per size, lining, thread, hem weights, embroidery), and the cut
list with construction notes and the pattern sheet.
"""
import datetime
import io
import math
import os

from . import __version__, APP_NAME, sewing

ROLES = (("main", "Main fabric"), ("lining", "Lining"), ("contrast", "Contrast"), ("thread", "Thread"))


# ------------------------------------------------------------------ colorways

def colorways(pat):
    """The pattern's colorways, with one made from its fabric if it has none yet."""
    cw = pat.get("colorways")
    if not cw:
        from . import motion
        fab = (pat.get("motion") or {}).get("fabric", {}).get("key", "velvet")
        main = motion.FABRICS.get(fab, motion.FABRICS["velvet"])[3]
        cw = [{"name": "Colorway 1", "main": main, "lining": "#d8cbb0", "contrast": "#c9a24a", "thread": main}]
        pat["colorways"] = cw
        pat["colorway"] = 0
    return cw


def active(pat):
    cw = colorways(pat)
    return cw[min(max(0, int(pat.get("colorway", 0))), len(cw) - 1)]


def add_colorway(pat, name=None, **colors):
    cw = colorways(pat)
    base = dict(active(pat))
    base.update({k: v for k, v in colors.items() if k in dict(ROLES)})
    base["name"] = name or "Colorway %d" % (len(cw) + 1)
    cw.append(base)
    pat["colorway"] = len(cw) - 1
    return base


def remove_colorway(pat, index):
    cw = colorways(pat)
    if len(cw) > 1 and 0 <= index < len(cw):
        cw.pop(index)
        pat["colorway"] = min(pat.get("colorway", 0), len(cw) - 1)


def _rgb(hexcol):
    h = hexcol.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# ------------------------------------------------------------------ the numbers

# Points of measure on the finished garment: (label, body measurement, ease option, default ease mm)
POM = {
    "bodice": [("Bust", "bust", "bust_ease", 80), ("Waist", "waist", "waist_ease", 30),
               ("Across back", "across_back", None, 0), ("Back length (neck to waist)", "back_length", None, 0),
               ("Upper arm", "upper_arm", "arm_ease", 50), ("Sleeve length", "sleeve_length", None, 0),
               ("Neck", "neck", None, 10)],
    "skirt": [("Waist", "waist", None, 10), ("Hip", "hip", "hip_ease", 40),
              ("Waist to hip", "waist_to_hip", None, 0), ("Length (waist to knee)", "waist_to_knee", None, 0)],
    "trousers": [("Waist", "waist", None, 10), ("Hip", "hip", "hip_ease", 40), ("Rise", "rise", "rise_ease", 10),
                 ("Thigh", "thigh", None, 60), ("Knee", "knee", None, 60), ("Inseam", "inseam", None, 0)],
}
TOLERANCE_MM = 6     # plus or minus, about a quarter inch


def spec_sheet(pat):
    """(size labels, rows of (label, [mm per size])) for the finished garment."""
    g = pat["garment"]
    o = pat.get("options", {})
    if pat.get("source") == "profile" and pat.get("profile"):
        sets = [(pat["profile"], sewing.measures_for(pat)[0])]
    else:
        chart = pat.get("chart", "women")
        sizes = [s for s in (pat.get("sizes") or [pat.get("size", "12")]) if s in sewing.SIZE_CHARTS[chart][1]]
        sets = [(s, sewing.standard_size(chart, s)) for s in sizes]
    rows = []
    for label, key, ease_key, ease in POM.get(g, []):
        vals = []
        for _s, m in sets:
            v = m.get(key)
            vals.append(None if v is None else v + (o.get(ease_key, ease) if ease_key else ease))
        if any(v is not None for v in vals):
            rows.append((label, vals))
    if g == "drapes":
        sets = sets[:1]
        rows = [("Finished width (rod)", [o.get("finished_width", 1200)] * len(sets)),
                ("Drop", [o.get("drop", 2200)] * len(sets)), ("Fullness", [o.get("fullness", 2.0)] * len(sets))]
    labels = [s for s, _m in sets] if g != "drapes" else ["All"]
    return labels, [(label, vals[:len(labels)]) for label, vals in rows]


def _stock_note(name, need_m):
    """'; in stock: ...' from the studio records, when there are any."""
    from . import records
    if not os.path.exists(records.db_path()):
        return ""
    try:
        con = records.connect()
        for word in [name] + name.split():
            ok, line = records.enough(con, word, need_m)
            if ok is not None:
                return "; records: " + line
    except Exception:  # noqa: BLE001
        pass
    return ""


def bill_of_materials(pat):
    """[(item, details, quantity)] for the active colorway and every size."""
    from . import motion
    out = []
    fw = pat.get("fabric_width", 1500)
    fab = (pat.get("motion") or {}).get("fabric", {})
    fkey = fab.get("key", "")
    fname, gsm = (motion.FABRICS[fkey][0], fab.get("gsm") or motion.FABRICS[fkey][1]) if fkey in motion.FABRICS \
        else ("Main fabric", None)
    cw = active(pat)
    sizes = pat.get("sizes") if pat.get("source") != "profile" and pat["garment"] not in ("drapes", "imported") \
        else [None]
    sizes = sizes or [pat.get("size")]
    perimeter = 0.0
    for fabric, label in (("main", fname), ("lining", "Lining")):
        qty, first_need = [], 0
        for s in sizes:
            pieces = [p for p in sewing.pieces_for(pat, s) if p.fabric == fabric]
            if not pieces:
                continue
            need, _pl, _w = sewing.fabric_needed(pieces, fw)
            if s == sizes[0]:
                first_need = need
            qty.append(("%s: " % s if s and len(sizes) > 1 else "") + "%.1f m (%.1f yd)" % (need / 1000, need / 914.4))
            if s == sizes[0]:
                perimeter += sum(p.polygon().length * p.cut * (2 if p.on_fold else 1) for p in pieces)
        if qty:
            det = "%d cm wide, colour %s" % (fw / 10, cw[fabric])
            if fabric == "main" and gsm:
                det = "%d g/m\u00b2 (%.1f oz/yd\u00b2), " % (gsm, gsm / motion.OZ_PER_YD2) + det
            if fabric == "main":
                det += _stock_note(fname, first_need / 1000)
            out.append((label, det, ", ".join(qty)))
    seams_m = perimeter / 2 / 1000                          # every seam joins two edges
    thread_m = math.ceil(seams_m * 4.5 / 50) * 50 + 100     # lockstitch uses about 3x the seam, plus overlocking
    out.append(("Sewing thread", "polyester 120 (tex 27), colour %s" % cw["thread"],
                "about %d m (one 500 m spool)" % thread_m if thread_m <= 500 else "about %d m" % thread_m))
    hem = (pat.get("motion") or {}).get("hem")
    if hem and hem.get("kind") == "chain":
        out.append(("Hem chain", "%g g per metre, sewn into the hem" % hem["grams_per_m"], "length of the hem"))
    elif hem and hem.get("kind") == "weights":
        out.append(("Hem weights", "%g g each, every %g cm" % (hem["grams_each"], hem["spacing_cm"]),
                    "along the hem"))
    g = pat["garment"]
    if g in ("skirt", "trousers"):
        out.append(("Zip", "invisible zip, colour %s" % cw["main"], "1 x 20 cm (8 in)"))
        out.append(("Interfacing", "lightweight fusible, for the waistband", "0.2 m"))
    if g == "bodice":
        out.append(("Interfacing", "lightweight fusible, for the neck facing", "0.3 m"))
    if g == "drapes":
        out.append(("Heading tape", "pencil pleat, for the rod", "panel width x fullness"))
    emb = (pat.get("motion") or {}).get("embroidery")
    if emb:
        out.append(("Embroidery", str(emb), "see placement"))
    return out


def cut_list(pat):
    return [(p.name, p.cut_text(), "Lining" if p.fabric == "lining" else "Main", p.note)
            for p in sewing.pieces_for(pat)]


# ------------------------------------------------------------------ the PDF

def _fmt(v, units, plain=False):
    if v is None:
        return "-"
    if plain:
        return "%g" % v
    return ("%.1f cm" % (v / 10)) if units == "cm" else ("%.2f in" % (v / 25.4)).replace(".00", "")


def _sketch_png(pat, color, px_wide=900):
    """The pattern pieces, tinted in a colorway's main colour (a flat sketch of the cut pieces)."""
    from PIL import Image, ImageDraw
    pieces = sewing.pieces_for(pat)
    placed, used, _w = sewing.layout(pieces, 1400, for_cutting=False)
    k = px_wide / 1450.0
    img = Image.new("RGB", (px_wide, max(60, int((used + 50) * k))), "white")
    dr = ImageDraw.Draw(img)
    fill = tuple(int(c * 255) for c in _rgb(color))
    for pl in placed:
        ring = sewing._ring(sewing._shape(pl.piece, pl.unfold, pl.mirror))
        pts = [((x + pl.dx + 25) * k, (y + pl.dy + 25) * k) for x, y in ring]
        dr.polygon(pts, fill=fill, outline=(40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf, img.size


def _motion_png(pat, color):
    """A still of the garment on the body, or None when it cannot be made."""
    try:
        from . import motion
        st = motion.Setup(fabric=(pat.get("motion") or {}).get("fabric", {}).get("key", "velvet"), motion="stand",
                          color=color)
        sim = motion.simulation_for(pat, st, "draft")
        img = motion.render_image(sim, cam=motion.camera_for(pat), w=360, h=450)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        buf.seek(0)
        return buf
    except Exception:  # noqa: BLE001
        return None


def make_pdf(pat, path, units="cm", designer="", with_render=True):
    """Write the tech pack. Returns the number of pages."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
    ss = getSampleStyleSheet()
    H1, H2, P = ss["Title"], ss["Heading2"], ss["BodyText"]
    small = ss["BodyText"].clone("small", fontSize=8, leading=10)
    cw = colorways(pat)
    act = active(pat)
    garment = sewing.GARMENTS[pat["garment"]][0]
    who = ("Made to measure: %s" % pat["profile"]) if pat.get("source") == "profile" and pat.get("profile") else \
        "Sizes: %s (%s)" % (", ".join(pat.get("sizes") or [pat.get("size", "")]),
                            sewing.SIZE_CHARTS[pat.get("chart", "women")][0])
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ece6da")),
                       ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    story = []
    # 1. cover
    story += [Paragraph("Tech pack: %s" % pat["name"], H1),
              Paragraph("%s &nbsp;&middot;&nbsp; %s &nbsp;&middot;&nbsp; %s &nbsp;&middot;&nbsp; %s" % (
                  garment, who, datetime.date.today().isoformat(), "Designer: %s" % (designer or "________")), P),
              Spacer(1, 4 * mm)]
    buf, (w, h) = _sketch_png(pat, act["main"])
    sw = 150 * mm
    sketch = Image(buf, width=sw, height=min(110 * mm, sw * h / w))
    still = _motion_png(pat, act["main"]) if with_render else None
    cells = [[sketch, Image(still, width=56 * mm, height=70 * mm) if still else ""]]
    story.append(Table(cells, colWidths=[160 * mm, 70 * mm]))
    story.append(Paragraph("Colorways", H2))
    rows = [["Colorway"] + [label for _k, label in ROLES]]
    styles = list(grid.getCommands())
    for r, c in enumerate(cw, start=1):
        rows.append([c["name"] + ("  (shown)" if c is act else "")] + [c.get(k, "") for k, _l in ROLES])
        for col, (k, _l) in enumerate(ROLES, start=1):
            styles.append(("BACKGROUND", (col, r), (col, r), colors.HexColor(c.get(k, "#ffffff"))))
            lum = sum(_rgb(c.get(k, "#ffffff"))) / 3
            styles.append(("TEXTCOLOR", (col, r), (col, r), colors.white if lum < 0.5 else colors.black))
    story.append(Table(rows, colWidths=[60 * mm] + [40 * mm] * 4, style=TableStyle(styles)))
    story.append(PageBreak())
    # 2. spec sheet
    sizes, spec = spec_sheet(pat)
    story.append(Paragraph("Spec sheet: finished garment measurements", H2))
    story.append(Paragraph("Measured flat and doubled where it goes all the way round. Tolerance &plusmn;%s." % (
        _fmt(TOLERANCE_MM, units)), P))
    rows = [["Point of measure"] + [str(s) for s in sizes]] + \
        [[label] + [_fmt(v, units, label == "Fullness") for v in vals] for label, vals in spec]
    story.append(Table(rows, style=grid, repeatRows=1))
    story.append(PageBreak())
    # 3. bill of materials
    story.append(Paragraph("Bill of materials (%s)" % act["name"], H2))
    from . import inventory
    pr = inventory.prices()
    rows = [["Item", "Details", "Quantity", "Cost (your prices)"]] + \
        [[Paragraph(a, small), Paragraph(b, small), Paragraph(c, small), inventory.bom_cost(a, b, c, pr)]
         for a, b, c in bill_of_materials(pat)]
    story.append(Table(rows, colWidths=[45 * mm, 120 * mm, 70 * mm, 25 * mm], style=grid, repeatRows=1))
    story.append(PageBreak())
    # 4. cut list and construction
    story.append(Paragraph("Cut list", H2))
    rows = [["Piece", "Cut", "Fabric", "Notes"]] + [[a, b, c, Paragraph(d or "", small)] for a, b, c, d in cut_list(pat)]
    story.append(Table(rows, colWidths=[60 * mm, 70 * mm, 25 * mm, 105 * mm], style=grid, repeatRows=1))
    story.append(Paragraph("Construction notes", H2))
    sa = pat.get("sa", 15)
    notes = ["Seam allowance %s included on every piece unless marked otherwise." % _fmt(sa, units),
             "Match notches; grain lines run parallel to the selvage.",
             "Make a toile in calico before cutting good fabric.",
             "Print the full-size pattern at 100% and check the test square." if pat["garment"] != "drapes" else
             "Hem the panels after hanging them for 24 hours."]
    if pat.get("nap"):
        notes.append("Fabric with a nap or pile: cut every piece pointing the same way.")
    story += [Paragraph("&bull; " + n, P) for n in notes]
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("Made with %s %s." % (APP_NAME, __version__), small))
    doc = SimpleDocTemplate(path, pagesize=landscape(letter), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title="Tech pack: %s" % pat["name"])
    pages = []
    doc.build(story, onLaterPages=lambda c, d: pages.append(1), onFirstPage=lambda c, d: pages.append(1))
    return len(pages)
