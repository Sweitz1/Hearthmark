"""Thread inventory and cost estimates.

My threads (~/Fdesigner/Thread inventory.json) lists the spools at home: name, colour, metres left.
A design's stitch plan says how much thread each needle uses; Fdesigner Studio matches each needle to
the nearest spool you own and warns when it is short or no spool is close in colour.

My prices (~/Fdesigner/Prices.json) holds what things cost you, so tech packs and designs show an
estimate. Every price is yours to set; the defaults are only placeholders.
"""
import json
import math
import os

from . import colors, paths

DEFAULT_PRICES = {"currency": "$", "thread_per_1000m": 6.0, "stabilizer_per_m": 4.0, "zip": 2.5,
                  "interfacing_per_m": 6.0, "hem_chain_per_m": 3.0, "fabric_per_m": {}}
TOP_FACTOR = 1.25          # top thread per mm of stitch path, with the loop into the fabric
BOBBIN_SHARE = 0.4         # bobbin thread for each metre of top thread (satin and fill)
CLOSE = 12.0               # colour distance that still counts as "the same thread"


def _file(name):
    return os.path.join(paths.home(), name)


def _load(name, default):
    try:
        with open(_file(name), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(name, data):
    os.makedirs(paths.home(), exist_ok=True)
    p = _file(name)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(p + ".tmp", p)


def spools():
    return _load("Thread inventory.json", [])


def save_spools(items):
    _save("Thread inventory.json", items)


def add_spool(name, color, metres=1000.0, brand=""):
    items = spools()
    items.append({"name": name or colors.thread_name(color), "color": color, "metres": float(metres), "brand": brand})
    save_spools(items)
    return items


def prices():
    p = dict(DEFAULT_PRICES)
    p.update(_load("Prices.json", {}))
    return p


def save_prices(p):
    _save("Prices.json", p)


# ------------------------------------------------------------------ thread use

def thread_use(plan):
    """{needle: (colour, top metres, stitches)} for a stitch plan."""
    from .stitches import STITCH
    out = {}
    for b in plan.blocks:
        length, n, prev = 0.0, 0, None
        for x, y, c in b.points:
            if c == STITCH:
                if prev is not None:
                    length += math.dist(prev, (x, y))
                n += 1
                prev = (x, y)
            else:
                prev = (x, y) if c != STITCH else prev
        col, m, s = out.get(b.needle, (b.color, 0.0, 0))
        out[b.needle] = (col, m + length * TOP_FACTOR / 1000.0 + n * 0.0004, s + n)
    return out


def nearest_spool(color, items=None):
    items = spools() if items is None else items
    best = None
    for sp in items:
        d = colors.distance(color, sp["color"])
        if best is None or d < best[0]:
            best = (d, sp)
    return best


def check(plan, items=None):
    """Plain lines: what each needle needs and whether a spool at home covers it."""
    items = spools() if items is None else items
    lines = []
    for needle, (col, metres, _n) in sorted(thread_use(plan).items()):
        need = "Needle %d (%s): about %.0f m" % (needle, colors.thread_name(col), math.ceil(metres))
        hit = nearest_spool(col, items)
        if not items:
            lines.append((True, need + "."))
        elif hit is None or hit[0] > CLOSE:
            lines.append((False, need + ": no spool at home is close in colour%s." % (
                " (nearest: %s)" % hit[1]["name"] if hit else "")))
        elif hit[1].get("metres", 0) < metres * 1.1:
            lines.append((False, need + ": %s has only about %.0f m left." % (hit[1]["name"], hit[1]["metres"])))
        else:
            lines.append((True, need + ": use %s (%.0f m left)." % (hit[1]["name"], hit[1]["metres"])))
    bob = sum(m for _c, m, _n in thread_use(plan).values()) * BOBBIN_SHARE
    lines.append((True, "Bobbin thread: about %.0f m." % math.ceil(bob)))
    return lines


def use_up(plan, items=None):
    """Take the thread used by one sewing off the matching spools. Returns the updated list."""
    items = spools() if items is None else items
    for needle, (col, metres, _n) in thread_use(plan).items():
        hit = nearest_spool(col, items)
        if hit and hit[0] <= CLOSE:
            hit[1]["metres"] = max(0.0, round(hit[1]["metres"] - metres, 1))
    save_spools(items)
    return items


# ------------------------------------------------------------------ costs

def money(v, p=None):
    p = p or prices()
    return "%s%.2f" % (p.get("currency", "$"), v)


def embroidery_cost(plan, design=None, p=None):
    """(total, [(item, cost)]) for thread and stabilizer of one sewing."""
    p = p or prices()
    use = thread_use(plan)
    top = sum(m for _c, m, _n in use.values())
    rows = [("Top thread, %.0f m" % top, top / 1000 * p["thread_per_1000m"]),
            ("Bobbin thread, %.0f m" % (top * BOBBIN_SHARE), top * BOBBIN_SHARE / 1000 * p["thread_per_1000m"])]
    b = plan.bounds()
    if b:
        area_m = ((b[2] - b[0]) + 40) * ((b[3] - b[1]) + 40) / 1e6        # stabilizer 2 cm past the design
        rows.append(("Stabilizer, %.2f m\u00b2" % area_m, area_m * p["stabilizer_per_m"] / 0.5))  # 50 cm wide roll
    return sum(c for _i, c in rows), rows


def bom_cost(item, details, quantity, p=None):
    """A cost for one tech-pack line, or "" when there is no price for it."""
    import re
    p = p or prices()
    m = re.search(r"([\d.]+) m\b", quantity)
    metres = float(m.group(1)) if m else None
    if item == "Sewing thread":
        n = re.search(r"about (\d+) m", quantity)
        return money(int(n.group(1)) / 1000 * p["thread_per_1000m"], p) if n else ""
    if item == "Zip":
        return money(p["zip"], p)
    if item == "Interfacing" and metres:
        return money(metres * p["interfacing_per_m"], p)
    fp = p.get("fabric_per_m", {})
    for name, price in fp.items():
        if name.lower() in item.lower() and metres:
            return money(metres * float(price), p)
    return ""
