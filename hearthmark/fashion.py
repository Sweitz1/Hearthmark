"""Fashion and sewing skills for Fdesigner Studio's assistant.

No model trained for fashion or pattern making runs on a Raspberry Pi today (the research models,
such as AIpparel and ChatGarment, are 7-billion-parameter vision models that need a PC with a large
graphics card). So the assistant uses the general model already on the Pi through Ollama, shared with
Tax Suite, and gives it Fdesigner Studio's own sewing knowledge and a short list of safe actions on the
pattern. The AI only picks actions; Fdesigner Studio checks every number and writes each step itself.
Without Ollama, the same knowledge answers from keywords and simple requests still work.
"""
import json
import re
from dataclasses import dataclass, field

from . import motion, sewing

# (topic, keywords, facts). Short, plain and practical; numbers in cm/mm and inches.
KNOWLEDGE = [
    ("Ease", "ease room fit tight loose wearing design",
     "Ease is room added to body measurements. Wearing ease lets you move: about 5-8 cm (2-3 in) at the bust "
     "for a fitted top, 2-3 cm (1 in) at the waist, 4-5 cm (1.5-2 in) at the hip. Design ease is extra for the "
     "look: a relaxed blouse may have 10-15 cm (4-6 in) at the bust."),
    ("Seam allowance", "seam allowance 5/8 1/4 serger overlock",
     "Home patterns in the US use 5/8 in (16 mm); many European patterns use 1 cm or 1.5 cm. Use 1/4 in (6 mm) "
     "for curved necklines and facings, or when you sew with an overlocker. Wider allowances (2-2.5 cm) on centre "
     "back and side seams leave room to let a garment out later."),
    ("Grain line", "grain straight bias selvage lengthwise crosswise",
     "Lay the grain line parallel to the selvage so the garment hangs straight. Bias (45 degrees) stretches and "
     "drapes softly: good for slip skirts and cowls, but bias hems drop over a day: hang the garment 24 hours "
     "before hemming."),
    ("Nap and pile", "nap pile velvet corduroy one way direction layout",
     "Velvet, velveteen, corduroy and faux fur have a nap: cut every piece pointing the same way (a one-way "
     "layout) or the colour looks different on each piece. Velvet looks richer with the pile running up. Buy "
     "about 10-20 % more fabric."),
    ("Sewing velvet", "velvet sew press needle walking foot",
     "Use a walking foot or hand-baste, a size 70-80 microtex needle, slightly longer stitch (3 mm) and sew in the "
     "direction of the pile. Never press velvet flat on an ironing board: steam it from the back over a needle "
     "board or a fluffy towel."),
    ("Hem weights", "hem weight chain drapery weights lead tape gram",
     "Hem weights make fabric hang straight, stop it blowing about and help it swing. Garment hem chain (as in "
     "classic jackets) is a few grams per metre to 15 g/m; drapery weight tape is about 30-100 g/m; single "
     "drapery weights are 5-20 g each, sewn at seams and corners. In See it move a heavier hem flares out "
     "later in a twirl, then swings further and settles more slowly; light chiffon flutters most."),
    ("Fabric weight", "fabric weight gsm oz ounce heavy light",
     "Fabric weight is grams per square metre (g/m2) or ounces per square yard (1 oz/yd2 = 33.9 g/m2). Chiffon "
     "about 30, lawn 70, linen 150-200, wool crepe 250, dress velvet 300, denim 400, drapery velvet 450 g/m2. "
     "Light fabrics flutter and float; heavy ones hang in deep, slow folds."),
    ("Embroidery and stabilizers", "embroidery stabilizer cutaway tearaway washaway backing pucker",
     "Use cut-away stabilizer for knits and dense designs (it stays in), tear-away for firm wovens, no-show mesh "
     "under light fabrics, wash-away for lace and sheer fabric. Dense fill makes the fabric stiffer and heavier and "
     "draws it in by about 1-3 %, which can pucker it without a stabilizer. Hoop the stabilizer, not only the "
     "fabric, and keep large fills away from places that must drape."),
    ("Embroidery on velvet", "embroidery velvet pile topping",
     "On velvet use a water-soluble topping so stitches do not sink into the pile, a lighter density, and "
     "no-show mesh or cut-away below. Do not hoop the velvet tightly: hoop the stabilizer and float the velvet "
     "on top, held with pins or a spray, to avoid hoop burn."),
    ("Full bust adjustment", "full bust adjustment fba bust bigger cup",
     "If the bust is more than about 5 cm (2 in) bigger than the high bust, make a full bust adjustment: slash "
     "the front from the waist through the bust point to the armhole and spread it, which adds width and length "
     "over the bust and makes the side dart deeper. In Fdesigner Studio, a made-to-measure pattern from a person's "
     "measurements already includes it."),
    ("Sway back", "sway back swayback pooling back waist",
     "Fabric pooling above the back waist means a sway back: fold out a wedge across the back at the waist, "
     "0 at the side seam and 1-2 cm at the centre back, then true the centre back line."),
    ("Lengthen or shorten", "lengthen shorten longer shorter length tall petite",
     "Lengthen or shorten on the lengthen/shorten lines (between bust and waist, between hip and hem, and on "
     "sleeves above the elbow), not at the hem, so darts and curves stay in place. In Fdesigner Studio just change "
     "the length setting or the person's measurements."),
    ("Toile", "toile muslin test garment fitting",
     "Always sew a test garment (toile or muslin) in cheap fabric of similar weight first. Mark the centre front, "
     "waist and hip lines on it, try it on, pin changes, then copy them back to the pattern."),
    ("Circle and A-line skirts", "circle skirt a-line flare twirl full",
     "Flare at the hem makes a skirt swing. An A-line adds a little at each side seam; a circle skirt is cut as "
     "a ring whose inner radius is waist divided by 2 pi. More flare means a wider hem that twirls out further; a "
     "heavier fabric or hem weight makes it swing more slowly with deeper folds."),
    ("Drapes fullness", "drapes curtain fullness pleat width",
     "Fullness is fabric width divided by finished width: 1.5 for flat, simple drapes, 2 to 2.5 for gathered or "
     "pleated drapes, up to 3 for sheers. Add double side hems (2.5-4 cm each turn) and a 10 cm double hem; "
     "lined velvet drapes hang best with corner weights or weight tape."),
    ("Drapes and velvet", "drapes velvet lining interlining heavy",
     "Velvet drapes are heavy (about 450 g/m2 or more): use a strong track, interlining for warmth and body, and "
     "a lining that stops 2-3 cm above the finished hem. Let them hang a week before the final hem, because "
     "heavy fabric drops."),
    ("Measuring", "measure measurement tape body bust waist hip how to",
     "Measure over close-fitting clothes with a soft tape kept level. Tie a string round the natural waist first "
     "and measure lengths to it. Bust is the fullest part, hip the fullest part of the seat. Another person "
     "should measure the back lengths. Measure twice; a 3D body scan is a good start but check shoulder, across "
     "back and front with a tape."),
    ("Interfacing", "interfacing fusible collar facing waistband",
     "Interface collars, cuffs, facings, waistbands and button bands. Choose interfacing a little lighter than "
     "the fabric; test fusing on a scrap. Never fuse velvet: use a sew-in interfacing."),
    ("Darts", "dart darts shaping bust waist",
     "Darts turn flat fabric into shape. Sew from the wide end to the point, run the last stitches right on "
     "the fold, and tie off instead of backstitching. Press waist darts toward the centre and bust darts "
     "downward."),
    ("Plotting and printing patterns", "plot plotter print scale test square tile",
     "Print home patterns at 100 % (Actual size), never Fit to page, and measure the test square before taping. "
     "For a plotter or print shop use the full-size PDF; for pen plotters and cutters the HP-GL (.plt) file. "
     "Check one piece's length against the pattern before cutting."),
]


