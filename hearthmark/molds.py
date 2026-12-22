"""Molds for casting: silicone, resin, plaster, wax, soap and chocolate.

* box_mold(design): a one-part open mold printed in one go. The relief is sunk into the floor,
  mirrored so the cast reads right, with walls around it; pour, level, let it set, pop it out.
  Tells you how much material to mix.
* two_part(model): a two-part mold for any 3D object (an STL, 3MF, OBJ or a scan), split in the middle,
  with keys so the halves line up and a pour hole. Needs the Studio engines (trimesh, manifold3d).

Print molds in PETG or resin; for food (chocolate) or skin contact, print a master and make a
food-safe or skin-safe silicone mold from it instead.
"""
import numpy as np

from . import relief

DEFAULTS = {"wall": 6.0, "floor": 2.0, "cast": 4.0}


def box_heights(design, px_per_mm=4.0, wall=6.0, floor=2.0, cast=4.0):
    """Heights of the mold above its floor, and the cavity volume in ml."""
    o = dict(relief.settings(design))
    h, _org, k = relief.height_map(design, px_per_mm, {"kind": "relief"})
    h = h[:, ::-1]                              # mirrored: the cast's design face lies on the floor
    hmax = float(h.max())
    inside = hmax - h                           # the design sinks into the floor
    rim = hmax + cast                           # the cast's back stands `cast` mm above the deepest point
    w = int(round(wall * k))
    full = np.pad(inside, w, mode="constant", constant_values=rim)
    vol_mm3 = float((rim - inside).sum()) / (k * k)
    return np.ascontiguousarray(full, np.float32), k, vol_mm3 / 1000.0, o


def box_mold(design, path, step_mm=0.25, **kw):
    s = dict(DEFAULTS)
    s.update({a: b for a, b in kw.items() if b is not None})
    k = max(4.0, 2.0 / step_mm)
    h, k, ml, _o = box_heights(design, k, s["wall"], s["floor"], s["cast"])
    verts, tris = relief.mesh(h, k, s["floor"], step_mm)
    data = relief.threemf_bytes(verts, tris, design.name + " mold") if path.lower().endswith(".3mf") \
        else relief.stl_bytes(verts, tris, design.name + " mold")
    with open(path, "wb") as f:
        f.write(data)
    return {"ml": ml, "width": h.shape[1] / k, "depth": h.shape[0] / k, "height": s["floor"] + float(h.max())}


def two_part(model_path, out_base, wall=8.0, key_mm=5.0, pour_mm=6.0):
    """Two halves (out_base + ' top.stl' and ' bottom.stl'). Returns the paths."""
    try:
        import manifold3d as mf
        import trimesh
    except ImportError as e:
        raise RuntimeError("Two-part molds need the Studio engines: run  fdesigner setup --edition studio") from e
    m = trimesh.load(model_path, force="mesh")
    if not m.is_watertight:
        trimesh.repair.fill_holes(m)
    lo, hi = m.bounds
    c = (lo + hi) / 2
    size = hi - lo + 2 * wall
    obj = mf.Manifold(mesh=mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                                   tri_verts=np.asarray(m.faces, np.uint32)))
    if obj.is_empty():
        raise ValueError("That model is not a closed solid; try repairing it in MeshLab first.")
    zmid = float(c[2])
    box = mf.Manifold.cube(size.tolist(), center=True).translate(c.tolist())
    half_lo = mf.Manifold.cube([size[0], size[1], size[2] / 2], center=False).translate(
        [float(c[0] - size[0] / 2), float(c[1] - size[1] / 2), float(c[2] - size[2] / 2)])
    bottom = (box ^ half_lo) - obj
    top = (box - half_lo) - obj
    # keys: half spheres at four corners, bumps on the bottom, sockets in the top
    dx, dy = size[0] / 2 - wall / 2, size[1] / 2 - wall / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            ball = mf.Manifold.sphere(key_mm / 2, 32).translate([float(c[0] + sx * dx), float(c[1] + sy * dy), zmid])
            bottom = bottom + (ball ^ (box - half_lo))
            top = top - ball
    pour = mf.Manifold.cylinder(size[2], pour_mm / 2, pour_mm / 2, 32).translate([float(c[0]), float(c[1]), zmid])
    top = top - pour
    out = []
    for part, name in ((bottom, "bottom"), (top, "top")):
        mm = part.to_mesh()
        t = trimesh.Trimesh(np.asarray(mm.vert_properties)[:, :3], np.asarray(mm.tri_verts))
        p = "%s %s.stl" % (out_base, name)
        t.export(p)
        out.append(p)
    return out
