"""My machines: send finished work straight to the embroidery machine or the 3D printer.

Ways to connect (set up once in My machines):

Embroidery machine (works with any machine that reads the usual stitch formats)
  usb       copy the stitch file to a USB stick or card, or to the machine itself when its USB cable
            makes it show up as a drive (many Brother, Baby Lock, Janome and Bernina models do)
  folder    copy it to a folder the machine reads, for example a network share (multi-needle
            machines on a network: Tajima, Happy, SWF, Ricoma and others)
  ftp       upload by FTP, for machines and network boxes that take files that way

3D printer (covers most printers reachable from Linux)
  octoprint   OctoPrint (any printer run from a Raspberry Pi)
  moonraker   Klipper through Moonraker: Voron, Creality K1/K2 and Ender with Klipper, Sovol, Elegoo
              Neptune 4, Anycubic Kobra with Klipper, Qidi, RatRig (Mainsail, Fluidd)
  prusalink   Prusa MK4, MK3.9, XL, MINI and Core One on the local network (PrusaLink)
  duet        Duet boards running RepRapFirmware
  bambu       Bambu Lab printers in LAN mode: uploads to the printer's card (start it on the printer)
  serial      a USB cable straight to the printer (Marlin firmware: Creality Ender, Prusa MK3,
              Anycubic, Artillery and most others); Hearthmark sends the G-code line by line
  card        copy to the printer's SD card or USB stick
  slicer      open the model in your slicer (PrusaSlicer, Cura, OrcaSlicer...) to finish there

Printers print G-code, not shapes, so for octoprint, moonraker and card Hearthmark slices the
model first with PrusaSlicer's command line (package prusa-slicer) and your own printer profile
(an .ini file saved from PrusaSlicer: File > Export > Export Config). Without PrusaSlicer, use the
slicer way.

Printing never starts on its own: uploads only start a print when the person ticks
"Start printing" and confirms.
"""
import json
import os
import shutil
import subprocess
import urllib.request
import uuid
from dataclasses import asdict, dataclass

from . import __version__

KINDS = {
    "embroidery": [("usb", "USB stick, card, or the machine plugged in by USB cable"),
                   ("folder", "A folder the machine reads (network share)"),
                   ("ftp", "FTP on the network")],
    "printer": [("octoprint", "OctoPrint"), ("moonraker", "Klipper (Moonraker, Mainsail, Fluidd)"),
                ("prusalink", "Prusa on the network (PrusaLink)"), ("duet", "Duet (RepRapFirmware)"),
                ("bambu", "Bambu Lab in LAN mode (upload only)"), ("serial", "USB cable to the printer (Marlin)"),
                ("card", "SD card or USB stick"), ("slicer", "Open in my slicer")],
    "plotter": [("queue", "A printer queue on this computer (wide-format printers and plotters set up in Printers)"),
                ("network", "On the network, HP-GL to port 9100 (pen and cutting plotters, wide-format printers)"),
                ("cable", "USB or serial cable, HP-GL (pen plotters, vinyl and pattern cutters)"),
                ("usb", "USB stick the plotter prints from"),
                ("folder", "A folder the plotter reads (network share or hot folder)")],
}
KIND_NAMES = {"embroidery": "embroidery machine", "printer": "3D printer", "plotter": "plotter or wide printer"}
NETWORK = {"octoprint", "moonraker", "prusalink", "duet", "bambu", "ftp", "network"}
NEEDS_GCODE = {"octoprint", "moonraker", "prusalink", "duet", "serial", "card"}


@dataclass
class Machine:
    name: str
    kind: str                 # embroidery or printer
    method: str               # see KINDS
    address: str = ""         # http://octopi.local, or a folder path
    api_key: str = ""
    file_format: str = "dst"  # embroidery machines: dst, pes, jef, exp, vp3, xxx, u01; plotters: plt or pdf
    profile: str = ""         # printers: PrusaSlicer .ini profile
    user: str = ""            # ftp user (bambu uses bblp)
    port: str = ""            # serial device such as /dev/ttyUSB0
    baud: int = 115200        # serial speed
    slicer: str = ""          # printers: slicer program to open (empty = find one)
    id: str = ""


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    p = os.path.join(base, "hearthmark")
    os.makedirs(p, exist_ok=True)
    return os.path.join(p, "machines.json")