def _words(text):
    return set(re.findall(r"[a-z0-9/]+", text.lower()))


def lookup(question, n=3, strong=False):
    """The knowledge entries that best match a question (strong: only by their keywords)."""
    q = _words(question)
    scored = []
    for topic, keys, facts in KNOWLEDGE:
        k = _words(keys) | _words(topic)
        score = len(q & k) * 3 + len(q & _words(facts)) * 0.2
        if score > 0 and (not strong or q & k):
            scored.append((score, topic, facts))
    scored.sort(key=lambda t: -t[0])
    return [(t, f) for _s, t, f in scored[:n]]


# ------------------------------------------------------------------ actions on a pattern

@dataclass
class Step:
    label: str
    action: str
    args: dict = field(default_factory=dict)
    done: bool = False


def _num(v, lo, hi, default=None):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def describe(action, args):
    if action == "garment":
        return "Change the garment to: %s" % sewing.GARMENTS[args["key"]][0].lower()
    if action == "size":
        return "Show size %s" % args["size"]
    if action == "option":
        label, unit = args["label"], args["unit"]
        if unit == "mm":
            return "Set %s to %.1f cm (%.2f in)" % (label.lower(), args["value"] / 10, args["value"] / 25.4)
        return "Set %s to %s" % (label.lower(), args["value"])
    if action == "fabric":
        return "Use %s (%d g/m\u00b2)" % (motion.FABRICS[args["key"]][0].lower(), motion.FABRICS[args["key"]][1])
    if action == "hem":
        if args["kind"] == "chain":
            return "Add a hem chain of %g g per metre" % args["grams_per_m"]
        if args["kind"] == "weights":
            return "Add %g g weights every %g cm along the hem" % (args["grams_each"], args["spacing_cm"])
        return "No hem weight"
    if action == "seam":
        return "Seam allowance %.1f mm" % args["mm"]
    if action == "move":
        return "See it move: %s" % {**motion.MOTIONS, **motion.DRAPE_MOTIONS}[args["motion"]].lower()
    if action == "files":
        return "Make the pattern files"
    return action


