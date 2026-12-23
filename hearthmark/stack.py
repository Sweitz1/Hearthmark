"""Fdesigner Studio's full stack: the program plus the free programs and local AI it works with, in a
Light and a Full edition, sized to share a Raspberry Pi 5 (8 GB) with Tax Suite.

Nothing here installs anything by itself: `fdesigner setup` shows the plan with sizes, asks, and
only then runs apt (which asks for your password) and Ollama. The AI model is shared with Tax Suite
when it already has the same one, so it is never downloaded twice.
"""
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass

from . import paths as _paths

CONFIG = os.path.join(_paths.config_dir(), "settings.json")
OLLAMA = "http://127.0.0.1:11434"


@dataclass
class Addon:
    key: str
    label: str
    packages: tuple           # apt packages
    command: str              # program to look for
    mb: int                   # space with its dependencies, about (measured on Debian/Ubuntu)
    why: str
    editions: tuple
    license: str = ""


ADDONS = [
    Addon("ffmpeg", "FFmpeg", ("ffmpeg",), "ffmpeg", 60, "saves See it move as an MP4 video", ("light", "full", "studio")),
    Addon("cups", "Printer queues (CUPS client)", ("cups-client",), "lpstat", 5,
          "sends full-size patterns to wide-format printers and plotters", ("light", "full", "studio")),
    Addon("serial", "Serial cable support", ("python3-serial",), "", 1,
          "USB-cable plotters and 3D printers at any speed", ("light", "full", "studio")),
    Addon("inkscape", "Inkscape", ("inkscape",), "inkscape", 121, "edit the SVG drawings and patterns Fdesigner Studio makes",
          ("full", "studio")),
    Addon("prusa-slicer", "PrusaSlicer", ("prusa-slicer",), "prusa-slicer", 461,
          "slices stamps, plates and tools for 3D printers", ("full", "studio")),
    Addon("blender", "Blender", ("blender",), "blender", 403, "opens the 3D moments from See it move and the stamps",
          ("full", "studio")),
    Addon("gimp", "GIMP", ("gimp",), "gimp", 200, "retouch pictures before tracing them", ("full", "studio")),
    # Studio only: companion programs for a power-user PC (sizes from Ubuntu package data, about)
    Addon("krita", "Krita", ("krita",), "krita", 450, "paint fabric prints, croquis and mood-board art", ("studio",),
          "GPL-3.0"),
    Addon("meshlab", "MeshLab", ("meshlab",), "meshlab", 80, "clean up and fill holes in 3D body scans",
          ("studio",), "GPL-3.0"),
    Addon("openscad", "OpenSCAD", ("openscad",), "openscad", 80, "parametric stamps, tools and fittings",
          ("studio",), "GPL-2.0"),
    Addon("venv", "Python engines folder", ("python3-venv", "python3-pip"), "", 15,
          "lets Fdesigner Studio add the engines below without touching the system Python", ("studio",), "PSF/MIT"),
]
for _a in ADDONS:
    if not _a.license:
        _a.license = {"ffmpeg": "LGPL/GPL", "cups": "Apache-2.0", "serial": "BSD-3", "inkscape": "GPL-2.0+",
                      "prusa-slicer": "AGPL-3.0", "blender": "GPL-3.0+", "gimp": "GPL-3.0+"}.get(_a.key, "")

# Engines from existing libraries, installed with pip into Fdesigner Studio's own folder (Studio).
# Each is GPL-3.0 compatible and used by a Fdesigner Studio feature today.
ENGINES_DIR = os.path.join(_paths.data_dir(), "engines")
ENGINES = [
    ("trimesh", "trimesh", "MIT", 10, "opens GLB, glTF, 3MF, OFF and DAE body scans from phone and booth scanners"),
    ("manifold3d", "manifold3d", "Apache-2.0", 5, "repairs scans into one closed body before measuring"),
    ("NVIDIA Warp", "warp", "Apache-2.0", 400, "runs See it move on the graphics card: faster, and 4 times the detail"),
]
PIP_NAMES = {"warp": "warp-lang"}

