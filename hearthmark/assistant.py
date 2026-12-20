"""The design assistant: a plain-words request becomes a list of steps you can read, then run.

It works offline and understands everyday requests, for example:
    make it 80 mm and centre it
    add a star 30 mm, then fill it with burgundy velvet
    add text "A & M" 25 mm high
    merge the colors to 6, then make stitches
    make a stamp 2 mm deep
    rotate 15 and make everything

Nothing happens until the person presses Do it. Every step is one undo step, so any of it can be
taken back. Steps that make files only run after that OK as well.
"""
import re
from dataclasses import dataclass, field

UNITS = {"mm": 1.0, "millimeter": 1.0, "millimetre": 1.0, "cm": 10.0, "centimeter": 10.0, "centimetre": 10.0,
         "in": 25.4, "inch": 25.4, "inches": 25.4, '"': 25.4}

APP_ACTIONS = {"stitches", "export", "build", "stamp", "preview", "send"}


@dataclass
class Step:
    label: str                     # what the person reads
    action: str                    # what runs; "" = not understood
    args: dict = field(default_factory=dict)
    done: bool = False
    note: str = ""


def _size(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|inch(?:es)?|in\b|\")", text)
    if not m:
        return None
    unit = m.group(2).rstrip("s")
    for k, v in UNITS.items():
        if unit.startswith(k):
            return float(m.group(1)) * v
    return float(m.group(1))


