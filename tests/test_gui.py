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
