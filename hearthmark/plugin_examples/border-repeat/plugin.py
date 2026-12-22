"""Example plugin: copy it, rename the folder, and change it to make your own."""
from shapely.affinity import translate


def repeat(design):
    """Repeat the shapes side by side until the hoop is full (a border)."""
    b = design.bounds()
    if not b:
        return
    hw, _hh = design.hoop_size()
    w = b[2] - b[0] + 3.0
    n = max(1, int((hw - (b[2] - b[0])) // w) + 1)
    orig = list(design.shapes)
    for i in range(1, n):
        for sh in orig:
            c = sh.copy()
            c.id = c.id[:6] + "%04d" % i
            c.geometry = translate(sh.geometry, xoff=w * i)
            design.shapes.append(c)


def outline_list(design, path):
    with open(path, "w", encoding="utf-8") as f:
        for sh in design.shapes:
            f.write("%s\t%s\t%.1f mm2\n" % (sh.name or sh.id, sh.color, sh.geometry.area))


def register(api):
    api.add_tool("Repeat as a border", repeat)
    api.add_export("Shape list (text)", ".txt", outline_list)
