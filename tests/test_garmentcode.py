import json
import math

from hearthmark import garmentcode, sewing


SPEC = {
    "pattern": {
        "panels": {
            # a 40 x 60 cm panel: straight bottom, a quadratic side bulging out, a semicircle top
            "front": {"translation": [0, 0, 20], "rotation": [0, 0, 0],
                      "vertices": [[0, 0], [40, 0], [40, 60], [0, 60]],
                      "edges": [{"endpoints": [0, 1]},
                                {"endpoints": [1, 2], "curvature": {"type": "quadratic", "params": [[0.5, 0.1]]}},
                                {"endpoints": [2, 3], "curvature": {"type": "circle", "params": [20, 0, 1]}},
                                {"endpoints": [3, 0], "curvature": [0.5, 0.0]}]},
            "back": {"translation": [0, 0, -20], "rotation": [0, 180, 0],
                     "vertices": [[0, 0], [40, 0], [40, 60], [0, 60]],
                     "edges": [{"endpoints": [0, 1]}, {"endpoints": [1, 2]},
                               {"endpoints": [2, 3], "curvature": {"type": "cubic",
                                                                   "params": [[0.3, 0.2], [0.7, 0.2]]}},
                               {"endpoints": [3, 0]}]},
        },
        "stitches": [[{"panel": "front", "edge": 1}, {"panel": "back", "edge": 3}],
                     [{"panel": "front", "edge": 3}, {"panel": "back", "edge": 1}]],
    },
    "properties": {"curvature_coords": "relative", "units_in_meter": 100},
}


def test_import_garmentcode(tmp_path):
    path = tmp_path / "tube_specification.json"
    path.write_text(json.dumps(SPEC))
    pat = garmentcode.import_file(str(path))
    assert pat["garment"] == "imported" and pat["name"] == "tube"
    pieces = sewing.pieces_for(pat)
    assert [p.name for p in pieces] == ["Front", "Back"]
    front = pieces[0]
    poly = front.polygon()
    assert poly.is_valid
    minx, miny, maxx, maxy = poly.bounds
    # GarmentCode curves the side inward (by up to 3 cm); the semicircle adds 20 cm on top
    assert abs((maxx - minx) - 400) < 2, poly.bounds
    assert abs((maxy - miny) - 800) < 2, poly.bounds
    expected = 400 * 600 + math.pi * 200 ** 2 / 2 - 2 / 3 * 30 * 600
    assert abs(poly.area - expected) / expected < 0.02
    assert len(front.notches) == 2 and "Seams to match: 2" in front.note
    assert front.cut_polygon().area > poly.area                  # seam allowance added
    # it prints and plots like any pattern
    files, report = sewing.outputs(pat, str(tmp_path / "out"))
    assert any(f.endswith(".plt") for f in files) and any(f.endswith(".pdf") for f in files)


def test_export_garmentcode_round_trip(tmp_path):
    pat = sewing.new_pattern("Skirt", "skirt")
    out = garmentcode.export_spec(pat, str(tmp_path / "skirt_specification.json"))
    spec = json.loads(open(out).read())
    assert spec["properties"]["units_in_meter"] == 100 and len(spec["pattern"]["panels"]) >= 2
    back = garmentcode.import_file(out)
    area = lambda p: sewing.Polygon(p.closed_outline()).area  # noqa: E731  (darts are closed on export)
    a = sorted(area(p) for p in sewing.pieces_for(pat))
    b = sorted(p.polygon().area for p in sewing.pieces_for(back))
    on_fold = [p for p in sewing.pieces_for(pat) if p.on_fold]
    # on-fold pieces come back opened out (twice the area)
    assert len(a) == len(b)
    total_a = sum(area(p) * (2 if p.on_fold else 1) for p in sewing.pieces_for(pat))
    assert abs(sum(b) - total_a) / total_a < 0.01, (on_fold, a, b)


def test_open_garmentcode_in_the_window(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("HOME", str(tmp_path))
    from PySide6 import QtWidgets
    from hearthmark import project
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    p = project.create("Research")
    w = MainWindow()
    w.start("projects")
    w.project = p
    spec = tmp_path / "tube_specification.json"
    spec.write_text(json.dumps(SPEC))
    w.open_path(str(spec))
    pg = w.pattern_page
    assert w.stack.currentWidget() is pg and pg.path.endswith(".hmp") and "Designs" in pg.path
    assert pg.pat["garment"] == "imported" and pg.imported_rb.isVisibleTo(pg)
    files = pg.make_files(quiet=True)
    assert any(f.endswith(".plt") for f in files)
    w.close()
