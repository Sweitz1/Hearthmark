"""The garment in motion: a body with a skeleton, built from measurements, that walks, turns,
twirls and sways, wearing cloth simulated from the drafted pattern.

Physics in SI units (metres, kilograms, seconds). The cloth is a grid of small masses joined by
stretch, shear and bend links, solved with position-based dynamics. Gravity pulls every mass the
same; what makes fabrics behave differently is how the air drags on them compared with their mass,
how stiff they are to bend, and where extra weight hangs: a hem chain or small weights make the hem
heavier, so it swings with more momentum, flutters less and pulls the fabric straight.

Skirts and drapes are simulated in this version. The body is a mannequin of rounded segments.
"""
import math
from dataclasses import dataclass, field

import numpy as np

# ------------------------------------------------------------------ fabrics

# key: (label, grams per square metre, bend stiffness 0..1, colour)
FABRICS = {
    "chiffon": ("Silk chiffon", 30, 0.01, "#d9b8c4"),
    "georgette": ("Georgette", 60, 0.03, "#b7c6d9"),
    "charmeuse": ("Silk charmeuse", 85, 0.05, "#c9a227"),
    "lawn": ("Cotton lawn", 70, 0.12, "#f2efe6"),
    "lining": ("Lining (Bemberg)", 70, 0.05, "#8a7f9e"),
    "linen": ("Linen", 180, 0.30, "#d8ccb1"),
    "crepe": ("Wool crepe", 250, 0.20, "#3d3b4a"),
    "satin": ("Duchess satin", 230, 0.55, "#efe6d2"),
    "velvet": ("Dress velvet", 300, 0.25, "#6d1a2a"),
    "denim": ("Denim", 400, 0.80, "#33507a"),
    "drapery-velvet": ("Drapery velvet", 450, 0.35, "#7a2232"),
}

OZ_PER_YD2 = 33.906          # grams per square metre in one ounce per square yard

# Stabilizers left in the garment after embroidery: (label, grams per square metre that stay)
STABILIZERS = {
    "cutaway": ("Cut-away (stays in)", 85),
    "mesh": ("No-show mesh (stays in)", 30),
    "tearaway": ("Tear-away (most torn off)", 15),
    "washaway": ("Wash-away (gone after washing)", 0),
    "none": ("None", 0),
}
THREAD_TEX = 27.0            # grams per kilometre: 40 wt polyester or rayon embroidery thread
BOBBIN_SHARE = 0.4           # bobbin thread used per metre of top thread


@dataclass
class Embroidery:
    """Embroidery sewn on the garment, worked out from a design's stitches."""
    name: str = ""
    stitches: int = 0
    thread_m: float = 0.0          # top thread
    width_mm: float = 0.0
    height_mm: float = 0.0
    placement: str = "hem"         # hem (a border all round), front (front centre), waist (below the waistband)
    stabilizer: str = "cutaway"
    repeat: bool = True            # a hem or waist border repeats the design all the way round

    def covered_mm2(self):
        # fill rows lie about 0.4 mm apart, so thread length x 0.4 mm is close to the area sewn,
        # never more than the design's own box
        return max(1.0, min(self.width_mm * self.height_mm, self.thread_m * 1000 * 0.4))

    def thread_grams(self):
        return self.thread_m * (1 + BOBBIN_SHARE) * THREAD_TEX / 1000.0

    def density(self):
        """Stitches per square centimetre over the area sewn."""
        return self.stitches / (self.covered_mm2() / 100.0)

    def added_gsm(self):
        """Extra grams per square metre over the embroidery's area: thread plus stabilizer."""
        box = max(1.0, self.width_mm * self.height_mm)
        return self.thread_grams() / (box / 1e6) + STABILIZERS[self.stabilizer][1]

    def stiffness(self):
        """How stiff to bend the embroidered area becomes, 0..1 (dense fill is like a patch)."""
        return float(np.clip(0.15 + self.density() / 220.0, 0.15, 0.95))

    def pull(self):
        """How much the stitches draw the fabric in (a fraction); more without a stabilizer."""
        base = 0.006 + 0.012 * min(self.density() / 200.0, 1.0)
        return base * (2.5 if self.stabilizer in ("none", "washaway") else 1.0)

    def describe(self, fabric_gsm, fabric_bend=0.25):
        g = self.added_gsm()
        return ("%s: %d stitches, %.0f m of thread (%.1f g with the bobbin thread), %s. In the embroidered area "
                "the fabric is %.0f %% heavier (%.0f g/m\u00b2 more) and about %.1f times as stiff to bend; the "
                "stitches draw it in by about %.1f %%." % (
                    self.name or "Embroidery", self.stitches, self.thread_m, self.thread_grams(),
                    STABILIZERS[self.stabilizer][0].lower(), 100 * g / max(fabric_gsm, 1), g,
                    max(1.0, self.stiffness() / max(fabric_bend, 0.01)), 100 * self.pull()))


def embroidery_from_design(path, placement="hem", stabilizer="cutaway"):
    """Stitch count, thread used and size from a Fdesigner Studio embroidery design (.hmk)."""
    import os
    from . import stitches
    from .model import Design
    d = Design.load(path)
    plan = stitches.plan(d)
    n, length = 0, 0.0
    xs, ys = [], []
    for b in plan.blocks:
        prev = None
        for x, y, cmd in b.points:
            if cmd == stitches.STITCH:
                n += 1
                xs.append(x)
                ys.append(y)
                if prev is not None:
                    length += math.hypot(x - prev[0], y - prev[1])
                prev = (x, y)
            else:
                prev = (x, y) if cmd == stitches.JUMP else None
    if not n:
        raise ValueError("The design has no stitches.")
    return Embroidery(d.name or os.path.splitext(os.path.basename(path))[0], n, length / 1000.0,
                      max(xs) - min(xs), max(ys) - min(ys), placement, stabilizer)


