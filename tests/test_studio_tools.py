import json
import os
import tarfile

from shapely.geometry import Point

from hearthmark import backup, paths, portfolio, project, sewing, templates, versions
from hearthmark.model import Design, Shape


def test_templates_make_valid_things(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    keys = [k for k, *_ in templates.all_templates()]
    assert len(keys) >= 10
    for k in keys:
        kind, obj = templates.make(k)
        if kind == "sew":
            assert sewing.pieces_for(obj)
        else:
            assert obj.shapes and obj.kind == kind
            obj.save(str(tmp_path / (k + ".hmk")))
            assert Design.load(str(tmp_path / (k + ".hmk"))).shapes


def test_versions_compare(tmp_path):
    d = Design(name="Rose")
    d.shapes.append(Shape(Point(50, 50).buffer(20), color="#8a1c2b", name="Petal"))
    p = str(tmp_path / "rose.hmk")
    d.save(p)
    d.shapes.append(Shape(Point(50, 50).buffer(5), color="#c9a24a", name="Centre"))
    d.save(p)
    d = Design.load(p)
    vs = versions.versions(d)
    assert vs and vs[0][1].startswith("Version 1 (1 shape)")
    old = versions.restore(d, vs[0][0])
    lines = versions.differences(old, d)
    assert any(l.startswith("Shapes: 1") for l in lines) and any("Added: Centre" in l for l in lines)
    img = versions.side_by_side(old, d)
    assert img.width > 3 * 200


def test_backup_and_restore(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    proj = project.create("Evening")
    open(os.path.join(proj, "Designs", "a.txt"), "w").write("hello")
    os.makedirs(paths.sub("Materials", "ambientcg", "x"))
    open(paths.sub("Materials", "ambientcg", "x", "big.jpg"), "wb").write(b"0" * 1000)
    import datetime
    made = [backup.run(now=datetime.datetime(2026, 12, 1 + i)) for i in range(16)]
    kept = backup.list_backups()
    assert len(kept) == backup.KEEP and made[-1] in kept and made[0] not in kept
    names = tarfile.open(kept[0]).getnames()
    assert any(n.endswith("Designs/a.txt") for n in names) and not any("Materials" in n for n in names)
    dest = backup.restore(kept[0])
    assert os.path.exists(os.path.join(dest, "Fdesigner", "Projects", "Evening", "Designs", "a.txt"))
    calls = []
    assert backup.install_timer(run_cmd=lambda c: calls.append(c) or 0) == 0
    unit = tmp_path / ".config" / "systemd" / "user" / "fdesigner-backup.timer"
    assert unit.exists() and "02:30" in unit.read_text()
    assert ["systemctl", "--user", "enable", "--now", "fdesigner-backup.timer"] in calls


def test_portfolio(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    proj = project.create("Evening", "Velvet evening wear, winter 2026")
    kind, d = templates.make("monogram")
    d.save(os.path.join(proj, "Designs", "Monogram.hmk"))
    kind, pat = templates.make("a-line-skirt")
    sewing.save_pattern(os.path.join(proj, "Designs", "Skirt.hmp"), pat)
    out = str(tmp_path / "p.pdf")
    assert portfolio.make_pdf(proj, out, with_render=False) == 3 and os.path.getsize(out) > 5000


def test_gui_templates_versions_portfolio(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark.gui.app import MainWindow
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    proj = project.create("Evening")
    w = MainWindow()
    w.start("projects")
    w.project = proj
    p = w.new_from_template("full-skirt")
    assert p.endswith(".hmp") and w.stack.currentWidget() is w.pattern_page
    p = w.new_from_template("tieback-flower")
    assert p.endswith(".hmk") and w.design.shapes
    n = len(w.design.shapes)
    w.change("remove one", lambda d: d.shapes.pop())
    w.save()
    from hearthmark.gui.versions_dialog import VersionsDialog
    vd = VersionsDialog(w)
    assert vd.pick.count() >= 1 and "Shapes" in vd.diff.text()
    vd.bring_back()
    assert len(w.design.shapes) == n
    w.undo.undo()
    assert len(w.design.shapes) == n - 1
    w.project_page.path = proj
    out = w.project_page.portfolio(str(tmp_path / "port.pdf"))
    assert os.path.getsize(out) > 3000
    w.dirty = False
    w.close()
