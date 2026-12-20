"""Smoke test of the window, run without a screen."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "data", "samples")


def test_window_open_stitch_undo(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    import hearthmark  # noqa: F401
    from hearthmark.gui.app import MainWindow
    from hearthmark.importers import text_shapes
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = MainWindow()
    w.show()
    w.open_path(os.path.join(SAMPLES, "velvet-medallion.svg"))
    assert len(w.design.shapes) == 22
    w.make_stitches()
    assert w.plan.stitch_count() > 1000
    sid = w.design.shapes[0].id
    w.work.canvas.select_ids({sid})
    w.change_selected("color", color="#2a4fa8")
    assert w.design.shapes[0].color == "#2a4fa8"
    w.undo.undo()
    assert w.design.shapes[0].color != "#2a4fa8"
    w.add_shapes(text_shapes("AW", "Serif", 20), "text")
    assert len(w.design.shapes) == 23
    w.path = str(tmp_path / "t.hmk")
    assert w.save()
    w.dirty = False
    w.close()
    app.processEvents()


def test_materials_dialog_fill(tmp_path, monkeypatch):
    import time
    monkeypatch.setenv("HOME", str(tmp_path))
    from shapely.geometry import Point
    from hearthmark.gui import materials_dialog as MD
    from hearthmark.gui.app import MainWindow
    from hearthmark.model import Design, Shape
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def wait(cond, t=30):
        end = time.time() + t
        while time.time() < end and not cond():
            app.processEvents()
            time.sleep(0.02)

    def fake_exec(self):
        self.library.setCurrentIndex(0)          # built-in, works offline
        wait(lambda: not self.jobs)
        self.grid.setCurrentRow(0)
        wait(lambda: self.maps is not None)
        self.action = "fill"
        return 1
    monkeypatch.setattr(MD.MaterialDialog, "exec", fake_exec)
    w = MainWindow()
    w.new_design(Design(name="Draw", hoop="8x8"), "draw")
    w.add_shapes([Shape(geometry=Point(100, 100).buffer(40))], "x")
    w.work.canvas.select_ids({w.design.shapes[0].id})
    w.open_materials()
    assert w.design.shapes[0].material
    w.undo.undo()
    w.undo.redo()
    assert w.design.has_tile(w.design.shapes[0])
    w.dirty = False
    w.close()


def test_project_page_make_everything(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from hearthmark import project
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: 0))
    p = project.create("Belt line")
    w = MainWindow()
    w.start("projects")
    assert w.project == p
    w.new_in_project("leather")
    w._add_svg(os.path.join(SAMPLES, "star-patch.svg"))
    w.change("fit", lambda d: d.fit_to_hoop(0.8))
    assert w.save()
    w.go_project()
    assert w.project_page.designs.count() == 1
    w.project_page.build()
    assert any(f.endswith(".stl") for f in os.listdir(w.project_page.last_run))
    w.dirty = False
    w.close()


def test_studio_view(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from hearthmark.gui.app import MainWindow
    from hearthmark.gui.style import STYLE
    from hearthmark.model import Design
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = MainWindow()
    w.show()
    w.new_design(Design(name="Draw", hoop="8x8", kind="draw"), "draw")
    w.studio.set_on(True)
    assert w.studio.docks["parts"].isVisible() and not w.work.left_panel.isVisible()
    a = w.studio.assistant
    a.entry.setText("add a heart 50 mm and centre it")
    a.make_plan()
    a.run()
    assert len(w.design.shapes) == 1
    assert w.studio.layers.tree.topLevelItemCount() == 1
    w.work.set_center("split")
    assert w.work.blueprint.pixmap() is not None
    for where in ("fabric", "leather", "bed"):
        assert w.studio.tryon.render(where).size[0] > 100
    w.studio.set_on(False)
    app.setStyleSheet(STYLE)
    assert w.work.left_panel.isVisible() and not w.studio.docks["parts"].isVisible()
    w.dirty = False
    w.close()


def test_moodboard_page(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from PIL import Image
    from hearthmark import moodboard, project
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    p = project.create("Drapery")
    pic = tmp_path / "swag.jpg"
    Image.new("RGB", (300, 300), (40, 60, 120)).save(pic)
    w = MainWindow()
    w.start("projects")
    w.open_moodboard(p)
    assert w.stack.currentWidget() is w.moodboard_page
    page = w.moodboard_page
    page.add_pictures([str(pic), str(tmp_path / "notes.txt")])
    page.add_designs()
    assert len(moodboard.load(p)["items"]) == 1
    page._add(moodboard.new_item("material", 400, 400, 200, 200, material="gone-from-library", name="Old"))
    page._add(moodboard.new_item("material", 600, 400, 200, 200, material="velvet-navy", name="Navy velvet"))
    assert len(moodboard.load(p)["items"]) == 3
    first = moodboard.load(p)["items"][0]["id"]
    g = [i for i in page.scene.items() if isinstance(getattr(i, "data", None), dict) and i.data["id"] == first][0]
    g.setPos(300, 200)
    page.item_changed(g)
    assert moodboard.load(p)["items"][0]["x"] == 300
    w.go_project()
    assert w.stack.currentWidget() is w.project_page
    w.close()