def clean(raw, pat):
    """Only known actions with checked values. Anything else shows as a "Not sure" line that does nothing."""
    out = []
    g = pat["garment"]
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict):
            continue
        a = str(s.get("action", "")).lower()
        args = s.get("args") if isinstance(s.get("args"), dict) else {}
        c = None
        if a == "garment" and args.get("key") in sewing.GARMENTS and args.get("key") != "imported":
            c = {"key": args["key"]}
            g = args["key"]
        elif a == "size":
            sizes = sewing.SIZE_CHARTS[pat.get("chart", "women")][1]
            sz = str(args.get("size", "")).strip()
            if sz in sizes:
                c = {"size": sz}
        elif a == "option":
            for key, label, default, lo, hi, unit in sewing.OPTIONS[g]:
                if args.get("key") == key:
                    if unit == "bool":
                        c = {"key": key, "label": label, "unit": unit, "value": bool(args.get("value"))}
                    else:
                        v = args.get("value_mm", args.get("value"))
                        if unit == "mm" and args.get("unit") in ("cm",):
                            v = _num(v, -1e9, 1e9, None)
                            v = v * 10 if v is not None else None
                        elif unit == "mm" and args.get("unit") in ("in", "inch", "inches"):
                            v = _num(v, -1e9, 1e9, None)
                            v = v * 25.4 if v is not None else None
                        v = _num(v, lo, hi)
                        if v is not None:
                            c = {"key": key, "label": label, "unit": unit, "value": int(v) if unit == "n" else v}
        elif a == "fabric" and args.get("key") in motion.FABRICS:
            c = {"key": args["key"]}
        elif a == "hem":
            kind = args.get("kind") if args.get("kind") in ("none", "chain", "weights") else None
            if kind:
                c = {"kind": kind, "grams_per_m": _num(args.get("grams_per_m"), 0.5, 200, 10.0),
                     "grams_each": _num(args.get("grams_each"), 0.1, 50, 1.0),
                     "spacing_cm": _num(args.get("spacing_cm"), 1, 100, 10.0)}
        elif a == "seam":
            mm = _num(args.get("mm"), 3, 30)
            if mm:
                c = {"mm": mm}
        elif a == "move":
            mv = args.get("motion")
            if mv in motion.MOTIONS or mv in motion.DRAPE_MOTIONS:
                c = {"motion": mv}
        elif a == "files":
            c = {}
        if c is not None:
            out.append(Step(describe(a, c), a, c))
        elif a:
            out.append(Step("Not sure how to do: %s (skipped)" % a[:40], "", {}, done=True))
    return out


