"""Privacy for body scans: keep the measurements, show only a faceless base model.

A 3D scan shows a real person's body and face. Fdesigner Studio reads a scan only to measure it:
* the measurements go into the person's profile (folder readable only by you);
* the profile records that a scan was used and when, never the scan's file name (names of scan
  files often hold a person's name);
* garments are shown and exported on a plain mannequin made from the measurements, with no face
  and no body detail ("base model");
* the scan file itself is left where it is and never copied, unless you turn on "Keep a private
  copy of scans", which puts it in Measurements/Scans, readable only by you.
Delete scans you no longer need, from your computer and from the scanner's cloud account.
"""
import datetime
import os
import shutil

from . import paths

NOTE = ("Only the measurements were kept. The scan file was read and left where it is: delete it, and the "
        "copy in the scanner's cloud, when you no longer need it.")


def scan_note(path, when=None):
    ext = os.path.splitext(path)[1].lstrip(".").upper() or "file"
    kind = "3D scan" if ext in ("OBJ", "PLY", "STL", "GLB", "GLTF", "3MF", "OFF", "DAE") else "scanner report"
    return "%s (%s), %s" % (kind, ext, (when or datetime.date.today()).isoformat())


def keep_copy(path, profile_name):
    """A private copy of the scan, only when the person asked for one. Returns its path."""
    from . import sewing
    d = paths.sub("Measurements", "Scans")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    ext = os.path.splitext(path)[1].lower()
    dest = os.path.join(d, "%s %s%s" % (sewing._safe(profile_name), datetime.date.today().isoformat(), ext))
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(d, "%s %s (%d)%s" % (sewing._safe(profile_name), datetime.date.today().isoformat(), n, ext))
        n += 1
    shutil.copyfile(path, dest)
    os.chmod(dest, 0o600)
    return dest


def base_model(measures):
    """(vertices in metres, triangles) of the faceless mannequin for these measurements."""
    import numpy as np
    from .motion import Body, _segment_mesh
    body = Body(measures)
    vs, ts, off = [], [], 0
    for seg in body.segments:
        pts, tris = _segment_mesh(seg)
        R, P = body.R[seg.joint], body.P[seg.joint]
        vs.append(pts @ R.T + P)
        ts.append(np.asarray(tris) + off)
        off += len(pts)
    return np.concatenate(vs), np.concatenate(ts)


def write_base_model(measures, path):
    """OBJ (metres, z up) or STL (millimetres) of the base model, for Blender, CLO-style tools or printing a
    dress form. Returns the path."""
    v, t = base_model(measures)
    if path.lower().endswith(".stl"):
        from . import relief
        with open(path, "wb") as f:
            f.write(relief.stl_bytes((v * 1000).astype("float32"), t.astype("int32"), "Fdesigner base model"))
        return path
    with open(path, "w") as f:
        f.write("# Fdesigner Studio base model: a plain mannequin made from measurements (no face, no scan data)\n")
        f.write("o base_model\n")
        for p in v:
            f.write("v %.5f %.5f %.5f\n" % tuple(p))
        for a, b, c in t:
            f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
    return path


def keep_scans():
    from . import stack
    return bool(stack.load_settings().get("keep_scans", False))


def set_keep_scans(on):
    from . import stack
    s = stack.load_settings()
    s["keep_scans"] = bool(on)
    stack.save_settings(s)
