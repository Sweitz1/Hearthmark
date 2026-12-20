"""Pictures (up to 8K), the tracing picture, extraction, and seed patterns."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from shapely.geometry import Point  # noqa: E402

import hearthmark  # noqa: E402,F401
from hearthmark import checks, export, importers, patterns, render, stitches  # noqa: E402
from hearthmark.model import Design, Shape, encode_underlay  # noqa: E402


@pytest.fixture(scope="module")
def picture_8k(tmp_path_factory):
    p = tmp_path_factory.mktemp("pics") / "8k.jpg"
    im = Image.new("RGB", (7680, 4320), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([500, 500, 3500, 3500], fill=(200, 30, 40))
    d.rectangle([4000, 1000, 7000, 3000], fill=(30, 60, 160))
    im.save(p, quality=90)
    return str(p)


@pytest.fixture(scope="module")
def sketch(tmp_path_factory):
    p = tmp_path_factory.mktemp("pics") / "sketch.png"
    im = Image.new("RGB", (3000, 2000), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([300, 300, 1500, 1500], outline="black", width=18)
    d.rectangle([1800, 900, 2600, 1700], outline="black", width=20)
    im.save(p)
    return str(p)


def test_open_8k_shrinks_on_request(picture_8k):
    assert importers.open_picture(picture_8k).size == (7680, 4320)
    assert max(importers.open_picture(picture_8k, max_px=1000).size) == 1000


def test_trace_8k_at_every_detail(picture_8k):
    for key, label, px in importers.DETAIL_LEVELS:
        shapes = importers.trace_image(picture_8k, max_colors=4, width_mm=160, detail=px)
        big = [s for s in shapes if s.geometry.area > 500]
        assert len(big) == 2, key


def test_line_drawing_gives_long_lines(sketch):
    shapes = importers.trace_lines(sketch, width_mm=150, detail=700)
    assert len(shapes) == 1
    g = shapes[0].geometry
    # circle (60 mm across) + square (40 mm sides) ~ 188 + 160 mm of line
    assert 300 < g.length < 400
    assert len(getattr(g, "geoms", [g])) <= 4


def test_underlay_saved_in_design(tmp_path, picture_8k):
    data, key, size = encode_underlay(importers.open_picture(picture_8k))
    assert max(size) == 7680
    d = Design()
    d.underlay = {"key": key, "x": 5, "y": 5, "width": 120, "opacity": 0.4, "visible": True}
    d.underlay_image = data
    d.save(str(tmp_path / "u.hmk"))
    e = Design.load(str(tmp_path / "u.hmk"))
    assert e.underlay["width"] == 120 and e.underlay_image == data


def test_8k_pictures_out():
    d = Design(hoop="5x7")
    d.shapes.append(Shape(geometry=Point(65, 90).buffer(30), color="#6d1a2a"))
    plan = stitches.plan(d)
    k = render.px_per_mm_for(130, 180, 7680)
    assert max(render.stitches_image(plan, "5x7", px_per_mm=k).size) == 7680
    assert max(render.design_image(d, px_per_mm=k).size) == 7680


def test_patterns_repeat_without_seams():
    import numpy as np
    for fam in patterns.FAMILIES:
        r = patterns.random_recipe()
        r["family"] = fam
        v = patterns.field(r, 128)
        assert v.shape == (128, 128) and 0 <= v.min() and v.max() <= 1
        # the step across the tile edge is no bigger than steps inside the tile
        inner = np.abs(np.diff(v, axis=1)).max()
        edge = np.abs(v[:, 0] - v[:, -1]).max()
        assert edge <= inner + 0.35, fam


def test_pattern_same_recipe_same_picture():
    r = patterns.STARTER[0][1]
    assert patterns.image(r, 64).tobytes() == patterns.image(r, 64).tobytes()
    assert patterns.from_code(patterns.code(r)) == r


def test_children_differ_but_keep_most_settings():
    r = patterns.STARTER[3][1]
    kids = patterns.children(r, 12, 0.3, seed=1)
    assert len(kids) == 12
    assert sum(k["family"] == r["family"] for k in kids) >= 9
    assert any(k != r for k in kids)


def test_pattern_books(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    books = patterns.list_books()
    assert any(b.endswith("Starter patterns.json") for b in books)
    path = os.path.join(patterns.books_folder(), "Mine.json")
    patterns.add_to_book(path, "Test", patterns.STARTER[1][1])
    assert patterns.load_book(path)[0]["name"] == "Test"


def test_pattern_to_stitch_areas():
    d = Design(hoop="5x7")
    d.shapes.append(Shape(geometry=Point(65, 90).buffer(30), pattern=patterns.STARTER[5][1], pattern_size=30))
    assert any(p.fix == "pattern-areas" for p in checks.check(d))
    checks.apply_fix(d, "pattern-areas")
    assert 2 <= len(d.colors_used()) <= 8
    assert not any(s.pattern for s in d.shapes)
    assert stitches.plan(d).stitch_count() > 1000


def test_pattern_svg_export_has_tile():
    d = Design()
    d.shapes.append(Shape(geometry=Point(50, 50).buffer(20), pattern=patterns.STARTER[0][1]))
    svg = export.design_svg(d)
    assert "<pattern" in svg and "url(#pat-" in svg
