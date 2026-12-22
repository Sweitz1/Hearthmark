"""Materials: realistic surface textures (color + height), built in or from free online libraries.

Built-in materials are drawn on the computer, so they work offline: leather grain,
suede, velvet, linen, denim, felt, hammered brass, brushed pewter, oak, cork, 3D
print layers and casting sand. Each repeats without a seam and comes with a height
map, so a light can rake across it for a true-to-life preview.

Online, two free libraries of photographed and scanned materials are offered.
Their materials are CC0 (free for any use); Fdesigner Studio shows where each came from:
  ambientCG  https://ambientcg.com   (about 2,000 materials, 1K to 8K)
  Poly Haven https://polyhaven.com   (textures up to 8K)
Downloads are kept in ~/Fdesigner/Materials so they work offline afterwards.
"""
import io
import json
import os
import re
import urllib.parse
import urllib.request
import zipfile

import numpy as np

from . import __version__, colors
from .patterns import _cells, _fbm, _grid

USER_AGENT = "FdesignerStudio/%s (fashion design studio; https://github.com/Sweitz1/hearthmark)" % __version__
CATEGORIES = ["Leather", "Fabric", "Metal", "Wood", "Plastic", "Stone", "Paper", "Ground"]


# ------------------------------------------------------------------ lighting