# Asset packs: CC0 materials from ambientCG, sizes measured from its catalog in December 2026.
# Every downloaded material keeps an info.json with its source, license and credit.
PACKS = [
    {"key": "starter", "label": "40 starter materials (1K)", "queries": ("fabric", "leather", "metal", "wood"),
     "size": "1K-JPG", "count": 40, "mb": 340, "editions": ("full",), "optional": False},
    {"key": "fabrics-4k", "label": "100 fabrics at 4K (velvet, silk, denim, knits, lace...)", "queries": ("fabric",),
     "size": "4K-JPG", "count": 100, "mb": 10750, "editions": ("studio",), "optional": False},
    {"key": "leather-4k", "label": "50 leathers at 4K", "queries": ("leather",), "size": "4K-JPG", "count": 50,
     "mb": 4840, "editions": ("studio",), "optional": False},
    {"key": "metal-wood-2k", "label": "100 metals and woods at 2K (hardware, buttons, stamps)",
     "queries": ("metal", "wood"), "size": "2K-JPG", "count": 100, "mb": 2900, "editions": ("studio",),
     "optional": False},
    {"key": "fabrics-8k", "label": "40 most-used fabrics at 8K, for close-up renders", "queries": ("fabric",),
     "size": "8K-JPG", "count": 40, "mb": 15800, "editions": ("studio",), "optional": True},
]
PACK_LICENSE = "CC0 (ambientCG.com): free for any use, no credit required"


def packs_for(ed, extras=()):
    return [p for p in PACKS if ed in p["editions"] and (not p["optional"] or p["key"] in extras)]


# Same model names as Tax Suite's editions, so one download serves both programs.
EDITIONS = {
    "light": {"label": "Light: for a 64 GB card", "model": "lfm3:1.7b", "model_gb": 1.7,
              "about": "Fdesigner Studio, video and printer-queue support, and the small assistant model."},
    "full": {"label": "Full: for a 128 GB card or bigger", "model": "qwen3.5:4b", "model_gb": 4.0,
             "about": "Adds Inkscape, PrusaSlicer, Blender, GIMP, 40 offline CC0 materials and the bigger, "
                      "smarter assistant model."},
    "studio": {"label": "Studio: for a PC with an NVIDIA graphics card (8 GB or more)", "model": "qwen3.5:9b",
               "model_gb": 6.6, "pc": True,
               "about": "The atelier for a power-user PC: everything in Full, the 9-billion-parameter assistant on "
                        "the graphics card, 250 materials at 4K and 2K, Krita, MeshLab and OpenSCAD, and engines "
                        "for more body-scan formats. The PC can also lend its AI to the Pi over your home network."},
}
CORE_MB = 250
MIN_VRAM_MB = 7500     # qwen3.5:9b at 4-bit needs about 7 GB with an 8K context          # Fdesigner Studio with Qt for Python, numpy, shapely, Pillow and ReportLab, about

# Tax Suite's own published sizes (its README, Light and Full editions)
TAXSUITE = {"light": {"with_ai_gb": 15.0, "models": ("llama3.2:1b", "lfm3:1.7b")},
            "full": {"with_ai_gb": 22.0, "models": ("llama3.2:3b", "qwen3.5:4b")}}


# ------------------------------------------------------------------ settings

def load_settings():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(s):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, CONFIG)


def edition():
    return load_settings().get("edition", "")


def card_gb(path="/"):
    return round(shutil.disk_usage(path).total / 1e9, 1)


def suggested_edition(size_gb=None, gpu=False):
    """Studio for a PC whose NVIDIA card can hold the big model; otherwise by disk size."""
    g = gpu_info() if gpu is False else gpu
    if g and g[1] >= MIN_VRAM_MB:
        return "studio"
    size_gb = card_gb() if size_gb is None else size_gb
    return "full" if size_gb >= 100 else "light"


def gpu_info(run=None):
    """(name, memory in MB) of the first NVIDIA card, or None (no card, or its driver is not installed)."""
    if run is None:
        if not shutil.which("nvidia-smi"):
            return None
        run = lambda c: subprocess.run(c, capture_output=True, text=True, timeout=10).stdout  # noqa: E731
    try:
        line = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]).strip()
        name, mb = line.splitlines()[0].rsplit(",", 1)
        return name.strip(), int(float(mb))
    except Exception:  # noqa: BLE001
        return None


