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
                s.material = {"key": key, "name": a["name"], "credit": "", "license": "Made by Fdesigner Studio (GPL-3.0)"}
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


# ------------------------------------------------------------------ local AI (Ollama), when installed

OLLAMA = "http://127.0.0.1:11434"
PREFERRED_MODELS = ["qwen3.5:9b", "qwen3.5:4b", "qwen3:4b", "llama3.2:3b", "qwen2.5:3b", "gemma3:4b", "llama3.2:1b"]

ACTIONS = {
    "part": ("add a ready-made shape in the middle", {"key": "one of: " + ", ".join(
        k for k, *_ in __import__("hearthmark.parts", fromlist=["PARTS"]).PARTS), "size": "mm across, number"}),
    "text": ("add words", {"text": "the words", "height": "letter height in mm, number"}),
    "material": ("fill selected shapes with a material", {"key": "a material id from the list"}),
    "pattern": ("fill selected shapes with a new seed pattern", {}),
    "size": ("resize the whole design", {"mm": "longest side in mm, number"}),
    "fit": ("fit the design to the hoop or plate", {}),
    "centre": ("move the design to the middle", {}),
    "rotate": ("turn the selected shapes", {"angle": "degrees, number"}),
    "merge": ("merge colors", {"n": "how many colors to keep, 1 to 8"}),
    "stitches": ("make the embroidery stitches", {}),
    "stamp": ("turn the design into a leather stamp, emboss plate or relief", {"kind": "stamp, plate or relief",
                                                                              "depth": "mm, number, optional"}),
    "preview": ("show the preview", {}),
    "export": ("export a file (the person picks where)", {}),
    "send": ("send to the embroidery machine or 3D printer (the person confirms)", {}),
    "build": ("make everything in the project", {}),
}


def ai_url():
    """Where the local AI is: this computer, or the PC chosen with `fdesigner use-ai`."""
    from . import stack
    return stack.ai_url()


def where(url):
    """'on this computer' or 'on <host>' for the answer's source line."""
    from urllib.parse import urlparse
    host = urlparse(url).hostname or ""
    return "on this computer" if host in ("127.0.0.1", "localhost", "::1", "") else "on %s" % host


def ollama_models(url=None, timeout=2):
    url = url or ai_url()
    import json as _json
    import urllib.request
    with urllib.request.urlopen(url + "/api/tags", timeout=timeout) as r:
        return [m["name"] for m in _json.loads(r.read().decode()).get("models", [])]


def pick_model(models, wanted=None):
    if wanted and wanted in models:
        return wanted
    for m in PREFERRED_MODELS:
        if m in models:
            return m
    return models[0] if models else None


def _system_prompt(mode):
    from . import materials
    lines = ["You turn a home designer's request into steps for the Fdesigner Studio design studio.",
             "The current workspace is: %s." % {"embroider": "embroidery", "leather": "leather stamp or plate",
                                                "draw": "drawing"}.get(mode, mode),
             "Answer ONLY with JSON: {\"steps\": [{\"action\": ..., \"args\": {...}}]}.",
             "Use only these actions, in the order the person wants them:"]
    for k, (desc, args) in ACTIONS.items():
        lines.append("- %s: %s%s" % (k, desc, ("; args: " + "; ".join("%s = %s" % a for a in args.items()))
                                     if args else ""))
    lines.append("Material ids: " + ", ".join("%s (%s)" % (m[0], m[1]) for m in materials.BUILTIN))
    lines.append("If part of the request cannot be done with these actions, add a step with action \"none\" and "
                 "args {\"text\": what was asked}. Never invent actions. Sizes are millimetres (1 inch = 25.4 mm).")
    return "\n".join(lines)