def shade(rgb, height, light=(-0.6, -0.7, 0.9), strength=4.0, gloss=0.0):
    """Light a color picture with its height map, as if a lamp shone from the top left."""
    h = height.astype(np.float32)
    # wrap around the edges, so a repeating tile stays seamless after lighting
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    nx, ny, nz = -gx * strength * h.shape[1] / 256, -gy * strength * h.shape[0] / 256, np.ones_like(h)
    n = np.sqrt(nx * nx + ny * ny + nz * nz)
    L = np.array(light, np.float32)
    L /= np.linalg.norm(L)
    lam = np.clip((nx * L[0] + ny * L[1] + nz * L[2]) / n, 0, 1)
    out = rgb.astype(np.float32) * (0.35 + 0.75 * lam[..., None])
    if gloss:
        hv = L + np.array([0, 0, 1], np.float32)
        hv /= np.linalg.norm(hv)
        spec = np.clip((nx * hv[0] + ny * hv[1] + nz * hv[2]) / n, 0, 1) ** 40 * 255 * gloss
        out += spec[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def _tint(v, dark, light):
    a = np.array(colors.hex_to_rgb(dark), np.float32)
    b = np.array(colors.hex_to_rgb(light), np.float32)
    return (a + (b - a) * np.clip(v, 0, 1)[..., None]).astype(np.uint8)


# ------------------------------------------------------------------ built-in materials

def _leather(size, rng, dark, light):
    x, y = _grid(size)
    crease = np.clip(_cells(x, y, 18, rng, second=True) * 2.2, 0, 1)
    pores = _fbm(x, y, 64, 2, rng)
    tone = _fbm(x, y, 3, 4, rng)
    h = 0.75 * crease + 0.15 * pores + 0.1 * tone
    return _tint(0.25 + 0.55 * tone + 0.3 * crease, dark, light), h


def _suede(size, rng, dark, light):
    x, y = _grid(size)
    fine = _fbm(x, y, 96, 2, rng)
    tone = _fbm(x, y, 4, 4, rng)
    return _tint(0.3 + 0.4 * tone + 0.25 * fine, dark, light), 0.6 * fine + 0.4 * tone


def _velvet(size, rng, dark, light):
    x, y = _grid(size)
    pile = _fbm(x, y, 128, 1, rng)
    crush = _fbm(x, y, 3, 5, rng)
    sheen = 0.5 + 0.5 * np.sin(2 * np.pi * (crush * 2 + x))
    return _tint(0.15 + 0.6 * sheen * crush + 0.15 * pile, dark, light), 0.3 * pile + 0.7 * crush


def _weave(size, rng, dark, light, n=48, twill=False):
    x, y = _grid(size)
    jitter = _fbm(x, y, 8, 3, rng) * 0.35
    wx = 0.5 + 0.5 * np.cos(2 * np.pi * (x * n + jitter))
    wy = 0.5 + 0.5 * np.cos(2 * np.pi * (y * n + jitter))
    if twill:
        over = ((np.floor(x * n) + np.floor(y * n)) % 3) != 0
    else:
        over = ((np.floor(x * n) + np.floor(y * n)) % 2) == 0
    h = np.where(over, wy, wx)
    slub = _fbm(x, y, 24, 2, rng)
    if twill:   # indigo warp over white weft
        rgb = np.where(over[..., None], _tint(0.2 + 0.5 * slub, dark, light),
                       _tint(0.85 + 0.15 * slub, "#9aa3b5", "#f2f2ee"))
        return rgb, h
    return _tint(0.35 + 0.35 * h + 0.25 * slub, dark, light), h


def _felt(size, rng, dark, light):
    x, y = _grid(size)
    v = 0.6 * _fbm(x, y, 160, 2, rng) + 0.4 * _fbm(x, y, 8, 3, rng)
    return _tint(0.35 + 0.4 * v, dark, light), v


def _hammered(size, rng, dark, light):
    x, y = _grid(size)
    dimple = _cells(x, y, 10, rng)
    h = np.clip(dimple, 0, 1)
    tone = _fbm(x, y, 4, 3, rng)
    return _tint(0.45 + 0.35 * tone + 0.2 * h, dark, light), h


def _brushed(size, rng, dark, light):
    x, y = _grid(size)
    streak = _fbm(x * 0.02 + 0.5, y, 256, 2, rng)   # stretched along x: brush lines
    tone = _fbm(x, y, 2, 3, rng)
    return _tint(0.5 + 0.3 * streak + 0.2 * tone, dark, light), streak * 0.4


def _wood(size, rng, dark, light):
    x, y = _grid(size)
    warp = _fbm(x, y, 3, 4, rng)
    rings = 0.5 + 0.5 * np.sin(2 * np.pi * (y * 14 + warp * 3))
    grain = _fbm(x * 0.05 + 0.3, y, 128, 2, rng)
    v = 0.55 * rings + 0.45 * grain
    return _tint(0.25 + 0.6 * v, dark, light), 0.3 * grain + 0.2 * rings


def _cork(size, rng, dark, light):
    x, y = _grid(size)
    v = _fbm(x, y, 48, 3, rng)
    holes = (_fbm(x, y, 24, 2, rng) < 0.32).astype(np.float32)
    return _tint(0.3 + 0.6 * v - 0.3 * holes, dark, light), v - 0.5 * holes


def _layers(size, rng, dark, light):
    x, y = _grid(size)
    lines = 0.5 + 0.5 * np.cos(2 * np.pi * y * 64)
    wob = _fbm(x, y, 16, 2, rng) * 0.2
    return _tint(0.55 + 0.25 * lines + wob, dark, light), lines


def _sand(size, rng, dark, light):
    x, y = _grid(size)
    v = 0.7 * _fbm(x, y, 200, 1, rng) + 0.3 * _fbm(x, y, 6, 3, rng)
    return _tint(0.3 + 0.5 * v, dark, light), v


# key, name, category, generator, (dark, light), gloss, kwargs
BUILTIN = [
    ("leather-saddle", "Saddle leather", "Leather", _leather, ("#4a2c1a", "#a8742c"), 0.15, {}),
    ("leather-black", "Black leather", "Leather", _leather, ("#141210", "#4a4642"), 0.25, {}),
    ("leather-oxblood", "Oxblood leather", "Leather", _leather, ("#3a0d14", "#7b2038"), 0.2, {}),
    ("leather-natural", "Natural veg-tan leather", "Leather", _leather, ("#a8742c", "#e6c79a"), 0.1, {}),
    ("suede-tan", "Tan suede", "Leather", _suede, ("#7a5230", "#c19a6b"), 0.0, {}),
    ("velvet-burgundy", "Burgundy velvet", "Fabric", _velvet, ("#2a0710", "#9a2a40"), 0.0, {}),
    ("velvet-navy", "Navy velvet", "Fabric", _velvet, ("#070c1c", "#2a4fa8"), 0.0, {}),
    ("velvet-emerald", "Emerald velvet", "Fabric", _velvet, ("#061a0e", "#1d7a46"), 0.0, {}),
    ("velvet-gold", "Old gold velvet", "Fabric", _velvet, ("#3a2a08", "#c9a227"), 0.0, {}),
    ("linen-natural", "Natural linen", "Fabric", _weave, ("#8b7d6b", "#e8dcc4"), 0.0, {}),
    ("linen-white", "White linen", "Fabric", _weave, ("#bdb8ad", "#fbf9f4"), 0.0, {}),
    ("denim", "Indigo denim", "Fabric", _weave, ("#0f1a3a", "#3a5a9a"), 0.0, {"twill": True, "n": 64}),
    ("wool-felt-gray", "Gray wool felt", "Fabric", _felt, ("#4a4a4a", "#9a9a9a"), 0.0, {}),
    ("wool-felt-red", "Red wool felt", "Fabric", _felt, ("#6d1018", "#c03040"), 0.0, {}),
    ("brass-hammered", "Hammered brass", "Metal", _hammered, ("#6b4e14", "#e6c35a"), 0.8, {}),
    ("copper-hammered", "Hammered copper", "Metal", _hammered, ("#5a2a10", "#d9844a"), 0.8, {}),
    ("pewter-brushed", "Brushed pewter", "Metal", _brushed, ("#5a5e62", "#c4c8cc"), 0.5, {}),
    ("bronze-cast", "Cast bronze", "Metal", _hammered, ("#3a2a14", "#9a7a3a"), 0.5, {}),
    ("oak", "Oak", "Wood", _wood, ("#6b4a28", "#c8a070"), 0.05, {}),
    ("walnut", "Walnut", "Wood", _wood, ("#2e1c10", "#7a5232"), 0.1, {}),
    ("cork", "Cork", "Wood", _cork, ("#7a5230", "#d0a070"), 0.0, {}),
    ("pla-white", "White PLA print layers", "Plastic", _layers, ("#c8c8c8", "#ffffff"), 0.3, {}),
    ("pla-black", "Black PLA print layers", "Plastic", _layers, ("#101010", "#3a3a3a"), 0.4, {}),
    ("casting-sand", "Green casting sand", "Ground", _sand, ("#4a4630", "#9a9470"), 0.0, {}),
]


def builtin_list():
    return [{"source": "builtin", "id": k, "name": n, "category": c, "license": "Made by Fdesigner Studio (GPL-3.0)"}
            for k, n, c, *_ in BUILTIN]


def builtin_maps(key, size=512, seed=1):
    """(color uint8 HxWx3, height float 0..1) for a built-in material, repeating seamlessly."""
    for k, n, c, fn, (dark, light), gloss, kw in BUILTIN:
        if k == key:
            rng = np.random.default_rng(seed + sum(map(ord, k)))
            rgb, h = fn(size, rng, dark, light, **kw)
            h = h.astype(np.float32)
            lo, hi = float(h.min()), float(h.max())
            h = (h - lo) / (hi - lo) if hi > lo else np.zeros_like(h)
            return rgb, h, gloss
    raise KeyError(key)


def builtin_preview(key, size=256, lit=True):
    from PIL import Image
    rgb, h, gloss = builtin_maps(key, size)
    return Image.fromarray(shade(rgb, h, gloss=gloss) if lit else rgb, "RGB")


# ------------------------------------------------------------------ local library

def folder():
    p = __import__("hearthmark.paths", fromlist=["x"]).sub("Materials")
    os.makedirs(p, exist_ok=True)
    return p


def local_list():
    out = []
    base = folder()
    for src in sorted(os.listdir(base)):
        sp = os.path.join(base, src)
        if not os.path.isdir(sp):
            continue
        for mid in sorted(os.listdir(sp)):
            info = os.path.join(sp, mid, "info.json")
            if os.path.exists(info):
                try:
                    with open(info, encoding="utf-8") as f:
                        d = json.load(f)
                    d["local"] = os.path.join(sp, mid)
                    out.append(d)
                except Exception:  # noqa: BLE001
                    pass
    return out


def local_maps(path, max_px=None):
    """(color PIL, height PIL or None) from a downloaded material folder."""
    from .importers import open_picture
    from PIL import Image
    files = os.listdir(path)

    def find(*words):
        for f in sorted(files):
            low = f.lower()
            if any(w in low for w in words) and low.endswith((".jpg", ".jpeg", ".png")):
                return os.path.join(path, f)
        return None
    c = find("color", "diff", "albedo", "basecolor")
    h = find("displacement", "height", "disp")
    if not c:
        raise FileNotFoundError("No color picture in %s" % path)
    color = open_picture(c, max_px=max_px)
    height = None
    if h:
        height = Image.open(h).convert("L")
        if max_px and max(height.size) > max_px:
            height = height.resize(color.size)
    return color, height


# ------------------------------------------------------------------ online libraries

def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url):
    return json.loads(_get(url).decode("utf-8"))