def os_release(path="/etc/os-release"):
    """(id, version) such as ('ubuntu', '26.04')."""
    info = {}
    try:
        with open(path) as f:
            for line in f:
                if "=" in line:
                    k, v = line.rstrip("\n").split("=", 1)
                    info[k] = v.strip('"')
    except OSError:
        pass
    return info.get("ID", ""), info.get("VERSION_ID", "")


def os_ok(rel=None):
    """Fdesigner Studio needs Qt for Python from the system: Debian 13+ or Ubuntu 25.04+."""
    i, v = rel or os_release()
    try:
        n = float(v)
    except ValueError:
        return True, "%s %s" % (i, v)
    if i == "ubuntu":
        return n >= 25.04, "Ubuntu %s" % v
    if i in ("debian", "raspbian"):
        return n >= 13, "Debian %s" % v
    return True, "%s %s" % (i, v)


# ------------------------------------------------------------------ where the AI is

def ai_url():
    """The Ollama address: this computer, or the PC set with `fdesigner use-ai`."""
    return load_settings().get("ai_url") or OLLAMA


def check_ai(url, timeout=4):
    """Models at an Ollama address, or None if nothing answers there."""
    return ollama_models(url, timeout)


def normal_url(addr):
    addr = addr.strip()
    if addr in ("", "local", "this", "here"):
        return ""
    if "://" not in addr:
        addr = "http://" + addr
    host_port = addr.split("://", 1)[1].split("/", 1)[0]
    if ":" not in host_port.rsplit("]", 1)[-1]:
        addr = addr.split("://", 1)[0] + "://" + host_port + ":11434"
    else:
        addr = addr.split("://", 1)[0] + "://" + host_port
    return addr


def use_ai(addr, out=print, check=check_ai):
    """Point Fdesigner Studio's assistant at the AI on another computer ('local' = this one). Returns 0 if it answers."""
    url = normal_url(addr)
    s = load_settings()
    if not url:
        s.pop("ai_url", None)
        save_settings(s)
        out("The assistant now uses the AI on this computer.")
        return 0
    models = check(url)
    if models is None:
        out("Nothing answered at %s. On the PC, run: fdesigner share-ai  (and check both are on the same network)." % url)
        return 1
    s["ai_url"] = url
    save_settings(s)
    out("The assistant now uses the AI at %s (models: %s)." % (url, ", ".join(models) or "none yet"))
    return 0


SHARE_CONF = "/etc/systemd/system/ollama.service.d/hearthmark-share.conf"


def lan_addresses():
    import socket
    out = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.0.1", 9))          # picks the home-network interface; nothing is sent
        out.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return out


def share_ai(stop=False, yes=False, ask=input, run=subprocess.call, out=print):
    """On the PC: let other computers on the home network use its Ollama (or stop that)."""
    if stop:
        if run(["sudo", "rm", "-f", SHARE_CONF]) != 0:
            return 1
        run(["sudo", "systemctl", "daemon-reload"])
        run(["sudo", "systemctl", "restart", "ollama"])
        out("The AI on this PC is private again.")
        return 0
    if not shutil.which("ollama") and run is subprocess.call:
        out("Ollama is not installed here. Run fdesigner setup first.")
        return 1
    out("This lets any device on your home network use the AI on this PC (port 11434).")
    out("Ollama has no password, so only do this on your own home network, never on public Wi-Fi.")
    out("Undo any time with: fdesigner share-ai --stop")
    if not yes and ask("Go ahead? Type yes: ").strip().lower() not in ("y", "yes"):
        out("Nothing was changed.")
        return 1
    conf = "[Service]\nEnvironment=\"OLLAMA_HOST=0.0.0.0:11434\"\n"
    if run(["sudo", "mkdir", "-p", os.path.dirname(SHARE_CONF)]) != 0 or \
            run(["sudo", "sh", "-c", "printf '%%s' '%s' > %s" % (conf.replace("'", ""), SHARE_CONF)]) != 0:
        out("Could not write the setting. Nothing was changed.")
        return 1
    run(["sudo", "systemctl", "daemon-reload"])
    run(["sudo", "systemctl", "restart", "ollama"])
    if shutil.which("ufw") and run is subprocess.call:
        out("If the firewall (ufw) is on, also run: sudo ufw allow from 192.168.0.0/16 to any port 11434")
    ips = lan_addresses()
    out("Done. On the Pi, run: fdesigner use-ai %s" % (ips[0] if ips else "<this PC's address>"))
    return 0