def load():
    try:
        with open(config_path(), encoding="utf-8") as f:
            return [Machine(**{k: v for k, v in d.items() if k in Machine.__dataclass_fields__}) for d in json.load(f)]
    except (OSError, ValueError, TypeError):
        return []


def save(machines):
    """Saved readable only by you, because it can hold printer API keys."""
    p = config_path()
    tmp = p + ".saving"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump([asdict(m) for m in machines], f, indent=1)
    os.replace(tmp, p)
    os.chmod(p, 0o600)


def add(m):
    ms = load()
    m.id = m.id or uuid.uuid4().hex[:10]
    ms = [x for x in ms if x.id != m.id] + [m]
    save(ms)
    return m


def remove(mid):
    save([m for m in load() if m.id != mid])


def for_kind(kind):
    return [m for m in load() if m.kind == kind]


# ------------------------------------------------------------------ network helpers

def _url(m, path):
    a = m.address.strip().rstrip("/")
    if not a.startswith(("http://", "https://")):
        a = "http://" + a
    return a + path


def _headers(m):
    h = {"User-Agent": "Hearthmark/%s" % __version__}
    if m.api_key:
        h["X-Api-Key"] = m.api_key
    return h


def _multipart(fields, file_field, filename, data):
    boundary = "----hearthmark" + uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode())
    out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                "Content-Type: application/octet-stream\r\n\r\n" % (boundary, file_field, filename)).encode())
    out.append(data)
    out.append(("\r\n--%s--\r\n" % boundary).encode())
    return b"".join(out), "multipart/form-data; boundary=%s" % boundary


def _request(m, path, body=None, content_type=None, timeout=30):
    h = _headers(m)
    if content_type:
        h["Content-Type"] = content_type
    req = urllib.request.Request(_url(m, path), data=body, headers=h, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        txt = r.read().decode("utf-8", "replace")
    try:
        return json.loads(txt)
    except ValueError:
        return {"text": txt}


def test(m):
    """Check the connection. Returns a sentence for the person; raises on failure."""
    if m.method in ("usb", "card"):
        sticks = usb_targets()
        return ("Found: %s" % ", ".join(sticks)) if sticks else "No USB stick or card is plugged in right now."
    if m.method == "folder":
        if not os.path.isdir(m.address):
            raise FileNotFoundError("The folder %s does not exist (is the network share connected?)" % m.address)
        if not os.access(m.address, os.W_OK):
            raise PermissionError("Hearthmark may not write into %s" % m.address)
        return "The folder is ready."
    if m.method == "octoprint":
        v = _request(m, "/api/version", timeout=8)
        return "Connected to OctoPrint %s." % v.get("server", "")
    if m.method == "moonraker":
        v = _request(m, "/server/info", timeout=8)
        st = (v.get("result") or {}).get("klippy_state", "unknown")
        return "Connected to Moonraker; the printer is %s." % st
    if m.method == "slicer":
        exe = find_slicer(m.slicer)
        if not exe:
            raise FileNotFoundError("No slicer found. Install one, for example: sudo apt install prusa-slicer")
        return "Will open models in %s." % os.path.basename(exe)
    if m.method == "prusalink":
        v = _request(m, "/api/version", timeout=8)
        return "Connected to PrusaLink (%s)." % (v.get("hostname") or v.get("server") or "printer")
    if m.method == "duet":
        _duet_connect(m)
        return "Connected to the Duet board."
    if m.method in ("ftp", "bambu"):
        with _ftp(m) as f:
            f.pwd()
        return "Connected by FTP."
    if m.method == "queue":
        qs = print_queues()
        if not qs:
            raise FileNotFoundError("No printers are set up on this computer. Add the plotter in Settings > Printers.")
        if m.address and m.address not in qs:
            raise FileNotFoundError("No printer queue called %s. Found: %s" % (m.address, ", ".join(qs)))
        return "Will print to %s." % (m.address or qs[0])
    if m.method == "network":
        import socket
        host, port = _host_port(m.address)
        with socket.create_connection((host, port), timeout=6):
            pass
        return "The plotter answers at %s port %d." % (host, port)
    if m.method == "cable":
        ports = serial_ports() + plotter_ports()
        port = m.port or (ports[0] if ports else "")
        if not port:
            raise FileNotFoundError("No plotter is plugged in (looked for /dev/ttyUSB*, /dev/ttyACM* and /dev/usb/lp*).")
        if not os.access(port, os.W_OK):
            raise PermissionError("Hearthmark may not use %s. Run this once, then log out and in again:\n"
                                  "sudo usermod -aG dialout,lp $USER" % port)
        return "Will plot through %s." % port
    if m.method == "serial":
        ports = serial_ports()
        port = m.port or (ports[0] if ports else "")
        if not port:
            raise FileNotFoundError("No printer is plugged in by USB (looked for /dev/ttyUSB* and /dev/ttyACM*).")
        if not os.access(port, os.R_OK | os.W_OK):
            raise PermissionError("Hearthmark may not use %s. Run this once, then log out and in again:\n"
                                  "sudo usermod -aG dialout $USER" % port)
        return "Found the printer on %s." % port
    raise ValueError("Unknown way to connect: %s" % m.method)


# ------------------------------------------------------------------ other connections

def _duet_connect(m):
    import urllib.parse
    q = urllib.parse.urlencode({"password": m.api_key or "reprap"})
    r = _request(m, "/rr_connect?" + q, timeout=8)
    if r.get("err", 0) not in (0, None):
        raise PermissionError("The Duet board refused the password.")


def _ftp(m):
    """FTP connection. Bambu Lab printers use implicit FTPS on port 990, user bblp, the access code as password."""
    import ftplib
    import ssl
    host = m.address.replace("ftp://", "").replace("http://", "").strip("/")
    if m.method == "bambu":
        class ImplicitFTPS(ftplib.FTP_TLS):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self._sock = None

            @property
            def sock(self):
                return self._sock

            @sock.setter
            def sock(self, value):
                if value is not None and not isinstance(value, ssl.SSLSocket):
                    value = self.context.wrap_socket(value)
                self._sock = value

            def ntransfercmd(self, cmd, rest=None):
                conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
                conn = self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session)
                return conn, size
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE            # the printer uses its own self-made certificate
        f = ImplicitFTPS(context=ctx, timeout=20)
        f.connect(host, 990)
        f.login(m.user or "bblp", m.api_key)
        f.prot_p()
        return f
    hostport = host.split(":")
    f = ftplib.FTP(timeout=20)
    f.connect(hostport[0], int(hostport[1]) if len(hostport) > 1 else 21)
    f.login(m.user or "anonymous", m.api_key or "")
    return f