SOURCES = {
    "ambientcg": {"name": "ambientCG", "site": "https://ambientcg.com", "license": "CC0 (free for any use)"},
    "polyhaven": {"name": "Poly Haven", "site": "https://polyhaven.com", "license": "CC0 (free for any use)"},
}


def search(source, text="", category="", offset=0, limit=60):
    """Search an online library. Returns a list of dicts with id, name, thumb (URL), source."""
    q = " ".join(t for t in (category, text) if t).strip()
    if source == "ambientcg":
        url = ("https://ambientcg.com/api/v2/full_json?type=Material&include=previewData,downloadData"
               "&sort=Popular&limit=%d&offset=%d" % (limit, offset))
        if q:
            url += "&q=" + urllib.parse.quote(q)
        data = _get_json(url)
        out = []
        for a in data.get("foundAssets", []):
            sizes = []
            try:
                dl = a["downloadFolders"]["default"]["downloadFiletypeCategories"]["zip"]["downloads"]
                sizes = [(d["attribute"], d["size"], d["downloadLink"]) for d in dl if d["attribute"].endswith("JPG")]
            except (KeyError, TypeError):
                pass
            out.append({"source": source, "id": a["assetId"], "name": a.get("displayName") or a["assetId"],
                        "thumb": (a.get("previewImage") or {}).get("256-PNG", ""), "sizes": sizes,
                        "license": SOURCES[source]["license"], "credit": "ambientCG.com"})
        return out
    if source == "polyhaven":
        data = _get_json("https://api.polyhaven.com/assets?t=textures")
        words = [w.lower() for w in q.split()]
        out = []
        for aid, a in sorted(data.items(), key=lambda kv: -kv[1].get("download_count", 0)):
            hay = " ".join([aid, a.get("name", "")] + a.get("tags", []) + a.get("categories", [])).lower()
            if all(w in hay or w.rstrip("s") in hay for w in words):
                out.append({"source": source, "id": aid, "name": a.get("name", aid),
                            "thumb": "https://cdn.polyhaven.com/asset_img/thumbs/%s.png?width=256&height=256" % aid,
                            "sizes": [("%dK-JPG" % k, None, None) for k in (1, 2, 4, 8)],
                            "license": SOURCES[source]["license"], "credit": "Poly Haven (polyhaven.com)"})
        return out[offset:offset + limit]
    raise ValueError("Unknown library: %s" % source)


