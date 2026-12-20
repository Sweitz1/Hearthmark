"""The check panel: problems in plain words, each with an optional Fix."""
import math
from dataclasses import dataclass

from . import colors, fabrics, hoops
from .stitches import STITCH


@dataclass
class Problem:
    level: str          # "stop" (must fix), "warn" (should look), "info" (good to know)
    message: str
    fix: str = ""       # id of the fix, or "" when there is no automatic fix
    fix_label: str = ""


def check(design, plan=None):
    out = []
    fab = fabrics.get(design.fabric)
    hw, hh = hoops.size(design.hoop)
    if not design.shapes:
        return [Problem("info", "The design is empty. Add a picture, a drawing or some text.")]
    n_colors = len(design.colors_used())
    if n_colors > colors.NEEDLES:
        out.append(Problem("stop", "The design has %d colors but the machine has %d needles." % (n_colors, colors.NEEDLES),
                           "merge-colors", "Merge to 8 colors"))
    b = design.bounds()
    if b and (b[0] < -0.01 or b[1] < -0.01 or b[2] > hw + 0.01 or b[3] > hh + 0.01):
        out.append(Problem("stop", "Part of the design is outside the hoop.", "fit-hoop", "Fit to hoop"))
    if plan is not None:
        count = plan.stitch_count()
        if count == 0:
            out.append(Problem("warn", "No stitches were made. Shapes may be too small (under 1 mm)."))
        if count > 60000:
            out.append(Problem("warn", "This design has {:,} stitches, which is a long sew (about {} minutes).".format(
                count, round(plan.minutes()))))
        short = _short_stitches(plan)
        if count and short / count > 0.05:
            out.append(Problem("warn", "%d very short stitches can break thread. Simplifying tiny details helps." % short))
        dense = _densest(plan)
        if dense > fab.max_density:
            out.append(Problem("warn", "Some areas are too dense for %s (%.1f stitches per mm², limit %.1f)." % (
                fab.name.split(" (")[0].lower(), dense, fab.max_density), "lighten", "Make lighter"))
    patterned = sum(1 for s in design.shapes if s.pattern)
    if patterned:
        out.append(Problem("warn", "%d shapes have a seed pattern, which sews in one color until it is turned "
                           "into stitch areas." % patterned, "pattern-areas", "Turn into stitch areas"))
    tiny = sum(1 for s in design.shapes if s.is_area and 0 < s.geometry.area < 1.0)
    if tiny:
        out.append(Problem("info", "%d tiny pieces (under 1 mm²) will be skipped." % tiny))
    for note in fab.notes[:1]:
        out.append(Problem("info", note))
    return out


def _short_stitches(plan):
    n = 0
    for b in plan.blocks:
        prev = None
        for x, y, c in b.points:
            if c == STITCH and prev is not None and math.dist(prev, (x, y)) < 0.4:
                n += 1
            prev = (x, y) if c == STITCH else None
    return n


def _densest(plan, cell=2.0):
    """Highest number of needle points per mm², measured on a 2 mm grid; ignores tie stitches' tiny areas."""
    grid = {}
    for b in plan.blocks:
        for x, y, c in b.points:
            if c == STITCH:
                k = (int(x // cell), int(y // cell))
                grid[k] = grid.get(k, 0) + 1
    if not grid:
        return 0.0
    vals = sorted(grid.values())
    # use the 98th percentile so a single tie-off spot doesn't raise an alarm
    v = vals[min(len(vals) - 1, int(len(vals) * 0.98))]
    return v / (cell * cell)


def apply_fix(design, fix):
    """Apply an automatic fix. Returns a sentence saying what changed."""
    if fix == "merge-colors":
        design.merge_to_needles()
        return "Merged the closest colors so the design uses %d needles." % len(design.colors_used())
    if fix == "fit-hoop":
        design.fit_to_hoop()
        return "Scaled and centred the design to fit the hoop."
    if fix == "pattern-areas":
        from . import patterns
        new = []
        for s in design.shapes:
            if s.pattern and s.is_area:
                new.extend(patterns.to_areas(s, max_colors=min(colors.NEEDLES, len(s.pattern.get("palette", [])) + 1)))
            else:
                new.append(s)
        design.shapes = new
        return "Turned the patterns into stitch areas."
    if fix == "lighten":
        design.density = round(design.density * 1.15, 3)
        return "Spaced the fill rows 15% further apart."
    return ""
