"""Relief: turn a design into heights, for leather stamps, emboss plates, relief tiles and casting patterns.

Every area becomes a raised plateau with a beveled edge; lines become rounded ridges. Shapes
filled with a seed pattern or a material get that texture pressed into their top. The result is a
height map in millimetres, which can be lit for a preview, saved as a 16-bit picture, or turned into
a closed 3D mesh (STL, 3MF or OBJ) for a 3D printer or a CNC router.

What the kinds mean:
  stamp   the design stands up from a block and is mirrored, so it reads right when pressed into leather
  plate   the design is sunk into a plate and mirrored; pressing damp leather into it raises the design
  relief  the design stands up and is not mirrored: a tile, a 3D-printed prototype or a casting pattern
"""
import io
import struct
import zipfile

import numpy as np

KINDS = [
    ("stamp", "Stamp: presses the design into leather"),
    ("plate", "Emboss plate: makes the design rise from the leather"),
    ("relief", "Relief tile or casting pattern (not mirrored)"),
]

DEFAULTS = {"kind": "stamp", "depth": 1.5, "bevel": 0.5, "base": 3.0, "texture": 0.3, "margin": 3.0}

DETAIL = [("normal", "Normal (0.25 mm)", 0.25), ("fine", "Fine (0.1 mm, big files)", 0.1),
          ("draft", "Quick (0.5 mm)", 0.5)]


def settings(design):
    s = dict(DEFAULTS)
    s.update(design.relief or {})
    return s


# ------------------------------------------------------------------ height map

def _distance(mask, limit):
    """Steps from the outside, up to `limit` (a cheap chamfer distance from repeated shrinking)."""
    from PIL import Image, ImageFilter
    im = Image.fromarray(mask.astype(np.uint8) * 255, "L")
    out = np.zeros(mask.shape, np.float32)
    for _ in range(int(limit)):
        a = np.asarray(im) > 127
        if not a.any():
            break
        out += a
        im = im.filter(ImageFilter.MinFilter(3))
    return out


def _texture(design, shape, w, h, px_per_mm):
    """0..1 heights of the shape's pattern or material, repeated over w x h pixels."""
    from PIL import Image
    tile_px = max(4, int(round(shape.pattern_size * px_per_mm)))
    if shape.pattern:
        from . import patterns
        t = patterns.field(shape.pattern, min(tile_px, 1024))
        tile = Image.fromarray((t * 255).astype(np.uint8), "L")
    else:
        tile = design.tile_image(shape, min(tile_px, 1024)).convert("L")
    if tile.size != (tile_px, tile_px):
        tile = tile.resize((tile_px, tile_px), Image.BILINEAR)
    a = np.asarray(tile, np.float32) / 255.0
    reps = (h // tile_px + 1, w // tile_px + 1)
    return np.tile(a, reps)[:h, :w]


def height_map(design, px_per_mm=10.0, opts=None):
    """Heights in mm (float32 array, row 0 at the top) covering the design plus a margin.

    Returns (heights, origin_mm, px_per_mm). Heights are the design only, before the base block,
    mirroring or sinking; see finished()."""
    from PIL import Image, ImageDraw
    o = dict(settings(design))
    o.update(opts or {})
    b = design.bounds()
    if not b:
        raise ValueError("The design is empty.")
    m = o["margin"]
    x0, y0 = b[0] - m, b[1] - m
    W = max(2, int(np.ceil((b[2] - b[0] + 2 * m) * px_per_mm)))
    H = max(2, int(np.ceil((b[3] - b[1] + 2 * m) * px_per_mm)))
    k = px_per_mm
    out = np.zeros((H, W), np.float32)
    depth, bevel_px = float(o["depth"]), max(1.0, o["bevel"] * k)

    def pt(x, y):
        return ((x - x0) * k, (y - y0) * k)
    for sh in design.shapes:
        g = sh.geometry
        mask_img = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(mask_img)
        if sh.is_area and sh.stitch != "outline":
            polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
            for p in polys:
                d.polygon([pt(*c) for c in p.exterior.coords], fill=255)
                for hole in p.interiors:
                    d.polygon([pt(*c) for c in hole.coords], fill=0)
            limit = bevel_px
        else:
            if sh.is_area:
                polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
                lines = [r for p in polys for r in [p.exterior, *p.interiors]]
            else:
                lines = [g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))
            width_mm = max(0.8, sh.line_width or 1.0)
            wpx = max(1, int(round(width_mm * k)))
            for ln in lines:
                pts = [pt(*c) for c in ln.coords]
                if len(pts) > 1:
                    d.line(pts, fill=255, width=wpx, joint="curve")
                    r = wpx / 2
                    for x, y in (pts[0], pts[-1]):
                        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
            limit = min(bevel_px, max(1.0, wpx / 2))
        mask = np.asarray(mask_img) > 127
        if not mask.any():
            continue
        ys, xs = np.nonzero(mask)
        r0, r1 = max(0, ys.min() - 2), min(H, ys.max() + 3)
        c0, c1 = max(0, xs.min() - 2), min(W, xs.max() + 3)
        sub = mask[r0:r1, c0:c1]
        t = np.clip(_distance(sub, limit) / limit, 0, 1)
        prof = t * t * (3 - 2 * t)                 # smooth shoulder instead of a sharp cliff
        hgt = depth * prof
        if design.has_tile(sh) and o["texture"] > 0:
            tex = _texture(design, sh, c1 - c0, r1 - r0, k)
            hgt = hgt - o["texture"] * (1.0 - tex) * prof
        cur = out[r0:r1, c0:c1]
        if sh.is_area and sh.stitch != "outline":
            # a shape laid over others replaces them, with its own beveled edge: like a carved
            # outline in leather, every shape boundary shows as a clean groove
            out[r0:r1, c0:c1] = np.where(sub, hgt, cur)
        else:
            out[r0:r1, c0:c1] = np.maximum(cur, np.where(sub, hgt, 0))
    # soften the one-pixel steps the shrinking leaves on the bevels
    for _ in range(2):
        p = np.pad(out, 1, mode="edge")
        out = sum(p[dy:dy + H, dx:dx + W] for dy in range(3) for dx in range(3)) / 9.0
    return out.astype(np.float32), (x0, y0), px_per_mm


