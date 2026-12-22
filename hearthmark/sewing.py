"""Sewing patterns: body measurements, drafted pattern pieces, grading and cutting layouts.

Everything is in millimetres. Pieces are drafted on the seam line (the line you sew); the cut line
adds the seam allowance around it. These are basic blocks (starting points): make a test garment
in cheap fabric (a toile or muslin) before cutting good fabric.

Coordinates: x to the right, y downward (down the body). Pieces that are cut on the fold have
their fold on the line x = 0 and are drawn as a half.
"""
import datetime
import json
import math
import os
import re
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon, box
from shapely.affinity import scale as _scale, translate as _translate

FORMAT = "hearthmark-pattern"

# ------------------------------------------------------------------ measurements

# key, label, how to measure
MEASURES = [
    ("height", "Height", "Standing straight, without shoes, from the floor to the top of the head."),
    ("bust", "Bust or chest", "All the way round the fullest part of the bust or chest, tape level under the arms."),
    ("waist", "Waist", "All the way round the natural waist, the narrowest part; tie a string there and let it settle."),
    ("hip", "Hip", "All the way round the fullest part of the seat, feet together."),
    ("neck", "Neck", "All the way round the base of the neck, where a shirt collar sits."),
    ("shoulder", "Shoulder length", "From the side of the neck to the shoulder bone, along the top of the shoulder."),
    ("across_back", "Across back", "Across the back from armpit crease to armpit crease, halfway between neck and underarm."),
    ("across_front", "Across front", "Across the front from armpit crease to armpit crease, above the bust."),
    ("back_length", "Back neck to waist", "From the bone at the back of the neck straight down to the waist string."),
    ("front_length", "Shoulder to waist over the bust",
     "From the side of the neck, over the fullest part of the bust, down to the waist string."),
    ("armhole_depth", "Back neck to underarm", "From the bone at the back of the neck down to the level of the armpits."),
    ("bust_span", "Bust point to bust point", "Straight across from one bust point to the other."),
    ("sleeve_length", "Sleeve length", "From the shoulder bone, over a slightly bent elbow, to the wrist bone."),
    ("upper_arm", "Upper arm", "All the way round the fullest part of the upper arm."),
    ("wrist", "Wrist", "All the way round the wrist bone."),
    ("waist_to_hip", "Waist to hip", "Down the side from the waist string to the fullest part of the hip."),
    ("waist_to_knee", "Waist to knee", "Down the side from the waist string to the middle of the knee."),
    ("waist_to_floor", "Waist to floor", "Down the side from the waist string to the floor, without shoes."),
    ("rise", "Seated rise (crotch depth)", "Sitting on a hard chair: down the side from the waist string to the seat."),
    ("knee", "Knee", "All the way round the knee."),
]
MEASURE_KEYS = [m[0] for m in MEASURES]
LABELS = {k: lab for k, lab, _ in MEASURES}
HOW = {k: how for k, _, how in MEASURES}

# Size charts. These are Fdesigner Studio's own starting points, close to common US ready-to-wear
# sizing; nobody is exactly a standard size, so a profile of real measurements is always better.
_WOMEN_BASE = dict(height=1660, bust=940, waist=760, hip=1000, neck=360, shoulder=125, across_back=345,
                   across_front=330, back_length=410, front_length=460, armhole_depth=205, bust_span=190,
                   sleeve_length=590, upper_arm=290, wrist=160, waist_to_hip=205, waist_to_knee=590,
                   waist_to_floor=1050, rise=280, knee=380)
_WOMEN_STEP = dict(height=0, bust=40, waist=40, hip=40, neck=10, shoulder=3, across_back=10, across_front=10,
                   back_length=5, front_length=8, armhole_depth=5, bust_span=6, sleeve_length=3, upper_arm=15,
                   wrist=5, waist_to_hip=2, waist_to_knee=3, waist_to_floor=5, rise=5, knee=15)
_MEN_BASE = dict(height=1780, bust=1020, waist=860, hip=1020, neck=390, shoulder=155, across_back=390,
                 across_front=370, back_length=450, front_length=450, armhole_depth=230, bust_span=200,
                 sleeve_length=640, upper_arm=320, wrist=175, waist_to_hip=200, waist_to_knee=600,
                 waist_to_floor=1080, rise=270, knee=400)
_MEN_STEP = dict(height=0, bust=51, waist=51, hip=51, neck=13, shoulder=4, across_back=13, across_front=13,
                 back_length=5, front_length=5, armhole_depth=6, bust_span=6, sleeve_length=5, upper_arm=15,
                 wrist=5, waist_to_hip=2, waist_to_knee=3, waist_to_floor=5, rise=5, knee=15)


def _chart(base, step, names, base_index):
    out = {}
    for i, n in enumerate(names):
        k = i - base_index
        out[n] = {key: base[key] + step[key] * k for key in MEASURE_KEYS}
    return out


SIZE_CHARTS = {
    "women": ("Women (US 6 to 20)", _chart(_WOMEN_BASE, _WOMEN_STEP, ["6", "8", "10", "12", "14", "16", "18", "20"], 3)),
    "men": ("Men (chest 36 to 48)", _chart(_MEN_BASE, _MEN_STEP, ["36", "38", "40", "42", "44", "46", "48"], 2)),
}


def standard_size(chart, size):
    return dict(SIZE_CHARTS[chart][1][size])


# ------------------------------------------------------------------ measurement profiles (one per person)

