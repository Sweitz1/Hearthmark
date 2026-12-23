import os
import stat

import pytest

from hearthmark import privacy, records, sewing, sheets, techpack


def test_records_buy_use_and_stock(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    con = records.connect()
    assert stat.S_IMODE(os.stat(records.db_path()).st_mode) == 0o600
    receipt = tmp_path / "receipt.pdf"
    receipt.write_bytes(b"%PDF-1.4 test")
    m = records.add_material(con, "fabric", "Silk velvet", colour="wine", width_mm=1400, low_alert=2)
    records.buy(con, m, 3, total=127.5, supplier_name="Mood Fabrics", receipt=str(receipt))
    records.buy(con, m, 1, unit_price=50, supplier_name="mood fabrics")          # same supplier
    assert con.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 1
    assert receipt.exists()                                                       # original kept
    rec = con.execute("SELECT receipt FROM purchases WHERE id = 1").fetchone()[0]
    assert os.path.exists(rec) and "Records" in rec
    assert records.unit_cost(con, m) == pytest.approx(44.375)
    assert records.use(con, m, 2.5, "gown") == pytest.approx(1.5)
    assert records.low_stock(con)[0]["name"] == "Silk velvet"
    ok, line = records.enough(con, "velvet", 2.0)
    assert ok is False and "0.50 more" in line
    assert records.use(con, m, 10) == 0                                           # never below zero
    assert dict(records.spending(con, int(sheets.today()[:4])))["fabric"] == pytest.approx(177.5)
    with pytest.raises(ValueError):
        records.add_material(con, "unobtainium", "x")


def test_excel_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    con = records.connect()
    records.add_material(con, "thread", "Madeira 40 gold", unit="spool", left=2)
    p = records.export_xlsx(con, str(tmp_path / "r.xlsx"))
    header, rows = sheets.read_table(p, "Materials")
    assert header[:3] == ["No.", "Kind", "Name"] and rows[0][2] == "Madeira 40 gold"
    # change a cell and add a row, as someone would in LibreOffice
    rows[0][8] = "5"
    rows.append(["", "fabric", "Wool crepe", "navy", "1500", "", "wool", "m", "4", "1", "", ""])
    sheets.write_xlsx(p, [("Materials", header, rows)])
    assert records.import_table(con, "materials", p) == (1, 1)
    assert [r[8] for r in records.rows(con, "materials")] == [5.0, 4.0]
    csvp = records.export_table(con, "materials", str(tmp_path / "m.csv"))
    assert records.import_table(con, "materials", csvp) == (0, 2)
    with pytest.raises(ValueError):
        records.update_cell(con, "materials", 1, "id", 9)


def test_library(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    con = records.connect()
    f = tmp_path / "rose.pes"
    f.write_bytes(b"#PES0001 rose")
    a = records.library_add(con, str(f), source="Etsy shop", license="personal use only", tags="flower red")
    assert records.library_add(con, str(f)) == a                                  # same file once
    assert records.library_search(con, "flower")[0]["kind"] == "stitch file"
    assert records.library_search(con, "nothing like this") == []
    assert records.library_check(con)[0][0] == "stop"
    path = records.library_search(con, "")[0]["path"]
    assert os.path.exists(path) and f.exists()
    records.library_forget(con, a)
    assert os.path.exists(path)                                                   # forgetting keeps the file
    with pytest.raises(ValueError):
        records.library_add(con, str(f), is_body_scan=True)


def test_scan_privacy(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    note = privacy.scan_note("/home/x/Jane Doe full body.obj")
    assert "Jane" not in note and note.startswith("3D scan (OBJ)")
    assert privacy.scan_note("/x/report.pdf").startswith("scanner report")
    m = sewing.standard_size("women", "12")
    v, t = privacy.base_model(m)
    assert abs(v[:, 2].max() * 1000 - m["height"]) < 0.08 * m["height"]
    p = privacy.write_base_model(m, str(tmp_path / "b.obj"))
    assert open(p).read().count("\nf ") == len(t)
    s = privacy.write_base_model(m, str(tmp_path / "b.stl"))
    assert os.path.getsize(s) == 84 + 50 * len(t)
    assert not privacy.keep_scans()
    scan = tmp_path / "scan.obj"
    scan.write_text("v 0 0 0\n")
    kept = privacy.keep_copy(str(scan), "Jane")
    assert stat.S_IMODE(os.stat(kept).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(kept)).st_mode) == 0o700


def test_techpack_stock_note(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert techpack._stock_note("Velvet", 2.0) == ""                              # no records yet: nothing
    con = records.connect()
    records.add_material(con, "fabric", "Velvet", left=5)
    assert "5.00 m left" in techpack._stock_note("Velvet", 2.0)


def test_gui_records_and_measure(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark.gui.app import MainWindow
    from hearthmark.gui.records_dialog import RecordsDialog
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = MainWindow()
    d = RecordsDialog(w)
    d.new_material("fabric", "Linen")
    t = d.tables["materials"]
    assert t.rowCount() == 1
    t.item(0, 8).setText("3")                                                     # type in the Left column
    assert records.rows(d.con, "materials")[0][8] == 3.0
    assert d.use_some(1, 1.0, "napkins") == 2.0
    f = tmp_path / "lace.png"
    f.write_bytes(b"\x89PNG fake")
    d.add_library(str(f), license="CC0")
    d.search.setText("lace")
    assert d.tables["library"].rowCount() == 1
    out = d.export(str(tmp_path / "all.xlsx"))
    assert os.path.exists(out) and d.import_sheet(out, "materials") == (0, 1)
    # the measurement dialog keeps no file name and offers the base model
    from hearthmark.gui.pattern_page import MeasurementsDialog
    md = MeasurementsDialog(w, sewing.new_profile("Jane"))
    exp = tmp_path / "jane-scan.csv"
    exp.write_text("Height,165\nBust,92\nWaist,74\nHip,100\n")
    md.auto_measure(str(exp))
    assert "jane" not in md.p["scan"].lower() and "deleted" not in md.source.text()
    assert "Only the measurements were kept" in md.source.text()
    assert os.path.exists(md.save_base_model(str(tmp_path / "jane.obj")))
    w.dirty = False
    w.close()
