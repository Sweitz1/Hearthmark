"""Colors: conversion, distance, thread names, and reducing a design to 8 needles."""
import math

NEEDLES = 8

# A plain thread chart with common embroidery shades. Names are descriptive,
# not a brand's catalogue; match them to your own thread when you load the machine.
THREADS = [
    ("Black", "#000000"), ("White", "#ffffff"), ("Natural", "#f2ead8"), ("Ivory", "#fff8e1"),
    ("Silver gray", "#b8b8b8"), ("Charcoal", "#3c3c3c"), ("Cream", "#f3e5ab"),
    ("Gold", "#c9a227"), ("Antique gold", "#a8842c"), ("Old brass", "#8c6d2c"), ("Copper", "#b5651d"),
    ("Burgundy", "#6d1a2a"), ("Wine", "#7b2038"), ("Crimson", "#b0102b"), ("Red", "#d4202c"),
    ("Coral", "#ef7b62"), ("Blush", "#f2c4c4"), ("Rose", "#d9738a"), ("Plum", "#5e2750"),
    ("Lavender", "#b59fd0"), ("Purple", "#6a3d9a"), ("Navy", "#1b2a4a"), ("Royal blue", "#2a4fa8"),
    ("Sky blue", "#86b8e0"), ("Teal", "#1f7a7a"), ("Peacock", "#0f5e6e"), ("Emerald", "#1d7a46"),
    ("Forest green", "#24472c"), ("Olive", "#6b6b2a"), ("Sage", "#a3b18a"), ("Mint", "#b8e0c8"),
    ("Lemon", "#f5e04f"), ("Mustard", "#d4a017"), ("Orange", "#e8762b"), ("Rust", "#a0461d"),
    ("Chocolate", "#4a2c1a"), ("Tan", "#c19a6b"), ("Taupe", "#8b7d6b"), ("Sand", "#d8c3a5"),
]


def hex_to_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def _lab(rgb):
    def lin(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def distance(a, b):
    """Perceived difference between two hex colors (CIE76 delta E)."""
    la, lb = _lab(hex_to_rgb(a)), _lab(hex_to_rgb(b))
    return math.dist(la, lb)


def thread_name(hex_color):
    """Nearest name in the thread chart."""
    return min(THREADS, key=lambda t: distance(t[1], hex_color))[0]


def reduce_palette(colors, weights=None, limit=NEEDLES):
    """Merge the closest colors until at most `limit` remain.

    Returns a dict mapping every input color to the color it becomes.
    Heavier colors (more stitches or area) win when two merge.
    """
    colors = list(dict.fromkeys(c.lower() for c in colors))
    weights = {c.lower(): w for c, w in (weights or {}).items()}
    groups = {c: [c] for c in colors}
    while len(groups) > limit:
        keys = list(groups)
        best = None
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                d = distance(a, b)
                if best is None or d < best[0]:
                    best = (d, a, b)
        _, a, b = best
        keep, drop = (a, b) if weights.get(a, 1) >= weights.get(b, 1) else (b, a)
        groups[keep].extend(groups.pop(drop))
        weights[keep] = weights.get(keep, 1) + weights.get(drop, 1)
    return {member: rep for rep, members in groups.items() for member in members}
