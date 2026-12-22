import json
import os

from PIL import Image, ImageDraw
from shapely.geometry import box

from hearthmark import camera, licensing, plugins, templates
from hearthmark.model import Design, Shape


def test_camera_scale_and_swatch():
    k = camera.mm_per_px((10, 10), (110, 10), 85.6)
    assert abs(k - 0.856) < 1e-9
    p = camera.placement((1000, 500), k, (100, 100), "x")
    assert abs(p["width"] - 856) < 1e-6 and p["true_size"]
    img = Image.new("RGB", (100, 100), "#8a1c2b")
    hx, name = camera.swatch(img, 50, 50)
    assert hx.lower() == "#8a1c2b" and name


def test_licences():
    d = Design(name="Gift")
    d.shapes.append(Shape(box(0, 0, 10, 10), name="Text: Disney fan"))
    d.shapes.append(Shape(box(0, 0, 10, 10), name="Bark", material={"name": "Bark", "license": "CC0",
                                                                  "credit": "ambientCG.com"}))
    d.sources.append({"kind": "stitch file", "name": "rose.pes"})
    rows = licensing.check(d, fonts=False)
    kinds = [l for l, _ in rows]
    assert licensing.STOP in kinds and licensing.CHECK in kinds and licensing.OK in kinds
    assert licensing.worst(rows) == licensing.STOP
    d2 = Design.from_json(json.loads(json.dumps(d.to_json())))
    assert d2.sources == d.sources
    assert licensing.check(Design(name="Mine"), fonts=False)[0][0] == licensing.OK
    assert licensing.check_plugin({"name": "x", "license": "MIT"})[0] == licensing.OK
    assert licensing.check_plugin({"name": "x", "license": "proprietary"})[0] == licensing.CHECK


def test_font_licence_read():
    import glob
    fonts = glob.glob("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if fonts:
        text, restricted = licensing.font_license(fonts[0])
        assert text and not restricted


def test_plugins(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert plugins.install_examples() == ["border-repeat"]
    assert plugins.load(force=True) == {}                  # off until turned on
    plugins.set_enabled("border-repeat", True)
    plugins.load(force=True)
    (title, fn), = plugins.tools()
    d = Design(name="b", hoop="5x7")
    d.shapes.append(Shape(box(0, 0, 20, 20), name="sq"))
    fn(d)
    assert len(d.shapes) >= 4
    (t, ext, ex), = plugins.exports()
    ex(d, str(tmp_path / "x.txt"))
    assert (tmp_path / "x.txt").read_text().count("\n") == len(d.shapes)
    # a broken plugin is reported, not fatal
    bad = tmp_path / "Fdesigner" / "Plugins" / "bad"
    bad.mkdir(parents=True)
    (bad / "plugin.json").write_text('{"name": "bad", "license": "MIT"}')
    (bad / "plugin.py").write_text("raise RuntimeError('boom')")
    plugins.set_enabled("bad", True)
    plugins.load(force=True)
    assert "bad" in plugins.errors and "border-repeat" in plugins.load()
    plugins.set_enabled("bad", False)
    plugins.set_enabled("border-repeat", False)
    plugins.load(force=True)


def test_gui_camera_plugins_licences(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark.gui.app import MainWindow
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = MainWindow()
    w.new_design(Design(name="Cam", hoop="5x7"), "embroider", None)
    w.design.shapes.append(Shape(box(10, 10, 30, 30), name="sq"))
    from hearthmark.gui.camera_dialog import CameraDialog
    cd = CameraDialog(w)
    img = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(img).rectangle((100, 100, 200, 200), fill="#224488")
    cd.set_photo(img)
    cd.clicked(100, 150)
    cd.clicked(300, 150)
    cd.length.setValue(100)
    cd._update_scale()
    assert abs(cd.scale - 0.5) < 1e-6 and cd.use_btn.isEnabled()
    cd.use_photo()
    assert abs(w.design.underlay["width"] - 200) < 0.5 and w.design.sources[-1]["kind"] == "photo"
    cd = CameraDialog(w)
    cd.set_photo(img)
    cd.colour_rb.setChecked(True)
    cd.clicked(150, 150)
    w.work.canvas.select_ids([w.design.shapes[0].id]) if hasattr(w.work.canvas, "select_ids") else None
    w.colour_selected(cd.colour[0])
    rows = w.check_licences(show=False)
    assert any(l == "check" for l, _ in rows)            # the photo is listed
    plugins.install_examples()
    plugins.set_enabled("border-repeat", True)
    plugins.load(force=True)
    w.refresh_plugins()
    assert not w.work.plugin_menu.isEmpty()
    n = len(w.design.shapes)
    w.run_plugin_tool(plugins.tools()[0][1], "Repeat")
    assert len(w.design.shapes) > n
    w.undo.undo()
    assert len(w.design.shapes) == n
    from hearthmark.gui.plugins_dialog import PluginsDialog
    assert "border-repeat" in PluginsDialog(w).boxes
    plugins.set_enabled("border-repeat", False)
    plugins.load(force=True)
    w.dirty = False
    w.close()