def serial_ports():
    import glob
    return sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))


class SerialPrint:
    """Streams G-code to a Marlin printer over its USB cable: one line, wait for "ok", next line.
    Runs in its own thread; keep Hearthmark open until it is finished."""

    def __init__(self, port, baud, gcode_path):
        self.port, self.baud, self.path = port, int(baud), gcode_path
        self.lines = [ln for ln in (l.split(";", 1)[0].strip() for l in open(gcode_path, encoding="utf-8",
                                                                             errors="replace")) if ln]
        self.sent = 0
        self.error = ""
        self.done = False
        self.stop = False
        self.thread = None

    def start(self):
        import threading
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def progress(self):
        return self.sent / max(1, len(self.lines))

    def _open(self):
        try:
            import serial  # python3-serial, if installed: any speed, including 250000
            s = serial.Serial(self.port, self.baud, timeout=2)
            return s.write, lambda: s.readline().decode("ascii", "replace"), s.close
        except ImportError:
            pass
        import termios
        import tty
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY)
        speed = getattr(termios, "B%d" % self.baud, None)
        if speed is None:
            os.close(fd)
            raise ValueError("Speed %d needs the python3-serial package: sudo apt install python3-serial" % self.baud)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = speed
            attrs[6][termios.VMIN] = 0
            attrs[6][termios.VTIME] = 20
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except termios.error:
            pass                                  # a pseudo-terminal in tests
        buf = bytearray()

        def readline():
            while b"\n" not in buf:
                chunk = os.read(fd, 256)
                if not chunk:
                    break
                buf.extend(chunk)
            i = buf.find(b"\n")
            if i < 0:
                out = bytes(buf)
                buf.clear()
            else:
                out = bytes(buf[:i + 1])
                del buf[:i + 1]
            return out.decode("ascii", "replace")
        return (lambda b: os.write(fd, b)), readline, (lambda: os.close(fd))

    def _run(self):
        import time
        try:
            write, readline, close = self._open()
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            self.done = True
            return
        try:
            time.sleep(0.5)                       # many boards restart when the port opens
            write(b"M110 N0\n")
            self._wait_ok(readline, 15)
            for n, line in enumerate(self.lines, start=1):
                if self.stop:
                    write(b"M104 S0\nM140 S0\nM84\n")      # heaters off, motors off
                    self.error = "Stopped by you."
                    break
                body = "N%d %s" % (n, line)
                cs = 0
                for ch in body.encode("ascii", "replace"):
                    cs ^= ch
                write(("%s*%d\n" % (body, cs)).encode("ascii", "replace"))
                self._wait_ok(readline, 600)       # heating up can take minutes
                self.sent = n
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
        finally:
            close()
            self.done = True

    def _wait_ok(self, readline, timeout):
        import time
        end = time.time() + timeout
        while time.time() < end:
            ln = readline().strip().lower()
            if ln.startswith("ok"):
                return
            if ln.startswith(("error", "!!")):
                raise RuntimeError("The printer reported: %s" % ln)
            if ln.startswith("resend"):
                raise RuntimeError("The printer asked for a line again; the cable connection is unreliable.")
        raise TimeoutError("The printer stopped answering.")


