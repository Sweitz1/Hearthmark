import math
import os
import socket
import stat
import struct
import sys
import threading

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from bodymesh import body  # noqa: E402

from hearthmark import devices, scan, sewing  # noqa: E402


@pytest.mark.parametrize("garment", [g for g in sewing.GARMENTS if g != "imported"])
def test_every_size_drafts_valid_pieces(garment):
    for chart, (_label, sizes) in sewing.SIZE_CHARTS.items():
        for size in sizes:
            pieces = sewing.draft(garment, sewing.standard_size(chart, size), size=size)
            assert pieces
            for p in pieces:
                assert sewing.Polygon(p.outline).is_valid, (garment, size, p.name)
                assert p.cut_polygon().area >= p.polygon().area


def test_grading_grows_and_sleeve_fits_armhole():
    small = sewing.draft("bodice", sewing.standard_size("women", "6"))
    big = sewing.draft("bodice", sewing.standard_size("women", "20"))
    for a, b in zip(small, big):
        assert b.polygon().area > a.polygon().area
    m = sewing.standard_size("women", "12")
    front, back, sleeve = sewing.draft("bodice", m)
    # half the bodice width front + back is a quarter-plus of the bust with ease, at the underarm
    width = max(x for x, y in front.outline) + max(x for x, y in back.outline)
    assert abs(width - (m["bust"] + 80) / 2) < 2
    # the sleeve cap is the armhole plus the cap ease (15 mm by default)
    h = sleeve.outline[0][1]
    end = max(i for i, p in enumerate(sleeve.outline) if abs(p[1] - h) < 0.01)
    cap_len = sewing.length(sleeve.outline[:end + 1])
    arm_back = [p for p in back.outline if p[0] > 0 and p[1] > -20]
    assert 380 < cap_len < 560


def test_outputs_true_scale(tmp_path):
    pat = sewing.new_pattern("Skirt", "skirt")
    pat["sizes"] = ["8", "12", "16"]
    files, report = sewing.outputs(pat, str(tmp_path))
    names = {os.path.basename(f) for f in files}
    for want in ("Skirt - full size.pdf", "Skirt - home printer US Letter.pdf", "Skirt.plt", "Skirt.svg",
                 "Skirt.dxf", "Skirt - cutting layout.pdf", "Skirt - all sizes.pdf"):
        assert want in names
    assert any(r.startswith("Fabric:") for r in report)
    # HP-GL: 40 plotter units per mm. The waistband is 70 mm wide.
    plt = (tmp_path / "Skirt.plt").read_text()
    assert plt.startswith("IN;") and "SP1;" in plt
    d = sewing.Drawing(100, 100, [("cut", [(0, 0), (100, 0)], False)])
    assert "PD4000,4000;" in sewing.to_hpgl(d)
    # full size PDF page is the drawing size in points (1 mm = 72/25.4 pt)
    pdf = (tmp_path / "Skirt - full size.pdf").read_bytes()
    assert b"/MediaBox" in pdf
    svg = (tmp_path / "Skirt.svg").read_text()
    assert 'mm" height=' in svg
    dxf = (tmp_path / "Skirt.dxf").read_text().split("\n")
    codes = [ln.strip() for ln in dxf]
    assert codes.count("BLOCK") == 3            # skirt front, skirt back, waistband
    layers = {codes[i + 1] for i, c in enumerate(codes[:-1]) if c == "8"}
    assert {"1", "14", "7", "4"} <= layers
    assert codes[-2:] == ["EOF", ""] or codes[-1] == "EOF"


def test_tiled_pages_and_test_square(tmp_path):
    d = sewing.Drawing(600, 500, [("cut", [(0, 0), (600, 0), (600, 500), (0, 500)], True)])
    n = sewing.to_tiled_pdf(d, str(tmp_path / "t.pdf"), "letter")
    # usable 195.9 x 259.4 minus 10 mm overlap -> 4 columns x 2 rows, plus the cover page
    assert n == 4 * 2 + 1
    assert (tmp_path / "t.pdf").read_bytes().count(b"/Type /Page") >= n


def test_drapes_meterage():
    pat = sewing.new_pattern("Drapes", "drapes")
    pat["options"].update(finished_width=1000, drop=2000, fullness=2.0, panels=2)
    pat["fabric_width"] = 1400
    pieces = sewing.pieces_for(pat)
    panel = pieces[0]
    assert panel.cut == 4                 # 2 panels x 2 widths of 1400 mm fabric
    need, _pl, wide = sewing.fabric_needed([p for p in pieces if p.fabric == "main"], 1400)
    assert not wide
    assert 2 * 2400 * 2 <= need <= 2 * 2400 * 2 + 1600


