"""Materials: built-in surfaces, downloaded folders, and materials stored inside designs."""
import json
import os

import numpy as np
from PIL import Image
from shapely.geometry import Point

from hearthmark import checks, export, materials, render
from hearthmark.model import Design, Shape


def test_builtins_render_and_tile():
    assert len(materials.builtin_list()) >= 20
    for m in materials.builtin_list():
        rgb, h, gloss = materials.builtin_maps(m["id"], 64)
        assert rgb.shape == (64, 64, 3) and h.shape == (64, 64)
        assert 0.0 <= h.min() and h.max() <= 1.0


def test_lighting_is_seamless():
    rgb, h, gloss = materials.builtin_maps("leather-saddle", 128)
    lit = materials.shade(rgb, h, gloss=gloss).astype(int)
    # the jump across the wrap-around edge is no bigger than jumps inside the tile
    edge = np.abs(lit[:, 0] - lit[:, -1]).mean()
    inside = np.abs(lit[:, 1:] - lit[:, :-1]).mean()
    assert edge < inside * 2.5


def test_local_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    d = os.path.join(materials.folder(), "ambientcg", "Test001")
    os.makedirs(d)
    Image.new("RGB", (32, 32), (120, 60, 30)).save(os.path.join(d, "Test001_1K-JPG_Color.jpg"))
    Image.new("L", (32, 32), 128).save(os.path.join(d, "Test001_1K-JPG_Displacement.jpg"))
    with open(os.path.join(d, "info.json"), "w") as f:
        json.dump({"source": "ambientcg", "id": "Test001", "name": "Test 001", "credit": "ambientCG.com"}, f)
    found = materials.local_list()
    assert [m["id"] for m in found] == ["Test001"]
    c, h, g = materials.open_item(found[0], 16)
    assert c.size == (16, 16) and h.size == (16, 16)


def _design_with_material():
    c, h, g = materials.open_item({"source": "builtin", "id": "brass-hammered"}, 128)
    tile = materials.tile_bytes(c, h, lit=True, gloss=g)
    d = Design(name="t", hoop="5x7")
    d.textures["abc"] = tile
    d.shapes.append(Shape(geometry=Point(60, 80).buffer(30), pattern_size=20,
                          material={"key": "abc", "name": "Hammered brass"}))
    return d


def test_material_saved_in_design(tmp_path):
    d = _design_with_material()
    p = tmp_path / "m.hmk"
    d.save(p)
    d2 = Design.load(p)
    assert d2.shapes[0].material["name"] == "Hammered brass"
    assert d2.has_tile(d2.shapes[0])
    assert d2.restore(0).has_tile(d2.shapes[0])


def test_material_render_svg_and_stitch_areas():
    d = _design_with_material()
    img = render.design_image(d, 2)
    px = img.getpixel((120, 160))
    assert px != (255, 255, 255)
    assert "data:image/jpeg;base64" in export.design_svg(d)
    assert any(p.fix == "pattern-areas" for p in checks.check(d, None))
    msg = checks.apply_fix(d, "pattern-areas")
    assert "materials" in msg
    assert d.shapes and all(not s.material for s in d.shapes)
    assert 1 <= len(d.colors_used()) <= 8


def test_relief_stamp_mesh_and_files(tmp_path):
    import struct
    from hearthmark import relief
    d = Design(name="stamp", hoop="plate-100", kind="leather", relief=dict(relief.DEFAULTS))
    d.shapes = [Shape(geometry=Point(50, 50).buffer(20)),
                Shape(geometry=Point(50, 50).buffer(8))]
    h, origin, k = relief.height_map(d, 8)
    assert abs(float(h.max()) - 1.5) < 0.05
    # the inner circle is cut out by a groove where it meets the outer one
    row = h[h.shape[0] // 2]
    assert row.min() < 0.2 and row.max() > 1.4
    top = relief.finished(h, relief.settings(d))
    assert np.allclose(top, h[:, ::-1])
    verts, tris = relief.mesh(top, k, 3.0, 0.5)
    # watertight: every edge is shared by exactly two triangles, in opposite directions
    t = relief._orient(verts, tris)
    edges = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    fwd = {tuple(e) for e in edges.tolist()}
    assert len(fwd) == len(edges)
    assert all((b, a) in fwd for a, b in fwd)
    for ext in ("stl", "3mf", "obj", "png"):
        msg = relief.export(d, str(tmp_path / ("s." + ext)), step_mm=0.5)
        assert "mm" in msg
    data = (tmp_path / "s.stl").read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    assert len(data) == 84 + 50 * n
    plate = relief.finished(h, dict(relief.settings(d), kind="plate"))
    assert plate.max() <= 1.51 and plate[plate.shape[0] // 2].min() < 0.2
    d.save(tmp_path / "s.hmk")
    d2 = Design.load(tmp_path / "s.hmk")
    assert d2.kind == "leather" and d2.relief["depth"] == 1.5 and d2.hoop == "plate-100"