def _system(pat, facts):
    g = pat["garment"]
    opts = "; ".join("%s (%s, %s%s)" % (k, l, u, "" if u in ("bool",) else " %g-%g" % (lo, hi))
                     for k, l, d, lo, hi, u in sewing.OPTIONS[g])
    lines = [
        "You are the sewing and fashion design assistant inside Fdesigner Studio, a home design studio.",
        "Answer the person's question in plain, friendly words (under 120 words), giving measurements in cm and "
        "inches. Use the sewing notes below; if they do not cover it, say what you are unsure of.",
        "If the person asks for a change to the pattern, also list steps using ONLY these actions:",
        "- garment: args {key: one of %s}" % ", ".join(k for k in sewing.GARMENTS if k != "imported"),
        "- size: args {size: one of %s}" % ", ".join(sewing.SIZE_CHARTS[pat.get("chart", "women")][1]),
        "- option: args {key, value_mm or value, unit: cm|in|mm}; options for this garment: " + opts,
        "- fabric: args {key: one of %s}" % ", ".join(motion.FABRICS),
        "- hem: args {kind: none|chain|weights, grams_per_m, grams_each, spacing_cm}",
        "- seam: args {mm}",
        "- move: args {motion: one of %s}" % ", ".join(list(motion.MOTIONS) + list(motion.DRAPE_MOTIONS)),
        "- files: make the pattern files",
        "Reply ONLY with JSON: {\"answer\": \"...\", \"steps\": [{\"action\": ..., \"args\": {...}}]}.",
        "The current pattern: %s, garment %s, options %s." % (pat["name"], g, json.dumps(pat["options"])),
        "Sewing notes:"]
    for t, f in facts:
        lines.append("* %s: %s" % (t, f))
    return "\n".join(lines)


def ask_ai(question, pat, model=None, url=None, timeout=240):
    """Ask the local model. Returns (answer, steps, model). Raises if Ollama is not there."""
    import urllib.request
    from . import assistant, stack
    url = url or assistant.ai_url()
    models = assistant.ollama_models(url)
    model = assistant.pick_model(models, model or stack.assistant_model())
    if not model:
        raise RuntimeError("Ollama has no models yet.")
    facts = lookup(question, 4)
    body = {"model": model, "stream": False, "format": "json", "think": False, "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": _system(pat, facts)}, {"role": "user", "content": question}]}
    req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        reply = json.loads(r.read().decode())
    data = json.loads((reply.get("message") or {}).get("content", "") or "{}")
    answer = str(data.get("answer", "")).strip()[:1500] if isinstance(data, dict) else ""
    steps = clean(data.get("steps", []) if isinstance(data, dict) else [], pat)
    return answer, steps, model


# ------------------------------------------------------------------ without the AI

_FABRIC_WORDS = {"chiffon": "chiffon", "georgette": "georgette", "charmeuse": "charmeuse", "silk": "charmeuse",
                 "lawn": "lawn", "cotton": "lawn", "lining": "lining", "linen": "linen", "crepe": "crepe",
                 "wool": "crepe", "satin": "satin", "denim": "denim", "velvet": "velvet"}