def profiles_folder():
    d = __import__("hearthmark.paths", fromlist=["x"]).sub("Measurements")
    os.makedirs(d, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _safe(name):
    return re.sub(r"[^\w .-]+", "", name).strip() or "Person"


def profile_path(name):
    return os.path.join(profiles_folder(), _safe(name) + ".json")


def new_profile(name, chart="women", size="12"):
    return {"format": "hearthmark-measurements", "name": name, "units": "in", "chart": chart, "size": size,
            "taken": datetime.date.today().isoformat(), "notes": "",
            "measures": standard_size(chart, size)}


def save_profile(p):
    """Measurements are personal: stored only on this computer, readable only by you."""
    path = profile_path(p["name"])
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return path


def load_profile(name_or_path):
    path = name_or_path if name_or_path.endswith(".json") else profile_path(name_or_path)
    with open(path, encoding="utf-8") as f:
        p = json.load(f)
    m = p.get("measures", {})
    base = standard_size(p.get("chart", "women"), p.get("size", "12")) if p.get("chart") in SIZE_CHARTS else {}
    for k in MEASURE_KEYS:                      # fill anything missing from the nearest size
        if not isinstance(m.get(k), (int, float)) or m[k] <= 0:
            m[k] = base.get(k, _WOMEN_BASE[k])
    p["measures"] = m
    return p


def list_profiles():
    d = profiles_folder()
    return sorted((os.path.splitext(f)[0] for f in os.listdir(d) if f.endswith(".json")), key=str.lower)


def delete_profile(name):
    os.remove(profile_path(name))


def nearest_size(measures, chart="women"):
    """The standard size closest to a person's bust, waist and hip, for a starting point."""
    best, bd = None, None
    for size, m in SIZE_CHARTS[chart][1].items():
        d = sum((measures[k] - m[k]) ** 2 for k in ("bust", "waist", "hip"))
        if bd is None or d < bd:
            best, bd = size, d
    return best


def check_measures(m):
    """Plain-language warnings for measurements that look mistyped. Returns a list of sentences."""
    out = []
    for k in MEASURE_KEYS:
        if m.get(k, 0) <= 0:
            out.append("%s is missing." % LABELS[k])
    if out:
        return out
    if not (0.55 < m["waist"] / m["hip"] < 1.25):
        out.append("Waist and hip look far apart; check both were measured all the way round.")
    if m["across_back"] > m["bust"] * 0.55:
        out.append("Across back is more than half the bust; it is measured across the back only.")
    if m["back_length"] > m["height"] * 0.35:
        out.append("Back neck to waist looks long for the height.")
    if m["armhole_depth"] >= m["back_length"]:
        out.append("Back neck to underarm must be shorter than back neck to waist.")
    if m["waist_to_knee"] >= m["waist_to_floor"]:
        out.append("Waist to knee must be shorter than waist to floor.")
    if m["rise"] >= m["waist_to_knee"]:
        out.append("Seated rise must be shorter than waist to knee.")
    return out


# ------------------------------------------------------------------ geometry helpers

def cubic(p0, p1, p2, p3, n=20):
    pts = []
    for i in range(1, n + 1):
        t = i / n
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t ** 2
        d = t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def at_distance(pts, dist):
    """The point `dist` mm along a polyline."""
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if dist <= seg and seg > 0:
            t = dist / seg
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
        dist -= seg
    return pts[-1]


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


@dataclass
class Piece:
    name: str
    outline: list                           # seam line, closed (first point not repeated)
    cut: int = 1                            # how many to cut
    on_fold: bool = False                   # the fold is the line x = 0
    grain: tuple = ((0, 0), (0, 100))
    notches: list = field(default_factory=list)      # points on the seam line
    lines: list = field(default_factory=list)        # inside lines: darts, hip line, fold lines
    marks: list = field(default_factory=list)        # drill holes, such as bust points
    sa: float = 15.0                        # seam allowance, mm
    note: str = ""
    size: str = ""
    fabric: str = "main"                    # main or lining: laid out and bought separately

    def closed_outline(self):
        """The outline with every dart closed across its mouth (the cut line bridges darts)."""
        apexes = {(round(ln[1][0], 3), round(ln[1][1], 3)) for ln in self.lines if len(ln) == 3}
        return [p for p in self.outline if (round(p[0], 3), round(p[1], 3)) not in apexes]

    def polygon(self):
        p = Polygon(self.outline)
        return p if p.is_valid else p.buffer(0)

    def cut_polygon(self):
        p = Polygon(self.closed_outline())
        p = p if p.is_valid else p.buffer(0)
        if self.sa > 0:
            p = p.buffer(self.sa, join_style=2, mitre_limit=3)
        if self.on_fold:                    # no allowance on the fold
            minx, miny, maxx, maxy = p.bounds
            p = p.intersection(box(0, miny - 1, maxx + 1, maxy + 1))
        return p

    def cut_text(self):
        if self.on_fold:
            return "Cut %d on the fold" % self.cut
        if self.cut == 2:
            return "Cut 2 (a pair: one face up, one face down)"
        return "Cut %d" % self.cut

    def to_dict(self):
        return {"name": self.name, "outline": [list(map(lambda v: round(v, 2), p)) for p in self.outline],
                "cut": self.cut, "on_fold": self.on_fold, "grain": [list(self.grain[0]), list(self.grain[1])],
                "notches": [list(n) for n in self.notches], "lines": [[list(p) for p in ln] for ln in self.lines],
                "marks": [list(m) for m in self.marks], "sa": self.sa, "note": self.note, "size": self.size,
                "fabric": self.fabric}


# ------------------------------------------------------------------ drafting

def _bodice(m, o):
    ease = o.get("bust_ease", 80)
    B = (m["bust"] + ease) / 4
    Wq = (m["waist"] + o.get("waist_ease", 30)) / 4
    nw = m["neck"] / 6 + 5
    L = m["shoulder"]

    # ---- back
    rise = 20
    under = m["armhole_depth"]
    wy = m["back_length"]
    Wb = B - 5
    drop = 0.36 * L
    snp = (nw, -rise)
    sp = (nw + math.sqrt(max(L * L - drop * drop, 1)), -rise + drop)
    ab = (m["across_back"] / 2, (sp[1] + under) / 2)
    ua = (Wb, under)
    S = Wb - Wq
    side_in = min(max(S * 0.4, 0), 25)
    dart = min(max(S - side_in, 0), 40)
    side_in = max(S - dart, 0) if S > 0 else 0
    ws = (Wb - side_in, wy)
    dc = 0.45 * Wb
    apex = (dc, under + 25)
    neck = cubic((0, 0), (nw * 0.5, 0), (nw * 0.9, -rise * 0.4), snp, 10)
    arm1 = cubic(sp, _lerp(sp, ab, 0.4), (ab[0], ab[1] - 30), ab, 12)
    arm2 = cubic(ab, (ab[0], ab[1] + 0.5 * (ua[1] - ab[1])), (ua[0] - 0.6 * (ua[0] - ab[0]), ua[1]), ua, 14)
    back_arm = [sp] + arm1 + arm2[:]
    out = [(0, 0)] + neck + [sp] + arm1 + arm2 + [ws]
    if dart > 0:
        out += [(dc + dart / 2, wy), apex, (dc - dart / 2, wy)]
    out += [(0, wy)]
    back = Piece("Bodice back", _dedupe(out), 1, True, ((Wb * 0.3, under * 0.6), (Wb * 0.3, wy - 30)),
                 notches=[ab, (ab[0] + 4, ab[1] + 8)], lines=[[(dc + dart / 2, wy), apex, (dc - dart / 2, wy)]] if dart else [])

    # ---- front
    dropf = 0.42 * L
    snpf = (nw, 0)
    spf = (nw + math.sqrt(max(L * L - dropf * dropf, 1)), dropf)
    nd = nw + 10
    fy = m["front_length"]
    sb = wy - under                                   # back side seam length
    extra = m["front_length"] - (m["back_length"] + rise)
    fd = min(max(extra - 10, 0), 70)                  # side bust dart
    Wf = B + 5
    uaf = (Wf, fy - sb - fd)
    af = (m["across_front"] / 2, (spf[1] + uaf[1]) / 2)
    bp = (m["bust_span"] / 2, max(uaf[1] + 20, fy * 0.55))
    Sf = Wf - Wq
    dart_f = min(max(Sf - side_in, 0), 50)
    wsf = (Wf - side_in, fy)
    d1 = (_lerp(uaf, wsf, 50 / max(sb + fd, 1)))
    d2 = (_lerp(uaf, wsf, (50 + fd) / max(sb + fd, 1)))
    side_apex = (bp[0] + 25, bp[1])
    w_apex = (bp[0], bp[1] + 25)
    out = [(0, nd), (0, fy)]
    if dart_f > 0:
        out += [(bp[0] - dart_f / 2, fy), w_apex, (bp[0] + dart_f / 2, fy)]
    out += [wsf]
    if fd > 0:
        out += [d2, side_apex, d1]
    farm1 = cubic(uaf, (uaf[0] - 0.6 * (uaf[0] - af[0]), uaf[1]), (af[0], af[1] + 0.5 * (uaf[1] - af[1])), af, 14)
    farm2 = cubic(af, (af[0], af[1] - 30), _lerp(af, spf, 0.6), spf, 12)
    out += [uaf] + farm1 + farm2 + [snpf]
    out += cubic(snpf, (nw * 0.95, nd * 0.5), (nw * 0.45, nd), (0, nd), 10)[:-1]
    lines = []
    if dart_f > 0:
        lines.append([(bp[0] - dart_f / 2, fy), w_apex, (bp[0] + dart_f / 2, fy)])
    if fd > 0:
        lines.append([d2, side_apex, d1])
    front = Piece("Bodice front", _dedupe(out), 1, True, ((Wf * 0.22, uaf[1] - 60), (Wf * 0.22, fy - 40)),
                  notches=[af], lines=lines, marks=[bp])
    front_arm = [uaf] + farm1 + farm2

    # ---- sleeve: cap height found so the cap is the armhole plus a little ease
    ah_back = length(arm1 + arm2) + math.dist(sp, arm1[0])
    ah_front = length(front_arm)
    target = ah_back + ah_front + o.get("cap_ease", 15)
    bw = m["upper_arm"] + o.get("arm_ease", 50)
    ww = m["wrist"] + o.get("wrist_ease", 60)
    sl = m["sleeve_length"]

    def cap(h):
        back_c = cubic((-bw / 2, h), (-bw / 2 + bw * 0.25, h), (-bw * 0.22, 0), (0, 0), 16)
        front_c = cubic((0, 0), (bw * 0.22, 0), (bw / 2 - bw * 0.25, h), (bw / 2, h), 16)
        return [(-bw / 2, h)] + back_c, front_c

    lo, hi = 20.0, target / 2
    for _ in range(40):
        h = (lo + hi) / 2
        bc, fc = cap(h)
        if length(bc) + length([(0, 0)] + fc) < target:
            lo = h
        else:
            hi = h
    h = (lo + hi) / 2
    bc, fc = cap(h)
    out = bc + fc + [(ww / 2, h + sl - 0), (-ww / 2, h + sl)]
    # notches matched to the armhole: measured from the underarm
    f_notch_d = length(farm1)                         # underarm to the front across point
    b_notch_d = length(arm2)
    fc_full = [(0, 0)] + fc
    sn_f = at_distance(list(reversed(fc_full)), f_notch_d + o.get("cap_ease", 15) * 0.3)
    sn_b = at_distance(bc, b_notch_d + o.get("cap_ease", 15) * 0.3)
    sn_b2 = at_distance(bc, b_notch_d + o.get("cap_ease", 15) * 0.3 + 10)
    sleeve = Piece("Sleeve", _dedupe(out), 2, False, ((0, h * 0.6), (0, h + sl - 60)),
                   notches=[(0, 0), sn_f, sn_b, sn_b2], lines=[[(-bw / 2, h), (bw / 2, h)]],
                   note="Single notch = front, double notch = back. Top notch meets the shoulder seam.")
    pieces = [front, back]
    if o.get("sleeves", True):
        pieces.append(sleeve)
    return pieces


def _skirt(m, o):
    hipq = (m["hip"] + o.get("hip_ease", 40)) / 4
    wq = (m["waist"] + 10) / 4
    hy = m["waist_to_hip"]
    L = o.get("skirt_length") or m["waist_to_knee"]
    flare = o.get("flare", 0)
    S = hipq - wq
    side_in = min(max(S * 0.5, 0), 30)
    pieces = []
    for name, darts, dart_len, cb_drop, fold in (("Skirt front", 1, 90, 0, True), ("Skirt back", 2, 140, 10, False)):
        rest = max(S - side_in, 0)
        out = [(0, cb_drop)]
        lines = []
        if rest > 0:
            per = rest / darts
            centres = [hipq * (0.35 + 0.25 * i) for i in range(darts)]
            for c in centres:
                a = (c, cb_drop + dart_len)
                out += [(c - per / 2, cb_drop), a, (c + per / 2, cb_drop)]
                lines.append([(c - per / 2, cb_drop), a, (c + per / 2, cb_drop)])
        top = (hipq - side_in, -10)
        out += [top] + cubic(top, (hipq - side_in * 0.2, hy * 0.35), (hipq, hy * 0.7), (hipq, hy), 12)
        out += [(hipq + flare, L), (0, L)]
        p = Piece(name, _dedupe(out), 1 if fold else 2, fold, ((hipq * 0.5, hy + 20), (hipq * 0.5, L - 40)),
                  notches=[(hipq, hy)], lines=lines + [[(0, hy), (hipq, hy)]])
        if not fold:                            # back: mirror so the centre back is the seam at x=0
            p.note = "Leave the top of the centre back seam open for the zip."
        pieces.append(p)
    pieces.append(_waistband(m))
    return pieces


def _waistband(m, width=35):
    """Cut along the grain: drawn upright so it lies down the length of the fabric like the rest."""
    w = m["waist"] + 10 + 40
    return Piece("Waistband", [(0, 0), (width * 2, 0), (width * 2, w), (0, w)], 1, False,
                 ((width * 0.5, w * 0.15), (width * 0.5, w * 0.85)), notches=[(0, w / 2), (width * 2, w / 2)],
                 lines=[[(width, 0), (width, w)]], note="Fold along the middle line. 40 mm overlap for the fastening.")


def _trousers(m, o):
    H = m["hip"] + o.get("hip_ease", 40)
    rise = m["rise"] + o.get("rise_ease", 10)
    hy = m["waist_to_hip"]
    ky = m["waist_to_knee"]
    L = o.get("trouser_length") or m["waist_to_floor"] - 30
    hem = o.get("leg_width", max(m["knee"] + 60, 0.42 * H))
    pieces = []
    for name, fw, ext, cb_top, crotch_drop, hem_q, wq in (
            ("Trousers front", H / 4 - 10, H / 16, (H / 4 - 20, 0), 0, hem / 4 - 10, (m["waist"] + 10) / 4 - 5),
            ("Trousers back", H / 4 + 10, H / 8 - 10, (H / 4 - 20, -25), 10, hem / 4 + 10, (m["waist"] + 10) / 4 + 5)):
        cp = (fw + ext, rise + crotch_drop)
        c = (fw + ext) / 2
        kh = hem_q + 10
        span = cb_top[0]
        S = span - wq
        side_in = min(max(S * 0.5, 0), 25)
        dart = max(S - side_in, 0)
        ws = (side_in, cb_top[1] * 0.3)
        out = [cb_top]
        lines = []
        if dart > 0:
            dc = c if name.endswith("front") else (span + side_in) / 2
            dl = 90 if name.endswith("front") else 120
            ytop = cb_top[1] * (0.3 + 0.7 * (dc - side_in) / max(span - side_in, 1))
            out += [(dc + dart / 2, ytop), (dc, ytop + dl), (dc - dart / 2, ytop)]
            lines.append([(dc + dart / 2, ytop), (dc, ytop + dl), (dc - dart / 2, ytop)])
        out += [ws] + cubic(ws, (side_in * 0.3, hy * 0.4), (0, hy * 0.7), (0, hy), 10)
        out += [(c - kh, ky), (c - hem_q, L), (c + hem_q, L), (c + kh, ky)]
        out += cubic((c + kh, ky), (c + kh, ky - (ky - cp[1]) * 0.45), (cp[0] - 8, cp[1] + (ky - cp[1]) * 0.25), cp, 12)
        out += cubic(cp, (fw + ext * 0.35, cp[1]), (fw, cp[1] - (cp[1] - hy) * 0.5), (fw, hy), 14)
        pieces.append(Piece(name, _dedupe(out), 2, False, ((c, hy + 30), (c, L - 60)),
                            notches=[(0, hy), (c + kh, ky), (c - kh, ky)],
                            lines=lines + [[(0, hy), (fw, hy)], [(c - kh, ky), (c + kh, ky)]],
                            note="The grain line is the crease line."))
    pieces.append(_waistband(m))
    return pieces


def _drapes(m, o):
    fabric = o.get("fabric_width", 1400)
    width = o.get("finished_width", 1200) * o.get("fullness", 2.0)
    drop = o.get("drop", 2200)
    side, header, hem = 80, 200, 200                  # double-turned hems, included in the piece
    cut_w = width + 2 * side
    cut_l = drop + header + hem
    usable = fabric - 30
    widths = max(1, math.ceil(cut_w / usable))
    pw = cut_w / widths                               # each fabric width, joined with 15 mm seams
    panels = int(o.get("panels", 2))
    lines = [[(0, header), (pw, header)], [(0, cut_l - hem), (pw, cut_l - hem)]]
    note = "Allowances are included: %d mm double hems at the sides, %d mm header and %d mm hem." % (
        side // 2, header // 2, hem // 2)
    if widths > 1:
        note += " Each panel is %d fabric widths joined side by side (15 mm seams)." % widths
        pw += 30 * (widths - 1) / widths
    name = "Drape panel" + (" (one fabric width)" if widths > 1 else "")
    pieces = [Piece(name, [(0, 0), (pw, 0), (pw, cut_l), (0, cut_l)], panels * widths, False,
                    ((pw * 0.5, 200), (pw * 0.5, cut_l - 300)), lines=lines, sa=0, note=note)]
    if o.get("lining", True):
        lw, ll = pw - 80 / widths, drop + header // 2 + hem // 2 - 50
        pieces.append(Piece("Drape lining" + (" (one fabric width)" if widths > 1 else ""),
                            [(0, 0), (lw, 0), (lw, ll), (0, ll)], panels * widths, False,
                            ((lw * 0.5, 200), (lw * 0.5, ll - 300)), sa=0, fabric="lining",
                            note="Lining sits 25 mm above the finished hem."))
    tb = o.get("tieback_length", 600)
    pieces.append(Piece("Tie-back", [(0, 0), (tb + 40, 0), (tb + 40, 220), (0, 220)], panels * 2, False,
                        ((60, 110), (tb - 20, 110)), lines=[[(0, 110), (tb + 40, 110)]], sa=0,
                        note="Two layers per tie-back; seam allowance 10 mm included. Fold on the middle line."))
    return pieces


def _dedupe(pts):
    out = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 0.05:
            out.append((float(p[0]), float(p[1])))
    if len(out) > 1 and math.dist(out[0], out[-1]) < 0.05:
        out.pop()
    return out


def _imported(m, o):
    from . import garmentcode
    return garmentcode.pieces(m, o)


GARMENTS = {
    "bodice": ("Fitted top (bodice and sleeve)", _bodice),
    "skirt": ("Straight or A-line skirt", _skirt),
    "trousers": ("Trousers", _trousers),
    "drapes": ("Drapes (panels, lining, tie-backs)", _drapes),
    "imported": ("Imported pattern (GarmentCode)", _imported),
}

# option key, label, default, min, max, unit ("mm" lengths, "x" multiplier, "n" count, "bool")
OPTIONS = {
    "imported": [],
    "bodice": [("bust_ease", "Room at the bust", 80, 0, 250, "mm"), ("waist_ease", "Room at the waist", 30, 0, 200, "mm"),
               ("cap_ease", "Sleeve cap ease", 15, 0, 40, "mm"), ("arm_ease", "Room at the upper arm", 50, 20, 150, "mm"),
               ("sleeves", "Sleeves", True, 0, 1, "bool")],
    "skirt": [("hip_ease", "Room at the hip", 40, 0, 200, "mm"), ("skirt_length", "Length (0 = to the knee)", 0, 0, 1300, "mm"),
              ("flare", "Flare at the hem, each side", 0, 0, 400, "mm")],
    "trousers": [("hip_ease", "Room at the hip", 40, 0, 200, "mm"), ("rise_ease", "Room in the rise", 10, 0, 50, "mm"),
                 ("leg_width", "Hem all the way round", 440, 300, 800, "mm")],
    "drapes": [("finished_width", "Finished width of one panel", 1200, 300, 4000, "mm"),
               ("drop", "Finished length (drop)", 2200, 300, 4000, "mm"), ("fullness", "Fullness", 2.0, 1.0, 3.0, "x"),
               ("panels", "Number of panels", 2, 1, 12, "n"), ("tieback_length", "Tie-back length", 600, 300, 1200, "mm"),
               ("lining", "Lining", True, 0, 1, "bool")],
}


def default_options(garment):
    return {k: d for k, _l, d, *_ in OPTIONS[garment]}


def draft(garment, measures, options=None, sa=15.0, size=""):
    o = default_options(garment)
    o.update(options or {})
    pieces = GARMENTS[garment][1](measures, o)
    for p in pieces:
        if p.sa:                                       # drapery keeps its own (included) allowances
            p.sa = sa
        p.size = size
    return pieces


# ------------------------------------------------------------------ the pattern document

def new_pattern(name, garment="bodice"):
    return {"format": FORMAT, "version": 1, "name": name, "garment": garment, "options": default_options(garment),
            "sa": 15.0, "source": "size", "chart": "women", "size": "12", "sizes": ["12"], "profile": "",
            "measures": None, "fabric_width": 1500, "roll_width": 914, "paper": "letter", "nap": False}


def save_pattern(path, pat):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(pat, f, indent=1)
    os.replace(tmp, path)


def load_pattern(path):
    with open(path, encoding="utf-8") as f:
        pat = json.load(f)
    if pat.get("format") != FORMAT:
        raise ValueError("Not a Fdesigner Studio sewing pattern.")
    base = new_pattern(pat.get("name", "Pattern"), pat.get("garment", "bodice"))
    base.update(pat)
    o = default_options(base["garment"])
    o.update(base.get("options") or {})
    base["options"] = o
    return base


def measures_for(pat, size=None):
    """(measures, label) for the pattern: a person's profile, or a standard size."""
    if pat.get("source") == "profile" and pat.get("profile"):
        if pat.get("measures"):
            return pat["measures"], pat["profile"]
        p = load_profile(pat["profile"])
        return p["measures"], p["name"]
    s = size or pat.get("size") or "12"
    return standard_size(pat.get("chart", "women"), s), "size " + s


def pieces_for(pat, size=None):
    m, label = measures_for(pat, size)
    if pat["garment"] == "drapes":
        o = dict(pat["options"])
        o["fabric_width"] = pat.get("fabric_width", 1500)
    else:
        o = pat["options"]
    return draft(pat["garment"], m, o, pat.get("sa", 15), label)


def graded(pat):
    """{size label: pieces} for every chosen standard size (grading)."""
    out = {}
    for s in pat.get("sizes") or [pat.get("size", "12")]:
        if s in SIZE_CHARTS[pat.get("chart", "women")][1]:
            out[s] = draft(pat["garment"], standard_size(pat["chart"], s), pat["options"], pat.get("sa", 15), "size " + s)
    return out


# ------------------------------------------------------------------ layout

@dataclass
class Placed:
    piece: Piece
    mirror: bool          # flipped left to right
    unfold: bool          # an on-fold piece opened out to its full width
    dx: float
    dy: float

    def transform(self, pts):
        out = []
        for x, y in pts:
            if self.mirror:
                x = -x
            out.append((x + self.dx, y + self.dy))
        return out


def _shape(piece, unfold, mirror):
    p = piece.cut_polygon()
    if unfold:
        p = p.union(_scale(p, xfact=-1, yfact=1, origin=(0, 0)))
    if mirror:
        p = _scale(p, xfact=-1, yfact=1, origin=(0, 0))
    return p


def layout(pieces, width, gap=10, for_cutting=True):
    """Shelf layout with every grain line running down the length (along the selvage or the roll).
    for_cutting: unfold on-fold pieces and repeat each piece as many times as it is cut (a
    cutting layout on single-layer fabric). Otherwise one of each piece (a pattern sheet).
    Returns (placements, used length in mm, [names wider than the width])."""
    items = []
    for pc in pieces:
        if for_cutting:
            n = 1 if pc.on_fold else pc.cut
            for i in range(n):
                items.append((pc, i % 2 == 1, pc.on_fold))
        else:
            items.append((pc, False, False))
    shapes = []
    for pc, mirror, unfold in items:
        s = _shape(pc, unfold, mirror)
        minx, miny, maxx, maxy = s.bounds
        shapes.append((pc, mirror, unfold, minx, miny, maxx - minx, maxy - miny))
    shapes.sort(key=lambda t: -t[6])
    placed, too_wide = [], []
    x = y = row_h = 0.0
    for pc, mirror, unfold, minx, miny, w, h in shapes:
        if w > width:
            too_wide.append(pc.name)
        if x > 0 and x + w > width:
            x, y, row_h = 0.0, y + row_h + gap, 0.0
        placed.append(Placed(pc, mirror, unfold, x - minx, y - miny))
        x += w + gap
        row_h = max(row_h, h)
    return placed, y + row_h, sorted(set(too_wide))


def fabric_needed(pieces, fabric_width):
    """Length of fabric to buy, in mm (rounded up to the next 10 cm), and the layout."""
    placed, used, wide = layout(pieces, fabric_width)
    return math.ceil((used + 50) / 100) * 100, placed, wide


# ------------------------------------------------------------------ drawings (shared by every output)

@dataclass
class Drawing:
    width: float
    height: float
    paths: list = field(default_factory=list)       # (pen, [points], closed); pen: cut seam inner grain notch
    texts: list = field(default_factory=list)       # (x, y, size_mm, text)
    colors: dict = field(default_factory=dict)      # path index -> "#rrggbb" (graded nests)


PEN_NUMBERS = {"cut": 1, "seam": 2, "inner": 2, "grain": 3, "notch": 1, "text": 3}


def _ring(poly):
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    return list(poly.exterior.coords)[:-1]


def _piece_paths(pl, color=None, labels=True):
    pc = pl.piece
    paths, texts = [], []
    shape = _shape(pc, pl.unfold, pl.mirror)
    cut = [(x + pl.dx, y + pl.dy) for x, y in _ring(shape)]
    paths.append(("cut", cut, True))
    halves = [False, True] if pl.unfold else [pl.mirror]
    for flip in halves:
        sub = Placed(pc, flip, False, pl.dx, pl.dy)
        if pc.sa > 0:
            seam = sub.transform(pc.outline)
            if pc.on_fold and not pl.unfold:
                paths.append(("seam", seam, True))
            else:
                paths.append(("seam", seam, True))
        for ln in pc.lines:
            paths.append(("inner", sub.transform(ln), False))
        # notches: a short cut into the allowance, square to the edge
        c = Polygon(pc.outline)
        for n in pc.notches:
            ring = LineString(list(c.exterior.coords))
            p = ring.interpolate(ring.project(Point(n)))
            q = ring.interpolate(ring.project(Point(n)) + 1)
            dx, dy = q.x - p.x, q.y - p.y
            d = math.hypot(dx, dy) or 1
            nx, ny = dy / d, -dx / d
            if c.contains(Point(p.x + nx * 2, p.y + ny * 2)):
                nx, ny = -nx, -ny
            ln = max(pc.sa, 6) if pc.sa else 6
            a, b = (p.x, p.y), (p.x + nx * ln * (1 if pc.sa else -1), p.y + ny * ln * (1 if pc.sa else -1))
            paths.append(("notch", sub.transform([a, b]), False))
        for mx, my in pc.marks:
            r = 3
            paths.append(("inner", sub.transform([(mx - r, my), (mx + r, my)]), False))
            paths.append(("inner", sub.transform([(mx, my - r), (mx, my + r)]), False))
    # grain line with arrow heads (on the first half)
    sub = Placed(pc, pl.mirror if not pl.unfold else False, False, pl.dx, pl.dy)
    (gx1, gy1), (gx2, gy2) = pc.grain
    g = sub.transform([(gx1, gy1), (gx2, gy2)])
    paths.append(("grain", g, False))
    gl = math.dist(g[0], g[1]) or 1
    ux, uy = (g[1][0] - g[0][0]) / gl, (g[1][1] - g[0][1]) / gl
    for (x, y), s in ((g[0], 1), (g[1], -1)):
        bx, by = x + ux * 12 * s, y + uy * 12 * s
        paths.append(("grain", [(bx - uy * 6, by + ux * 6), (x, y), (bx + uy * 6, by - ux * 6)], False))
    if pc.on_fold and not pl.unfold:
        fx = pl.dx
        miny = min(p[1] for p in pc.outline) + pl.dy
        maxy = max(p[1] for p in pc.outline) + pl.dy
        paths.append(("grain", [(fx + 25, miny + 40), (fx + 6, miny + 40)], False))
        paths.append(("grain", [(fx + 25, maxy - 40), (fx + 6, maxy - 40)], False))
        texts.append((fx + 8, (miny + maxy) / 2 + 40, 5, "PLACE ON FOLD"))
    if labels:
        rp = shape.representative_point()
        cx, cy = rp.x + pl.dx, rp.y + pl.dy
        cx = (g[0][0] + g[1][0]) / 2 + 8
        cy = (g[0][1] + g[1][1]) / 2 - 20
        size = 7 if pc.cut_polygon().area > 40000 else 4.5
        texts.append((cx, cy, size, pc.name.upper()))
        texts.append((cx, cy + size * 1.6, size * 0.7, pc.size))
        texts.append((cx, cy + size * 2.8, size * 0.7, pc.cut_text() + ("" if not pl.unfold else " (shown opened out)")))
        if pc.sa:
            texts.append((cx, cy + size * 4.0, size * 0.6, "Seam allowance %g mm included" % pc.sa))
    return paths, texts


def drawing_for(placed, width, height, title="", margin=15):
    d = Drawing(width + 2 * margin, height + 2 * margin + 20)
    for pl in placed:
        pl2 = Placed(pl.piece, pl.mirror, pl.unfold, pl.dx + margin, pl.dy + margin + 20)
        paths, texts = _piece_paths(pl2)
        d.paths += paths
        d.texts += texts
    if title:
        d.texts.append((margin, margin + 6, 6, title))
    return d


SIZE_COLORS = ["#b0213b", "#1f5fa8", "#2e7d32", "#c77700", "#6a1b9a", "#00838f", "#5d4037", "#ad1457"]


def nest_drawing(grades, title="", gap=25, margin=15):
    """Every size of every piece on top of each other (a graded nest), one colour per size."""
    sizes = list(grades)
    names = [p.name for p in grades[sizes[0]]]
    d = Drawing(0, 0)
    x = margin
    max_h = 0
    for i, name in enumerate(names):
        polys = [grades[s][i].cut_polygon() for s in sizes]
        minx = min(p.bounds[0] for p in polys)
        miny = min(p.bounds[1] for p in polys)
        maxx = max(p.bounds[2] for p in polys)
        maxy = max(p.bounds[3] for p in polys)
        for k, s in enumerate(sizes):
            pc = grades[s][i]
            pl = Placed(pc, False, False, x - minx, margin + 30 - miny)
            paths, texts = _piece_paths(pl, labels=(k == 0))
            for pen, pts, closed in paths:
                if pen in ("cut", "seam", "notch") or k == 0:
                    d.colors[len(d.paths)] = SIZE_COLORS[k % len(SIZE_COLORS)]
                    d.paths.append((pen, pts, closed))
            if k == 0:
                d.texts += [(tx, ty, sz, t) for tx, ty, sz, t in texts if not t.startswith("size")]
        x += (maxx - minx) + gap
        max_h = max(max_h, maxy - miny)
    d.width = x - gap + margin
    d.height = max_h + 2 * margin + 40
    d.texts.append((margin, margin + 8, 6, title or "All sizes"))
    lx = margin + 8 * max(len(title or "All sizes"), 9) * 0.55 + 10
    for k, s in enumerate(sizes):
        d.colors[len(d.paths)] = SIZE_COLORS[k % len(SIZE_COLORS)]
        d.paths.append(("cut", [(lx, margin + 6), (lx + 20, margin + 6)], False))
        d.texts.append((lx + 24, margin + 8, 5, "size " + s))
        lx += 60
    d.legend = [(SIZE_COLORS[k % len(SIZE_COLORS)], "size " + s) for k, s in enumerate(sizes)]
    return d


# ------------------------------------------------------------------ writers

DASH = {"seam": "6 3", "inner": "2 2"}


def to_svg(d):
    w, h = d.width, d.height
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">' % (w, h, w, h),
           '<rect width="100%" height="100%" fill="white"/>']
    for i, (pen, pts, closed) in enumerate(d.paths):
        col = d.colors.get(i, "#000000" if pen in ("cut", "notch") else "#444444")
        sw = 0.5 if pen == "cut" else 0.3
        dash = ' stroke-dasharray="%s"' % DASH[pen] if pen in DASH else ""
        tag = "polygon" if closed else "polyline"
        out.append('<%s points="%s" fill="none" stroke="%s" stroke-width="%s"%s/>' % (
            tag, " ".join("%.2f,%.2f" % p for p in pts), col, sw, dash))
    for x, y, s, t in d.texts:
        out.append('<text x="%.2f" y="%.2f" font-family="DejaVu Sans, sans-serif" font-size="%.2f">%s</text>' % (
            x, y, s, _xml(t)))
    out.append("</svg>")
    return "\n".join(out)


def _xml(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _pdf_draw(c, d, ox=0.0, oy=0.0):
    """Draw in millimetres with y downward. ox, oy: the drawing point at the page's top-left."""
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    for i, (pen, pts, closed) in enumerate(d.paths):
        col = d.colors.get(i, "#000000" if pen in ("cut", "notch") else "#444444")
        c.setStrokeColor(HexColor(col))
        c.setLineWidth(0.5 * mm if pen == "cut" else 0.3 * mm)
        c.setDash(*([[6 * mm, 3 * mm]] if pen == "seam" else [[2 * mm, 2 * mm]] if pen == "inner" else [[]]))
        p = c.beginPath()
        x0, y0 = pts[0]
        p.moveTo((x0 - ox) * mm, -(y0 - oy) * mm)
        for x, y in pts[1:]:
            p.lineTo((x - ox) * mm, -(y - oy) * mm)
        if closed:
            p.close()
        c.drawPath(p, stroke=1, fill=0)
    c.setDash([])
    c.setFillColor(HexColor("#000000"))
    for x, y, s, t in d.texts:
        c.setFont("Helvetica", s * mm * 1.0)
        c.drawString((x - ox) * mm, -(y - oy) * mm, t)


def to_pdf(d, path):
    """One page the size of the whole pattern, at true scale: for a plotter or a print shop."""
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    c = canvas.Canvas(path, pagesize=(d.width * mm, d.height * mm))
    c.translate(0, d.height * mm)
    _pdf_draw(c, d)
    c.showPage()
    c.save()


PAPERS = {"letter": (215.9, 279.4, "US Letter"), "a4": (210.0, 297.0, "A4"),
          "legal": (215.9, 355.6, "US Legal"), "a3": (297.0, 420.0, "A3"), "tabloid": (279.4, 431.8, "Tabloid")}


def to_tiled_pdf(d, path, paper="letter", margin=10.0, overlap=10.0):
    """The pattern split over home-printer pages, at true scale. Page 1 has test squares
    (10 cm and 4 inches) to check the printer did not shrink it: print at 100 % / Actual size.
    Pages are labelled by row letter and column number with marks for taping them together."""
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    pw, ph, pname = PAPERS[paper]
    uw, uh = pw - 2 * margin, ph - 2 * margin
    sw, sh = uw - overlap, uh - overlap
    cols = max(1, math.ceil((d.width - overlap) / sw))
    rows = max(1, math.ceil((d.height - overlap) / sh))
    c = canvas.Canvas(path, pagesize=(pw * mm, ph * mm))
    # cover page: instructions and test squares
    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin * mm, (ph - margin - 8) * mm, "Print at 100 % (Actual size). Do not use Fit to page.")
    c.setFont("Helvetica", 10)
    lines = ["Measure both squares. If they are not exactly 10 cm and 4 inches, check the printer settings.",
             "%d pages: %d rows (A, B, ...) by %d columns (1, 2, ...). Paper: %s." % (rows * cols, rows, cols, pname),
             "Trim each page along one edge, line up the crosses, and tape the pages together in order."]
    for i, t in enumerate(lines):
        c.drawString(margin * mm, (ph - margin - 18 - i * 6) * mm, t)
    c.setLineWidth(0.4 * mm)
    c.rect(margin * mm, (ph - margin - 130) * mm, 100 * mm, 100 * mm)
    c.drawString((margin + 2) * mm, (ph - margin - 125) * mm, "10 cm")
    c.rect((margin + 110) * mm, (ph - margin - 131.6) * mm, 101.6 * mm, 101.6 * mm) if pw > 230 else \
        c.rect(margin * mm, (ph - margin - 240) * mm, 101.6 * mm, 101.6 * mm)
    c.drawString((margin + (112 if pw > 230 else 2)) * mm, (ph - margin - (126.6 if pw > 230 else 235)) * mm, "4 inches")
    # page map
    mx, my = margin + 110, ph - margin - 40
    if pw <= 230:
        mx = margin + 110
    cell = min(8, 80 / max(cols, rows))
    c.setFont("Helvetica", 6)
    for r in range(rows):
        for k in range(cols):
            c.rect((mx + k * cell) * mm, (my - (r + 1) * cell) * mm, cell * mm, cell * mm)
            c.drawString((mx + k * cell + 1) * mm, (my - (r + 1) * cell + 1.5) * mm, "%s%d" % (_row(r), k + 1))
    c.showPage()
    for r in range(rows):
        for k in range(cols):
            ox, oy = k * sw, r * sh
            c.saveState()
            p = c.beginPath()
            p.rect(margin * mm, margin * mm, uw * mm, uh * mm)
            c.clipPath(p, stroke=0, fill=0)
            c.translate(margin * mm, (ph - margin) * mm)
            _pdf_draw(c, d, ox, oy)
            c.restoreState()
            c.setLineWidth(0.2 * mm)
            c.setDash([1 * mm, 1 * mm])
            c.rect(margin * mm, margin * mm, uw * mm, uh * mm)
            c.setDash([])
            # crosses in the overlap, to line pages up
            for cx, cy in ((margin + sw, ph - margin - 20), (margin + sw, margin + 20),
                           (margin + 20, margin + overlap / 2), (margin + uw - 20, margin + overlap / 2)):
                c.line((cx - 4) * mm, cy * mm, (cx + 4) * mm, cy * mm)
                c.line(cx * mm, (cy - 4) * mm, cx * mm, (cy + 4) * mm)
            c.setFont("Helvetica-Bold", 9)
            c.drawString((margin + 2) * mm, (margin - 6) * mm, "%s%d   (row %s, column %d)" % (_row(r), k + 1, _row(r), k + 1))
            c.showPage()
    c.save()
    return rows * cols + 1


def _row(r):
    s = ""
    r += 1
    while r:
        r, rem = divmod(r - 1, 26)
        s = chr(65 + rem) + s
    return s


def to_hpgl(d, cut_only=False, units_per_mm=40):
    """HP-GL for pen plotters and cutting plotters. Pen 1 cut lines, pen 2 seam and inside lines,
    pen 3 grain lines and labels. cut_only: only the cut lines and notches, for a cutter."""
    h = d.height
    out = ["IN;", "IP;", "DT\x03;"]
    for pen in ([1] if cut_only else [1, 2, 3]):
        out.append("SP%d;" % pen)
        for kind, pts, closed in d.paths:
            if PEN_NUMBERS[kind] != pen or (cut_only and kind not in ("cut", "notch")):
                continue
            if cut_only and kind == "notch":
                pass
            seq = pts + [pts[0]] if closed else pts
            xy = [(round(x * units_per_mm), round((h - y) * units_per_mm)) for x, y in seq]
            out.append("PU%d,%d;" % xy[0])
            out.append("PD" + ",".join("%d,%d" % p for p in xy[1:]) + ";")
        if pen == 3 and not cut_only:
            for x, y, s, t in d.texts:
                t = re.sub(r"[^\x20-\x7e]", "", t)
                out.append("SI%.3f,%.3f;" % (s * 0.06, s * 0.09))
                out.append("PU%d,%d;" % (round(x * units_per_mm), round((h - y) * units_per_mm)))
                out.append("LB%s\x03" % t)
    out += ["PU;", "SP0;", "IN;"]
    return "\n".join(out) + "\n"


def to_dxf(placed):
    """A DXF (R12) in the AAMA pattern style that pattern programs read: one block per piece,
    layer 1 cut line, 14 sewing line, 8 inside lines, 7 grain line, 4 notches, 15 text. Millimetres."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
           "0", "SECTION", "2", "BLOCKS"]
    inserts = []
    for i, pl in enumerate(placed):
        name = re.sub(r"[^A-Za-z0-9_]", "_", "%s_%s_%d" % (pl.piece.name, pl.piece.size, i + 1))
        out += ["0", "BLOCK", "8", "0", "2", name, "70", "0", "10", "0.0", "20", "0.0", "30", "0.0", "3", name]
        local = Placed(pl.piece, pl.mirror, pl.unfold, 0, 0)
        paths, texts = _piece_paths(local)
        layer = {"cut": "1", "seam": "14", "inner": "8", "grain": "7", "notch": "4"}
        for kind, pts, closed in paths:
            out += ["0", "POLYLINE", "8", layer[kind], "66", "1", "70", "1" if closed else "0"]
            for x, y in pts:
                out += ["0", "VERTEX", "8", layer[kind], "10", "%.3f" % x, "20", "%.3f" % -y]
            out += ["0", "SEQEND", "8", layer[kind]]
        for x, y, s, t in texts:
            out += ["0", "TEXT", "8", "15", "10", "%.3f" % x, "20", "%.3f" % -y, "40", "%.2f" % s, "1", t]
        out += ["0", "ENDBLK", "8", "0"]
        inserts.append((name, pl.dx, pl.dy))
    out += ["0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for name, x, y in inserts:
        out += ["0", "INSERT", "8", "0", "2", name, "10", "%.3f" % x, "20", "%.3f" % -y]
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\r\n".join(out) + "\r\n"


def to_png(d, px_per_mm=2.0):
    from PIL import Image, ImageDraw
    from .render import _font
    w, h = max(1, int(d.width * px_per_mm)), max(1, int(d.height * px_per_mm))
    img = Image.new("RGB", (w, h), "white")
    dr = ImageDraw.Draw(img)
    for i, (pen, pts, closed) in enumerate(d.paths):
        col = d.colors.get(i, "#000000" if pen in ("cut", "notch") else "#666666")
        seq = [(x * px_per_mm, y * px_per_mm) for x, y in pts]
        if closed:
            seq.append(seq[0])
        dr.line(seq, fill=col, width=2 if pen == "cut" else 1)
    for x, y, s, t in d.texts:
        dr.text((x * px_per_mm, (y - s) * px_per_mm), t, fill="#000000", font=_font(max(8, int(s * px_per_mm))))
    return img


# ------------------------------------------------------------------ one call to make the files

def outputs(pat, folder, base=None, kinds=("pdf", "tiled", "plt", "svg", "dxf", "layout", "garmentcode")):
    """Write the pattern's files into `folder`. Returns (files, report lines)."""
    os.makedirs(folder, exist_ok=True)
    base = base or _safe(pat["name"])
    files, report = [], []
    pieces = pieces_for(pat)
    who = pieces[0].size if pieces else ""
    title = "%s - %s - %s" % (pat["name"], GARMENTS[pat["garment"]][0], who)
    placed, used, wide = layout(pieces, pat.get("roll_width", 914) - 30, for_cutting=False)
    sheet = drawing_for(placed, pat.get("roll_width", 914) - 30, used, title)
    if "pdf" in kinds:
        f = os.path.join(folder, base + " - full size.pdf")
        to_pdf(sheet, f)
        files.append(f)
    if "tiled" in kinds and pat["garment"] == "drapes":
        report.append("Drapes are rectangles: measure and mark them straight on the fabric; no paper pattern needed.")
    elif "tiled" in kinds:
        f = os.path.join(folder, base + " - home printer %s.pdf" % PAPERS[pat.get("paper", "letter")][2])
        n = to_tiled_pdf(sheet, f, pat.get("paper", "letter"))
        files.append(f)
        report.append("Home printer file: %d pages." % n)
    if "plt" in kinds:
        f = os.path.join(folder, base + ".plt")
        with open(f, "w", encoding="ascii", newline="\n") as fh:
            fh.write(to_hpgl(sheet))
        files.append(f)
    if "svg" in kinds:
        f = os.path.join(folder, base + ".svg")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(to_svg(sheet))
        files.append(f)
    if "garmentcode" in kinds and pat["garment"] != "imported":
        from . import garmentcode
        files.append(garmentcode.export_spec(pat, os.path.join(folder, base + "_specification.json")))
    if "dxf" in kinds:
        f = os.path.join(folder, base + ".dxf")
        with open(f, "w", encoding="ascii", errors="replace", newline="") as fh:
            fh.write(to_dxf(placed))
        files.append(f)
    if "layout" in kinds:
        fw = pat.get("fabric_width", 1500)
        for fabric in ("main", "lining"):
            group = [p for p in pieces if p.fabric == fabric]
            if not group:
                continue
            need, cplaced, cwide = fabric_needed(group, fw)
            what = "fabric" if fabric == "main" else "lining"
            lay = drawing_for(cplaced, fw, need - 50, "Cutting layout on %d cm %s: buy %.1f m" % (fw / 10, what, need / 1000))
            f = os.path.join(folder, base + (" - cutting layout.pdf" if fabric == "main" else " - lining layout.pdf"))
            to_pdf(lay, f)
            files.append(f)
            report.append("%s: %.1f m of %d cm wide %s (%.1f yards of %d inch)." % (
                what.capitalize(), need / 1000, fw / 10, what, need / 914.4, round(fw / 25.4)))
            for n in cwide:
                report.append("%s is wider than the fabric; it needs joined widths or wider fabric." % n)
        if pat.get("nap"):
            report.append("Fabric with a nap or pile (velvet): every piece points the same way in this layout.")
    if pat.get("source") != "profile" and len(pat.get("sizes") or []) > 1 and pat["garment"] != "drapes":
        nest = nest_drawing(graded(pat), pat["name"])
        f = os.path.join(folder, base + " - all sizes.pdf")
        to_pdf(nest, f)
        files.append(f)
    if wide:
        report += ["%s is wider than the plotter roll." % n for n in wide]
    return files, report