# ------------------------------------------------------------------ plotters

def print_queues():
    """Printer queues set up on this computer (CUPS)."""
    try:
        out = subprocess.run(["lpstat", "-e"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def plotter_ports():
    import glob
    return sorted(glob.glob("/dev/usb/lp*"))


def _host_port(address, default=9100):
    a = (address or "").strip().replace("socket://", "").replace("http://", "").rstrip("/")
    if not a:
        raise ValueError("Type the plotter's address, for example 192.168.1.70")
    if a.count(":") == 1:
        h, p = a.split(":")
        return h, int(p)
    return a, default


class PlotJob:
    """Sends an HP-GL file through a cable a little at a time (the plotter draws while it
    receives). Same progress interface as SerialPrint."""

    def __init__(self, port, baud, path):
        self.port, self.baud, self.path = port, int(baud or 9600), path
        with open(path, "rb") as f:
            self.data = f.read()
        self.lines = self.data.split(b";")
        self.sent = 0
        self.error = ""
        self.done = False
        self.stop = False
        self.thread = None

    def start(self):
        import threading
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def progress(self):
        return self.sent / max(1, len(self.data))

    def _run(self):
        try:
            if self.port.startswith("/dev/usb/lp"):
                write, close = self._open_lp()
            else:
                write, close = self._open_tty()
            try:
                for i in range(0, len(self.data), 256):
                    if self.stop:
                        break
                    write(self.data[i:i + 256])
                    self.sent = min(len(self.data), i + 256)
            finally:
                close()
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
        self.done = True

    def _open_lp(self):
        fd = os.open(self.port, os.O_WRONLY)
        return (lambda b: os.write(fd, b)), (lambda: os.close(fd))

    def _open_tty(self):
        try:
            import serial
            s = serial.Serial(self.port, self.baud, xonxoff=True, timeout=5, write_timeout=60)
            return s.write, s.close
        except ImportError:
            pass
        import termios
        import tty
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            speed = getattr(termios, "B%d" % self.baud, termios.B9600)
            attrs[4] = attrs[5] = speed
            attrs[0] |= termios.IXON           # the plotter says "wait" (XOFF) when its memory is full
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except termios.error:
            pass

        def write(b):
            view = memoryview(b)
            while view:
                n = os.write(fd, view)
                view = view[n:]
        return write, lambda: os.close(fd)


def send_plot(m, path):
    """Send a pattern file (.plt HP-GL or .pdf) to a plotter. Plotting starts as it arrives."""
    name = os.path.basename(path)
    if m.method == "queue":
        if not path.lower().endswith(".pdf"):
            raise ValueError("Printer queues take the full-size PDF.")
        cmd = ["lp", "-o", "print-scaling=none", "-o", "fit-to-page=false", "-t", name]
        if m.address:
            cmd[1:1] = ["-d", m.address]
        r = subprocess.run(cmd + [path], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise RuntimeError(r.stderr.strip() or "The print queue refused the file.")
        return "Sent %s to %s at full size (100 %%)." % (name, m.address or "the default printer")
    if m.method == "network":
        import socket
        if not path.lower().endswith((".plt", ".hpgl")):
            raise ValueError("Network plotters take the HP-GL file (.plt).")
        host, port = _host_port(m.address)
        with open(path, "rb") as f, socket.create_connection((host, port), timeout=15) as sock:
            sock.sendall(f.read())
        return "Sent %s to the plotter at %s." % (name, host)
    if m.method == "cable":
        if not path.lower().endswith((".plt", ".hpgl")):
            raise ValueError("Plotters on a cable take the HP-GL file (.plt).")
        ports = serial_ports() + plotter_ports()
        port = m.port or (ports[0] if ports else "")
        if not port:
            raise FileNotFoundError("No plotter is plugged in.")
        job = PlotJob(port, m.baud or 9600, path).start()
        global LAST_JOB
        LAST_JOB = job
        return "Plotting %s through %s. Keep Hearthmark open until it finishes." % (name, port)
    if m.method == "usb":
        sticks = usb_targets()
        if not sticks:
            raise FileNotFoundError("Plug in the plotter's USB stick first.")
        _copy(path, sticks[0])
        return "Copied %s to %s. Eject it safely, then print it from the plotter's panel." % (name, sticks[0])
    if m.method == "folder":
        dest = _copy(path, m.address)
        return "Copied %s to %s." % (name, os.path.dirname(dest))
    raise ValueError("Unknown way to connect: %s" % m.method)


# ------------------------------------------------------------------ files

def usb_targets():
    from .export import usb_folders
    return usb_folders()


def _copy(src, folder):
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, os.path.basename(src))
    tmp = dest + ".part"
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)
    try:
        os.sync()
    except AttributeError:
        pass
    return dest


SLICERS = ["prusa-slicer", "PrusaSlicer", "superslicer", "orca-slicer", "OrcaSlicer", "cura", "UltiMaker-Cura",
           "bambu-studio", "flatpak"]


def find_slicer(preferred=""):
    if preferred and (os.path.isfile(preferred) or shutil.which(preferred)):
        return shutil.which(preferred) or preferred
    for s in SLICERS[:-1]:
        p = shutil.which(s)
        if p:
            return p
    return None


def slice_model(model_path, profile, out_dir=None):
    """Make G-code from an STL/3MF with PrusaSlicer's command line and the person's profile."""
    exe = None
    for s in ("prusa-slicer", "PrusaSlicer", "superslicer"):
        exe = shutil.which(s)
        if exe:
            break
    if not exe:
        raise FileNotFoundError("Slicing needs PrusaSlicer. Install it with: sudo apt install prusa-slicer\n"
                                "Or set this printer to \u201cOpen in my slicer\u201d.")
    if not profile or not os.path.isfile(profile):
        raise FileNotFoundError("Choose this printer's PrusaSlicer profile (.ini) in My machines first.")
    out = os.path.join(out_dir or os.path.dirname(model_path),
                       os.path.splitext(os.path.basename(model_path))[0] + ".gcode")
    r = subprocess.run([exe, "--export-gcode", "--load", profile, "--output", out, model_path],
                       capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError("PrusaSlicer could not slice the model:\n%s" % (r.stderr or r.stdout)[-800:])
    return out


def send(m, path, start=False, folder_on_stick=None):
    """Send a finished file to a machine. `path` is a stitch file for embroidery machines and an
    STL/3MF for printers. Returns a sentence for the person."""
    name = os.path.basename(path)
    if m.kind == "plotter":
        return send_plot(m, path)
    if m.kind == "embroidery":
        if m.method == "ftp":
            with _ftp(m) as f, open(path, "rb") as fh:
                f.storbinary("STOR " + name, fh)
            return "Uploaded %s to %s." % (name, m.address)
        if m.method == "usb":
            sticks = usb_targets()
            target = folder_on_stick or (sticks[0] if sticks else None)
            if not target:
                raise FileNotFoundError("Plug in the machine's USB stick first.")
            dest = _copy(path, target)
            return "Copied %s to %s. Eject the stick safely before unplugging it." % (name, target)
        if m.method == "folder":
            dest = _copy(path, m.address)
            return "Copied %s to %s." % (name, os.path.dirname(dest))
        raise ValueError("Unknown way to connect: %s" % m.method)
    # printers
    if m.method == "slicer":
        exe = find_slicer(m.slicer)
        if not exe:
            raise FileNotFoundError("No slicer found. Install one, for example: sudo apt install prusa-slicer")
        subprocess.Popen([exe, path], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Opened %s in %s. Slice and print from there." % (name, os.path.basename(exe))
    if m.method == "bambu":
        if not path.lower().endswith(".3mf") or "gcode" not in path.lower():
            raise ValueError("Bambu printers need a sliced file (.gcode.3mf) from Bambu Studio or OrcaSlicer. "
                             "Set this printer to \u201cOpen in my slicer\u201d to slice it there.")
        with _ftp(m) as f, open(path, "rb") as fh:
            f.storbinary("STOR " + name, fh)
        return "Uploaded %s to the printer's card. Start it from the printer's screen." % name
    gcode = path if path.lower().endswith((".gcode", ".gco", ".bgcode")) else slice_model(path, m.profile)
    gname = os.path.basename(gcode)
    with open(gcode, "rb") as f:
        data = f.read()
    if m.method == "card":
        sticks = usb_targets()
        target = folder_on_stick or (sticks[0] if sticks else None)
        if not target:
            raise FileNotFoundError("Put the printer's SD card or USB stick in this computer first.")
        _copy(gcode, target)
        return "Copied %s to %s. Eject it safely, then print it from the printer's screen." % (gname, target)
    if m.method == "octoprint":
        body, ct = _multipart({"select": "true" if start else "false", "print": "true" if start else "false"},
                              "file", gname, data)
        _request(m, "/api/files/local", body, ct, timeout=300)
        return "Sent %s to OctoPrint%s." % (gname, " and started printing" if start else "; start it there when ready")
    if m.method == "moonraker":
        body, ct = _multipart({"root": "gcodes", "print": "true" if start else "false"}, "file", gname, data)
        _request(m, "/server/files/upload", body, ct, timeout=300)
        return "Sent %s to the printer%s." % (gname, " and started printing" if start else "; start it there when ready")
    if m.method == "prusalink":
        import urllib.parse
        h = _headers(m)
        h.update({"Content-Type": "text/x.gcode", "Overwrite": "?1"})
        if start:
            h["Print-After-Upload"] = "?1"
        req = urllib.request.Request(_url(m, "/api/v1/files/usb/" + urllib.parse.quote(gname)), data=data,
                                     headers=h, method="PUT")
        with urllib.request.urlopen(req, timeout=300):
            pass
        return "Sent %s to the Prusa%s." % (gname, " and started printing" if start else "; start it there when ready")
    if m.method == "duet":
        import urllib.parse
        import zlib
        _duet_connect(m)
        q = urllib.parse.urlencode({"name": "0:/gcodes/" + gname, "crc32": "%08x" % (zlib.crc32(data) & 0xffffffff)})
        r = _request(m, "/rr_upload?" + q, data, "application/octet-stream", timeout=300)
        if r.get("err", 0) != 0:
            raise RuntimeError("The Duet board did not accept the file.")
        if start:
            _request(m, "/rr_gcode?" + urllib.parse.urlencode({"gcode": 'M32 "0:/gcodes/%s"' % gname}), timeout=20)
        return "Sent %s to the Duet%s." % (gname, " and started printing" if start else "; start it there when ready")
    if m.method == "serial":
        if not start:
            raise ValueError("A printer on a USB cable prints while it receives, so tick \u201cStart printing\u201d.")
        ports = serial_ports()
        port = m.port or (ports[0] if ports else "")
        if not port:
            raise FileNotFoundError("No printer is plugged in by USB.")
        job = SerialPrint(port, m.baud or 115200, gcode).start()
        global LAST_JOB
        LAST_JOB = job
        return "Printing %s over the USB cable (%d lines). Keep Hearthmark open until it finishes." % (
            gname, len(job.lines))
    raise ValueError("Unknown way to connect: %s" % m.method)


LAST_JOB = None
