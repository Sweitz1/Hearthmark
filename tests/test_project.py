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