# ------------------------------------------------------------------ what is here

def taxsuite_info():
    """Tax Suite on this computer: its edition and AI models, or None."""
    path = os.path.join(os.environ.get("TAXSUITE_CONFIG", os.path.join(os.path.expanduser("~"), ".config", "taxsuite")),
                        "settings.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    return {"edition": s.get("edition", "light"), "models": [m for m in (s.get("ollama_model"), s.get("assistant_model")) if m]}


def ollama_models(url=OLLAMA, timeout=2):
    import urllib.request
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=timeout) as r:
            return [m["name"] for m in json.loads(r.read().decode()).get("models", [])]
    except Exception:  # noqa: BLE001
        return None


def installed(addon):
    if addon.command:
        return shutil.which(addon.command) is not None
    if addon.key == "serial":
        try:
            import serial  # noqa: F401
            return True
        except ImportError:
            return False
    return False


def assistant_model():
    """The model Fdesigner Studio's assistant should use: the edition's model when it is there."""
    s = load_settings()
    return s.get("assistant_model") or EDITIONS.get(s.get("edition", ""), {}).get("model")


# ------------------------------------------------------------------ the plan

def plan(ed, models=None, tax=None, extras=()):
    """What setup would add for an edition: (missing add-ons, model to pull or None, MB to add, notes)."""
    if ed not in EDITIONS:
        raise ValueError("Use light, full or studio.")
    e = EDITIONS[ed]
    missing = [a for a in ADDONS if ed in a.editions and not installed(a)]
    mb = sum(a.mb for a in missing)
    notes = []
    model = e["model"]
    if models is None:
        models = ollama_models() or []
    if model in models:
        notes.append("The assistant model %s is already on this computer%s: nothing to download." % (
            model, " (Tax Suite uses it too)" if tax and model in tax.get("models", []) else ""))
        model = None
    else:
        mb += int(e["model_gb"] * 1024)
    mb += sum(p["mb"] for p in packs_for(ed, extras) if not pack_done(p))
    if ed == "studio":
        mb += sum(e_[3] for e_ in ENGINES if not engine_ok(e_[1]))
    return missing, model, mb, notes


def compare_rows(ed_tax=None, ed_hm=None):
    """Space used, for the size comparison: (row label, Tax Suite, Fdesigner Studio, both on one Pi)."""
    rows = []
    for ed in ("light", "full"):
        t = TAXSUITE[ed]
        e = EDITIONS[ed]
        apps = CORE_MB + sum(a.mb for a in ADDONS if ed in a.editions) + sum(p["mb"] for p in packs_for(ed))
        hm_alone = apps / 1024 + e["model_gb"]
        shared = e["model"] in t["models"]
        both = t["with_ai_gb"] + apps / 1024 + (0 if shared else e["model_gb"])
        rows.append((ed, t["with_ai_gb"], round(apps / 1024, 1), round(hm_alone, 1), round(both, 1), shared))
    return rows


def studio_parts(extras=()):
    """(part, MB) of the Studio edition on the PC, about."""
    rows = [("Fdesigner Studio", CORE_MB)]
    rows += [(a.label, a.mb) for a in ADDONS if "studio" in a.editions]
    rows += [("Engines: " + ", ".join(e[0] for e in ENGINES), sum(e[3] for e in ENGINES))]
    rows += [("Ollama (runs the AI)", OLLAMA_MB), ("AI model " + EDITIONS["studio"]["model"],
                                                   int(EDITIONS["studio"]["model_gb"] * 1024))]
    rows += [("Materials: " + p["label"], p["mb"]) for p in packs_for("studio", extras)]
    return rows


def studio_gb(extras=()):
    return round(sum(mb for _n, mb in studio_parts(extras)) / 1024, 1)


