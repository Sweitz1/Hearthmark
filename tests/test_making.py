import os
import re

import numpy as np
import pytest

from hearthmark import cnc, engrave, molds, templates
from hearthmark.model import Design, Shape
from shapely.geometry import box


def square(size=20):
    d = Design(name="Square", kind="leather")
    d.shapes.append(Shape(box(10, 10, 10 + size, 10 + size), color="#000000", name="Sq"))
    return d


def coords(text):
    return [(float(x), float(y)) for x, y in re.findall(r"X(-?[\d.]+) Y(-?[\d.]+)", text)]


def test_laser_engrave_fills_inside_and_cut_closes():
    t, info = engrave.gcode(square(), "engrave", "plywood", interval=0.5)
    pts = coords(t)
    assert all(-0.01 <= x <= 20.01 and -0.01 <= y <= 20.01 for x, y in pts)
    assert len([l for l in t.splitlines() if l.startswith("G1")]) >= 38      # ~40 rows at 0.5 mm
    assert "M4 S0" in t and t.rstrip().endswith("M2") and "S400" in t      # 40 % of S1000
    t, info = engrave.gcode(square(), "cut", "plywood")
    assert len(re.findall(r"^G0 X.* S0$", t, re.M)) == 2                                       # 2 passes of one outline
    assert "PVC" in t
    with pytest.raises(ValueError):
        engrave.gcode(Design(name="empty"), "engrave")


def test_cnc_never_cuts_below_the_design():
    k, d = templates.make("leather-coaster")
    t, info = cnc.gcode(d, cell=0.5)
    zs = [float(z) for z in re.findall(r"Z(-?[\d.]+)", t)]
    assert min(zs) >= info["target_lowest"] - 1e-3 and info["depth"] > 0.5
    assert t.count("M0") == 2 and "M3 S18000" in t
    # the ball nose surface stays at or above the target everywhere
    target = np.array([[0, 0, -1, -1], [0, 0, -1, -1]], np.float32)
    assert (cnc._tool_surface(target, 0.5, 1.5, True) >= target - 1e-6).all()


def test_box_mold_volume_and_mesh(tmp_path):
    d = square(20)
    d.relief = {"kind": "relief", "depth": 2.0, "bevel": 0.1, "base": 2.0, "texture": 0}
    p = str(tmp_path / "m.stl")
    info = molds.box_mold(d, p, step_mm=0.5, cast=4.0)
    # cast = the 4 mm back over the whole design area plus the margin, plus the raised square
    assert 1.5 < info["ml"] < 8 and os.path.getsize(p) > 10000


def test_two_part_mold(tmp_path):
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("manifold3d")
    src = str(tmp_path / "ball.stl")
    trimesh.creation.icosphere(2, 10).export(src)
    paths = molds.two_part(src, str(tmp_path / "ball mold"))
    vols = [trimesh.load(p).volume for p in paths]
    box_v = 36 ** 3
    assert all(trimesh.load(p).is_watertight for p in paths)
    assert abs(sum(vols) - (box_v - 4 / 3 * np.pi * 1000)) < box_v * 0.03


def test_gui_laser_cnc_mold(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark.gui.app import MainWindow
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = MainWindow()
    w.start("leather")
    w.design = templates.make("leather-coaster")[1]
    assert w.export_laser(str(tmp_path / "a.gcode"), "leather", "both")
    assert w.export_cnc(str(tmp_path / "a.nc"), {"rough": "flat-6", "finish": "ball-3"})
    assert w.export_mold(str(tmp_path / "a.stl"))
    from hearthmark.gui.make_dialogs import CncDialog, LaserDialog
    assert LaserDialog(w).values()["mat"] == "leather" and CncDialog(w).values()["finish"].startswith("ball")
    w.dirty = False
    w.close()