def apply_embroidery(cloth, emb, circ_hem=None, length=None, hip_row=0):
    """Make the cloth heavier, stiffer and drawn in where the embroidery sits. Returns the mask."""
    rows, cols = cloth.rows, cloth.cols
    ds = (length or 1.0) / (rows - 1)
    h_rows = max(1, int(round(emb.height_mm / 1000.0 / ds)))
    if emb.placement == "front":
        r0 = min(rows - 1, max(1, hip_row))
        width_cols = max(1, int(round(emb.width_mm / 1000.0 / ((circ_hem or 1.0) / cols))))
        cs = [(c - width_cols // 2) % cols for c in range(width_cols)]
        rs = range(r0, min(rows, r0 + h_rows))
    elif emb.placement == "waist":
        cs = range(cols)
        rs = range(1, min(rows, 1 + h_rows))
    else:
        cs = range(cols)
        rs = range(max(0, rows - h_rows - 1), rows)
    mask = np.zeros(rows * cols, bool)
    for r in rs:
        for c in cs:
            mask[r * cols + c] = True
    if emb.placement in ("hem", "waist") and emb.repeat:
        fill = 1.0
    else:
        fill = 1.0
    cloth.mass[mask] += cloth.area[mask] * emb.added_gsm() * fill / 1000.0
    both = mask[cloth.links[:, 0]] & mask[cloth.links[:, 1]]
    bend = both & (cloth.stiff < 0.7)
    cloth.stiff[bend] = np.maximum(cloth.stiff[bend], emb.stiffness())
    struct = both & (cloth.stiff >= 0.99)
    cloth.rest[struct] *= (1.0 - emb.pull())
    cloth.embroidered = mask
    return mask


# ------------------------------------------------------------------ small 3D helpers


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


D = math.radians

# ------------------------------------------------------------------ body and skeleton


@dataclass
class Joint:
    name: str
    parent: str
    offset: np.ndarray            # rest position in the parent's frame


@dataclass
class Segment:
    """A rounded body segment between a joint and a point in its frame, with an elliptical
    cross-section (width rx, depth ry) that changes from one end to the other."""
    joint: str
    a: np.ndarray
    b: np.ndarray
    rx: tuple
    ry: tuple
    round: bool = False           # an egg shape (the head) rather than a rounded tube


class Body:
    """A mannequin with a skeleton, sized from Fdesigner Studio's measurements (millimetres)."""

    def __init__(self, m):
        mm = {k: v / 1000.0 for k, v in m.items()}
        H = mm["height"]
        waist_h = mm["waist_to_floor"]
        hip_line = waist_h - mm["waist_to_hip"]
        crotch = waist_h - mm["rise"]
        knee_h = waist_h - mm["waist_to_knee"]
        neck_h = waist_h + mm["back_length"]
        under_h = neck_h - mm["armhole_depth"]
        pz = crotch + 0.03 * H                       # hip joints
        self.height = H
        self.waist_h, self.hip_line, self.crotch, self.knee_h = waist_h, hip_line, crotch, knee_h
        hip_r = mm["hip"] / (2 * math.pi)
        waist_r = mm["waist"] / (2 * math.pi)
        bust_r = mm["bust"] / (2 * math.pi)
        neck_r = mm["neck"] / (2 * math.pi)
        arm_r = mm["upper_arm"] / (2 * math.pi)
        wrist_r = mm["wrist"] / (2 * math.pi)
        knee_r = mm["knee"] / (2 * math.pi)
        sw = mm["across_back"] / 2 + 0.035
        upper = mm["sleeve_length"] * 0.47
        fore = mm["sleeve_length"] * 0.53
        hx = hip_r * 0.55
        J = [Joint("pelvis", "", np.array([0, 0, pz])),
             Joint("spine", "pelvis", np.array([0, 0, waist_h - pz])),
             Joint("chest", "spine", np.array([0, 0, under_h - waist_h])),
             Joint("neck", "chest", np.array([0, 0, neck_h - under_h])),
             Joint("head", "neck", np.array([0, 0, 0.055 * H]))]
        for side, s in (("l", 1), ("r", -1)):
            J += [Joint(side + "_shoulder", "chest", np.array([s * sw, 0, 0.55 * (neck_h - under_h)])),
                  Joint(side + "_elbow", side + "_shoulder", np.array([0, 0, -upper])),
                  Joint(side + "_wrist", side + "_elbow", np.array([0, 0, -fore])),
                  Joint(side + "_hip", "pelvis", np.array([s * hx, 0, 0])),
                  Joint(side + "_knee", side + "_hip", np.array([0, 0, -(pz - knee_h)])),
                  Joint(side + "_ankle", side + "_knee", np.array([0, 0, -(knee_h - 0.075)]))]
        self.joints = {j.name: j for j in J}
        self.order = [j.name for j in J]
        e = lambda r: (r * 1.13, r * 0.87)          # an ellipse with about the same girth
        S = [Segment("pelvis", np.array([0, 0, crotch - pz + 0.02]), np.array([0, 0, hip_line - pz]),
                     (e(hip_r * 0.92)[0], e(hip_r)[0]), (e(hip_r * 0.92)[1], e(hip_r)[1])),
             Segment("pelvis", np.array([0, 0, hip_line - pz]), np.array([0, 0, waist_h - pz]),
                     (e(hip_r)[0], e(waist_r)[0]), (e(hip_r)[1], e(waist_r)[1])),
             Segment("spine", np.zeros(3), np.array([0, 0, under_h - waist_h]),
                     (e(waist_r)[0], e(bust_r)[0]), (e(waist_r)[1], e(bust_r)[1])),
             Segment("chest", np.zeros(3), np.array([0, 0, (neck_h - under_h) * 0.8]),
                     (e(bust_r)[0] * 0.97, sw * 0.85), (e(bust_r)[1], e(bust_r)[1] * 0.75)),
             Segment("neck", np.array([0, 0, -0.02]), np.array([0, 0, 0.05 * H]), (neck_r, neck_r), (neck_r, neck_r)),
             Segment("head", np.array([0, 0, 0.0]), np.array([0, 0, max(0.12, H - neck_h - 0.055 * H)]),
                     (0.046 * H, 0.046 * H), (0.055 * H, 0.055 * H), round=True)]
        thigh_r = 0.6 * mm["hip"] / (2 * math.pi)
        for side in ("l", "r"):
            S += [Segment(side + "_shoulder", np.array([0, 0, 0.02]), self.joints[side + "_elbow"].offset,
                          (arm_r, arm_r * 0.85), (arm_r, arm_r * 0.85)),
                  Segment(side + "_elbow", np.zeros(3), self.joints[side + "_wrist"].offset,
                          (arm_r * 0.85, wrist_r), (arm_r * 0.85, wrist_r)),
                  Segment(side + "_hip", np.array([0, 0, -0.02]), self.joints[side + "_knee"].offset,
                          (thigh_r, knee_r), (thigh_r, knee_r)),
                  Segment(side + "_knee", np.zeros(3), self.joints[side + "_ankle"].offset,
                          (knee_r * 0.98, wrist_r * 1.3), (knee_r * 0.98, wrist_r * 1.3)),
                  Segment(side + "_ankle", np.zeros(3), np.array([0, 0.13, -0.05]),
                          (0.04, 0.035), (0.045, 0.03))]
        self.segments = S
        self.pose({})

    def pose(self, rots, root_pos=None, root_rot=None):
        """Forward kinematics: local rotations by joint name -> world frames."""
        self.R, self.P = {}, {}
        for name in self.order:
            j = self.joints[name]
            local = rots.get(name, np.eye(3))
            if not j.parent:
                base_r = root_rot if root_rot is not None else np.eye(3)
                self.R[name] = base_r @ local
                self.P[name] = (root_pos if root_pos is not None else j.offset).astype(float)
            else:
                pr = self.R[j.parent]
                self.P[name] = self.P[j.parent] + pr @ j.offset
                self.R[name] = pr @ local
        return self

    def capsules(self):
        """World-space segments for collisions: (a, b, rx0, rx1, ry0, ry1, x axis, y axis)."""
        out = []
        for s in self.segments:
            R, P = self.R[s.joint], self.P[s.joint]
            out.append((P + R @ s.a, P + R @ s.b, s.rx, s.ry, R[:, 0], R[:, 1]))
        return out


# ------------------------------------------------------------------ motions

A_POSE = 14.0      # degrees the arms hang away from the body


def _arms(rots, swing_l=0.0, swing_r=0.0, out=A_POSE, elbow=8.0):
    rots["l_shoulder"] = rot_y(-D(out)) @ rot_x(D(swing_l))
    rots["r_shoulder"] = rot_y(D(out)) @ rot_x(D(swing_r))
    rots["l_elbow"] = rot_x(D(elbow))
    rots["r_elbow"] = rot_x(D(elbow))


def _twirl_angle(t, top=1.4, up=1.5, hold=2.0, down=1.5, rest=1.0):
    """Turns so far (radians) for a twirl that speeds up, holds and slows down, repeating."""
    cyc = up + hold + down + rest
    n, t = divmod(t, cyc)
    w = 2 * math.pi * top
    full = w * (up / 2 + hold + down / 2)
    if t < up:
        a = w * t * t / (2 * up)
    elif t < up + hold:
        a = w * up / 2 + w * (t - up)
    elif t < up + hold + down:
        u = t - up - hold
        a = w * up / 2 + w * hold + w * (u - u * u / (2 * down))
    else:
        a = full
    return n * full + a


MOTIONS = {
    "stand": "Stand",
    "walk": "Walk",
    "turn": "Turn around",
    "twirl": "Twirl",
    "sway": "Sway",
}
DRAPE_MOTIONS = {
    "still": "Still air",
    "breeze": "Breeze",
    "window": "Open the window (gust)",
}


def pose_at(body, motion, t, speed=1.0):
    """Joint rotations, root position and rotation, and the air velocity, at time t."""
    t *= speed
    rots = {}
    pelvis = body.joints["pelvis"].offset.copy()
    yaw, roll, pitch = 0.0, 0.0, 0.0
    wind = np.zeros(3)
    if motion == "walk":
        T = 1.1
        ph = 2 * math.pi * t / T
        for side, s in (("l", 1), ("r", -1)):
            hip = 24 * math.sin(ph) * s
            rots[side + "_hip"] = rot_x(D(hip))
            knee = 38 * max(0.0, math.sin(ph * 1.0 + (0.9 if s > 0 else 0.9 + math.pi)))
            rots[side + "_knee"] = rot_x(-D(knee))
            rots[side + "_ankle"] = rot_x(D(-0.3 * hip))
        _arms(rots, -18 * math.sin(ph), 18 * math.sin(ph), elbow=15)
        pelvis[2] += 0.012 * abs(math.cos(ph))
        yaw = D(5) * math.sin(ph)
        roll = D(3) * math.sin(ph)
        wind = np.array([0.0, -1.2 * speed, 0.0])       # walking forward = air coming from the front
    elif motion == "turn":
        T = 4.0
        u = t % T
        if u < 1.2:
            yaw = math.pi * (1 - math.cos(math.pi * u / 1.2)) / 2
        elif u < 2.0:
            yaw = math.pi
        elif u < 3.2:
            yaw = math.pi + math.pi * (1 - math.cos(math.pi * (u - 2.0) / 1.2)) / 2
        else:
            yaw = 2 * math.pi
        _arms(rots, out=A_POSE + 6)
    elif motion == "twirl":
        yaw = _twirl_angle(t)
        _arms(rots, out=55, elbow=20)
    elif motion == "sway":
        ph = 2 * math.pi * t / 2.0
        roll = D(6) * math.sin(ph)
        pelvis[0] += 0.03 * math.sin(ph)
        rots["l_hip"] = rot_y(-D(6) * math.sin(ph))
        rots["r_hip"] = rot_y(-D(6) * math.sin(ph))
        rots["spine"] = rot_y(-D(5) * math.sin(ph))
        _arms(rots, out=A_POSE + 4 * math.sin(ph))
    else:
        _arms(rots)
        pelvis[2] += 0.002 * math.sin(2 * math.pi * t / 4)
    root = rot_z(yaw) @ rot_y(roll) @ rot_x(pitch)
    return rots, pelvis, root, wind


def pose_body(body, motion, t, speed=1.0):
    """Pose the body for time t with the lower foot on the floor. Returns the air velocity."""
    rots, root_pos, root_rot, wind = pose_at(body, motion, t, speed)
    body.pose(rots, root_pos, root_rot)
    low = min(body.P["l_ankle"][2], body.P["r_ankle"][2])
    rest = body.joints["pelvis"].offset[2] + body.joints["l_knee"].offset[2] + body.joints["l_ankle"].offset[2]
    if abs(low - rest) > 1e-4:
        root_pos = root_pos + np.array([0, 0, rest - low])
        body.pose(rots, root_pos, root_rot)
    return wind


# ------------------------------------------------------------------ cloth


@dataclass
class HemWeight:
    kind: str = "none"            # none, chain (grams per metre) or weights (grams each)
    grams_per_m: float = 10.0
    grams_each: float = 1.0
    spacing_cm: float = 10.0

    def label(self):
        if self.kind == "chain":
            return "hem chain %g g/m" % self.grams_per_m
        if self.kind == "weights":
            return "%g g weights every %g cm" % (self.grams_each, self.spacing_cm)
        return "no hem weight"


@dataclass
class Cloth:
    x: np.ndarray                 # positions (N, 3)
    v: np.ndarray
    mass: np.ndarray              # kg
    rows: int
    cols: int
    wrap: bool
    links: np.ndarray             # (L, 2)
    rest: np.ndarray
    stiff: np.ndarray             # per link 0..1
    pins: np.ndarray              # indices
    pin_local: np.ndarray         # pinned rest positions in the pin frame
    area: np.ndarray              # m2 per particle
    hem: np.ndarray               # indices of the hem row
    color: str = "#6d1a2a"
    tris: np.ndarray = None
    embroidered: np.ndarray = None
    tether_len: np.ndarray = None  # longest allowed distance from the top of each column
    tether_top: np.ndarray = None  # index of the top of each point's column (several pieces)
    pin_bone: np.ndarray = None    # joint name per pin (tops and trousers hang from several bones)

    def tops(self):
        return self.tether_top if self.tether_top is not None else np.arange(len(self.x)) % self.cols

    def tether(self, p):
        """Long-range limits: no point may hang further from the top of its column than the
        fabric between them is long, so heavy fabric and hem weights cannot stretch it."""
        top = p[self.tops()]
        d = p - top
        L = np.linalg.norm(d, axis=1)
        over = L > self.tether_len
        if over.any():
            p[over] = top[over] + d[over] * (self.tether_len[over] / L[over])[:, None]
        return p

    @property
    def inv(self):
        w = 1.0 / self.mass
        w[self.pins] = 0.0
        return w


def _grid_links(rows, cols, wrap, bend):
    def idx(r, c):
        return r * cols + (c % cols)
    L, K = [], []
    cmax = cols if wrap else cols - 1
    for r in range(rows):
        for c in range(cols):
            if c < cmax:
                L.append((idx(r, c), idx(r, c + 1)))
                K.append(1.0)
            if r < rows - 1:
                L.append((idx(r, c), idx(r + 1, c)))
                K.append(1.0)
            if r < rows - 1 and c < cmax:
                L.append((idx(r, c), idx(r + 1, c + 1)))
                K.append(0.7)
                L.append((idx(r, c + 1), idx(r + 1, c)))
                K.append(0.7)
            if c < (cols if wrap else cols - 2):
                L.append((idx(r, c), idx(r, c + 2)))
                K.append(bend)
            if r < rows - 2:
                L.append((idx(r, c), idx(r + 2, c)))
                K.append(bend)
    tris = []
    for r in range(rows - 1):
        for c in range(cmax):
            a, b, cc, d = idx(r, c), idx(r, c + 1), idx(r + 1, c), idx(r + 1, c + 1)
            tris += [(a, b, d), (a, d, cc)]
    return np.array(L, int), np.array(K, float), np.array(tris, int)


def _add_hem(cloth, hem_len, weight):
    n = len(cloth.hem)
    if weight.kind == "chain":
        cloth.mass[cloth.hem] += weight.grams_per_m / 1000.0 * hem_len / n
    elif weight.kind == "weights" and weight.spacing_cm > 0:
        count = max(1, int(round(hem_len / (weight.spacing_cm / 100.0))))
        for k in range(count):
            i = cloth.hem[int(round(k * n / count)) % n]
            cloth.mass[i] += weight.grams_each / 1000.0


def skirt_cloth(body, circ_waist, circ_hip, circ_hem, hip_drop, length, fabric="velvet", gsm=None,
                weight=None, rows=26, cols=60):
    """A skirt as a tube: waistband pinned to the pelvis, the hip line, then out to the hem."""
    label, g, bend, color = FABRICS[fabric]
    gsm = gsm or g
    weight = weight or HemWeight()
    ds = length / (rows - 1)
    circ = []
    for r in range(rows):
        s = r * ds
        if s <= hip_drop:
            c = circ_waist + (circ_hip - circ_waist) * math.sin(0.5 * math.pi * s / max(hip_drop, 1e-6))
        else:
            c = circ_hip + (circ_hem - circ_hip) * (s - hip_drop) / max(length - hip_drop, 1e-6)
        circ.append(c)
    pz = body.joints["pelvis"].offset[2]
    z = body.waist_h - pz
    local = []
    zs = [z]
    for r in range(1, rows):
        dr = (circ[r] - circ[r - 1]) / (2 * math.pi)
        zs.append(zs[-1] - math.sqrt(max(ds * ds - dr * dr, (0.2 * ds) ** 2)))
    for r in range(rows):
        rad = circ[r] / (2 * math.pi)
        for c in range(cols):
            a = 2 * math.pi * c / cols
            local.append((rad * math.sin(a) * 1.05, rad * math.cos(a) * 0.95, zs[r]))
    local = np.array(local)
    links, K, tris = _grid_links(rows, cols, True, max(0.005, bend))
    x = local + body.joints["pelvis"].offset
    rest = np.linalg.norm(x[links[:, 0]] - x[links[:, 1]], axis=1)
    area = np.zeros(rows * cols)
    for r in range(rows):
        area[r * cols:(r + 1) * cols] = circ[r] / cols * ds
    mass = area * gsm / 1000.0
    pins = np.arange(cols)
    cl = Cloth(x.copy(), np.zeros_like(x), mass, rows, cols, True, links, rest, K, pins, local[pins], area,
               np.arange((rows - 1) * cols, rows * cols), color, tris)
    cl.tether_len = np.repeat(np.arange(rows) * ds, cols) * 1.01 + 1e-6
    _add_hem(cl, circ[-1], weight)
    return cl


def tube_cloth(body, bone, rings, gsm, bend, rows, cols, color, centre=(0.0, 0.0)):
    """A tube hung from one bone: rings = [(z in the bone's frame, girth, width/depth ratio), ...]
    from the top down. The top ring is pinned to the bone."""
    zs = np.array([r[0] for r in rings])
    u = np.linspace(0, 1, rows)
    src = np.linspace(0, 1, len(rings))
    z = np.interp(u, src, zs)
    circ = np.interp(u, src, [r[1] for r in rings])
    ratio = np.interp(u, src, [r[2] for r in rings])
    local = []
    for r in range(rows):
        rad = circ[r] / (2 * math.pi)
        for c in range(cols):
            a = 2 * math.pi * c / cols
            local.append((centre[0] + rad * math.sin(a) * ratio[r], centre[1] + rad * math.cos(a) / ratio[r], z[r]))
    local = np.array(local)
    links, K, tris = _grid_links(rows, cols, True, max(0.005, bend))
    P, R = body.P[bone], body.R[bone]
    x = P + local @ R.T
    rest = np.linalg.norm(x[links[:, 0]] - x[links[:, 1]], axis=1)
    seg = np.r_[0.0, np.linalg.norm(np.diff(x[::cols], axis=0), axis=1)]
    ds = np.diff(z).__abs__().mean() if rows > 1 else 0.01
    area = np.repeat(circ / cols * ds, cols)
    mass = area * gsm / 1000.0
    pins = np.arange(cols)
    cl = Cloth(x.copy(), np.zeros_like(x), mass, rows, cols, True, links, rest, K, pins, local[pins], area,
               np.arange((rows - 1) * cols, rows * cols), color, tris)
    down = np.cumsum(seg)                                   # fabric length from the top ring, per row
    cl.tether_len = np.repeat(down, cols) * 1.01 + 1e-6
    cl.pin_bone = np.array([bone] * cols)
    return cl


def merge_cloths(parts, hem_parts=None):
    """One cloth from several pieces (a top and its sleeves, the legs of trousers)."""
    hem_parts = range(len(parts)) if hem_parts is None else hem_parts
    off = np.cumsum([0] + [len(p.x) for p in parts])
    cat = lambda f: np.concatenate([f(p, o) for p, o in zip(parts, off)])  # noqa: E731
    first = parts[0]
    cl = Cloth(cat(lambda p, o: p.x), cat(lambda p, o: p.v), cat(lambda p, o: p.mass), first.rows, first.cols,
               True, cat(lambda p, o: p.links + o), cat(lambda p, o: p.rest), cat(lambda p, o: p.stiff),
               cat(lambda p, o: p.pins + o), cat(lambda p, o: p.pin_local), cat(lambda p, o: p.area),
               np.concatenate([parts[k].hem + off[k] for k in hem_parts]), first.color,
               cat(lambda p, o: p.tris + o))
    cl.tether_len = cat(lambda p, o: p.tether_len)
    cl.tether_top = cat(lambda p, o: p.tops() + o)
    cl.pin_bone = cat(lambda p, o: p.pin_bone)
    if any(p.embroidered is not None for p in parts):
        cl.embroidered = cat(lambda p, o: p.embroidered if p.embroidered is not None else np.zeros(len(p.x), bool))
    return cl


def top_cloth(body, m, o, fabric="lawn", gsm=None, weight=None, rows=24, cols=48, emb=None):
    """A top: the body from the shoulders to the hip, and sleeves hung from the shoulders."""
    label, g, bend, color = FABRICS[fabric]
    gsm = gsm or g
    weight = weight or HemWeight()
    mm = lambda k: m[k] / 1000.0  # noqa: E731
    neck_h = body.waist_h + mm("back_length")
    under_h = neck_h - mm("armhole_depth")
    sh = 0.55 * (neck_h - under_h)
    sw = mm("across_back") / 2 + 0.035
    bust = mm("bust") + o.get("bust_ease", 80) / 1000
    waist = mm("waist") + o.get("waist_ease", 30) / 1000
    hip = mm("hip") + o.get("bust_ease", 80) / 1000
    arm_r = mm("upper_arm") / (2 * math.pi)
    shoulder_w = sw - arm_r * 1.2                       # the body of the top passes inside the arms
    bust_w = min(bust / (2 * math.pi) * 1.13, sw - arm_r * 1.25)
    bust_ratio = bust_w / (bust / (2 * math.pi))
    body_t = tube_cloth(body, "chest", [(sh + 0.01, 2 * math.pi * shoulder_w * 0.75, 1.33),
                                        (0.0, bust, bust_ratio),
                                        (body.waist_h - under_h, max(waist, bust * 0.85), 1.13),
                                        (body.hip_line - under_h, max(hip, bust * 0.9), 1.13)],
                        gsm, bend, rows, cols, color)
    if emb:
        apply_embroidery(body_t, emb, hip, under_h - body.hip_line + sh, hip_row=rows // 3)
    _add_hem(body_t, hip, weight)
    parts = [body_t]
    if o.get("sleeves", True):
        arm = mm("upper_arm") + o.get("arm_ease", 50) / 1000
        wrist = mm("wrist") + 0.06
        L = mm("sleeve_length") * 0.95
        for side in ("l", "r"):
            parts.append(tube_cloth(body, side + "_shoulder", [(0.03, arm * 1.1, 1.0), (-L * 0.47, arm, 1.0),
                                                               (-L, max(wrist, arm * 0.7), 1.0)],
                                    gsm, bend, max(10, rows * 2 // 3), max(16, cols // 3), color))
    return merge_cloths(parts, hem_parts=[0])


def trouser_cloth(body, m, o, fabric="crepe", gsm=None, weight=None, rows=26, cols=40, emb=None):
    """Trousers: the seat from the waist to the crotch on the pelvis, and each leg on its hip joint."""
    label, g, bend, color = FABRICS[fabric]
    gsm = gsm or g
    weight = weight or HemWeight()
    mm = lambda k: m[k] / 1000.0  # noqa: E731
    pz = body.joints["pelvis"].offset[2]
    hip = mm("hip") + o.get("hip_ease", 40) / 1000
    seat = tube_cloth(body, "pelvis", [(body.waist_h - pz + 0.005, mm("waist") + 0.01, 1.13),
                                       (body.hip_line - pz, hip, 1.13), (body.crotch - pz, hip * 1.02, 1.13),
                                       (body.crotch - pz - 0.07, hip * 1.0, 1.13)],     # overlaps the legs' tops
                      gsm, bend, max(9, rows // 3 + 1), cols, color)
    hem = max(o.get("leg_width", 440) / 1000, mm("knee") * 0.9)
    thigh = 0.6 * mm("hip") + o.get("hip_ease", 40) / 1000 / 2
    hz = body.joints["l_hip"].offset[2]
    top = body.crotch - pz - hz - 0.03                 # just below the seat, clear of the pelvis
    length = body.crotch - 0.055
    legs = []
    for side in ("l", "r"):
        leg = tube_cloth(body, side + "_hip", [(top, thigh * 1.08, 1.0), (top - length * 0.45, max(thigh * 0.8, hem), 1.0),
                                               (top - length, hem, 1.0)], gsm, bend, rows, max(16, cols * 2 // 3),
                         color)
        _add_hem(leg, hem, weight)
        legs.append(leg)
    if emb:
        apply_embroidery(legs[0], emb, hem, length, hip_row=rows // 2)
    return merge_cloths([seat] + legs, hem_parts=[1, 2])


def drape_cloth(width, drop, fullness, fabric="drapery-velvet", gsm=None, weight=None, rows=30, cols=44,
                rod_z=None):
    """A drape panel hung from a rod with pleats: `width` is the finished (rod) width."""
    label, g, bend, color = FABRICS[fabric]
    gsm = gsm or g
    weight = weight or HemWeight()
    fab_w = width * fullness
    dxr = fab_w / (cols - 1)
    dxc = width / (cols - 1)
    amp = math.sqrt(max(dxr * dxr - dxc * dxc, 0)) / 2
    rod_z = rod_z or drop + 0.1
    dz = drop / (rows - 1)
    pts = []
    for r in range(rows):
        for c in range(cols):
            pts.append((-width / 2 + c * dxc, (amp if c % 2 else -amp), rod_z - r * dz))
    x = np.array(pts)
    links, K, tris = _grid_links(rows, cols, False, max(0.005, bend))
    rest = np.linalg.norm(x[links[:, 0]] - x[links[:, 1]], axis=1)
    area = np.full(rows * cols, dxr * dz)
    mass = area * gsm / 1000.0
    pins = np.arange(cols)
    cl = Cloth(x.copy(), np.zeros_like(x), mass, rows, cols, False, links, rest, K, pins, x[pins].copy(), area,
               np.arange((rows - 1) * cols, rows * cols), color, tris)
    cl.tether_len = np.repeat(np.arange(rows) * dz, cols) * 1.01 + 1e-6
    _add_hem(cl, fab_w, weight)
    return cl


AIR = 0.6          # half the air density times a drag coefficient, kg/m3


def _collide(p, caps, margin=0.004):
    for a, b, rx, ry, ax, ay in caps:
        ab = b - a
        L2 = float(ab @ ab) or 1e-9
        d = p - a
        u = np.clip(d @ ab / L2, 0.0, 1.0)
        rxu = rx[0] + (rx[1] - rx[0]) * u + margin
        ryu = ry[0] + (ry[1] - ry[0]) * u + margin
        foot = a + u[:, None] * ab
        q = p - foot
        qx, qy = q @ ax, q @ ay
        qz = q - qx[:, None] * ax - qy[:, None] * ay          # along the bone (end caps)
        e = np.sqrt((qx / rxu) ** 2 + (qy / ryu) ** 2 + (np.linalg.norm(qz, axis=1) / np.minimum(rxu, ryu)) ** 2)
        hit = e < 1.0
        if hit.any():
            k = 1.0 / np.maximum(e[hit], 1e-6)
            p[hit] = foot[hit] + q[hit] * k[:, None]
    np.maximum(p[:, 2], 0.0, out=p[:, 2])                     # the floor
    return p


def _vertex_normals(x, tris, n):
    a, b, c = x[tris[:, 0]], x[tris[:, 1]], x[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = np.zeros((n, 3))
    for ax in range(3):
        w = fn[:, ax]
        vn[:, ax] = (np.bincount(tris[:, 0], w, n) + np.bincount(tris[:, 1], w, n) + np.bincount(tris[:, 2], w, n))
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


class Simulation:
    """Cloth on a moving body (or a rod), stepped at a fixed rate."""

    def __init__(self, cloth, body=None, motion="stand", speed=1.0, fps=30, substeps=6, iterations=6,
                 wind_scale=1.0, engine="numpy"):
        self.c, self.body, self.motion, self.speed = cloth, body, motion, speed
        self.engine = engine           # "numpy" (processor) or "warp" (graphics card, Studio)
        self.gpu = None
        self.fps, self.sub, self.iters = fps, substeps, iterations
        self.t = 0.0
        self.wind_scale = wind_scale
        self.history = []          # per frame: (time, flare radius, hem height, hem flutter)
        self._prev_hem_v = np.zeros((len(cloth.hem), 3))
        self.pin_frame = (np.zeros(3), np.eye(3))
        self.caps = []
        self._update_body(0.0)
        self.c.x[self.c.pins] = self._pin_targets()

    def _update_body(self, t):
        if self.body is not None:
            wind = pose_body(self.body, self.motion, t, self.speed)
            self.pin_frame = (self.body.P["pelvis"], self.body.R["pelvis"])
            self.caps = self.body.capsules()
            self.wind = wind * self.wind_scale
        else:
            self.wind = drape_wind(self.motion, t) * self.wind_scale

    def _pin_targets(self):
        if self.body is None:
            return self.c.pin_local
        if self.c.pin_bone is not None:
            out = np.empty_like(self.c.pin_local)
            for bone in set(self.c.pin_bone):
                k = self.c.pin_bone == bone
                out[k] = self.body.P[bone] + self.c.pin_local[k] @ self.body.R[bone].T
            return out
        P, R = self.pin_frame
        return P + self.c.pin_local @ R.T

    def _near_caps(self, p, pad=0.08):
        """Only the body segments the cloth can reach (a skirt never meets the head)."""
        if not self.caps:
            return []
        lo, hi = p.min(0) - pad, p.max(0) + pad
        out = []
        for cap in self.caps:
            a, b = cap[0], cap[1]
            r = max(max(cap[2]), max(cap[3]))
            if (np.minimum(a, b) - r <= hi).all() and (np.maximum(a, b) + r >= lo).all():
                out.append(cap)
        return out

    def settle(self, seconds=1.5):
        m, self.motion = self.motion, ("stand" if self.body is not None else "still")
        for _ in range(int(seconds * self.fps)):
            self.step(record=False)
        self.motion = m
        self.t = 0.0
        self.history = []

    def _step_warp(self):
        from . import gpu_cloth
        c = self.c
        if self.gpu is None:
            self.gpu = gpu_cloth.WarpCloth(c)
        dt = 1.0 / (self.fps * self.sub)
        for s in range(self.sub):
            t = self.t + s * dt
            self._update_body(t + dt)
            self.gpu.set_caps(self._near_caps(c.x, pad=0.15))
            self.gpu.substep(dt, self.wind, self._pin_targets(), self.iters)
        c.x, c.v = self.gpu.read()

    def step(self, record=True):
        if self.engine == "warp":
            self._step_warp()
            self.t += 1.0 / self.fps
            if record:
                self._record()
            return
        c = self.c
        dt = 1.0 / (self.fps * self.sub)
        w = c.inv
        g = np.array([0, 0, -9.81])
        i, j = c.links[:, 0], c.links[:, 1]
        wi, wj = w[i], w[j]
        wsum = wi + wj
        ok = wsum > 0
        N = len(c.x)
        for s in range(self.sub):
            t = self.t + s * dt
            self._update_body(t + dt)
            # air pushes on the fabric across its surface; sliding edgewise it hardly drags
            n = _vertex_normals(c.x, c.tris, N)
            rel = c.v - self.wind
            vn = np.sum(rel * n, axis=1)
            vt = rel - vn[:, None] * n
            k = (AIR * c.area / c.mass)
            a_drag = -(k * vn * np.abs(vn))[:, None] * n - 0.03 * (k * np.linalg.norm(vt, axis=1))[:, None] * vt
            c.v += dt * (g + a_drag)
            p = c.x + c.v * dt
            p[c.pins] = self._pin_targets()
            caps = self._near_caps(p)
            for it in range(self.iters):
                d = p[j] - p[i]
                L = np.linalg.norm(d, axis=1)
                L = np.maximum(L, 1e-9)
                C = (L - c.rest) / L
                k = np.where(ok, c.stiff / np.where(ok, wsum, 1.0), 0.0)
                corr = d * (C * k)[:, None]
                dp = np.zeros_like(p)
                cnt = np.bincount(i, minlength=N) + np.bincount(j, minlength=N)
                for ax in range(3):
                    dp[:, ax] += np.bincount(i, weights=corr[:, ax] * wi, minlength=N)
                    dp[:, ax] -= np.bincount(j, weights=corr[:, ax] * wj, minlength=N)
                p += 1.5 * dp / np.maximum(cnt, 1)[:, None]
                if c.tether_len is not None:
                    p = c.tether(p)
                if caps and (it % 2 == 1 or it == self.iters - 1):
                    p = _collide(p, caps)
                else:
                    np.maximum(p[:, 2], 0.0, out=p[:, 2])
                p[c.pins] = self._pin_targets()
            c.v = (p - c.x) / dt * 0.998
            c.x = p
        self.t += 1.0 / self.fps
        if record:
            self._record()

    def _record(self):
        c = self.c
        hem = c.x[c.hem]
        if self.body is not None:
            centre = self.body.P["pelvis"]
            flare = float(np.mean(np.linalg.norm(hem[:, :2] - centre[:2], axis=1)))
        else:
            flare = float(np.mean(np.abs(hem[:, 1])))
        hv = c.v[c.hem]
        flutter = float(np.mean(np.linalg.norm(hv - self._prev_hem_v, axis=1)) * self.fps)
        self._prev_hem_v = hv.copy()
        self.history.append((self.t, flare, float(np.mean(hem[:, 2])), flutter))

    def summary(self):
        """Plain numbers for comparing two settings."""
        if not self.history:
            return {}
        h = np.array(self.history)
        return {"weight_g": round(float(self.c.mass.sum()) * 1000, 1),
                "flare_avg_cm": round(float(h[:, 1].mean()) * 100, 1),
                "flare_max_cm": round(float(h[:, 1].max()) * 100, 1),
                "hem_height_cm": round(float(h[:, 2].mean()) * 100, 1),
                "flutter": round(float(h[5:, 3].mean()) if len(h) > 5 else 0.0, 2)}


def drape_wind(motion, t):
    if motion == "breeze":
        s = 0.6 + 0.4 * math.sin(t * 1.3) + 0.25 * math.sin(t * 3.7 + 1.0)
        return np.array([0.0, 1.0 * s, 0.0])
    if motion == "window":
        u = t % 5.0
        gust = math.exp(-((u - 1.0) / 0.5) ** 2) * 3.0
        return np.array([0.3 * gust, 1.0 * gust, 0.0])
    return np.zeros(3)


# ------------------------------------------------------------------ from a pattern


@dataclass
class Setup:
    fabric: str = "velvet"
    gsm: float = 0.0              # 0 = the fabric's own weight
    weight: HemWeight = field(default_factory=HemWeight)
    motion: str = "walk"
    speed: float = 1.0
    embroidery: Embroidery = None
    color: str = ""


QUALITIES = {"draft": (16, 36), "normal": (24, 56), "fine": (32, 80), "studio": (48, 120)}


def best_engine():
    """Warp when the Studio engines have it (on the graphics card if there is one; it is quicker than
    numpy even on the processor), otherwise numpy."""
    try:
        from . import gpu_cloth
        return "warp" if gpu_cloth.warp() else "numpy"
    except Exception:  # noqa: BLE001
        return "numpy"


def simulation_for(pat, setup, quality="normal", engine=None):
    """A ready simulation of the pattern's garment, or raises ValueError if it cannot move yet."""
    from . import sewing
    m, _label = sewing.measures_for(pat)
    engine = engine or best_engine()
    rows, cols = QUALITIES[quality]
    g = pat["garment"]
    if g == "drapes":
        o = pat["options"]
        cloth = drape_cloth(o.get("finished_width", 1200) / 1000, o.get("drop", 2200) / 1000,
                            o.get("fullness", 2.0), setup.fabric, setup.gsm or None, setup.weight,
                            rows=rows + 4, cols=max(24, cols * 3 // 4))
        motion = setup.motion if setup.motion in DRAPE_MOTIONS else "breeze"
        if setup.embroidery:
            apply_embroidery(cloth, setup.embroidery, o.get("finished_width", 1200) / 1000 * o.get("fullness", 2.0),
                             o.get("drop", 2200) / 1000, hip_row=cloth.rows // 2)
        sim = Simulation(cloth, None, motion, setup.speed, engine=engine)
    elif g == "skirt":
        o = pat["options"]
        body = Body(m)
        hipq = (m["hip"] + o.get("hip_ease", 40)) / 4
        length = (o.get("skirt_length") or m["waist_to_knee"]) / 1000
        cloth = skirt_cloth(body, (m["waist"] + 10) / 1000, 4 * hipq / 1000, 4 * (hipq + o.get("flare", 0)) / 1000,
                            m["waist_to_hip"] / 1000, length, setup.fabric, setup.gsm or None, setup.weight,
                            rows=rows, cols=cols)
        motion = setup.motion if setup.motion in MOTIONS else "walk"
        if setup.embroidery:
            apply_embroidery(cloth, setup.embroidery, 4 * (hipq + o.get("flare", 0)) / 1000, length,
                             hip_row=int(round(m["waist_to_hip"] / 1000 / (length / (rows - 1)))))
        sim = Simulation(cloth, body, motion, setup.speed, engine=engine)
    elif g in ("bodice", "trousers"):
        o = pat["options"]
        body = Body(m)
        pose_body(body, "stand", 0.0)          # sleeves and legs are cut around the limbs as they stand
        make = top_cloth if g == "bodice" else trouser_cloth
        cloth = make(body, m, o, setup.fabric, setup.gsm or None, setup.weight, rows=rows,
                     cols=max(32, cols * 4 // 5), emb=setup.embroidery)
        motion = setup.motion if setup.motion in MOTIONS else "walk"
        sim = Simulation(cloth, body, motion, setup.speed, engine=engine)
    else:
        raise ValueError("This garment cannot move yet.")
    if setup.color:
        cloth.color = setup.color
    sim.setup = setup
    sim.settle()
    return sim


def body_only(pat):
    from . import sewing
    m, _ = sewing.measures_for(pat)
    return Body(m)


def camera_for(pat):
    if pat["garment"] == "drapes":
        drop = pat["options"].get("drop", 2200) / 1000
        width = pat["options"].get("finished_width", 1200) / 1000
        return Camera(yaw=30, pitch=10, dist=max(4.0, 2.8 * max(drop, width)), target=(0, 0, drop / 2 + 0.1))
    return Camera()


# ------------------------------------------------------------------ drawing (software 3D)

def _segment_mesh(seg, rings=6, sides=14):
    pts, tris = [], []
    for k in range(rings + 1):
        u = k / rings
        bulge = math.sqrt(max(math.sin(math.pi * u), 0.08)) if seg.round else math.sin(math.pi * u) * 0.08 + 0.92
        rx = (seg.rx[0] + (seg.rx[1] - seg.rx[0]) * u) * bulge
        ry = (seg.ry[0] + (seg.ry[1] - seg.ry[0]) * u) * bulge
        c = seg.a + (seg.b - seg.a) * u
        for sd in range(sides):
            a = 2 * math.pi * sd / sides
            pts.append(c + np.array([rx * math.cos(a), ry * math.sin(a), 0.0]))
    for k in range(rings):
        for sd in range(sides):
            a, b = k * sides + sd, k * sides + (sd + 1) % sides
            tris += [(a, b, b + sides), (a, b + sides, a + sides)]
    for end, k in ((seg.a, 0), (seg.b, rings)):           # caps
        ci = len(pts)
        pts.append(end + (seg.b - seg.a) * (0.04 if k == rings else -0.04))
        for sd in range(sides):
            tris.append((ci, k * sides + sd, k * sides + (sd + 1) % sides))
    return np.array(pts), np.array(tris)


class Camera:
    def __init__(self, yaw=25.0, pitch=8.0, dist=3.6, target=(0, 0, 0.95), fov=35.0):
        self.yaw, self.pitch, self.dist, self.target, self.fov = yaw, pitch, dist, np.array(target, float), fov

    def eye(self):
        y, p = D(self.yaw), D(self.pitch)
        return self.target + self.dist * np.array([math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), math.sin(p)])

    def project(self, pts, w, h):
        """Screen points and depth. Yaw 0 looks at the front of the body (it faces +y)."""
        e = self.eye()
        f = self.target - e
        f /= np.linalg.norm(f)
        r = np.cross(f, np.array([0.0, 0.0, 1.0]))
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        q = pts - e
        x, y, z = q @ r, q @ u, q @ f
        z = np.maximum(z, 0.05)
        F = 0.5 * h / math.tan(D(self.fov) / 2)
        return np.stack([w / 2 + F * x / z, h / 2 - F * y / z], 1), z


def scene_triangles(sim=None, body=None, cam=None, w=640, h=720, light=(0.45, 0.75, 0.5), body_color="#cfc6b8"):
    """Triangles to paint, back to front: [(points 3x2, (r, g, b))]."""
    cam = cam or Camera()
    body = body if body is not None else (sim.body if sim else None)
    L = np.array(light, float)
    L /= np.linalg.norm(L)
    out = []

    def add(pts3, tris, color, two_sided=False, accent=None, bias=0.0):
        p2, dz = cam.project(pts3, w, h)
        a, b, c = pts3[tris[:, 0]], pts3[tris[:, 1]], pts3[tris[:, 2]]
        n = np.cross(b - a, c - a)
        nl = np.linalg.norm(n, axis=1)
        n = n / np.maximum(nl, 1e-12)[:, None]
        lam = n @ L
        lam = np.abs(lam) if two_sided else np.clip(lam, 0, 1)
        shade = 0.35 + 0.65 * lam
        depth = (dz[tris[:, 0]] + dz[tris[:, 1]] + dz[tris[:, 2]]) / 3 - bias
        col = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], float)
        acc = np.array([201, 162, 39], float)
        for k in range(len(tris)):
            cc = acc if accent is not None and accent[k] else col
            out.append((depth[k], p2[tris[k]], tuple(int(v) for v in np.clip(cc * shade[k], 0, 255))))

    if body is not None:
        for seg in body.segments:
            pts, tris = _segment_mesh(seg)
            R, P = body.R[seg.joint], body.P[seg.joint]
            add(pts @ R.T + P, tris, body_color, two_sided=True)
    if sim is not None:
        em = sim.c.embroidered
        acc = em[sim.c.tris].all(1) if em is not None else None
        add(sim.c.x, sim.c.tris, sim.c.color, two_sided=True, accent=acc, bias=0.03)
    out.sort(key=lambda t: -t[0])
    return out


def render_image(sim=None, body=None, cam=None, w=640, h=720, background="#f4f1ea", title=""):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (w, h), background)
    d = ImageDraw.Draw(img)
    d.ellipse([w * 0.3, h * 0.9, w * 0.7, h * 0.96], fill="#e2ddd2")
    for _depth, pts, col in scene_triangles(sim, body, cam, w, h):
        d.polygon([tuple(p) for p in pts], fill=col)
    if title:
        from .render import _font
        d.text((12, 10), title, fill="#2b2520", font=_font(16))
    return img


def obj_text(sim, body=None):
    """The moment as a 3D model (OBJ, metres, z up) for Blender or other 3D programs."""
    lines = ["# Fdesigner Studio garment in motion", "o garment"]
    for p in sim.c.x:
        lines.append("v %.5f %.5f %.5f" % tuple(p))
    for a, b, c in sim.c.tris:
        lines.append("f %d %d %d" % (a + 1, b + 1, c + 1))
    off = len(sim.c.x)
    body = body if body is not None else sim.body
    if body is not None:
        lines.append("o body")
        for seg in body.segments:
            pts, tris = _segment_mesh(seg)
            R, P = body.R[seg.joint], body.P[seg.joint]
            for p in pts @ R.T + P:
                lines.append("v %.5f %.5f %.5f" % tuple(p))
            for a, b, c in tris:
                lines.append("f %d %d %d" % (a + 1 + off, b + 1 + off, c + 1 + off))
            off += len(pts)
    return "\n".join(lines) + "\n"


def record(sims, seconds, cam=None, w=480, h=600, titles=None, progress=None):
    """Run one or more simulations side by side and return the frames (PIL images)."""
    frames = []
    n = int(seconds * sims[0].fps)
    for k in range(n):
        tiles = []
        for i, s in enumerate(sims):
            s.step()
            tiles.append(render_image(s, cam=cam, w=w, h=h, title=(titles or [""] * len(sims))[i]))
        if len(tiles) == 1:
            frames.append(tiles[0])
        else:
            from PIL import Image
            im = Image.new("RGB", (w * len(tiles) + 6 * (len(tiles) - 1), h), "#888")
            for i, t in enumerate(tiles):
                im.paste(t, (i * (w + 6), 0))
            frames.append(im)
        if progress:
            progress(k + 1, n)
    return frames


def save_gif(frames, path, fps=30):
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(1000 / fps), loop=0, optimize=False)


def save_video(frames, path, fps=30):
    """MP4 through ffmpeg if it is installed (sudo apt install ffmpeg); returns False if not."""
    import shutil
    import subprocess
    exe = shutil.which("ffmpeg")
    if not exe:
        return False
    w, h = frames[0].size
    w2, h2 = w - w % 2, h - h % 2
    p = subprocess.Popen([exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w2, h2),
                          "-r", str(fps), "-i", "-", "-pix_fmt", "yuv420p", "-c:v", "libx264", path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.crop((0, 0, w2, h2)).tobytes())
    p.stdin.close()
    return p.wait() == 0