def finished(heights, opts):
    """Apply the kind: mirror stamps and plates, sink plates. Returns heights above the base (mm)."""
    kind = opts.get("kind", "stamp")
    h = heights
    if kind in ("stamp", "plate"):
        h = h[:, ::-1]
    if kind == "plate":
        h = float(opts.get("depth", 1.5)) - h
    return np.ascontiguousarray(h, np.float32)


def leather_after(heights, opts):
    """Heights of the leather surface after pressing (the design as you will see it, not mirrored)."""
    kind = opts.get("kind", "stamp")
    if kind == "stamp":
        return -heights                 # pressed in
    return heights                      # plate raises it; relief shows as is


def height_png(h, max_mm=None):
    """16-bit grayscale picture of a height map: white = highest."""
    from PIL import Image
    lo = float(h.min())
    hi = float(max_mm if max_mm is not None else h.max())
    v = (h - lo) / (hi - lo) if hi > lo else np.zeros_like(h)
    return Image.fromarray((np.clip(v, 0, 1) * 65535).astype(np.uint16))


def light_from(angle_deg=135.0, height=0.9):
    """Lamp direction for shade(): angle around the picture, 135 = top left (the usual)."""
    import math
    a = math.radians(angle_deg)
    return (math.cos(a) * 0.85, -math.sin(a) * 0.85, height)


def preview(h, color="#b0814a", px_per_mm=10.0, gloss=0.15, exaggerate=1.5, light=None):
    """Light and shadow picture of a height map in mm, as RGB PIL (lamp at the top left)."""
    from PIL import Image
    from . import colors
    from .materials import shade
    H, W = h.shape
    rgb = np.empty((H, W, 3), np.uint8)
    rgb[:] = colors.hex_to_rgb(color)
    # shade() multiplies slopes by strength * width / 256; this makes the slope true millimetres
    strength = px_per_mm * exaggerate * 256.0 / W
    return Image.fromarray(shade(rgb, h.astype(np.float32), strength=strength, gloss=gloss,
                                 light=light or light_from()), "RGB")


def leather_preview(design, px_per_mm=8.0, light=None):
    """(tool picture, leather picture) lit, for the preview window."""
    from . import materials
    o = settings(design)
    h, _, k = height_map(design, px_per_mm)
    tool = finished(h, o)
    tool_img = preview(tool, "#9a9fa6", k, gloss=0.35, light=light)
    after = leather_after(h, o)
    leather = preview(after * 0.8, "#b58552", k, gloss=0.1, light=light)
    # leather grain on top of the pressed design
    rgb, grain, _ = materials.builtin_maps("leather-natural", 256)
    from PIL import Image
    g = Image.fromarray(rgb).resize((256, 256))
    tiles = Image.new("RGB", leather.size)
    for yy in range(0, leather.height, 256):
        for xx in range(0, leather.width, 256):
            tiles.paste(g, (xx, yy))
    leather = Image.blend(leather, Image.composite(tiles, leather, Image.new("L", leather.size, 90)), 0.5)
    return tool_img, leather


# ------------------------------------------------------------------ meshes

