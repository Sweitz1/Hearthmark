"""A simple synthetic body (elliptical tubes) for testing the scan measuring. Millimetres, z up."""
import math
import numpy as np


def tube(rings, n=48):
    """rings: [(z, cx, cy, rx, ry)] bottom to top -> closed tube (caps at both ends)."""
    v, f = [], []
    for z, cx, cy, rx, ry in rings:
        for k in range(n):
            a = 2 * math.pi * k / n
            v.append((cx + rx * math.cos(a), cy + ry * math.sin(a), z))
    for r in range(len(rings) - 1):
        for k in range(n):
            a, b = r * n + k, r * n + (k + 1) % n
            c, d = a + n, b + n
            f += [(a, b, d), (a, d, c)]
    for idx, z in ((0, rings[0][0]), (len(rings) - 1, rings[-1][0])):
        v.append((rings[idx][1], rings[idx][2], z))
        ci = len(v) - 1
        for k in range(n):
            f.append((ci, idx * n + k, idx * n + (k + 1) % n))
    return v, f


def ellipse_perimeter(rx, ry):
    h = ((rx - ry) / (rx + ry)) ** 2
    return math.pi * (rx + ry) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def body(H=1660.0, bust=(150, 110), waist=(120, 85), hip=(165, 120)):
    parts = []
    crotch, hip_z, waist_z, bust_z, armpit, neck_z = 0.47 * H, 0.52 * H, 0.62 * H, 0.70 * H, 0.735 * H, 0.84 * H
    for side in (-1, 1):   # legs
        parts.append(tube([(0, side * 85, 0, 45, 45), (0.285 * H, side * 85, 0, 55, 55),
                           (crotch - 5, side * 80, 0, 80, 75)]))
    parts.append(tube([(crotch - 40, 0, 0, hip[0] * 0.95, hip[1] * 0.9), (hip_z, 0, 0, *hip),
                       (waist_z, 0, 0, *waist), (bust_z, 0, 0, *bust), (armpit + 30, 0, 0, bust[0] * 0.95, bust[1]),
                       (0.80 * H, 0, 0, 170, 90), (0.82 * H, 0, 0, 60, 55), (neck_z, 0, 0, 55, 52), (0.87 * H, 0, 0, 58, 55),
                       (0.93 * H, 0, 0, 80, 95), (H, 0, 0, 40, 40)]))
    for side in (-1, 1):   # arms, a little away from the body (A-pose)
        parts.append(tube([(0.45 * H, side * 260, 0, 30, 30), (armpit - 60, side * 215, 0, 48, 46),
                           (0.79 * H, side * 190, 0, 55, 50)]))
    v, f = [], []
    for pv, pf in parts:
        off = len(v)
        v += pv
        f += [(a + off, b + off, c + off) for a, b, c in pf]
    return np.array(v), np.array(f), dict(bust=ellipse_perimeter(*bust), waist=ellipse_perimeter(*waist),
                                         hip=ellipse_perimeter(*hip), height=H, waist_z=waist_z)
