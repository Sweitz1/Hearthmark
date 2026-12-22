"""Seed patterns: procedural colors and textures that you grow and breed.

A pattern is a small recipe (a family, a seed number and a few settings). The
same recipe always draws the same pattern, at any size, and it always tiles
without a seam. "More like this" makes children with small random changes, so
you can keep picking the one you like best. Favorites are kept in pattern books
(plain JSON files in ~/Fdesigner/Pattern books).

Every pattern gives two pictures: color, and height (light = raised), so the
same pattern can fill a shape, become embroidery areas, or later emboss leather.
"""
import base64
import json
import math
import os
import random

import numpy as np

from . import colors

FAMILIES = ["waves", "rings", "cells", "weave", "scales", "marble", "plaid", "blots", "kaleido", "spirals",
            "stripes", "crackle"]

FAMILY_NAMES = {
    "waves": "Waves", "rings": "Rings", "cells": "Cells", "weave": "Basket weave", "scales": "Scales",
    "marble": "Marble", "plaid": "Plaid", "blots": "Blots", "kaleido": "Kaleidoscope", "spirals": "Spirals",
    "stripes": "Stripes", "crackle": "Crackle",
}

# Color sets in keeping with the studio's crafts: heritage textiles, leather, metal, garden.
PALETTES = [
    ["#6d1a2a", "#c9a227", "#f2ead8"], ["#1b2a4a", "#f2ead8", "#a8842c"], ["#24472c", "#f3e5ab", "#6b6b2a"],
    ["#4a2c1a", "#c19a6b", "#f2ead8"], ["#5e2750", "#d9738a", "#fff8e1"], ["#0f5e6e", "#86b8e0", "#f2ead8"],
    ["#3c3c3c", "#b8b8b8", "#ffffff"], ["#8c6d2c", "#b5651d", "#3c3c3c", "#f3e5ab"],
    ["#1d7a46", "#f5e04f", "#1b2a4a"], ["#b0102b", "#1b2a4a", "#f2ead8", "#c9a227"],
    ["#a3b18a", "#d8c3a5", "#6b6158"], ["#2a4fa8", "#b59fd0", "#fff8e1"], ["#a0461d", "#e8762b", "#f3e5ab"],
    ["#000000", "#c9a227"], ["#6d1a2a", "#f2c4c4"], ["#1b2a4a", "#86b8e0", "#ffffff", "#c9a227"],
]


def random_recipe(rng=None):
    rng = rng or random.Random()
    fam = rng.choice(FAMILIES)
    return {
        "family": fam,
        "seed": rng.randrange(1_000_000),
        "freq": rng.randint(1, 8),
        "freq2": rng.randint(1, 8),
        "warp": round(rng.uniform(0, 0.8), 3),
        "detail": rng.randint(1, 5),
        "contrast": round(rng.uniform(0.7, 1.8), 3),
        "bands": rng.choice([0, 0, 0, 2, 3, 4, 5]),
        "palette": list(rng.choice(PALETTES)),
    }


def mutate(recipe, strength=0.5, rng=None):
    """A child of `recipe`: same family most of the time, with nudged settings."""
    rng = rng or random.Random()
    r = json.loads(json.dumps(recipe))
    s = max(0.05, min(1.0, strength))
    if rng.random() < 0.08 * s:
        r["family"] = rng.choice(FAMILIES)
    if rng.random() < 0.35 * s:
        r["seed"] = rng.randrange(1_000_000)
    for key, lo, hi in (("freq", 1, 12), ("freq2", 1, 12), ("detail", 1, 6)):
        if rng.random() < 0.6 * s:
            r[key] = max(lo, min(hi, r.get(key, lo) + rng.choice([-2, -1, 1, 2])))
    for key, lo, hi in (("warp", 0.0, 1.2), ("contrast", 0.5, 2.5)):
        if rng.random() < 0.7:
            r[key] = round(max(lo, min(hi, r.get(key, lo) + rng.gauss(0, 0.25 * s))), 3)
    if rng.random() < 0.25 * s:
        r["bands"] = rng.choice([0, 2, 3, 4, 5, 6])
    pal = r.get("palette") or ["#000000", "#ffffff"]
    if rng.random() < 0.3 * s:
        r["palette"] = list(rng.choice(PALETTES))
    elif rng.random() < 0.6 * s:
        i = rng.randrange(len(pal))
        rgb = colors.hex_to_rgb(pal[i])
        pal[i] = colors.rgb_to_hex([c + rng.gauss(0, 40 * s) for c in rgb])
        r["palette"] = pal
    return r


