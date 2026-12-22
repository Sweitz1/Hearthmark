"""Portfolio export: one PDF showing a project's work, for clients, shows or your own records.

A cover with the project name and notes, the mood board, then a page per design (its picture) and per
sewing pattern (the pieces in the colorway, with the garment on the body when it can move).
"""
import datetime
import io
import os

from . import APP_NAME, __version__, project, render, sewing


def make_pdf(project_path, path, with_render=True):
    """Write the portfolio. Returns the number of pages."""
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    W, H = landscape(letter)
    c = canvas.Canvas(path, pagesize=(W, H))
    info = project.info(project_path)
    name = info.get("name") or os.path.basename(project_path)
    pages = 0

    def page_title(t, sub=""):
        c.setFont("Helvetica-Bold", 22)
        c.drawString(40, H - 50, t)
        if sub:
            c.setFont("Helvetica", 11)
            c.drawString(40, H - 70, sub)

    def image(img, x, y, w, h):
        k = min(w / img.width, h / img.height)
        c.drawImage(ImageReader(img), x + (w - img.width * k) / 2, y + (h - img.height * k) / 2,
                    img.width * k, img.height * k)

    # cover
    page_title(name, "Portfolio  \u00b7  %s" % datetime.date.today().strftime("%B %Y"))
    c.setFont("Helvetica", 12)
    y = H - 110
    for line in (info.get("notes") or "").splitlines()[:20]:
        c.drawString(40, y, line[:110])
        y -= 16
    c.setFont("Helvetica", 9)
    c.drawString(40, 30, "Made with %s %s" % (APP_NAME, __version__))
    try:
        from . import moodboard
        board = moodboard.load(project_path)
        if board.get("items"):
            image(moodboard.render(project_path, board, 0.6), W / 2 - 20, 60, W / 2, H - 140)
    except Exception:  # noqa: BLE001
        pass
    c.showPage()
    pages += 1
    from .model import Design
    for f in project.designs(project_path):
        try:
            d = Design.load(f)
        except Exception:  # noqa: BLE001
            continue
        page_title(d.name, "%s  \u00b7  %s" % (project.KIND_NAMES.get(d.kind, d.kind), d.fabric))
        image(render.design_image(d, px_per_mm=6), 40, 50, W - 80, H - 130)
        c.showPage()
        pages += 1
    for f in project.patterns(project_path):
        try:
            pat = sewing.load_pattern(f)
        except Exception:  # noqa: BLE001
            continue
        from . import techpack
        act = techpack.active(pat)
        page_title(pat["name"], "%s  \u00b7  %s" % (sewing.GARMENTS[pat["garment"]][0], act["name"]))
        from PIL import Image
        buf, _size = techpack._sketch_png(pat, act["main"])
        image(Image.open(buf), 40, 50, (W - 80) * 0.62, H - 130)
        still = techpack._motion_png(pat, act["main"]) if with_render else None
        if still:
            image(Image.open(still), 40 + (W - 80) * 0.64, 50, (W - 80) * 0.36, H - 130)
        c.showPage()
        pages += 1
    c.save()
    return pages
