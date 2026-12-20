"""Fabric presets. Each preset sets the stitch settings that suit the fabric.

All sizes are millimetres. The values are sensible starting points, not rules:
always stitch a sample on a scrap of the same fabric first.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Fabric:
    key: str
    name: str
    fill_spacing: float      # distance between fill rows
    fill_stitch: float       # length of each fill stitch
    satin_spacing: float     # distance between satin zig-zags
    run_stitch: float        # running stitch length
    pull_comp: float         # how much shapes are widened to make up for thread pull
    edge_underlay: bool      # a running stitch just inside the edge, under the top stitches
    fill_underlay: float     # spacing of a light fill under the top fill; 0 = none
    max_density: float       # stitches per square millimetre before we warn
    notes: tuple


FABRICS = {
    f.key: f for f in (
        Fabric("velvet", "Velvet (including second-chance drapery velvet)", 0.45, 3.5, 0.45, 2.5, 0.25,
               True, 2.0, 5.0,
               ("Lay water-soluble topping on the velvet so stitches don't sink into the pile.",
                "Use cut-away stabilizer underneath. Hoop gently, or float the velvet, to avoid hoop burn.",
                "Brush the pile in one direction before hooping.")),
        Fabric("satin", "Satin and silk", 0.40, 3.0, 0.40, 2.0, 0.15,
               True, 0.0, 6.0,
               ("Use a light tear-away or cut-away stabilizer and a fine (size 65/9 or 75/11) needle.",
                "Keep designs light: dense fills pucker slippery fabric.")),
        Fabric("wool", "Wool suiting", 0.40, 3.5, 0.40, 2.5, 0.25,
               True, 2.5, 6.0,
               ("Use cut-away stabilizer. Topping helps on textured weaves.",)),
        Fabric("cotton", "Cotton and linen", 0.40, 3.5, 0.40, 2.5, 0.20,
               True, 0.0, 6.5,
               ("Medium tear-away stabilizer works for most cotton.",)),
        Fabric("denim", "Denim and canvas", 0.40, 4.0, 0.40, 3.0, 0.20,
               True, 0.0, 7.0,
               ("Use a size 90/14 needle. Tear-away stabilizer is enough on heavy denim.",)),
        Fabric("leather", "Leather and faux leather", 0.55, 4.0, 0.50, 3.0, 0.10,
               False, 0.0, 4.0,
               ("Every needle hole is permanent: test on scrap and keep designs open.",
                "Use a leather needle and tear-away stabilizer. Don't pin inside the design area.")),
    )
}

DEFAULT_FABRIC = "cotton"


def get(key):
    return FABRICS.get(key) or FABRICS[DEFAULT_FABRIC]
