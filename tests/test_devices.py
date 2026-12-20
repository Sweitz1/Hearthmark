"""My machines: every connection type, against small fake printers."""
import json
import os
import pty
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from hearthmark import devices


class Fake(BaseHTTPRequestHandler):
    log = []

    def log_message(self, *a):
        pass

    def _reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Fake.log.append(("GET", self.path, dict(self.headers), b""))
        if self.path.startswith("/api/version"):
            self._reply({"server": "1.10.0", "hostname": "prusa"})
        elif self.path.startswith("/server/info"):
            self._reply({"result": {"klippy_state": "ready"}})
        else:
            self._reply({"err": 0})

    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_POST(self):
        Fake.log.append(("POST", self.path, dict(self.headers), self._body()))
        self._reply({"done": True, "err": 0}, 201)

    def do_PUT(self):
        Fake.log.append(("PUT", self.path, dict(self.headers), self._body()))
        self._reply({}, 201)


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    Fake.log = []
    yield "http://127.0.0.1:%d" % srv.server_port
    srv.shutdown()


@pytest.fixture
def gcode(tmp_path):
    p = tmp_path / "part.gcode"
    p.write_text("; made by test\nG28 ; home\nG1 X10 Y10\n\nM84\n")
    return str(p)


def test_config_is_private(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    m = devices.add(devices.Machine("Printer", "printer", "octoprint", "x", api_key="secret"))
    assert devices.load()[0].api_key == "secret"
    assert oct(os.stat(devices.config_path()).st_mode)[-3:] == "600"
    devices.remove(m.id)
    assert devices.load() == []


def test_octoprint(server, gcode):
    m = devices.Machine("O", "printer", "octoprint", server, api_key="k1")
    assert "OctoPrint" in devices.test(m)
    devices.send(m, gcode, start=False)
    meth, path, headers, body = Fake.log[-1]
    assert (meth, path) == ("POST", "/api/files/local")
    assert headers["X-Api-Key"] == "k1" and b"G1 X10 Y10" in body
    assert b'name="print"\r\n\r\nfalse' in body
    devices.send(m, gcode, start=True)
    assert b'name="print"\r\n\r\ntrue' in Fake.log[-1][3]


def test_moonraker(server, gcode):
    m = devices.Machine("K", "printer", "moonraker", server)
    assert "ready" in devices.test(m)
    devices.send(m, gcode)
    meth, path, headers, body = Fake.log[-1]
    assert path == "/server/files/upload" and b'name="root"\r\n\r\ngcodes' in body


def test_prusalink(server, gcode):
    m = devices.Machine("P", "printer", "prusalink", server, api_key="pk")
    devices.send(m, gcode, start=True)
    meth, path, headers, body = Fake.log[-1]
    assert meth == "PUT" and path == "/api/v1/files/usb/part.gcode"
    assert headers["Print-After-Upload"] == "?1" and body.startswith(b"; made by test")


def test_duet(server, gcode):
    m = devices.Machine("D", "printer", "duet", server)
    devices.send(m, gcode, start=True)
    paths = [p for _, p, _, _ in Fake.log]
    assert paths[0].startswith("/rr_connect") and any(p.startswith("/rr_upload?name=0%3A%2Fgcodes%2Fpart.gcode")
                                                       for p in paths)
    assert paths[-1].startswith("/rr_gcode?gcode=M32")


def test_folder_and_usb(tmp_path, monkeypatch):
    src = tmp_path / "rose.dst"
    src.write_bytes(b"stitches")
    share = tmp_path / "share"
    share.mkdir()
    m = devices.Machine("E", "embroidery", "folder", str(share))
    assert "ready" in devices.test(m)
    devices.send(m, str(src))
    assert (share / "rose.dst").read_bytes() == b"stitches"
    stick = tmp_path / "stick"
    stick.mkdir()
    monkeypatch.setattr(devices, "usb_targets", lambda: [str(stick)])
    devices.send(devices.Machine("U", "embroidery", "usb"), str(src))
    assert (stick / "rose.dst").exists()


def test_models_need_a_slicer(tmp_path, monkeypatch):
    monkeypatch.setattr(devices.shutil, "which", lambda name: None)
    stl = tmp_path / "s.stl"
    stl.write_bytes(b"solid")
    with pytest.raises(FileNotFoundError):
        devices.send(devices.Machine("O", "printer", "octoprint", "http://x"), str(stl))


def test_serial_marlin(gcode):
    master, slave = pty.openpty()
    got = []

    def printer():
        buf = b""
        while len(got) < 4:
            buf += os.read(master, 1024)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                got.append(line.decode())
                os.write(master, b"ok\n")
    threading.Thread(target=printer, daemon=True).start()
    job = devices.SerialPrint(os.ttyname(slave), 115200, gcode).start()
    end = time.time() + 20
    while not job.done and time.time() < end:
        time.sleep(0.05)
    assert job.error == "" and job.sent == 3
    assert got[0] == "M110 N0"
    body, cs = got[1].split("*")
    assert body == "N1 G28"
    c = 0
    for ch in body.encode():
        c ^= ch
    assert int(cs) == c
