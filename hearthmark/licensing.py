"""Can I sell this? A plain check of what a design is made from.

It looks at the fonts of typed text, the material pictures, pictures, drawings and stitch files
brought in, plugins, and words that look like brand names. It is a reminder, not legal advice: when
something says "check", find out before you sell.
"""
import os
import re
import shutil
import struct
import subprocess

OK, CHECK, STOP = "ok", "check", "stop"

FREE_FONT = re.compile(r"SIL Open Font|OFL|Apache License|GNU General Public|GPL|Ubuntu Font Licen|"
                       r"Bitstream Vera|DejaVu|public domain|MIT License|Creative Commons Zero|CC0|"
                       r"LaTeX Project Public|GUST Font|IPA Font", re.I)
GPL_OK = {"gpl-3.0", "gpl-3.0-or-later", "gpl-2.0-or-later", "lgpl-3.0", "lgpl-2.1-or-later", "agpl-3.0",
          "mit", "bsd-2-clause", "bsd-3-clause", "apache-2.0", "mpl-2.0", "isc", "cc0-1.0", "unlicense", "zlib"}
BRANDS = ["nike", "adidas", "gucci", "chanel", "louis vuitton", "lv", "prada", "dior", "hermes", "herm\u00e8s",
          "versace", "burberry", "fendi", "balenciaga", "supreme", "disney", "marvel", "pixar", "star wars",
          "hello kitty", "pokemon", "pok\u00e9mon", "nfl", "nba", "mlb", "nhl", "fifa", "olympic", "coca-cola",
          "harley-davidson", "john deere", "ford", "chevrolet", "jeep", "ferrari", "rolex", "apple", "barbie",
          "lego", "nintendo", "mickey", "minnie", "yeti", "carhartt", "levi's", "levis", "ralph lauren", "polo"]


def font_file(family):
    if not shutil.which("fc-match"):
        return None
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", family], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return out.strip() or None


def font_license(path):
    """(licence text or "", embedding-restricted?) from a TTF/OTF name and OS/2 tables."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return "", False
    if data[:4] == b"ttcf":
        data_off = struct.unpack(">I", data[12:16])[0]
    else:
        data_off = 0
    try:
        n = struct.unpack(">H", data[data_off + 4:data_off + 6])[0]
        tables = {}
        for i in range(n):
            rec = data[data_off + 12 + 16 * i:data_off + 28 + 16 * i]
            tables[rec[:4]] = struct.unpack(">II", rec[8:16])
        texts = []
        if b"name" in tables:
            off, _ln = tables[b"name"]
            _fmt, count, soff = struct.unpack(">HHH", data[off:off + 6])
            for i in range(count):
                pid, eid, lid, nid, ln, so = struct.unpack(">HHHHHH", data[off + 6 + 12 * i:off + 18 + 12 * i])
                if nid in (0, 13, 14):
                    raw = data[off + soff + so:off + soff + so + ln]
                    texts.append(raw.decode("utf-16-be", "ignore") if pid in (0, 3) else raw.decode("latin-1"))
        restricted = False
        if b"OS/2" in tables:
            off, _ln = tables[b"OS/2"]
            fs = struct.unpack(">H", data[off + 8:off + 10])[0]
            restricted = bool(fs & 0x0002)
        return " ".join(texts), restricted
    except (struct.error, IndexError):
        return "", False


def check_font(family):
    path = font_file(family)
    if not path:
        return CHECK, "Font %s: could not find its file. Check its licence before selling." % family
    text, restricted = font_license(path)
    name = os.path.basename(path)
    if FREE_FONT.search(text) or "/usr/share/fonts" in path and not restricted and text and "Microsoft" not in text:
        m = FREE_FONT.search(text)
        return OK, "Font %s (%s): free licence%s; fine for things you sell." % (
            family, name, " (%s)" % m.group(0) if m else "")
    if restricted:
        return STOP, "Font %s (%s) is marked restricted by its maker: use another font for things you sell." % (family, name)
    return CHECK, "Font %s (%s): licence not found in the font. Check its licence before selling." % (family, name)


def check(design, fonts=True):
    """[(level, line)] for one design."""
    out = []
    seen_fonts = set()
    texts = []
    for sh in design.shapes:
        if sh.material:
            lic = sh.material.get("license") or ""
            src = sh.material.get("credit") or sh.material.get("source") or ""
            if "CC0" in lic or "GPL" in lic or "Made by" in lic:
                out.append((OK, "Material %s (%s, %s): free to use and sell." % (sh.material.get("name", ""), src or "built in", lic)))
            else:
                out.append((CHECK, "Material %s: your own picture? Make sure you may use it." % sh.material.get("name", "")))
        if sh.font and fonts and sh.font not in seen_fonts:
            seen_fonts.add(sh.font)
            out.append(check_font(sh.font))
        if sh.name.startswith("Text: "):
            texts.append(sh.name[6:])
    for s in design.sources:
        kind, name = s.get("kind", "file"), s.get("name", "")
        if kind == "stitch file":
            out.append((CHECK, "Stitch file %s: bought or downloaded designs often allow selling only the stitched "
                               "item, not the file. Read its terms." % name))
        else:
            out.append((CHECK, "%s %s: if you did not make it, you need the owner's permission to sell things made "
                               "from it." % (kind.capitalize(), name)))
    words = " ".join(texts + [design.name] + [sh.name for sh in design.shapes]).lower()
    for b in BRANDS:
        if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(b), words):
            out.append((STOP, "\u201c%s\u201d looks like a brand or character name. Using it on things you sell "
                              "needs the owner's licence." % b.title()))
    if not out:
        out.append((OK, "Made from your own shapes and built-in patterns: nothing to check."))
    return out


def check_plugin(meta):
    lic = (meta.get("license") or "").strip()
    if lic.lower() in GPL_OK:
        return OK, "Plugin %s: %s, works with Fdesigner Studio's GPL-3.0." % (meta.get("name"), lic)
    return CHECK, "Plugin %s: licence %s is not one known to work with GPL-3.0. Ask its author." % (
        meta.get("name"), lic or "missing")


def check_project(project_path, fonts=True):
    from . import project
    from .model import Design
    out = []
    for f in project.designs(project_path):
        try:
            d = Design.load(f)
        except Exception:  # noqa: BLE001
            continue
        for lvl, line in check(d, fonts):
            out.append((lvl, "%s: %s" % (d.name, line)))
    return out


def worst(rows):
    return STOP if any(l == STOP for l, _ in rows) else CHECK if any(l == CHECK for l, _ in rows) else OK
