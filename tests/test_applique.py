import os

from shapely.geometry import Point

from hearthmark import export, stitches
from hearthmark.model import Design, Shape


def test_applique_has_three_steps_with_stops(tmp_path):
    d = Design(name="Heart patch")
    d.shapes.append(Shape(Point(50, 50).buffer(25), color="#8a1c2b", stitch="applique"))
    d.shapes.append(Shape(Point(50, 50).buffer(5), color="#c9a24a", stitch="fill"))
    plan = stitches.plan(d)
    assert [b.color for b in plan.blocks] == ["#8a1c2b"] * 3 + ["#c9a24a"]
    assert plan.stops() == 2 and plan.blocks[0].stop.startswith("Place") and plan.blocks[1].stop.startswith("Trim")
    assert plan.blocks[2].stop == "" and plan.blocks[2].stitch_count() > plan.blocks[0].stitch_count()
    # the satin cover stays within a few mm of the outline
    xs = [x for x, y, c in plan.blocks[2].points if c == stitches.STITCH]
    assert min(xs) > 50 - 25 - 3 and max(xs) < 50 + 25 + 3
    import pyembroidery
    pat = export.to_pattern(plan, d)
    cmds = [s[2] & pyembroidery.COMMAND_MASK for s in pat.stitches]
    assert cmds.count(pyembroidery.STOP) == 2 and cmds.count(pyembroidery.COLOR_CHANGE) == 1
    assert len(pat.threadlist) == 2
    out = export.write_machine_file(plan, d, str(tmp_path / "patch.dst"))
    assert os.path.getsize(out) > 500
    sheet = export.thread_sheet_pdf(plan, d, str(tmp_path / "sheet.pdf"))
    assert os.path.getsize(sheet) > 1000


def test_cut_files(tmp_path):
    from shapely.geometry import LineString, box
    from hearthmark import cutfile
    d = Design(name="Patch")
    d.shapes.append(Shape(box(10, 10, 60, 40), color="#8a1c2b", stitch="applique"))
    d.shapes.append(Shape(Point(100, 30).buffer(10), color="#222222"))
    d.shapes.append(Shape(LineString([(0, 0), (20, 20)]), color="#222222"))
    path, n = cutfile.write(d, str(tmp_path / "all.svg"), "areas")
    svg = open(path).read()
    assert n == 2 and 'width="' in svg and "stroke=\"#ff0000\"" in svg
    path, n = cutfile.write(d, str(tmp_path / "patch.plt"), "applique")
    plt = open(path).read()
    assert n == 1 and plt.count("PD") == 1 and "SP1;" in plt
    # 50 x 30 mm patch at 40 units per mm
    import re
    pts = [tuple(map(int, p.split(","))) for p in re.findall(r"-?\d+,-?\d+", plt.split("PD")[1].split(";")[0])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert max(xs) - min(xs) == 2000 and max(ys) - min(ys) == 1200
    path, n = cutfile.write(d, str(tmp_path / "laser.dxf"), "all", tool="laser")
    dxf = open(path).read()
    assert "CUT" in dxf and "ENGRAVE" in dxf and dxf.strip().endswith("EOF")
    import pytest
    with pytest.raises(ValueError):
        cutfile.write(Design(name="empty"), str(tmp_path / "x.svg"))