def children(recipe, n=12, strength=0.5, seed=None):
    rng = random.Random(seed)
    return [mutate(recipe, strength, rng) for _ in range(n)]


def code(recipe):
    """A short text code for a recipe, to share or paste back in."""
    raw = json.dumps(recipe, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def from_code(text):
    text = text.strip()
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    r = json.loads(raw)
    if r.get("family") not in FAMILIES:
        raise ValueError("Not a Fdesigner Studio pattern code.")
    return r


def describe(recipe):
    return "%s %d" % (FAMILY_NAMES.get(recipe["family"], recipe["family"]), recipe["seed"] % 10000)


# ------------------------------------------------------------------ drawing

def _grid(size):
    t = (np.arange(size, dtype=np.float32) + 0.5) / size
    return np.meshgrid(t, t)


def _vnoise(x, y, n, rng):
    """Value noise that repeats every 1.0 in x and y (n x n lattice)."""
    lat = rng.random((n, n)).astype(np.float32)
    gx, gy = x * n, y * n
    x0, y0 = np.floor(gx).astype(int), np.floor(gy).astype(int)
    fx, fy = gx - x0, gy - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    x0, y0 = x0 % n, y0 % n
    x1, y1 = (x0 + 1) % n, (y0 + 1) % n
    a, b = lat[y0, x0], lat[y0, x1]
    c, d = lat[y1, x0], lat[y1, x1]
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def _fbm(x, y, base, octaves, rng):
    v = np.zeros_like(x)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        v += amp * _vnoise(x, y, base * (2 ** o), rng)
        tot += amp
        amp *= 0.5
    return v / tot


def _cells(x, y, n, rng, second=False):
    """Worley cells on a repeating n x n grid: distance to the nearest point (or F2 - F1)."""
    pts = rng.random((n, n, 2)).astype(np.float32)
    gx, gy = x * n, y * n
    cx, cy = np.floor(gx).astype(int), np.floor(gy).astype(int)
    d1 = np.full(x.shape, 9.0, np.float32)
    d2 = np.full(x.shape, 9.0, np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            ix, iy = (cx + ox) % n, (cy + oy) % n
            px = cx + ox + pts[iy, ix, 0]
            py = cy + oy + pts[iy, ix, 1]
            d = np.hypot(gx - px, gy - py)
            d2 = np.where(d < d1, d1, np.minimum(d2, d))
            d1 = np.minimum(d1, d)
    return (d2 - d1) if second else d1


def field(recipe, size=256):
    """The pattern's value field (0..1) at size x size, repeating seamlessly."""
    rng = np.random.default_rng(int(recipe.get("seed", 0)))
    x, y = _grid(size)
    f, f2 = int(recipe.get("freq", 3)), int(recipe.get("freq2", 3))
    det = int(recipe.get("detail", 3))
    warp = float(recipe.get("warp", 0.2))
    if warp:
        wx = _fbm(x, y, 2, det, rng) - 0.5
        wy = _fbm(x + 0.37, y + 0.71, 2, det, rng) - 0.5
        # warp by whole-tile periodic offsets so the edges still meet
        x = (x + warp * 0.25 * wx) % 1.0
        y = (y + warp * 0.25 * wy) % 1.0
    fam = recipe.get("family", "waves")
    tau = 2 * math.pi
    if fam == "waves":
        v = 0.5 + 0.5 * np.sin(tau * (f * x + f2 * y))
    elif fam == "rings":
        cx, cy = (x * f) % 1.0 - 0.5, (y * f) % 1.0 - 0.5
        v = 0.5 + 0.5 * np.sin(tau * f2 * np.hypot(cx, cy) * 2)
    elif fam == "cells":
        v = _cells(x, y, max(2, f + 1), rng, second=f2 % 2 == 0)
    elif fam == "weave":
        n = max(2, f) * 2
        check = (np.floor(x * n) + np.floor(y * n)) % 2
        m = max(2, f2 + 1)
        v = np.where(check == 0, 0.5 + 0.5 * np.sin(tau * y * n * m), 0.5 + 0.5 * np.sin(tau * x * n * m))
        edge = np.minimum(np.abs((x * n) % 1 - 0.5), np.abs((y * n) % 1 - 0.5)) * 2
        v = v * (0.55 + 0.45 * np.clip(edge * 3, 0, 1))
    elif fam == "scales":
        n = max(2, f + 1)
        gx, gy = x * n, y * n
        row = np.floor(gy)
        gx = gx + 0.5 * (row % 2)
        cx, cy = gx % 1.0 - 0.5, gy % 1.0
        v = np.clip(1.0 - np.hypot(cx, cy) * 1.1, 0, 1)
    elif fam == "marble":
        t = _fbm(x, y, 2, det + 1, rng)
        v = 0.5 + 0.5 * np.sin(tau * (f * x + f2 * 0.0 * y) + t * 6.0 * (1 + warp))
    elif fam == "plaid":
        bx = 0.5 + 0.5 * np.sin(tau * f * x) * np.sin(tau * f2 * x * 3)
        by = 0.5 + 0.5 * np.sin(tau * f * y) * np.sin(tau * f2 * y * 3)
        v = (bx + by) / 2
    elif fam == "blots":
        v = _fbm(x, y, max(2, f), det, rng)
        v = np.clip((v - 0.5) * 4 + 0.5, 0, 1)
    elif fam == "kaleido":
        k = max(1, f)
        u = np.abs((x * k) % 1.0 * 2 - 1)
        w = np.abs((y * k) % 1.0 * 2 - 1)
        u, w = np.minimum(u, w), np.maximum(u, w)
        v = _fbm(u * 0.999, w * 0.999, max(2, f2), det, rng)
    elif fam == "spirals":
        n = max(1, f)
        cx, cy = (x * n) % 1.0 - 0.5, (y * n) % 1.0 - 0.5
        ang, r = np.arctan2(cy, cx), np.hypot(cx, cy)
        v = 0.5 + 0.5 * np.sin(ang * max(1, f2) + tau * r * (2 + det * 2))
    elif fam == "stripes":
        jitter = _fbm(x, y, 2, det, rng) * 0.3
        v = ((x * f * 2 + jitter * f2) % 1.0 < 0.5).astype(np.float32) * 0.8 + jitter
    else:  # crackle
        v = np.clip(_cells(x, y, max(2, f + 2), rng, second=True) * (2 + f2 * 0.3), 0, 1)
    v = v.astype(np.float32)
    lo, hi = float(v.min()), float(v.max())
    v = (v - lo) / (hi - lo) if hi > lo else np.zeros_like(v)
    c = float(recipe.get("contrast", 1.0))
    v = np.clip(0.5 + (v - 0.5) * c, 0, 1)
    bands = int(recipe.get("bands", 0))
    if bands >= 2:
        v = np.floor(v * bands * 0.9999) / (bands - 1)
    return v


def colorize(v, palette):
    pal = np.array([colors.hex_to_rgb(p) for p in palette], dtype=np.float32)
    if len(pal) == 1:
        pal = np.vstack([pal, pal])
    pos = v * (len(pal) - 1)
    i = np.clip(np.floor(pos).astype(int), 0, len(pal) - 2)
    t = (pos - i)[..., None]
    rgb = pal[i] * (1 - t) + pal[i + 1] * t
    return np.clip(rgb, 0, 255).astype(np.uint8)


def image(recipe, size=256):
    """Color picture of one tile (PIL image)."""
    from PIL import Image
    return Image.fromarray(colorize(field(recipe, size), recipe.get("palette") or ["#000000", "#ffffff"]), "RGB")


def height_image(recipe, size=512):
    """Height map of one tile as a 16-bit grayscale PIL image (light = raised)."""
    from PIL import Image
    v = field(recipe, size)
    return Image.fromarray((v * 65535).astype(np.uint16))


def tiled(recipe, width_px, height_px, tile_px=256):
    """The pattern repeated to fill width x height pixels."""
    from PIL import Image
    tile = image(recipe, tile_px)
    out = Image.new("RGB", (width_px, height_px))
    for yy in range(0, height_px, tile_px):
        for xx in range(0, width_px, tile_px):
            out.paste(tile, (xx, yy))
    return out


# ------------------------------------------------------------------ pattern books

STARTER = [
    ("Burgundy damask", {"family": "kaleido", "seed": 4113, "freq": 2, "freq2": 3, "warp": 0.1, "detail": 3,
                         "contrast": 1.6, "bands": 3, "palette": ["#6d1a2a", "#c9a227", "#f2ead8"]}),
    ("Basket weave leather", {"family": "weave", "seed": 7, "freq": 3, "freq2": 2, "warp": 0.05, "detail": 2,
                              "contrast": 1.2, "bands": 0, "palette": ["#4a2c1a", "#c19a6b", "#f2ead8"]}),
    ("Hammered brass", {"family": "cells", "seed": 902, "freq": 6, "freq2": 1, "warp": 0.2, "detail": 2,
                        "contrast": 1.3, "bands": 0, "palette": ["#8c6d2c", "#c9a227", "#f3e5ab"]}),
    ("Navy marble", {"family": "marble", "seed": 55, "freq": 2, "freq2": 1, "warp": 0.4, "detail": 4,
                     "contrast": 1.1, "bands": 0, "palette": ["#1b2a4a", "#f2ead8", "#a8842c"]}),
    ("Garden scales", {"family": "scales", "seed": 3, "freq": 5, "freq2": 2, "warp": 0.0, "detail": 1,
                       "contrast": 1.4, "bands": 4, "palette": ["#24472c", "#a3b18a", "#f3e5ab"]}),
    ("Velvet tartan", {"family": "plaid", "seed": 21, "freq": 3, "freq2": 2, "warp": 0.0, "detail": 1,
                       "contrast": 1.5, "bands": 4, "palette": ["#6d1a2a", "#1b2a4a", "#24472c", "#c9a227"]}),
]


def books_folder():
    p = __import__("hearthmark.paths", fromlist=["x"]).sub("Pattern books")
    os.makedirs(p, exist_ok=True)
    starter = os.path.join(p, "Starter patterns.json")
    if not os.path.exists(starter):
        save_book(starter, [{"name": n, "recipe": r} for n, r in STARTER])
    return p


def list_books():
    folder = books_folder()
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".json"))


