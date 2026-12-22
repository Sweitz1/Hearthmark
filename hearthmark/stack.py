"""Hearthmark's full stack: the program plus the free programs and local AI it works with, in a
Light and a Full edition, sized to share a Raspberry Pi 5 (8 GB) with Tax Suite.

Nothing here installs anything by itself: `hearthmark setup` shows the plan with sizes, asks, and
only then runs apt (which asks for your password) and Ollama. The AI model is shared with Tax Suite
when it already has the same one, so it is never downloaded twice.
"""
import json
import os
import shutil
import subprocess
from dataclasses import dataclass

CONFIG = os.path.join(os.path.expanduser("~"), ".config", "hearthmark", "settings.json")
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


ADDONS = [
    Addon("ffmpeg", "FFmpeg", ("ffmpeg",), "ffmpeg", 60, "saves See it move as an MP4 video", ("light", "full")),
    Addon("cups", "Printer queues (CUPS client)", ("cups-client",), "lpstat", 5,
          "sends full-size patterns to wide-format printers and plotters", ("light", "full")),
    Addon("serial", "Serial cable support", ("python3-serial",), "", 1,
          "USB-cable plotters and 3D printers at any speed", ("light", "full")),
    Addon("inkscape", "Inkscape", ("inkscape",), "inkscape", 121, "edit the SVG drawings and patterns Hearthmark makes",
          ("full",)),
    Addon("prusa-slicer", "PrusaSlicer", ("prusa-slicer",), "prusa-slicer", 461,
          "slices stamps, plates and tools for 3D printers", ("full",)),
    Addon("blender", "Blender", ("blender",), "blender", 403, "opens the 3D moments from See it move and the stamps",
          ("full",)),
    Addon("gimp", "GIMP", ("gimp",), "gimp", 200, "retouch pictures before tracing them", ("full",)),
]

MATERIALS_PACK = {"count": 40, "size": "1K-JPG", "mb": 160}

# Same model names as Tax Suite's editions, so one download serves both programs.
EDITIONS = {
    "light": {"label": "Light: for a 64 GB card", "model": "lfm3:1.7b", "model_gb": 1.7, "materials": False,
              "about": "Hearthmark, video and printer-queue support, and the small assistant model."},
    "full": {"label": "Full: for a 128 GB card or bigger", "model": "qwen3.5:4b", "model_gb": 4.0, "materials": True,
             "about": "Adds Inkscape, PrusaSlicer, Blender, GIMP, 40 offline CC0 materials and the bigger, "
                      "smarter assistant model."},
}
CORE_MB = 250          # Hearthmark with Qt for Python, numpy, shapely, Pillow and ReportLab, about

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


def suggested_edition(size_gb=None):
    size_gb = card_gb() if size_gb is None else size_gb
    return "full" if size_gb >= 100 else "light"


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
    """The model Hearthmark's assistant should use: the edition's model when it is there."""
    s = load_settings()
    return s.get("assistant_model") or EDITIONS.get(s.get("edition", ""), {}).get("model")


# ------------------------------------------------------------------ the plan

def plan(ed, models=None, tax=None):
    """What setup would add for an edition: (missing add-ons, model to pull or None, MB to add, notes)."""
    if ed not in EDITIONS:
        raise ValueError("Use light or full.")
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
    if e["materials"]:
        mb += MATERIALS_PACK["mb"]
    return missing, model, mb, notes


def compare_rows(ed_tax=None, ed_hm=None):
    """Space used, for the size comparison: (row label, Tax Suite, Hearthmark, both on one Pi)."""
    rows = []
    for ed in ("light", "full"):
        t = TAXSUITE[ed]
        e = EDITIONS[ed]
        apps = CORE_MB + sum(a.mb for a in ADDONS if ed in a.editions) + (MATERIALS_PACK["mb"] if e["materials"] else 0)
        hm_alone = apps / 1024 + e["model_gb"]
        shared = e["model"] in t["models"]
        both = t["with_ai_gb"] + apps / 1024 + (0 if shared else e["model_gb"])
        rows.append((ed, t["with_ai_gb"], round(apps / 1024, 1), round(hm_alone, 1), round(both, 1), shared))
    return rows


def compare_text():
    lines = ["Space used after setup, about (GB):", "",
             "%-8s %10s %16s %20s %16s" % ("Edition", "Tax Suite", "Hearthmark apps", "Hearthmark with AI",
                                           "Both on one Pi")]
    for ed, tax, apps, alone, both, shared in compare_rows():
        lines.append("%-8s %10.1f %16.1f %20.1f %16.1f%s" % (ed.capitalize(), tax, apps, alone, both,
                                                             "  (AI model shared)" if shared else ""))
    lines += ["", "Memory: Hearthmark uses about 120 MB, a little more while a simulation runs. The AI model is",
              "loaded once by Ollama for both programs, inside Tax Suite's memory cap (4.5 GB Light, 6 GB Full)."]
    return "\n".join(lines)