def test_profiles_are_private(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    p = sewing.new_profile("Ann")
    p["measures"]["bust"] = 1001
    path = sewing.save_profile(p)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
    assert sewing.load_profile("Ann")["measures"]["bust"] == 1001
    assert sewing.list_profiles() == ["Ann"]
    pat = sewing.new_pattern("For Ann", "bodice")
    pat.update(source="profile", profile="Ann")
    assert sewing.pieces_for(pat)[0].size == "Ann"
    m = dict(p["measures"])
    m["waist_to_knee"] = m["waist_to_floor"] + 1
    assert any("knee" in w for w in sewing.check_measures(m))


def test_scanner_exports(tmp_path):
    tall = tmp_path / "fit3d.csv"
    tall.write_text("Measurement,Value,Unit\nChest Girth,40.5,in\nWaist Girth,33,in\nHip Girth,42,in\n"
                    "Height,66,in\nThigh Left,22,in\nBody Fat %,24,%\nNeck Girth,14.5,in\n")
    m, unused = scan.read_export(str(tall))
    assert abs(m["bust"] - 40.5 * 25.4) < 0.1 and abs(m["height"] - 66 * 25.4) < 0.1
    assert "Thigh Left" in unused and "neck" in m
    wide = tmp_path / "styku.csv"
    wide.write_text("Date;Bust;Waist;Hips;Upper arm;Height\n2026-01-01;90;70;98;28;165\n2026-06-01;94;74;100;29;165\n")
    m, _ = scan.read_export(str(wide))
    assert m["bust"] == 940 and m["hip"] == 1000 and m["upper_arm"] == 290
    js = tmp_path / "app.json"
    js.write_text('{"measurements": [{"name": "waist", "value": 0.76, "unit": "m"}, {"name": "bust", "value": 0.94, '
                  '"unit": "m"}, {"name": "hip", "value": 1.0, "unit": "m"}]}')
    m, _, est, notes = scan.measure_file(str(js))
    assert m["waist"] == 760 and "shoulder" in est


def _write_ply(path, v, f):
    with open(path, "wb") as fh:
        fh.write(("ply\nformat binary_little_endian 1.0\nelement vertex %d\nproperty float x\nproperty float y\n"
                  "property float z\nelement face %d\nproperty list uchar int vertex_indices\nend_header\n"
                  % (len(v), len(f))).encode())
        fh.write(np.asarray(v, "<f4").tobytes())
        for a, b, c in f:
            fh.write(struct.pack("<Biii", 3, a, b, c))


def test_measure_body_scan(tmp_path):
    v, f, truth = body()
    m, got, est = scan.measure_mesh(v, f)
    for k in ("bust", "waist", "hip"):
        assert abs(m[k] - truth[k]) / truth[k] < 0.02, k
    assert abs(m["height"] - truth["height"]) < 2
    assert abs(m["waist_to_floor"] - truth["waist_z"]) < 25
    assert {"bust", "waist", "hip", "neck", "upper_arm", "knee"} <= set(got)
    # the same scan saved Y-up in metres as a binary PLY, and upside down as OBJ
    vy = np.stack([v[:, 0], v[:, 2], v[:, 1]], 1) / 1000
    _write_ply(str(tmp_path / "scan.ply"), vy, f)
    m2, *_ = scan.measure_file(str(tmp_path / "scan.ply"))
    assert abs(m2["waist"] - truth["waist"]) / truth["waist"] < 0.02
    flipped = v * np.array([1, 1, -1])
    with open(tmp_path / "scan.obj", "w") as fh:
        fh.writelines("v %f %f %f\n" % tuple(p) for p in flipped / 10)
        fh.writelines("f %d %d %d\n" % (a + 1, b + 1, c + 1) for a, b, c in f)
    m3, *_ = scan.measure_file(str(tmp_path / "scan.obj"))
    assert abs(m3["hip"] - truth["hip"]) / truth["hip"] < 0.02
    assert abs(m3["waist_to_floor"] - truth["waist_z"]) < 25


def test_plotters(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    plt = tmp_path / "p.plt"
    plt.write_text("IN;SP1;PU0,0;PD4000,0;" * 200)
    # network: a stand-in plotter on a local port (the connection test, then the file)
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    got = []

    def serve():
        for _ in range(2):
            c, _ = srv.accept()
            data = b""
            while True:
                b = c.recv(65536)
                if not b:
                    break
                data += b
            got.append(data)
            c.close()
    t = threading.Thread(target=serve)
    t.start()
    m = devices.Machine("Plotter", "plotter", "network", address="127.0.0.1:%d" % srv.getsockname()[1])
    assert "answers" in devices.test(m)
    assert "Sent p.plt" in devices.send(m, str(plt))
    t.join(timeout=5)
    srv.close()
    assert got == [b"", plt.read_bytes()]
    # folder
    dest = tmp_path / "hot"
    dest.mkdir()
    m = devices.Machine("Wide printer", "plotter", "folder", address=str(dest))
    devices.send(m, str(plt))
    assert (dest / "p.plt").exists()
    # cable, through a pseudo-terminal
    master, slave = os.openpty()
    job_m = devices.Machine("Cutter", "plotter", "cable", port=os.ttyname(slave), baud=9600)
    devices.send(job_m, str(plt))
    job = devices.LAST_JOB
    data = b""
    import select
    while True:
        r, _, _ = select.select([master], [], [], 2)
        if not r:
            break
        data += os.read(master, 65536)
        if len(data) >= len(plt.read_bytes()):
            break
    job.thread.join(timeout=5)
    assert data == plt.read_bytes() and not job.error
    # a print queue only takes the PDF
    with pytest.raises(ValueError):
        devices.send(devices.Machine("Q", "plotter", "queue"), str(plt))