def mesh(h, px_per_mm, base_mm, step_mm=0.25):
    """A closed (watertight) mesh: the height surface on top of a solid block.

    Returns (vertices float32 Nx3 in mm, triangles int32 Mx3), facing outwards."""
    step = max(1, int(round(step_mm * px_per_mm)))
    s = h[::step, ::step]
    if s.shape[0] < 2 or s.shape[1] < 2:
        raise ValueError("The design is too small.")
    ny, nx = s.shape
    d = step / px_per_mm
    xs = np.arange(nx, dtype=np.float32) * d
    ys = (ny - 1 - np.arange(ny, dtype=np.float32)) * d          # picture rows go down; 3D y goes up
    X, Y = np.meshgrid(xs, ys)
    top = np.stack([X, Y, s + base_mm], -1).reshape(-1, 3)
    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, e = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    # rows go down the picture, which is -y in 3D: (a, c, b) is counter-clockwise seen from above
    tris = [np.stack([a, c, b], 1), np.stack([b, c, e], 1)]
    # the rim: walk the border once, counter-clockwise seen from above
    ring = np.concatenate([idx[-1, :], idx[::-1, -1][1:], idx[0, ::-1][1:], idx[:, 0][1:-1]])
    n_top = len(top)
    bottom = top[ring].copy()
    bottom[:, 2] = 0
    bot_idx = n_top + np.arange(len(ring))
    centre = np.array([[xs[-1] / 2, ys[0] / 2, 0]], np.float32)
    c_idx = n_top + len(ring)
    t_next = np.roll(ring, -1)
    b_next = np.roll(bot_idx, -1)
    tris.append(np.stack([ring, bot_idx, b_next], 1))
    tris.append(np.stack([ring, b_next, t_next], 1))
    tris.append(np.stack([np.full(len(ring), c_idx), b_next, bot_idx], 1))
    verts = np.concatenate([top, bottom, centre]).astype(np.float32)
    return verts, np.concatenate(tris).astype(np.int32)


def _orient(verts, tris):
    """Make sure the triangles face outwards (signed volume must be positive)."""
    v0, v1, v2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    vol = np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6.0
    return tris if vol > 0 else tris[:, ::-1].copy()


def stl_bytes(verts, tris, name="Fdesigner Studio"):
    tris = _orient(verts, tris)
    v0, v1, v2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    n = np.cross(v1 - v0, v2 - v0)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(ln > 0, n / np.where(ln > 0, ln, 1), 0)
    rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"] = n
    rec["v"] = np.stack([v0, v1, v2], 1)
    head = (name.encode("ascii", "replace")[:80]).ljust(80, b" ")
    return head + struct.pack("<I", len(tris)) + rec.tobytes()


def obj_text(verts, tris):
    tris = _orient(verts, tris)
    out = io.StringIO()
    out.write("# Fdesigner Studio relief, millimetres\n")
    np.savetxt(out, verts, fmt="v %.4f %.4f %.4f")
    np.savetxt(out, tris + 1, fmt="f %d %d %d")
    return out.getvalue()


def threemf_bytes(verts, tris, name="Fdesigner Studio"):
    """3MF (the 3D printing format of PrusaSlicer, Cura, Bambu Studio and Windows 3D Builder)."""
    tris = _orient(verts, tris)
    vs = "".join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % tuple(v) for v in verts)
    ts = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in tris)
    model = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             '<metadata name="Title">%s</metadata><resources><object id="1" type="model"><mesh>'
             '<vertices>%s</vertices><triangles>%s</triangles></mesh></object></resources>'
             '<build><item objectid="1"/></build></model>') % (_esc(name), vs, ts)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    return buf.getvalue()


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def export(design, path, step_mm=0.25, px_per_mm=None):
    """Write the design as a 3D file (.stl, .3mf or .obj) or a 16-bit height map (.png).

    Returns a short summary for the person."""
    o = settings(design)
    k = px_per_mm or max(4.0, 1.0 / step_mm * 2)
    h, _, k = height_map(design, k)
    top = finished(h, o)
    low = path.lower()
    if low.endswith(".png"):
        height_png(top).save(path)
        return "Height map %d x %d pixels, white = %.1f mm high." % (top.shape[1], top.shape[0], float(top.max()))
    verts, tris = mesh(top, k, o["base"], step_mm)
    if low.endswith(".3mf"):
        data = threemf_bytes(verts, tris, design.name)
    elif low.endswith(".obj"):
        data = obj_text(verts, tris).encode("ascii")
    else:
        data = stl_bytes(verts, tris, design.name)
    with open(path, "wb") as f:
        f.write(data)
    W = top.shape[1] / k
    D = top.shape[0] / k
    return "%.0f x %.0f mm, %.1f mm tall, %s triangles." % (W, D, o["base"] + float(top.max()),
                                                           "{:,}".format(len(tris)))