def thumbnail(url):
    from PIL import Image
    return Image.open(io.BytesIO(_get(url, timeout=20))).convert("RGB")


def download(item, size="2K-JPG", progress=None):
    """Download a material's color and height maps into ~/Fdesigner/Materials. Returns its folder."""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", item["id"])
    dest = os.path.join(folder(), item["source"], safe)
    os.makedirs(dest, exist_ok=True)
    if item["source"] == "ambientcg":
        link = next((l for a, s, l in item.get("sizes", []) if a == size), None)
        if not link:
            link = "https://ambientcg.com/get?file=%s_%s.zip" % (item["id"], size)
        data = _download(link, progress)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                low = n.lower()
                if low.endswith((".jpg", ".png")) and any(w in low for w in ("color", "displacement", "normalgl", "roughness")):
                    with open(os.path.join(dest, os.path.basename(n)), "wb") as f:
                        f.write(z.read(n))
    elif item["source"] == "polyhaven":
        files = _get_json("https://api.polyhaven.com/files/%s" % urllib.parse.quote(item["id"]))
        res = size.split("-")[0].lower()

        def pick_key(*cands):
            for c in cands:
                for k in sorted(files):
                    if k.lower() == c.lower() or (c.endswith("*") and k.lower().startswith(c[:-1].lower())):
                        return k
            return None
        for key, name in ((pick_key("Diffuse", "col_1", "col_01", "col*"), "color"),
                          (pick_key("Displacement", "disp*", "height"), "displacement"),
                          (pick_key("nor_gl"), "normalgl"), (pick_key("Rough"), "roughness")):
            m = files.get(key, {}) if key else {}
            pick = m.get(res) or (m.get(sorted(m)[0]) if m else None)
            if not pick:
                continue
            f = pick.get("jpg") or pick.get("png")
            if not f:
                continue
            ext = ".jpg" if "jpg" in pick else ".png"
            with open(os.path.join(dest, "%s_%s%s" % (safe, name, ext)), "wb") as out:
                out.write(_download(f["url"], progress))
    else:
        raise ValueError("Unknown library")
    info = {k: item.get(k) for k in ("source", "id", "name", "license", "credit")}
    info["size"] = size
    info["category"] = item.get("category", "")
    with open(os.path.join(dest, "info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    return dest


def _download(url, progress=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            buf.write(chunk)
            got += len(chunk)
            if progress:
                progress(got, total)
    return buf.getvalue()


def open_item(item, max_px=1024):
    """(color PIL, height PIL or None, gloss) for a built-in or downloaded material."""
    from PIL import Image
    if item.get("source") == "builtin":
        rgb, h, gloss = builtin_maps(item["id"], max_px)
        return Image.fromarray(rgb, "RGB"), Image.fromarray((h * 255).astype(np.uint8), "L"), gloss
    if item.get("local"):
        c, h = local_maps(item["local"], max_px=max_px)
        if max(c.size) > max_px:
            k = max_px / max(c.size)
            c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS)
        if h is not None and h.size != c.size:
            h = h.resize(c.size, Image.LANCZOS)
        return c, h, 0.0
    raise ValueError("Download this material first.")


def lit_image(color, height, gloss=0.0):
    """The color picture lit by its height map (PIL in, PIL out)."""
    from PIL import Image
    if height is None:
        return color
    h = np.asarray(height.convert("L").resize(color.size), np.float32) / 255.0
    return Image.fromarray(shade(np.asarray(color.convert("RGB")), h, gloss=gloss), "RGB")


def height_16bit(item, px):
    """The height map as a 16-bit PIL picture, px across (built-ins are drawn at that size)."""
    from PIL import Image
    if item.get("source") == "builtin":
        _, h, _ = builtin_maps(item["id"], px)
        return Image.fromarray((h * 65535).astype(np.uint16))
    c, h, _ = open_item(item, px)
    if h is None:
        raise ValueError("This material has no height map.")
    return h


def tile_bytes(color_img, height_img=None, max_px=2048, lit=False, gloss=0.0):
    """Encode a material tile for storing inside a design (JPEG, at most max_px across)."""
    from PIL import Image
    img = color_img
    if max(img.size) > max_px:
        k = max_px / max(img.size)
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
    if lit and height_img is not None:
        h = np.asarray(height_img.resize(img.size).convert("L"), np.float32) / 255.0
        img = Image.fromarray(shade(np.asarray(img), h, gloss=gloss), "RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()
