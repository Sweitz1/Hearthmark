import io
import json
import os
import zipfile

import pytest

from hearthmark import aipparel, garmentcode, scan, sewing


class FakeProc:
    def __init__(self, lines, code=0):
        self.stdout = io.StringIO("".join(l + "\n" for l in lines))
        self.code = code

    def wait(self):
        return self.code


def fake_install(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    os.makedirs(os.path.dirname(aipparel.python()), exist_ok=True)
    open(aipparel.python(), "w").close()
    os.makedirs(aipparel.code_dir(), exist_ok=True)
    for d in ("llava-v1.5-7b", "clip-vit-large-patch14"):
        os.makedirs(os.path.join(aipparel.models_dir(), d), exist_ok=True)
    open(os.path.join(aipparel.models_dir(), "aipparel_bf16.pth"), "w").close()
    assert aipparel.installed()


def test_generate_imports_the_pattern(tmp_path, monkeypatch):
    fake_install(tmp_path, monkeypatch)
    spec = garmentcode.export_spec(sewing.new_pattern("Skirt", "skirt"), str(tmp_path / "s_pred_specification.json"))
    seen = {}

    def popen(cmd, **kw):
        seen["cmd"], seen["env"] = cmd, kw["env"]
        seen["job"] = json.load(open(cmd[4]))
        return FakeProc(["noise", "STEP Loading the model", "RESULT " + spec, "DONE"])
    steps = []
    pats = aipparel.generate("description", "a flared skirt", progress=steps.append, popen=popen)
    assert seen["job"] == [{"type": "description", "inputs": {"description": "a flared skirt"}}]
    assert seen["cmd"][1].endswith("aipparel_runner.py") and "HF_HOME" in seen["env"]
    assert steps == ["Loading the model"] and len(pats) == 1
    assert pats[0]["garment"] == "imported" and len(sewing.pieces_for(pats[0])) == 3
    assert pats[0]["options"]["_ai"]["model"] == "AIpparel"
    # editing sends the pattern as a GarmentCode file
    aipparel.generate("editing", "longer", pattern=sewing.new_pattern("S", "skirt"), popen=popen)
    assert seen["job"][0]["type"] == "editing" and os.path.exists(seen["job"][0]["inputs"]["spec_path"])
    with pytest.raises(RuntimeError) as e:
        aipparel.generate("description", "x", popen=lambda c, **k: FakeProc(["Traceback", "CUDA out of memory"], 1))
    assert "out of memory" in str(e.value)
    with pytest.raises(ValueError):
        aipparel.generate("image", "", popen=popen)


def test_setup_checks_and_asks(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    out = []
    assert aipparel.setup(checks=[(False, "no card")], out=out.append) == 1 and any("nothing" in l for l in out)
    rows = aipparel.check(gpu=("NVIDIA GeForce RTX 5060", 8151), ram=31.2, free_gb=120)
    assert all(ok for ok, _ in rows)
    assert not aipparel.check(gpu=None, ram=31, free_gb=120)[0][0]
    calls = []
    assert aipparel.setup(checks=rows, ask=lambda q: "no", run=lambda c: calls.append(c) or 0, out=out.append) == 1
    assert calls == []                                  # said no: nothing ran

    def run(c):
        calls.append(c)
        if "--convert" in c:
            open(os.path.join(aipparel.models_dir(), "aipparel_bf16.pth"), "w").close()
        if c[:2] == ["git", "clone"]:
            os.makedirs(os.path.join(c[3], ".git"))
        if c[0] == "/uv" and c[1] == "venv":
            os.makedirs(os.path.dirname(aipparel.python()), exist_ok=True)
            open(aipparel.python(), "w").close()
        return 0
    os.makedirs(aipparel.models_dir())
    open(os.path.join(aipparel.models_dir(), "aipparel_pretrained.pth"), "w").close()
    answers = iter(["yes", "no"])
    assert aipparel.setup(checks=rows, ask=lambda q: next(answers), run=run, out=out.append,
                          which=lambda n: "/uv") == 0
    text = " ".join(" ".join(c) for c in calls)
    assert "cu128" in text and "torch==2.8.0" in text and aipparel.CODE_COMMIT in text
    assert "liuhaotian/llava-v1.5-7b" in text and "georgeNakayama/AIpparel" in text
    assert os.path.exists(os.path.join(aipparel.models_dir(), "aipparel_pretrained.pth"))   # said no to removing
    assert not any("sudo" in c for c in calls)


def test_howbody_style_exports(tmp_path):
    csv_text = ("项目,数值,单位\n身高,172.5,cm\n胸围,96.0,cm\n腰围,80.2,cm\n臀围,99.1,cm\n颈围,37.0,cm\n"
                "左上臂围,30.1,cm\n右上臂围,30.4,cm\n左大腿围,55,cm\n体脂率,22.1,%\n体重,70.2,kg\n")
    p = tmp_path / "a7.csv"
    p.write_text(csv_text, encoding="utf-8")
    m, unused = scan.read_export(str(p))
    assert m == {"height": 1725.0, "bust": 960.0, "waist": 802.0, "hip": 991.0, "neck": 370.0, "upper_arm": 301.0}
    # Excel export with English names, the latest scan in the last row
    x = tmp_path / "a7.xlsx"
    shared = ["Date", "Height", "Chest", "Waist", "Hip", "Neck", "Body fat %"]
    row = lambda r, vals: "<row r='%d'>%s</row>" % (r, "".join(vals))  # noqa: E731
    s = lambda i: "<c t='s'><v>%d</v></c>" % i  # noqa: E731
    n = lambda v: "<c><v>%s</v></c>" % v  # noqa: E731
    sheet = ("<worksheet xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'><sheetData>" +
             row(1, [s(i) for i in range(7)]) + row(2, [n(1), n(170), n(94), n(79), n(98), n(36), n(21)]) +
             row(3, [n(2), n(171), n(95), n(78), n(97), n(36.5), n(20)]) + "</sheetData></worksheet>")
    sst = ("<sst xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'>" +
           "".join("<si><t>%s</t></si>" % t for t in shared) + "</sst>")
    with zipfile.ZipFile(x, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/sharedStrings.xml", sst)
    m, _ = scan.read_export(str(x))
    assert m["bust"] == 950.0 and m["waist"] == 780.0 and m["height"] == 1710.0 and "neck" in m


def test_pdf_report(tmp_path):
    import shutil
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext not installed")
    from reportlab.pdfgen import canvas
    p = str(tmp_path / "report.pdf")
    c = canvas.Canvas(p)
    for i, line in enumerate(["Body report", "Height: 168.0 cm", "Chest 92.5 cm   Waist 74.0 cm",
                              "Hip 101.0 cm", "Body fat 24 %", "Neck 34.0 cm"]):
        c.drawString(72, 750 - 20 * i, line)
    c.save()
    m, _ = scan.read_export(p)
    assert m["height"] == 1680.0 and m["bust"] == 925.0 and m["waist"] == 740.0 and m["hip"] == 1010.0


def test_gui_aipparel_dialog(tmp_path, monkeypatch):
    fake_install(tmp_path, monkeypatch)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from hearthmark import project
    from hearthmark.gui.app import MainWindow
    from hearthmark.gui.aipparel_dialog import AIpparelDialog
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    proj = project.create("Evening")
    w = MainWindow()
    w.project = proj
    d = AIpparelDialog(w)
    assert d.go.isEnabled()
    d.kind.setCurrentIndex(3)
    with pytest.raises(ValueError):
        d.request()                                    # no pattern in the project yet
    d.kind.setCurrentIndex(0)
    d.text.setText("a wrap skirt")
    assert d.request()["kind"] == "description"
    pats = [garmentcode.import_file(garmentcode.export_spec(sewing.new_pattern("Wrap", "skirt"),
                                                           str(tmp_path / "w_specification.json")), name="Wrap")]
    paths = w.save_ai_patterns(pats)
    assert paths[0].startswith(os.path.join(proj, "Designs")) and w.stack.currentWidget() is w.pattern_page
    assert w.save_ai_patterns(pats)[0].endswith("Wrap 2.hmp")
    w.dirty = False
    w.close()
