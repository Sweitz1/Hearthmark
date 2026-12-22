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


def test_pattern_page(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from bodymesh import body
    from hearthmark import project, sewing
    from hearthmark.gui.app import MainWindow
    from hearthmark.gui.pattern_page import MeasurementsDialog
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    p = project.create("Evening wear")
    w = MainWindow()
    w.start("projects")
    w.new_in_project("sew")
    pg = w.pattern_page
    assert w.stack.currentWidget() is pg and pg.path.endswith("Pattern 1.hmp")
    pg.garments.buttons()[1].click()                          # skirt
    assert pg.pat["garment"] == "skirt" and "flare" in pg.opt_widgets
    pg.opt_widgets["flare"][0].setValue(pg.opt_widgets["flare"][0].value() + 2)
    assert pg.pat["options"]["flare"] > 0
    pg.size_cb["16"].setChecked(True)
    pg.views.button(1).click()
    assert "Fabric to buy" in pg.report.text()
    # a person auto-measured from a scan
    v, f, _truth = body()
    with open(tmp_path / "scan.obj", "w") as fh:
        fh.writelines("v %f %f %f\n" % tuple(q) for q in v)
        fh.writelines("f %d %d %d\n" % (a + 1, b + 1, c + 1) for a, b, c in f)
    prof = sewing.new_profile("Ann")
    dlg = MeasurementsDialog(pg, prof)
    m = dlg.auto_measure(str(tmp_path / "scan.obj"))
    assert m and "estimated" in dlg.flags["shoulder"].text() and dlg.flags["bust"].text() == ""
    dlg._save()
    pg._fill_people()
    pg.src_person.setChecked(True)
    pg.person.setCurrentText("Ann")
    pg._person()
    assert pg.pat["source"] == "profile" and pg.pat["profile"] == "Ann"
    files = pg.make_files(quiet=True)
    assert any(x.endswith(".plt") for x in files)
    pg.save()
    assert sewing.load_pattern(pg.path)["profile"] == "Ann"
    w.go_project()
    assert any(w.project_page.designs.item(i).text().startswith("Pattern:")
               for i in range(w.project_page.designs.count()))
    run, items = project.build(p)
    assert [i.kind for i in items] == ["sew"] and items[0].files
    w.close()


def test_motion_page(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from hearthmark import project
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    project.create("Evening")
    w = MainWindow()
    w.start("projects")
    w.new_in_project("sew")
    pg = w.pattern_page
    pg.garments.buttons()[1].click()                          # skirt
    pg.see_it_move()
    mp = w.motion_page
    assert w.stack.currentWidget() is mp and len(mp.sims) == 1
    mp.timer.stop()
    mp.compare.setChecked(True)                               # rebuilds with two versions
    mp.timer.stop()
    assert len(mp.sims) == 2
    for _ in range(10):
        mp.tick()
    mp.show_numbers()
    assert "A: no hem weight" in mp.numbers.text() and "B: hem chain" in mp.numbers.text()
    pg.garments.buttons()[2].click()                          # trousers move too
    pg.see_it_move()
    mp.timer.stop()
    assert len(mp.sims) == 2 and mp.sims[0].c.pin_bone is not None
    mp.go_back()
    assert w.stack.currentWidget() is pg
    w.close()


def test_pattern_assistant_and_addons(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    import time
    from hearthmark import project, stack
    from hearthmark.gui.addons_dialog import AddonsDialog
    from hearthmark.gui.app import MainWindow
    monkeypatch.setattr(stack, "CONFIG", str(tmp_path / "settings.json"))
    monkeypatch.setattr(stack, "ollama_models", lambda *a, **k: None)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    project.create("Evening")
    w = MainWindow()
    w.start("projects")
    w.new_in_project("sew")
    pg = w.pattern_page
    pg.garments.buttons()[1].click()                          # skirt
    pg.use_ai.setChecked(False)
    pg.ask_box.setText("A-line with 12 cm flare in chiffon, add a 15 g per metre hem chain and show me a twirl")
    pg.ask()
    t = time.time()
    while pg._pending and time.time() - t < 10:
        app.processEvents()
        time.sleep(0.05)
    assert pg.do_btn.isVisible() or len(pg._steps) == 4, pg.answer.text()
    assert [s.action for _cb, s in pg._steps] == ["option", "fabric", "hem", "move"]
    pg.do_steps()
    assert abs(pg.pat["options"]["flare"] - 120) < 0.5
    mp = w.motion_page
    assert w.stack.currentWidget() is mp
    assert mp.fabric.currentData() == "chiffon" and mp.hem_a.weight().kind == "chain"
    assert mp.hem_a.weight().grams_per_m == 15 and mp.motion.currentData() == "twirl"
    d = AddonsDialog(w)
    assert "Both on one Pi" in d.text.toPlainText() and "Edition" in d.text.toPlainText()
    d.close()
    w.close()


def test_colorways_tech_pack_and_motion_colour(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from hearthmark import project
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    project.create("Evening")
    w = MainWindow()
    w.start("projects")
    w.new_in_project("sew")
    pg = w.pattern_page
    pg.garments.buttons()[1].click()                          # skirt
    pg._cw_add()
    pg.set_colorway_color("main", "#1d2440")
    assert pg.cw_combo.count() == 2 and "#1d2440" in pg.cw_btns["main"].styleSheet()
    path = pg.make_techpack(quiet=True)
    assert path and os.path.getsize(path) > 5000
    pg.see_it_move()
    w.motion_page.timer.stop()
    assert w.motion_page.color == "#1d2440"
    w.close()
