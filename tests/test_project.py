"""Projects: folders, adding files, checking and Make everything."""
import os

from shapely.geometry import Point

from hearthmark import project, relief
from hearthmark.model import Design, Shape


def test_project_build(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    p = project.create("Drapes / set", "velvet panels")
    assert os.path.basename(p) == "Drapes  set"
    assert project.list_projects() == [p]
    e = Design(name="motif", hoop="5x7", kind="embroider")
    e.shapes = [Shape(geometry=Point(65, 90).buffer(25), color="#6d1a2a")]
    e.save(os.path.join(p, "Designs", "motif.hmk"))
    s = Design(name="stamp", hoop="plate-50", kind="leather", relief=dict(relief.DEFAULTS))
    s.shapes = [Shape(geometry=Point(25, 25).buffer(15))]
    s.save(os.path.join(p, "Designs", "stamp.hmk"))
    bad = Design(name="too big", hoop="plate-50", kind="leather")
    bad.shapes = [Shape(geometry=Point(25, 25).buffer(40))]
    bad.save(os.path.join(p, "Designs", "too big.hmk"))
    assert project.project_of(os.path.join(p, "Designs", "motif.hmk")) == p
    items = {i.name: i for i in project.check_all(p)}
    assert any(x.level == "stop" for x in items["too big"].problems)
    run, built = project.build(p)
    made = {i.name: [os.path.basename(f) for f in i.files] for i in built}
    assert made["motif"] == ["motif.dst", "motif-thread-sheet.pdf", "motif-stitches.png"]
    assert made["stamp"] == ["stamp.stl", "stamp.3mf", "stamp-preview.png"]
    assert made["too big"] == [] and "Must fix" in [i for i in built if i.name == "too big"][0].error
    assert "NOT MADE" in open(os.path.join(run, "report.txt")).read()
    assert project.output_runs(p) == [run]
    # adding never overwrites
    pic = tmp_path / "a.png"
    pic.write_bytes(b"x")
    a = project.add_file(p, str(pic))
    b = project.add_file(p, str(pic))
    assert a != b and os.path.exists(a) and os.path.exists(b)


def test_assistant_plans_and_applies():
    from hearthmark import assistant
    steps = assistant.plan('add a star 30 mm, then fill it with burgundy velvet and add text "AM" 20 mm high')
    assert [s.action for s in steps] == ["part", "material", "text"]
    assert abs(assistant.plan("make it 3 in")[0].args["mm"] - 76.2) < 0.01
    assert assistant.plan("make an emboss plate 2 mm deep")[0].args == {"kind": "plate", "depth": 2.0}
    assert assistant.plan("fly to the moon")[0].action == ""
    d = Design(name="t", hoop="5x7")
    msg, ids = assistant.apply(d, steps[0])
    assert len(d.shapes) == 1 and ids == [d.shapes[0].id]
    assistant.apply(d, steps[1], ids)
    assert d.shapes[0].material["name"] == "Burgundy velvet" and d.has_tile(d.shapes[0])
    assistant.apply(d, steps[2])
    assert d.shapes[1].color != d.shapes[0].color
    assistant.apply(d, assistant.plan("make it 50 mm")[0])
    b = d.bounds()
    assert abs(max(b[2] - b[0], b[3] - b[1]) - 50) < 0.5


def test_moodboard_pin_render_export(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from PIL import Image
    from hearthmark import moodboard, project
    p = project.create("Spring velvet")
    pic = tmp_path / "drape.png"
    Image.new("RGB", (400, 300), (120, 20, 40)).save(pic)
    b = moodboard.load(p)
    assert b["items"] == []
    moodboard.pin_picture(p, b, str(pic), 50, 60)
    b["items"].append(moodboard.new_item("swatch", 500, 60, 160, 160, color="#c9a227"))
    b["items"].append(moodboard.new_item("note", 700, 60, 300, 180, text="Deep wine velvet, gold trim, quiet lines."))
    b["items"].append(moodboard.new_item("material", 50, 500, 200, 200, material="velvet-burgundy", name="Burgundy velvet"))
    moodboard.save(p, b)
    b2 = moodboard.load(p)
    assert len(b2["items"]) == 4
    rel = b2["items"][0]["path"]
    assert not os.path.isabs(rel) and os.path.exists(moodboard.resolve(p, rel))   # copied into the project
    img = moodboard.render(p, b2, 0.5)
    assert img.size == (moodboard.BOARD_W // 2, moodboard.BOARD_H // 2)
    assert img.getpixel((600 // 2 + 10, 140 // 2))[:3] == (0xc9, 0xa2, 0x27)
    for ext in ("png", "pdf"):
        out = tmp_path / ("board." + ext)
        moodboard.export(p, b2, str(out))
        assert out.stat().st_size > 1000
