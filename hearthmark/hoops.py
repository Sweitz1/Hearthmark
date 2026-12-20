"""Common hoop sizes (sewing field, millimetres). The person can add their own in Settings."""

HOOPS = [
    ("4x4", "4 x 4 in (100 x 100 mm)", 100, 100),
    ("5x7", "5 x 7 in (130 x 180 mm)", 130, 180),
    ("6x10", "6 x 10 in (160 x 260 mm)", 160, 260),
    ("8x8", "8 x 8 in (200 x 200 mm)", 200, 200),
    ("12x8", "12 x 8 in (300 x 200 mm)", 300, 200),
    ("cap", "Cap frame (130 x 50 mm)", 130, 50),
    ("14x8", "14 x 8 in (360 x 200 mm)", 360, 200),
]

DEFAULT_HOOP = "5x7"

# Work areas for leather stamps, emboss plates and relief tiles (sized for common 3D printer beds)
PLATES = [
    ("plate-50", "Small stamp, 50 x 50 mm", 50, 50),
    ("plate-100", "Stamp or plate, 100 x 100 mm", 100, 100),
    ("plate-150", "Plate, 150 x 150 mm", 150, 150),
    ("plate-200x100", "Belt or wallet panel, 200 x 100 mm", 200, 100),
    ("plate-220", "Large plate, 220 x 220 mm", 220, 220),
]

DEFAULT_PLATE = "plate-100"


def get(key):
    for k, label, w, h in HOOPS + PLATES:
        if k == key:
            return k, label, w, h
    return get(DEFAULT_HOOP)


def size(key):
    _, _, w, h = get(key)
    return w, h