def compare_text():
    lines = ["Space used after setup, about (GB):", "",
             "%-8s %10s %16s %20s %16s" % ("Edition", "Tax Suite", "Fdesigner Studio apps", "Fdesigner Studio with AI",
                                           "Both on one Pi")]
    for ed, tax, apps, alone, both, shared in compare_rows():
        lines.append("%-8s %10.1f %16.1f %20.1f %16.1f%s" % (ed.capitalize(), tax, apps, alone, both,
                                                             "  (AI model shared)" if shared else ""))
    lines += ["", "Memory: Fdesigner Studio uses about 120 MB, a little more while a simulation runs. The AI model is",
              "loaded once by Ollama for both programs, inside Tax Suite's memory cap (4.5 GB Light, 6 GB Full).",
              "",
              "Studio, on a PC with an NVIDIA card (about, MB):"]
    lines += ["  %-70s %7d" % (n, mb) for n, mb in studio_parts()]
    lines += ["  %-70s %7.1f GB" % ("Studio in all", studio_gb()),
              "  %-70s %7.1f GB" % ("With the optional 8K fabrics (--with fabrics-8k)", studio_gb(("fabrics-8k",))),
              "The Pi then needs no AI space for Fdesigner Studio: fdesigner use-ai <PC address>."]
    return "\n".join(lines)


def doctor_lines():
    """(ok, label, detail) for the stack part of `fdesigner doctor`."""
    out = []
    ed = edition()
    out.append((True, "Edition", (EDITIONS[ed]["label"] if ed in EDITIONS else "not chosen yet: run fdesigner setup")))
    for a in ADDONS:
        if ed and ed not in a.editions:
            continue
        good = installed(a)
        out.append((good or not ed, a.label, ("found" if good else "missing: sudo apt install %s" % " ".join(a.packages))
                    + " - " + a.why))
    if ed == "studio":
        for name, mod, lic, mb, why in ENGINES:
            good = engine_ok(mod)
            out.append((good, "Engine " + name, ("found" if good else "missing: run fdesigner setup") + " - " + why))
    for p in packs_for(ed) if ed else []:
        good = pack_done(p)
        out.append((good, "Materials " + p["key"], p["label"] + ("" if good else " - not all downloaded yet: "
                                                                "run fdesigner setup (it picks up where it stopped)")))
    if ed == "studio" or gpu_info():
        g = gpu_info()
        out.append((bool(g) or ed != "studio", "Graphics card", ("%s, %.1f GB" % (g[0], g[1] / 1024)) if g else
                    "no NVIDIA card answered: sudo ubuntu-drivers install, then restart"))
    good, name = os_ok()
    out.append((good, "System", name + ("" if good else ": Fdesigner Studio needs Ubuntu 25.04+ or Debian 13")))
    tax = taxsuite_info()
    out.append((True, "Tax Suite", ("%s edition on this computer" % tax["edition"]) if tax else "not on this computer"))
    url = ai_url()
    models = ollama_models(url)
    if url != OLLAMA:
        out.append((models is not None, "AI on another computer", url + ("" if models is not None else
                                                                       " is not answering (is the PC on?)")))
    if models is None:
        out.append((not ed or url != OLLAMA, "Local AI (Ollama)", "not running; the assistant uses its built-in rules"
                    + (" - run: taxsuite assistant-setup" if tax else "")))
    else:
        want = assistant_model()
        have = want in models if want else bool(models)
        out.append((have, "Local AI (Ollama)", "models: %s%s" % (", ".join(models) or "none",
                                                               "" if have or not want else " - missing %s: ollama pull %s" % (want, want))))
    du = shutil.disk_usage(os.path.expanduser("~"))
    out.append((du.free > 3e9, "Free space", "%.1f GB free of %.0f GB" % (du.free / 1e9, du.total / 1e9)))
    try:
        with open("/proc/meminfo") as f:
            info = {l.split(":")[0]: int(l.split()[1]) for l in f if ":" in l}
        out.append((info.get("MemAvailable", 0) > 600_000, "Memory", "%.1f GB available of %.1f GB" % (
            info.get("MemAvailable", 0) / 1e6, info.get("MemTotal", 0) / 1e6)))
    except OSError:
        pass
    from . import aipparel
    out.append(aipparel.status_line())
    from . import backup
    bks = backup.list_backups()
    timer = os.path.exists(os.path.join(os.path.expanduser("~"), ".config", "systemd", "user", backup.UNIT + ".timer"))
    out.append((True, "Backups", ("nightly at 02:30" if timer else "not automatic: fdesigner backup --on") +
                ("; newest %s" % os.path.basename(bks[0]) if bks else "; none yet")))
    mdir = _paths.sub("Measurements")
    if os.path.isdir(mdir):
        private = (os.stat(mdir).st_mode & 0o077) == 0
        out.append((private, "Measurements folder", "only you can read it" if private else "others can read it: chmod 700 " + mdir))
    return out


