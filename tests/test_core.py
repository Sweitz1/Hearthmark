"""Core tests: geometry to stitches, file formats, checks. Run with: python3 -m pytest tests"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
from shapely.geometry import LineString, Point, Polygon  # noqa: E402

import hearthmark  # noqa: E402,F401
from hearthmark import checks, colors, export, importers, stitches  # noqa: E402
from hearthmark.model import Design, Shape  # noqa: E402

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "data", "samples")


def simple_design(fabric="velvet"):
    d = Design(name="Test", fabric=fabric, hoop="5x7")
    d.shapes.append(Shape(geometry=Point(65, 90).buffer(30), color="#6d1a2a"))
    d.shapes.append(Shape(geometry=Polygon([(40, 60), (90, 60), (90, 66), (40, 66)]), color="#c9a227"))
    d.shapes.append(Shape(geometry=LineString([(30, 130), (100, 140)]), color="#1b2a4a", line_width=2.5))
    d.shapes.append(Shape(geometry=LineString([(30, 150), (100, 150)]), color="#000000"))
    return d


def test_fill_covers_shape():
    c = Point(50, 50).buffer(30)
    runs = stitches.fill(c, 45, 0.45, 3.5)
    from shapely.geometry import MultiPoint
    hull = MultiPoint([p for r in runs for p in r]).convex_hull
    assert hull.area / c.area > 0.98


def test_plan_has_blocks_per_color_and_needles():
    d = simple_design()
    plan = stitches.plan(d)
    assert plan.stitch_count() > 1000
    assert [b.needle for b in plan.blocks] == [1, 2, 3, 4]
    assert plan.color_changes() == 3
    b = plan.bounds()
    assert 0 <= b[0] and b[2] <= 130 and 0 <= b[1] and b[3] <= 180


def test_no_overlong_stitches():
    plan = stitches.plan(simple_design())
    import math
    for blk in plan.blocks:
        prev = None
        for x, y, c in blk.points:
            if c == stitches.STITCH and prev is not None:
                assert math.dist(prev, (x, y)) <= 12.1
            prev = (x, y) if c == stitches.STITCH else None


@pytest.mark.parametrize("ext", export.MACHINE_EXTS)
def test_machine_files_round_trip(tmp_path, ext):
    import pyembroidery
    d = simple_design()
    plan = stitches.plan(d)
    out = str(tmp_path / ("t" + ext))
    export.write_machine_file(plan, d, out)
    p = pyembroidery.read(out)
    assert p is not None
    n = p.count_stitch_commands(pyembroidery.STITCH)
    # formats may add or merge a few stitches, but the count must be close
    assert abs(n - plan.stitch_count()) <= plan.stitch_count() * 0.05 + 20


def test_stitch_file_reads_back_as_blocks(tmp_path):
    d = simple_design()
    plan = stitches.plan(d)
    out = str(tmp_path / "t.dst")
    export.write_machine_file(plan, d, out)
    blocks = importers.load_stitch_file(out)
    assert len(blocks) == 4


def test_hmk_save_load_and_history(tmp_path):
    d = simple_design()
    path = str(tmp_path / "t.hmk")
    d.save(path)
    d.name = "Renamed"
    d.save(path)
    e = Design.load(path)
    assert e.name == "Renamed" and len(e.shapes) == 4 and e.fabric == "velvet"
    assert len(e.history) == 2
    assert e.restore(0).name == "Test"


def test_reject_other_zip(tmp_path):
    import zipfile
    p = tmp_path / "x.hmk"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("manifest.json", '{"format": "something-else"}')
    with pytest.raises(ValueError):
        Design.load(str(p))


def test_reduce_to_eight_needles():
    d = Design()
    for i in range(12):
        d.shapes.append(Shape(geometry=Point(10 + i * 8, 50).buffer(3), color=colors.THREADS[i * 3][1]))
    probs = checks.check(d)
    assert any(p.fix == "merge-colors" for p in probs)
    checks.apply_fix(d, "merge-colors")
    assert len(d.colors_used()) <= 8
    assert len(d.assign_needles()) <= 8


def test_outside_hoop_fix():
    d = Design(hoop="4x4")
    d.shapes.append(Shape(geometry=Point(150, 150).buffer(20)))
    assert any(p.fix == "fit-hoop" for p in checks.check(d))
    checks.apply_fix(d, "fit-hoop")
    assert not any(p.fix == "fit-hoop" for p in checks.check(d))


def test_lighten_spaces_rows():
    d = simple_design()
    n1 = stitches.plan(d).stitch_count()
    checks.apply_fix(d, "lighten")
    assert stitches.plan(d).stitch_count() < n1


def test_knockout_reduces_hidden_stitches():
    d = Design(fabric="cotton")
    d.shapes.append(Shape(geometry=Point(50, 50).buffer(30), color="#1b2a4a"))
    alone = stitches.plan(d).stitch_count()
    d.shapes.append(Shape(geometry=Point(50, 50).buffer(15), color="#ffffff"))
    plan = stitches.plan(d)
    assert plan.blocks[0].stitch_count() < alone * 0.9


@pytest.mark.parametrize("name", sorted(f for f in os.listdir(SAMPLES) if f.endswith(".svg")))
def test_samples_import_and_stitch(name):
    d = Design(fabric="velvet")
    d.shapes = importers.load_svg(os.path.join(SAMPLES, name))
    assert d.shapes
    d.fit_to_hoop()
    plan = stitches.plan(d)
    assert plan.stitch_count() > 100
    assert not [p for p in checks.check(d, plan) if p.level == "stop"]


def test_trace_picture(tmp_path):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (400, 300), "white")
    dr = ImageDraw.Draw(im)
    dr.ellipse([50, 50, 250, 250], fill=(200, 30, 40))
    dr.rectangle([200, 100, 380, 200], fill=(30, 60, 160))
    p = tmp_path / "logo.png"
    im.save(p)
    shapes = importers.trace_image(str(p), width_mm=80)
    big = [s for s in shapes if s.geometry.area > 100]
    assert len(big) == 2
    assert len({s.color for s in shapes}) <= 8


def test_thread_sheet_and_svg(tmp_path):
    d = simple_design()
    plan = stitches.plan(d)
    pdf = export.thread_sheet_pdf(plan, d, str(tmp_path / "s.pdf"))
    assert os.path.getsize(pdf) > 2000
    svg = export.design_svg(d)
    p = tmp_path / "d.svg"
    p.write_text(svg)
    back = importers.load_svg(str(p))
    assert len([s for s in back if s.is_area]) == 2


def test_cli_stitch(tmp_path):
    from hearthmark.cli import main
    out = str(tmp_path / "patch.pes")
    assert main(["stitch", os.path.join(SAMPLES, "star-patch.svg"), "-o", out, "--hoop", "4x4", "--size", "80"]) == 0
    assert os.path.exists(out) and os.path.exists(str(tmp_path / "patch-thread-sheet.pdf"))