def describe(action, args, mode="embroider"):
    """The sentence the person reads for a step, built by Fdesigner Studio itself (never by the AI)."""
    from . import materials, parts
    if action == "part":
        label = next((lbl for k, lbl, *_ in parts.PARTS if k == args.get("key")), args.get("key"))
        return "Add a %s, %.0f mm across, in the middle" % (str(label).lower(), args.get("size", 40))
    if action == "text":
        return "Add the text \u201c%s\u201d, %.0f mm high" % (args.get("text", ""), args.get("height", 20))
    if action == "material":
        name = next((m[1] for m in materials.BUILTIN if m[0] == args.get("key")), args.get("key"))
        return "Fill the selected shapes (or all shapes if none are selected) with %s" % str(name).lower()
    if action == "size":
        return "Resize the design so its longest side is %.0f mm" % args.get("mm", 0)
    if action == "rotate":
        return "Rotate the selected shapes (or all) by %.0f\u00b0" % args.get("angle", 0)
    if action == "merge":
        return "Merge the closest colors so the design uses %d or fewer" % args.get("n", 8)
    if action == "stamp":
        kind = args.get("kind", "stamp")
        label = {"stamp": "a leather stamp", "plate": "an emboss plate", "relief": "a relief"}.get(kind, "a stamp")
        return "Turn this into %s%s" % (label, (", %.1f mm deep" % args["depth"]) if args.get("depth") else "")
    fixed = {"pattern": "Fill the selected shapes with a new seed pattern",
             "fit": "Fit the design to the %s" % ("plate" if mode == "leather" else "hoop"),
             "centre": "Move the design to the middle", "stitches": "Make the stitches",
             "preview": "Show the light and shadow preview",
             "export": "Export for your machine or printer (you choose where to save)",
             "send": "Send it to your machine (you pick which, and nothing starts without your OK)",
             "build": "Make everything in the project"}
    return fixed.get(action, action)


def _clean(raw, mode):
    """Check every step the AI proposed: only known actions, with arguments of the right kind and range."""
    from . import materials, parts
    steps = []
    num = lambda v, lo, hi, d: max(lo, min(hi, float(v))) if isinstance(v, (int, float, str)) and \
        str(v).replace(".", "", 1).lstrip("-").isdigit() else d
    for s in raw:
        if not isinstance(s, dict):
            continue
        a = str(s.get("action", "")).lower().strip()
        args = s.get("args") if isinstance(s.get("args"), dict) else {}
        if a not in ACTIONS:
            steps.append(Step("Not sure how to: \u201c%s\u201d" % str(args.get("text") or a)[:120], "",
                              note="Try simpler words, one thing at a time."))
            continue
        clean = {}
        if a == "part":
            key = args.get("key")
            if key not in [k for k, *_ in parts.PARTS]:
                key = parts.find(str(key or ""))
            if not key:
                steps.append(Step("Not sure which shape: \u201c%s\u201d" % args.get("key"), ""))
                continue
            clean = {"key": key, "size": num(args.get("size"), 2, 400, 40.0)}
        elif a == "text":
            if not str(args.get("text", "")).strip():
                continue
            clean = {"text": str(args["text"])[:60], "height": num(args.get("height"), 3, 200, 20.0)}
        elif a == "material":
            m = next((m for m in materials.BUILTIN if m[0] == args.get("key")), None)
            if not m:
                continue
            clean = {"key": m[0], "name": m[1]}
        elif a == "size":
            clean = {"mm": num(args.get("mm"), 5, 1000, 0)}
            if not clean["mm"]:
                continue
        elif a == "rotate":
            clean = {"angle": num(args.get("angle"), -360, 360, 0)}
        elif a == "merge":
            clean = {"n": int(num(args.get("n"), 1, 8, 8))}
        elif a == "stamp":
            kind = args.get("kind") if args.get("kind") in ("stamp", "plate", "relief") else "stamp"
            d = num(args.get("depth"), 0.2, 10, 0)
            clean = {"kind": kind, "depth": d or None}
        steps.append(Step(describe(a, clean, mode), a, clean))
    return steps


def ai_plan(text, mode="embroider", model=None, url=None, timeout=180):
    """Ask the local Ollama model for steps. Raises if Ollama or a model is not there."""
    url = url or ai_url()
    import json as _json
    import urllib.request
    model = pick_model(ollama_models(url), model)
    if not model:
        raise RuntimeError("Ollama has no models yet.")
    body = {"model": model, "stream": False, "format": "json", "think": False,
            "options": {"temperature": 0.1},
            "messages": [{"role": "system", "content": _system_prompt(mode)},
                         {"role": "user", "content": text}]}
    req = urllib.request.Request(url + "/api/chat", data=_json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        reply = _json.loads(r.read().decode())
    content = (reply.get("message") or {}).get("content", "")
    data = _json.loads(content)
    raw = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError("The model's answer had no steps.")
    return _clean(raw, mode), model


def smart_plan(text, mode="embroider", model=None, url=None):
    """Local AI first when it is installed; the built-in rules otherwise or if the AI fails.
    Returns (steps, where the plan came from)."""
    url = url or ai_url()
    try:
        steps, used = ai_plan(text, mode, model, url)
        if steps:
            return steps, "%s %s" % (used, where(url))
    except Exception:  # noqa: BLE001
        pass
    return plan(text, mode), "built-in rules"