def doctor_lines():
    """(ok, label, detail) for the stack part of `hearthmark doctor`."""
    out = []
    ed = edition()
    out.append((True, "Edition", (EDITIONS[ed]["label"] if ed in EDITIONS else "not chosen yet: run hearthmark setup")))
    for a in ADDONS:
        if ed and ed not in a.editions:
            continue
        good = installed(a)
        out.append((good or not ed, a.label, ("found" if good else "missing: sudo apt install %s" % " ".join(a.packages))
                    + " - " + a.why))
    tax = taxsuite_info()
    out.append((True, "Tax Suite", ("%s edition on this computer" % tax["edition"]) if tax else "not on this computer"))
    models = ollama_models()
    if models is None:
        out.append((not ed, "Local AI (Ollama)", "not running; the assistant uses its built-in rules"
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
    mdir = os.path.join(os.path.expanduser("~"), "Hearthmark", "Measurements")
    if os.path.isdir(mdir):
        private = (os.stat(mdir).st_mode & 0o077) == 0
        out.append((private, "Measurements folder", "only you can read it" if private else "others can read it: chmod 700 " + mdir))
    return out


# ------------------------------------------------------------------ setup (asks first)

def materials_pack(progress=None, count=None):
    """Download popular CC0 fabric, leather and metal materials at 1K for offline use."""
    from . import materials
    got = 0
    count = count or MATERIALS_PACK["count"]
    for q in ("fabric", "leather", "metal", "wood"):
        try:
            items = materials.search("ambientcg", q, limit=count // 4)
        except Exception:  # noqa: BLE001
            continue
        for it in items:
            try:
                materials.download(it, MATERIALS_PACK["size"])
                got += 1
                if progress:
                    progress(got, it.get("name", ""))
            except Exception:  # noqa: BLE001
                pass
    return got


def setup(ed, yes=False, ask=input, run=subprocess.call, out=print):
    """Show the plan, ask, then install. Returns 0 when done."""
    tax = taxsuite_info()
    models = ollama_models()
    missing, model, mb, notes = plan(ed, models or [], tax)
    out("Hearthmark %s" % EDITIONS[ed]["label"])
    out(EDITIONS[ed]["about"])
    if tax:
        out("Tax Suite (%s edition) is on this computer; the AI model is shared, never downloaded twice." % tax["edition"])
    for a in missing:
        out("  add %-28s about %4d MB  (%s)" % (a.label, a.mb, a.why))
    if model:
        out("  add AI model %-19s about %4d MB  (the assistant%s)" % (model, int(EDITIONS[ed]["model_gb"] * 1024),
                                                                     "" if models is not None else
                                                                     "; Ollama is not running, so this is skipped"))
    if EDITIONS[ed]["materials"]:
        out("  add %d offline materials     about %4d MB  (CC0, from ambientCG)" % (MATERIALS_PACK["count"],
                                                                                   MATERIALS_PACK["mb"]))
    for n in notes:
        out("  " + n)
    out("About %.1f GB in all. Free now: %.1f GB." % (mb / 1024, shutil.disk_usage(os.path.expanduser("~")).free / 1e9))
    if not yes and ask("Go ahead? Type yes: ").strip().lower() not in ("y", "yes"):
        out("Nothing was changed.")
        return 1
    pkgs = [p for a in missing for p in a.packages]
    if pkgs:
        out("Installing with apt (it asks for your password):")
        if run(["sudo", "apt-get", "install", "-y"] + pkgs) != 0:
            out("apt did not finish. Nothing else was changed; run hearthmark setup again later.")
            return 1
    if model and models is not None:
        out("Downloading the AI model %s (this takes a while)..." % model)
        run(["ollama", "pull", model])
    elif model:
        out("Ollama is not running. %s" % ("Run: taxsuite assistant-setup, then hearthmark setup again." if tax else
                                          "Install it from ollama.com, then run hearthmark setup again."))
    if EDITIONS[ed]["materials"]:
        out("Downloading offline materials...")
        n = materials_pack(lambda i, name: out("  %d %s" % (i, name)))
        out("%d materials ready in ~/Hearthmark/Materials." % n)
    s = load_settings()
    s.update(edition=ed, assistant_model=EDITIONS[ed]["model"])
    save_settings(s)
    out("Done. Check with: hearthmark doctor")
    return 0
