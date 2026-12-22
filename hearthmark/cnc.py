"""CNC carving: G-code for a router (GRBL, grblHAL, FluidNC; Shapeoko, X-Carve, 3018, Onefinity...).

Carves the relief of a stamp, emboss plate or relief tile into wood, MDF, wax or HDPE: a roughing pass
with a flat end mill in layers, then a finishing pass with a ball-nose bit along rows. The bit's
shape is taken into account, so it never cuts below the design. Z0 is the top of the stock; X0 Y0 is
the bottom-left corner of the design. Speeds are starting points for a hobby router in hardwood.
A G-code file never starts by itself: load it in your sender (Candle, UGS, gSender, CNCjs).
"""
import math

import numpy as np

from . import relief

# key: (title, diameter mm, ball?)
TOOLS = {
    "flat-6": ("6 mm flat end mill", 6.0, False),
    "flat-3": ("3.175 mm (1/8\") flat end mill", 3.175, False),
    "ball-3": ("3.175 mm (1/8\") ball nose", 3.175, True),
    "ball-1.5": ("1.5 mm ball nose (fine detail)", 1.5, True),
    "ball-0.5": ("0.5 mm tapered ball nose (very fine)", 0.5, True),
}
DEFAULTS = {"rough": "flat-3", "finish": "ball-1.5", "step_down": 1.0, "stepover": 0.15, "feed": 1200,
            "plunge": 300, "rpm": 18000, "safe_z": 5.0, "leave": 0.3, "cell": 0.25}


def _tool_surface(target, cell, dia, ball):
    """Lowest the tool tip may go at every point so no part of the tool cuts below `target`."""
    r = dia / 2.0
    k = int(math.ceil(r / cell))
    H, W = target.shape
    pad = np.pad(target, k, mode="constant", constant_values=float(target.min()))
    out = np.full_like(target, -1e9)
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            d = math.hypot(dx, dy) * cell
            if d > r:
                continue
            lift = (r - math.sqrt(r * r - d * d)) if ball else 0.0
            np.maximum(out, pad[k + dy:k + dy + H, k + dx:k + dx + W] - lift, out=out)
    return out


def surface(design, cell=0.25):
    """Target heights below the stock top (mm, <= 0), not mirrored, and the stock thickness."""
    o = relief.settings(design)
    h, _o, k = relief.height_map(design, 1.0 / cell)
    top = relief.finished(h, o)
    return top - float(top.max()), float(top.max())


def _rows(z, cell, stepover_mm, feed_keep=0.01):
    """Back-and-forth rows over a grid of tip heights -> list of point lists (x, y, z), y up."""
    H, W = z.shape
    step = max(1, int(round(stepover_mm / cell)))
    out = []
    for n, r in enumerate(range(0, H, step)):
        row = z[r]
        cols = range(W) if n % 2 == 0 else range(W - 1, -1, -1)
        pts = []
        for c in cols:
            p = (c * cell, (H - 1 - r) * cell, float(row[c]))
            if len(pts) >= 2 and abs(pts[-1][2] - p[2]) < feed_keep and abs(pts[-2][2] - p[2]) < feed_keep:
                pts[-1] = p                 # same height: extend the straight move
            else:
                pts.append(p)
        out.append(pts)
    return out


def gcode(design, **kw):
    o = dict(DEFAULTS)
    o.update({k: v for k, v in kw.items() if v is not None})
    cell = o["cell"]
    target, depth = surface(design, cell)
    tr, tf = TOOLS[o["rough"]], TOOLS[o["finish"]]
    H, W = target.shape
    L = ["; Fdesigner Studio CNC carving: %s" % design.name,
         "; Stock: at least %.1f x %.1f mm, %.1f mm deep carving. Z0 = top of stock, X0 Y0 = bottom left."
         % (W * cell, H * cell, depth),
         "; Clamp the stock, zero X, Y and Z, and keep your hands clear. It never starts by itself.",
         "G21", "G90", "G17", "G0 Z%.2f" % o["safe_z"]]
    length = {"cut": 0.0}
    paths = []

    def emit(rows, feed, tool):
        L.append("; ---- %s ----" % tool[0])
        L.append("M5")
        L.append("; change to the %s, zero Z on the stock top, then continue" % tool[0])
        L.append("M0")
        L.append("M3 S%d" % o["rpm"])
        L.append("G4 P3")
        for pts in rows:
            if not pts:
                continue
            x, y, z = pts[0]
            L.append("G0 Z%.2f" % o["safe_z"])
            L.append("G0 X%.3f Y%.3f" % (x, y))
            L.append("G1 Z%.3f F%d" % (z, o["plunge"]))
            L.append("F%d" % feed)
            prev = pts[0]
            for p in pts[1:]:
                L.append("G1 X%.3f Y%.3f Z%.3f" % p)
                length["cut"] += math.dist(prev, p)
                prev = p
            paths.append(pts)

    # roughing: flat end mill in layers, leaving a skin for the finish
    rough = _tool_surface(target, cell, tr[1], tr[2]) + o["leave"]
    rows = []
    zl = -o["step_down"]
    while zl > float(rough.min()) - o["step_down"]:
        lay = np.maximum(rough, zl)
        if float((lay < 0).sum()):
            rows += _rows(np.minimum(lay, 0.0), cell, tr[1] * 0.4)
        zl -= o["step_down"]
    emit(rows, o["feed"], tr)
    fin = np.minimum(_tool_surface(target, cell, tf[1], tf[2]), 0.0)
    emit(_rows(fin, cell, max(tf[1] * o["stepover"], cell)), int(o["feed"] * 0.8), tf)
    L += ["G0 Z%.2f" % o["safe_z"], "M5", "G0 X0 Y0", "M2"]
    minutes = length["cut"] / (o["feed"] * 0.9) + len(paths) * 0.02
    return "\n".join(L) + "\n", {"minutes": minutes, "width": W * cell, "height": H * cell, "depth": depth,
                                 "lowest": float(fin.min()), "target_lowest": float(target.min())}


def write(design, path, **kw):
    text, info = gcode(design, **kw)
    with open(path, "w", encoding="ascii") as f:
        f.write(text)
    return info
