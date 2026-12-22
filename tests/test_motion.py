import os

import numpy as np

from hearthmark import importers, motion, sewing
from hearthmark.model import Design

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "data", "samples")


def _skirt(flare=150):
    pat = sewing.new_pattern("Skirt", "skirt")
    pat["options"]["flare"] = flare
    return pat


def test_body_from_measurements():
    m = sewing.standard_size("women", "12")
    b = motion.Body(m)
    top = max(max((b.P[s.joint] + b.R[s.joint] @ s.b)[2], (b.P[s.joint] + b.R[s.joint] @ s.a)[2]) for s in b.segments)
    assert abs(top - m["height"] / 1000) < 0.08
    assert abs(b.P["spine"][2] - m["waist_to_floor"] / 1000) < 1e-6
    # bones keep their length in any pose
    before = np.linalg.norm(b.P["l_knee"] - b.P["l_hip"])
    for t in np.linspace(0, 2, 9):
        motion.pose_body(b, "walk", t)
        assert abs(np.linalg.norm(b.P["l_knee"] - b.P["l_hip"]) - before) < 1e-9
        assert abs(min(b.P["l_ankle"][2], b.P["r_ankle"][2]) - 0.075) < 1e-6     # a foot on the floor


def test_skirt_hangs_and_moves_stably():
    for mv in ("stand", "walk", "turn", "twirl", "sway"):
        sim = motion.simulation_for(_skirt(), motion.Setup("velvet", motion=mv), "draft")
        for _ in range(15):
            sim.step()
        x = sim.c.x
        assert np.isfinite(x).all(), mv
        # no column is stretched more than 3 % beyond the fabric's length
        top = x[np.arange(len(x)) % sim.c.cols]
        assert (np.linalg.norm(x - top, axis=1) <= sim.c.tether_len * 1.03 + 1e-6).all(), mv
        s = sim.summary()
        assert 0 < s["hem_height_cm"] < 110 and s["flare_avg_cm"] > 10, (mv, s)


def test_hem_weights_add_the_right_mass():
    base = motion.simulation_for(_skirt(), motion.Setup("chiffon"), "draft")
    chain = motion.simulation_for(_skirt(), motion.Setup("chiffon", weight=motion.HemWeight("chain", 20)), "draft")
    pat = _skirt()
    m = sewing.standard_size("women", "12")
    hem_circ = 4 * ((m["hip"] + 40) / 4 + 150) / 1000
    added = (chain.c.mass.sum() - base.c.mass.sum()) * 1000
    assert abs(added - 20 * hem_circ) < 0.01
    w = motion.simulation_for(pat, motion.Setup("chiffon", weight=motion.HemWeight("weights", grams_each=2,
                                                                                       spacing_cm=10)), "draft")
    count = round(hem_circ / 0.10)
    assert abs((w.c.mass.sum() - base.c.mass.sum()) * 1000 - 2 * count) < 0.01
    # chiffon weighs its g/m2 over the pattern's area
    assert abs(base.c.mass.sum() - base.c.area.sum() * 30 / 1000) < 1e-9


def test_heavier_hem_is_slower_to_flare():
    """A weighted hem has more inertia: as the twirl speeds up it flares out later."""
    a = motion.simulation_for(_skirt(250), motion.Setup("chiffon", motion="twirl"), "draft")
    b = motion.simulation_for(_skirt(250), motion.Setup("chiffon", motion="twirl",
                                                         weight=motion.HemWeight("chain", 40)), "draft")
    for _ in range(75):
        a.step()
        b.step()
    fa = np.array(a.history)[30:75, 1].mean()
    fb = np.array(b.history)[30:75, 1].mean()
    assert fb < fa


def _design(tmp_path):
    d = Design(name="Leaf border", hoop="8x8")
    d.shapes = importers.load_svg(os.path.join(SAMPLES, "collar-leaf-spray.svg"))
    d.fit_to_hoop(0.5)
    p = str(tmp_path / "leaf.hmk")
    d.save(p)
    return p


def test_embroidery_changes_the_fabric(tmp_path):
    emb = motion.embroidery_from_design(_design(tmp_path), "hem", "cutaway")
    assert emb.stitches > 100 and emb.thread_m > 0.5
    assert abs(emb.thread_grams() - emb.thread_m * 1.4 * 0.027) < 1e-9
    assert emb.added_gsm() > motion.STABILIZERS["cutaway"][1]
    assert "stitches" in emb.describe(300, 0.25)
    plain = motion.simulation_for(_skirt(), motion.Setup("velvet"), "draft")
    sewn = motion.simulation_for(_skirt(), motion.Setup("velvet", embroidery=emb), "draft")
    mask = sewn.c.embroidered
    assert mask.any() and mask[sewn.c.hem].all()
    assert sewn.c.mass[mask].sum() > plain.c.mass[mask].sum()
    both = mask[sewn.c.links[:, 0]] & mask[sewn.c.links[:, 1]]
    assert (sewn.c.stiff[both] >= plain.c.stiff[both]).all() and (sewn.c.stiff[both] > plain.c.stiff[both]).any()
    loose = motion.Embroidery("x", 5000, 30, 100, 40, "front", "none")
    assert loose.pull() > motion.Embroidery("x", 5000, 30, 100, 40, "front", "cutaway").pull()


def test_drapes_and_exports(tmp_path):
    pat = sewing.new_pattern("Drapes", "drapes")
    sims = [motion.simulation_for(pat, motion.Setup("drapery-velvet", motion="breeze", weight=w), "draft")
            for w in (motion.HemWeight(), motion.HemWeight("weights", grams_each=20, spacing_cm=15))]
    frames = motion.record(sims, 0.2, motion.camera_for(pat), 200, 260, ["A", "B"])
    assert len(frames) == 6 and frames[0].size == (406, 260)
    assert all(np.isfinite(s.c.x).all() for s in sims)
    motion.save_gif(frames, str(tmp_path / "m.gif"))
    assert (tmp_path / "m.gif").stat().st_size > 1000
    obj = motion.obj_text(motion.simulation_for(_skirt(), motion.Setup(), "draft"))
    assert obj.count("\no ") == 2 and "\nf " in obj


def test_tops_and_trousers_move():
    for g in ("bodice", "trousers"):
        pat = sewing.new_pattern("T", g)
        sim = motion.simulation_for(pat, motion.Setup(fabric="linen", motion="walk"), "draft", engine="numpy")
        for _ in range(15):
            sim.step()
        c = sim.c
        assert np.isfinite(c.x).all()
        stretch = np.linalg.norm(c.x[c.links[:, 0]] - c.x[c.links[:, 1]], axis=1) / c.rest
        assert np.percentile(stretch, 99) < 1.5                 # the fabric is not torn apart
        b = sim.body
        if g == "bodice":                                       # long sleeves reach the wrists
            assert c.x[:, 2].min() < b.P["l_elbow"][2]
            assert set(c.pin_bone) == {"chest", "l_shoulder", "r_shoulder"}
        else:                                                   # trouser hems near the floor
            assert np.mean(c.x[c.hem, 2]) < 0.15
            assert set(c.pin_bone) == {"pelvis", "l_hip", "r_hip"}
