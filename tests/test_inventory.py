import os

from shapely.geometry import Point

from hearthmark import inventory, stitches
from hearthmark.model import Design, Shape


def _plan():
    d = Design(name="Rose")
    d.shapes.append(Shape(Point(50, 50).buffer(20), color="#8a1c2b", stitch="fill"))
    d.shapes.append(Shape(Point(50, 50).buffer(6), color="#c9a24a", stitch="satin"))
    return d, stitches.plan(d)


def test_thread_use_and_inventory(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    d, plan = _plan()
    use = inventory.thread_use(plan)
    assert set(use) == {b.needle for b in plan.blocks}
    red = [m for c, m, n in use.values() if c == "#8a1c2b"][0]
    assert 2 < red < 50                                          # a 40 mm fill uses a few metres
    lines = inventory.check(plan)                                # no spools yet: just the needs
    assert all(ok for ok, _t in lines) and "Bobbin" in lines[-1][1]
    inventory.add_spool("Burgundy", "#8b1d2c", 1000)
    inventory.add_spool("Gold", "#c9a24a", 0.2)
    lines = dict((t.split(":")[0], (ok, t)) for ok, t in inventory.check(plan))
    assert any("use Burgundy" in t for ok, t in lines.values() if ok)
    assert any("Gold has only" in t for ok, t in lines.values() if not ok)
    items = inventory.use_up(plan)
    burg = [s for s in items if s["name"] == "Burgundy"][0]
    assert burg["metres"] < 1000 and os.path.exists(inventory._file("Thread inventory.json"))
    total, rows = inventory.embroidery_cost(plan)
    assert total > 0 and rows[0][0].startswith("Top thread")
    p = inventory.prices()
    p["fabric_per_m"] = {"velvet": 30}
    assert inventory.bom_cost("Dress velvet", "", "1.5 m (1.6 yd)", p) == "$45.00"
    assert inventory.bom_cost("Zip", "", "1", p) == "$2.50"


def test_threads_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark.gui.threads_dialog import ThreadsDialog
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    d, plan = _plan()
    dlg = ThreadsDialog(None, plan)
    dlg.add_design_colours()
    assert dlg.table.rowCount() == 2 and "\u2713" in dlg.report.text()
    dlg.thread_price.setValue(12)
    dlg.done_()
    assert inventory.prices()["thread_per_1000m"] == 12 and len(inventory.spools()) == 2