def _length_mm(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(cm|mm|in|inch|inches|\")", text)
    if not m:
        return None
    v, u = float(m.group(1)), m.group(2)
    return v * {"cm": 10, "mm": 1}.get(u, 25.4)


def is_question(text):
    t = text.strip().lower()
    return t.endswith("?") or bool(re.match(r"(how|what|which|why|when|should|can|could|do|does|is|are|where)\b", t))


def rule_steps(text, pat):
    """Simple requests understood without the AI. Questions get no steps unless they ask for a change."""
    t = text.lower()
    raw = []
    if is_question(text) and not re.search(r"\b(make|use|add|change|set|show|switch|give)\b", t):
        return []
    for key in ("bodice", "skirt", "trousers", "drapes"):
        if re.search(r"\b%s\b" % {"bodice": "(top|bodice|blouse)", "skirt": "skirt", "trousers": "(trousers|pants)",
                                   "drapes": "(drapes|curtains?)"}[key], t) and re.search(r"\b(make|change|switch|draft|new)\b", t):
            raw.append({"action": "garment", "args": {"key": key}})
    g = raw[-1]["args"]["key"] if raw else pat["garment"]
    m = re.search(r"\bsize\s+(\d+)", t)
    if m:
        raw.append({"action": "size", "args": {"size": m.group(1)}})
    mm = _length_mm(t)
    if mm and "flare" in t and g == "skirt":
        raw.append({"action": "option", "args": {"key": "flare", "value_mm": mm}})
    elif "a-line" in t and g == "skirt":
        raw.append({"action": "option", "args": {"key": "flare", "value_mm": 60}})
    if mm and re.search(r"\b(long|length)\b", t) and g == "skirt" and "flare" not in t:
        raw.append({"action": "option", "args": {"key": "skirt_length", "value_mm": mm}})
    for w, key in _FABRIC_WORDS.items():
        if re.search(r"\b%s\b" % w, t) and (g != "drapes" or key != "velvet"):
            raw.append({"action": "fabric", "args": {"key": key}})
            break
    if g == "drapes" and "velvet" in t:
        raw.append({"action": "fabric", "args": {"key": "drapery-velvet"}})
    gm = re.search(r"(\d+(?:\.\d+)?)\s*g(?:rams?)?\s*(?:per|/)\s*m", t)
    ge = re.search(r"(\d+(?:\.\d+)?)\s*g(?:rams?)?\s*(?:weights?|each)", t)
    if gm or "chain" in t:
        raw.append({"action": "hem", "args": {"kind": "chain", "grams_per_m": float(gm.group(1)) if gm else 10}})
    elif ge:
        sp = re.search(r"every\s+(\d+(?:\.\d+)?)\s*cm", t)
        raw.append({"action": "hem", "args": {"kind": "weights", "grams_each": float(ge.group(1)),
                                               "spacing_cm": float(sp.group(1)) if sp else 10}})
    for k in list(motion.MOTIONS) + list(motion.DRAPE_MOTIONS):
        word = {"turn": "turn", "twirl": "twirl", "walk": "walk", "sway": "sway", "breeze": "breeze",
                "window": "window"}.get(k)
        if word and re.search(r"\b%s" % word, t):
            raw.append({"action": "move", "args": {"motion": k}})
            break
    if re.search(r"\b(make|print|plot)\b.*\b(files?|pattern)\b", t) and not raw:
        raw.append({"action": "files", "args": {}})
    return clean(raw, {**pat, "garment": pat["garment"]})


def answer_without_ai(question, pat):
    steps = rule_steps(question, pat)
    facts = lookup(question, 2) if is_question(question) else lookup(question, 1, strong=True)
    if steps and not is_question(question):
        text = "Here are the steps for that." + ("\n\n%s: %s" % facts[0] if facts else "")
    elif facts:
        text = "\n\n".join("%s: %s" % (t, f) for t, f in facts)
    elif steps:
        text = "Here are the steps for that."
    else:
        text = ("I could not find that in Fdesigner Studio's sewing notes. Try words like ease, seam allowance, velvet, "
                "hem weights, stabilizer, fullness, or ask for a change such as \u201cA-line with 10 cm flare in "
                "chiffon\u201d.")
    return text, steps


def ask(question, pat, use_ai=True, model=None, url=None):
    """(answer, steps, where it came from)."""
    if use_ai:
        from . import assistant
        url = url or assistant.ai_url()
        try:
            a, s, used = ask_ai(question, pat, model, url)
            if a or s:
                return a or "Here are the steps.", s, "%s %s" % (used, assistant.where(url))
        except Exception:  # noqa: BLE001
            pass
    a, s = answer_without_ai(question, pat)
    return a, s, "Fdesigner Studio's sewing notes"


def apply(pat, step):
    """Apply a step to a pattern dict. Returns a short message; 'move' and 'files' are done by the page."""
    a, c = step.action, step.args
    if a == "garment":
        pat["garment"] = c["key"]
        pat["options"] = sewing.default_options(c["key"])
    elif a == "size":
        pat["source"] = "size"
        pat["size"] = c["size"]
        if c["size"] not in pat.get("sizes", []):
            pat["sizes"] = sorted(set(pat.get("sizes", [])) | {c["size"]}, key=lambda s: float(s))
    elif a == "option":
        pat["options"][c["key"]] = c["value"]
    elif a == "seam":
        pat["sa"] = c["mm"]
    elif a in ("fabric", "hem"):
        pat.setdefault("motion", {})[a] = c
    step.done = True
    return step.label