# ------------------------------------------------------------------ setup (asks first)

def pack_done(pack):
    """True when a pack's materials are already downloaded at its size."""
    from . import materials
    have = 0
    root = os.path.join(materials.folder(), "ambientcg")
    if os.path.isdir(root):
        for d in os.listdir(root):
            try:
                with open(os.path.join(root, d, "info.json"), encoding="utf-8") as f:
                    info = json.load(f)
            except (OSError, ValueError):
                continue
            if info.get("size") == pack["size"] and info.get("pack") == pack["key"]:
                have += 1
    return have >= pack["count"] * 0.9


def download_pack(pack, progress=None, search=None, download=None):
    """Download one asset pack. Skips materials already there. Returns how many are ready."""
    from . import materials
    search = search or materials.search
    download = download or materials.download
    got = 0
    each = max(1, pack["count"] // len(pack["queries"]))
    for q in pack["queries"]:
        items, offset = [], 0
        while len(items) < each:
            try:
                page = search("ambientcg", q, offset=offset, limit=min(100, each))
            except Exception:  # noqa: BLE001
                break
            if not page:
                break
            items += [it for it in page if any(a == pack["size"] for a, _s, _l in it.get("sizes", [])) or
                      not it.get("sizes")]
            offset += len(page)
        for it in items[:each]:
            it = dict(it, pack=pack["key"], category=q)
            dest = os.path.join(materials.folder(), "ambientcg", re.sub(r"[^A-Za-z0-9_.-]", "_", it["id"]))
            try:
                with open(os.path.join(dest, "info.json"), encoding="utf-8") as f:
                    if json.load(f).get("size") == pack["size"]:
                        got += 1
                        continue
            except (OSError, ValueError):
                pass
            try:
                download(it, pack["size"])
                _mark_pack(dest, pack["key"])
                got += 1
                if progress:
                    progress(got, it.get("name", ""))
            except Exception:  # noqa: BLE001
                pass
    return got


def _mark_pack(dest, key):
    path = os.path.join(dest, "info.json")
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
        info["pack"] = key
        with open(path, "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1)
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ engines (Studio)

def engine_ok(module):
    enable_engines()
    import importlib.util
    return importlib.util.find_spec(module) is not None


def enable_engines():
    """Let Fdesigner Studio import the engines installed in its own folder."""
    import glob
    import sys
    for sp in glob.glob(os.path.join(ENGINES_DIR, "lib", "python3*", "site-packages")):
        if sp not in sys.path:
            sys.path.append(sp)


def install_engines(run=subprocess.call, out=print):
    py = os.path.join(ENGINES_DIR, "bin", "python3")
    if not os.path.exists(py):
        if run(["python3", "-m", "venv", "--system-site-packages", ENGINES_DIR]) != 0:
            out("Could not make the engines folder (is python3-venv installed?).")
            return 1
    return run([py, "-m", "pip", "install", "--upgrade"] + [PIP_NAMES.get(e[1], e[1]) for e in ENGINES])


OLLAMA_INSTALL = "curl -fsSL https://ollama.com/install.sh | sh"     # Ollama's own installer
OLLAMA_MB = 2000      # Ollama with its NVIDIA libraries, about


def setup(ed, yes=False, ask=input, run=subprocess.call, out=print, which=shutil.which, gpu=False, rel=None,
          extras=(), free=None, pack=None):
    """Show the plan, ask, then install. Returns 0 when done."""
    good, name = os_ok(rel)
    if not good:
        out("Fdesigner Studio needs Ubuntu 25.04 or newer, or Debian 13. This computer has %s." % name)
        return 1
    if EDITIONS[ed].get("pc"):
        g = gpu_info() if gpu is False else gpu
        if not g:
            out("No NVIDIA graphics card answered. If the PC has one, install its driver first:")
            out("  sudo ubuntu-drivers install    then restart the PC and run fdesigner setup again.")
            out("Without the card, use: fdesigner setup --edition full")
            return 1
        out("Graphics card: %s with %.1f GB of memory%s." % (g[0], g[1] / 1024, "" if g[1] >= MIN_VRAM_MB else
                                                               " (less than 8 GB: the big model will be slow)"))
    tax = taxsuite_info()
    models = ollama_models()
    missing, model, mb, notes = plan(ed, models or [], tax, extras)
    need_ollama = models is None and not which("ollama") and not tax
    if need_ollama:
        mb += OLLAMA_MB
    out("Fdesigner Studio %s on %s" % (EDITIONS[ed]["label"], name))
    out(EDITIONS[ed]["about"])
    if need_ollama:
        out("  add Ollama (runs the AI)        about %4d MB  (from ollama.com, its own installer)" % OLLAMA_MB)
    if tax:
        out("Tax Suite (%s edition) is on this computer; the AI model is shared, never downloaded twice." % tax["edition"])
    for a in missing:
        out("  add %-28s about %5d MB  (%s; %s)" % (a.label, a.mb, a.why, a.license))
    if model:
        out("  add AI model %-19s about %4d MB  (the assistant%s)" % (model, int(EDITIONS[ed]["model_gb"] * 1024),
                                                                     "" if models is not None or need_ollama else
                                                                     "; Ollama is not running, so this is skipped"))
    todo_packs = [p for p in packs_for(ed, extras) if not pack_done(p)]
    for p in todo_packs:
        out("  add %-50s about %5d MB  (%s)" % (p["label"], p["mb"], PACK_LICENSE.split(":")[0]))
    todo_engines = [e for e in ENGINES if not engine_ok(e[1])] if ed == "studio" else []
    for e in todo_engines:
        out("  add engine %-21s about %5d MB  (%s; %s)" % (e[0], e[3], e[4], e[2]))
    for n in notes:
        out("  " + n)
    free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9 if free is None else free
    out("About %.1f GB in all. Free now: %.1f GB." % (mb / 1024, free))
    if mb / 1024 + 2 > free:
        out("Not enough free space: this needs about %.1f GB plus 2 GB to spare. Nothing was changed." % (mb / 1024))
        return 1
    if not yes and ask("Go ahead? Type yes: ").strip().lower() not in ("y", "yes"):
        out("Nothing was changed.")
        return 1
    pkgs = [p for a in missing for p in a.packages]
    if pkgs:
        out("Installing with apt (it asks for your password):")
        if run(["sudo", "apt-get", "install", "-y"] + pkgs) != 0:
            out("apt did not finish. Nothing else was changed; run fdesigner setup again later.")
            return 1
    if need_ollama:
        out("Installing Ollama with its own installer (it asks for your password)...")
        if run(["sh", "-c", OLLAMA_INSTALL]) == 0:
            models = []
        else:
            out("Ollama did not install. The rest goes on; run fdesigner setup again later for the AI.")
    if model and models is not None:
        out("Downloading the AI model %s (this takes a while)..." % model)
        run(["ollama", "pull", model])
    elif model:
        out("Ollama is not running. %s" % ("Run: taxsuite assistant-setup, then fdesigner setup again." if tax else
                                          "Install it from ollama.com, then run fdesigner setup again."))
    if todo_engines:
        out("Adding the engines (pip, into %s)..." % ENGINES_DIR)
        if install_engines(run, out) != 0:
            out("The engines did not install. The rest goes on; run fdesigner setup again later.")
    for p in todo_packs:
        out("Downloading %s (about %.1f GB; this can take hours, and can be stopped and started again)..." % (
            p["label"], p["mb"] / 1024))
        n = (pack or download_pack)(p, lambda i, name: out("  %d %s" % (i, name)))
        out("%d materials ready in ~/Fdesigner/Materials." % n)
    s = load_settings()
    s.update(edition=ed, assistant_model=EDITIONS[ed]["model"])
    save_settings(s)
    out("Done. Check with: fdesigner doctor")
    return 0