def load_book(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [e for e in data.get("patterns", []) if isinstance(e, dict) and "recipe" in e]


def save_book(path, entries):
    tmp = path + ".saving"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"format": "hearthmark-pattern-book", "version": 1, "patterns": entries}, f, indent=1)
    os.replace(tmp, path)


def add_to_book(path, name, recipe):
    entries = load_book(path) if os.path.exists(path) else []
    entries.append({"name": name, "recipe": recipe})
    save_book(path, entries)


def tile_fill(tile, width_px, height_px):
    """A tile image repeated to fill width x height pixels."""
    from PIL import Image
    out = Image.new("RGB", (width_px, height_px))
    for yy in range(0, height_px, tile.height):
        for xx in range(0, width_px, tile.width):
            out.paste(tile, (xx, yy))
    return out


def to_areas(shape, max_colors=8, px_per_mm=4.0, detail=None, tile=None):
    """Turn a patterned shape into flat color areas that can be stitched (one per thread color).

    tile: a PIL tile to use instead of the shape's seed pattern (for example a material)."""
    from PIL import Image, ImageDraw
    from shapely import affinity
    from .importers import trace_image
    g = shape.geometry
    x0, y0, x1, y1 = g.bounds
    W, H = max(2, int((x1 - x0) * px_per_mm)), max(2, int((y1 - y0) * px_per_mm))
    tile_px = max(8, int(shape.pattern_size * px_per_mm))
    if tile is not None:
        from PIL import Image as _I
        pat = tile_fill(tile.convert("RGB").resize((tile_px, tile_px), _I.LANCZOS), W, H)
    else:
        pat = tiled(shape.pattern, W, H, tile_px)
    # paint everything outside the shape a color no pattern uses, so it is left out as background
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    polys = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
    for p in polys:
        d.polygon([((x - x0) * px_per_mm, (y - y0) * px_per_mm) for x, y in p.exterior.coords], fill=255)
        for hole in p.interiors:
            d.polygon([((x - x0) * px_per_mm, (y - y0) * px_per_mm) for x, y in hole.coords], fill=0)
    outside = Image.new("RGB", (W, H), (255, 0, 255))
    img = Image.composite(pat, outside, mask)
    pad = Image.new("RGB", (W + 4, H + 4), (255, 0, 255))
    pad.paste(img, (2, 2))
    shapes = trace_image(pad, max_colors=max_colors, width_mm=(W + 4) / px_per_mm, drop_background=True,
                         detail=detail or max(W + 4, H + 4))
    out = []
    for s in shapes:
        geom = affinity.translate(s.geometry, x0 - 2 / px_per_mm, y0 - 2 / px_per_mm).intersection(g)
        if geom.is_empty or geom.area < 1.0:
            continue
        if geom.geom_type not in ("Polygon", "MultiPolygon"):
            from shapely.geometry import MultiPolygon
            ps = [q for q in getattr(geom, "geoms", []) if q.geom_type == "Polygon"]
            if not ps:
                continue
            geom = MultiPolygon(ps)
        s.geometry = geom
        s.angle = shape.angle
        out.append(s)
    return out
