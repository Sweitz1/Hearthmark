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
    patterned = sum(1 for s in design.shapes if design.has_tile(s))
    if patterned:
        out.append(Problem("warn", "%d shapes have a seed pattern or material, which sews in one color until it is turned "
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
            if design.has_tile(s):
                new.extend(areas_for(design, s))
            else:
                new.append(s)
        design.shapes = new
        return "Turned the patterns and materials into stitch areas."
    if fix == "lighten":
        design.density = round(design.density * 1.15, 3)
        return "Spaced the fill rows 15% further apart."
    return ""


def check_relief(design):
    """Problems for a leather stamp, emboss plate or relief."""
    from . import relief
    if not design.shapes:
        return [Problem("info", "The design is empty. Add a picture, a drawing or some text.")]
    out = []
    r = relief.settings(design)
    hw, hh = hoops.size(design.hoop)
    b = design.bounds()
    if b and (b[0] < -0.01 or b[1] < -0.01 or b[2] > hw + 0.01 or b[3] > hh + 0.01):
        out.append(Problem("stop", "Part of the design is outside the plate.", "fit-hoop", "Fit to plate"))
    thin = [s for s in design.shapes if not s.is_area and 0 < (s.line_width or 1.0) < 0.8]
    narrow = [s for s in design.shapes if s.is_area and s.geometry.buffer(-0.4).is_empty]
    if thin or narrow:
        out.append(Problem("warn", "%d pieces are thinner than 0.8 mm. They may not print cleanly or may "
                           "tear the leather." % (len(thin) + len(narrow))))
    if r["depth"] > 3.0:
        out.append(Problem("warn", "The design is %.1f mm high. Most leather takes 1 to 2.5 mm; deeper "
                           "stamps can cut through thin leather." % r["depth"]))
    if r["bevel"] * 2 > r["depth"] * 3:
        out.append(Problem("info", "The edge slope is wide for this height, so edges will look soft."))
    if r["kind"] in ("stamp", "plate"):
        out.append(Problem("info", "Stamps and plates are mirrored so the leather reads the right way."))
    out.append(Problem("info", "Print with 0.1 to 0.12 mm layers and 100% infill so the stamp does not "
                       "squash. Test on a scrap of the same leather first."))
    return out


def areas_for(design, shape, max_colors=None):
    """Stitch areas (one per thread color) for a shape filled with a seed pattern or a material."""
    from . import patterns
    if shape.material and shape.material.get("key") in design.textures:
        n = max_colors or 5
        return patterns.to_areas(shape, max_colors=min(colors.NEEDLES, n), tile=design.tile_image(shape, 512))
    n = max_colors or len(shape.pattern.get("palette", [])) + 1
    return patterns.to_areas(shape, max_colors=min(colors.NEEDLES, n))
