import os

from hearthmark import sewing, techpack


def test_colorways_and_tech_pack(tmp_path):
    pat = sewing.new_pattern("Evening skirt", "skirt")
    pat["sizes"] = ["8", "12", "16"]
    pat["motion"] = {"fabric": {"key": "velvet"}, "hem": {"kind": "chain", "grams_per_m": 15, "grams_each": 1,
                                                         "spacing_cm": 10}}
    assert len(techpack.colorways(pat)) == 1                       # one made from the fabric
    techpack.add_colorway(pat, "Midnight", main="#1d2440")
    assert techpack.active(pat)["name"] == "Midnight" and techpack.active(pat)["lining"] == "#d8cbb0"
    sizes, rows = techpack.spec_sheet(pat)
    assert sizes == ["8", "12", "16"]
    hip = dict(rows)["Hip"]
    assert hip[0] < hip[1] < hip[2]                               # graded
    assert hip[1] == sewing.standard_size("women", "12")["hip"] + pat["options"]["hip_ease"]
    bom = techpack.bill_of_materials(pat)
    items = [b[0] for b in bom]
    assert items[0] == "Dress velvet" and "Hem chain" in items and "Zip" in items
    assert "16: " in bom[0][2] and "300 g/m" in bom[0][1]
    path = str(tmp_path / "tp.pdf")
    n = techpack.make_pdf(pat, path, with_render=False)
    assert n == 4 and os.path.getsize(path) > 5000
    techpack.remove_colorway(pat, 1)
    assert len(techpack.colorways(pat)) == 1 and pat["colorway"] == 0
    for g in ("bodice", "trousers", "drapes"):
        p = sewing.new_pattern("x", g)
        assert techpack.make_pdf(p, str(tmp_path / ("%s.pdf" % g)), with_render=False) == 4