def _number(text):
    m = re.search(r"(-?\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else None


def _clauses(text):
    text = text.strip().rstrip(".!")
    parts = re.split(r"\s*(?:,\s*then\b|\bthen\b|;|\band then\b|,\s*and\b|\band\b(?=\s+(?:make|add|fill|rotate|merge|"
                     r"centre|center|fit|export|use|turn|save|check|show|preview|resize|scale|move|put)))\s*",
                     text, flags=re.I)
    return [p.strip(" ,") for p in parts if p and p.strip(" ,")]


def plan(text, mode="embroider"):
    """Turn a request into steps. Unknown parts come back as steps with no action, so the person sees them."""
    from . import materials, parts
    steps = []
    for c in _clauses(text):
        low = c.lower()
        q = re.search(r"[\"\u201c](.+?)[\"\u201d]", c)
        if (low.startswith(("add text", "write", "type", "add the words", "add words")) or "monogram" in low) and q:
            h = _size(low[q.end():]) or 20.0
            steps.append(Step("Add the text \u201c%s\u201d, %.0f mm high" % (q.group(1), h), "text",
                              {"text": q.group(1), "height": h}))
            continue
        if low.startswith(("add", "draw", "put", "place")):
            words = re.findall(r"[a-z]+", low)
            key = next((parts.find(w) for w in words if parts.find(w)), None)
            if key:
                size = _size(low) or 40.0
                label = next(lbl for k, lbl, *_ in parts.PARTS if k == key)
                steps.append(Step("Add a %s, %.0f mm across, in the middle" % (label.lower(), size), "part",
                                  {"key": key, "size": size}))
                continue
        if low.startswith(("fill", "cover", "use material", "make it look like", "texture")):
            found = None
            for m in materials.BUILTIN:
                name = m[1].lower()
                if all(w in low for w in name.split() if len(w) > 2):
                    found = m
                    break
            if found is None:
                for m in materials.BUILTIN:
                    if any(w in low for w in m[1].lower().split() if len(w) > 3 and w not in ("print", "layers")):
                        found = m
                        break
            if found:
                steps.append(Step("Fill the selected shapes (or all shapes if none are selected) with %s"
                                  % found[1].lower(), "material", {"key": found[0], "name": found[1]}))
                continue
            if "pattern" in low:
                steps.append(Step("Fill the selected shapes with a new seed pattern", "pattern", {}))
                continue
        if re.search(r"\b(make it|resize|scale|size)\b", low) and _size(low):
            s = _size(low)
            steps.append(Step("Resize the design so its longest side is %.0f mm" % s, "size", {"mm": s}))
            continue
        if re.search(r"\b(fit)\b", low):
            steps.append(Step("Fit the design to the %s" % ("plate" if mode == "leather" else "hoop"), "fit", {}))
            continue
        if re.search(r"\b(centre|center|middle)\b", low):
            steps.append(Step("Move the design to the middle", "centre", {}))
            continue
        if low.startswith(("rotate", "turn")) and _number(low) is not None:
            a = _number(low)
            steps.append(Step("Rotate the selected shapes (or all) by %.0f\u00b0" % a, "rotate", {"angle": a}))
            continue
        if re.search(r"\b(merge|reduce|fewer)\b.*\bcolou?rs?\b", low):
            n = int(_number(low) or 8)
            n = max(1, min(8, n))
            steps.append(Step("Merge the closest colors so the design uses %d or fewer" % n, "merge", {"n": n}))
            continue
        if re.search(r"\b(stamp|emboss|plate|relief)\b", low):
            kind = "plate" if re.search(r"\b(plate|emboss)\b", low) else "relief" if "relief" in low else "stamp"
            depth = _size(low)
            label = {"stamp": "a leather stamp", "plate": "an emboss plate", "relief": "a relief"}[kind]
            steps.append(Step("Turn this into %s%s" % (label, (", %.1f mm deep" % depth) if depth else ""), "stamp",
                              {"kind": kind, "depth": depth}))
            continue
        if re.search(r"\bstitch", low) and not re.search(r"\bexport\b", low):
            steps.append(Step("Make the stitches", "stitches", {}))
            continue
        if re.search(r"\b(make everything|build|make all)\b", low):
            steps.append(Step("Make everything in the project", "build", {}))
            continue
        if re.search(r"\bsend\b.*\b(machine|printer|embroider)", low) or re.search(r"\bprint it\b", low):
            steps.append(Step("Send it to your %s (you pick which, and nothing starts without your OK)" % (
                "3D printer" if mode == "leather" or "print" in low else "embroidery machine"), "send", {}))
            continue
        if re.search(r"\b(export|save for|send to)\b", low):
            steps.append(Step("Export for your machine or printer (you choose where to save)", "export", {}))
            continue
        if re.search(r"\b(preview|try it on|show me|light and shadow)\b", low):
            steps.append(Step("Show the light and shadow preview", "preview", {}))
            continue
        steps.append(Step("Not sure how to: \u201c%s\u201d" % c, "", {},
                          note="Try words like add, fill, make it 80 mm, centre, rotate, merge colors, stamp."))
    return steps


def apply(design, step, selected_ids=()):
    """Run a step that only changes the design. Returns a short message. App steps are run by the window."""
    from shapely import affinity
    from . import importers, parts
    a = step.args
    sel = [s for s in design.shapes if s.id in set(selected_ids)] or list(design.shapes)
    hw, hh = design.hoop_size()
    if step.action == "part":
        cols = design.colors_used()
        sh = parts.make(a["key"], a["size"], (hw / 2, hh / 2), cols[0] if cols else "#6d1a2a")
        design.shapes.append(sh)
        return "Added a %s." % sh.name.lower(), [sh.id]
    if step.action == "text":
        shapes = importers.text_shapes(a["text"], "Serif", a["height"], color=_contrast(design))
        for s in shapes:
            x0, y0, x1, y1 = s.geometry.bounds
            s.geometry = affinity.translate(s.geometry, hw / 2 - (x0 + x1) / 2, hh / 2 - (y0 + y1) / 2)
        design.shapes.extend(shapes)
        return "Added the text.", [s.id for s in shapes]
    if step.action == "size":
        design.scale_to(a["mm"])
        return "Resized to %.0f mm." % a["mm"], None
    if step.action == "fit":
        design.fit_to_hoop()
        return "Fitted.", None
    if step.action == "centre":
        b = design.bounds()
        if b:
            dx, dy = hw / 2 - (b[0] + b[2]) / 2, hh / 2 - (b[1] + b[3]) / 2
            for s in design.shapes:
                s.geometry = affinity.translate(s.geometry, dx, dy)
        return "Moved to the middle.", None
    if step.action == "rotate":
        xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in sel)) if sel else ((0,), (0,), (0,), (0,))
        c = ((min(xs0) + max(xs1)) / 2, (min(ys0) + max(ys1)) / 2)
        for s in sel:
            s.geometry = affinity.rotate(s.geometry, a["angle"], origin=c)
        return "Rotated.", None
    if step.action == "merge":
        design.merge_to_needles(a["n"])
        return "Now %d colors." % len(design.colors_used()), None
    if step.action == "material":
        import hashlib
        from . import materials
        c, h, g = materials.open_item({"source": "builtin", "id": a["key"]}, 512)
        tile = materials.tile_bytes(c, h, max_px=512, lit=True, gloss=g)
        key = hashlib.sha1(tile).hexdigest()[:16]
        design.textures[key] = tile
        n = 0
        for s in sel:
            if s.is_area:
                s.material = {"key": key, "name": a["name"], "credit": "", "license": "Made by Hearthmark (GPL-3.0)"}
                s.pattern = None
                n += 1
        return "Filled %d shapes with %s." % (n, a["name"].lower()), None
    if step.action == "pattern":
        import random
        from . import patterns
        r = patterns.random_recipe(random.Random())
        for s in sel:
            if s.is_area:
                s.pattern, s.material = r, None
        return "Filled with a new pattern.", None
    raise ValueError("Not a design step: %s" % step.action)


def _contrast(design):
    """A thread color that stands out from what is already in the design (for new text).
    Classic choices first (gold, ivory, navy, black); otherwise the most different thread."""
    from . import colors
    used = design.colors_used()
    if not used:
        return "#1b2a4a"
    for c in ("#c9a227", "#fff8e1", "#1b2a4a", "#000000"):
        if min(colors.distance(c, u) for u in used) > 35:
            return c
    return max((t[1] for t in colors.THREADS), key=lambda c: min(colors.distance(c, u) for u in used))
