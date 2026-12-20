"""Mood boards: one per project (a collection or season). Pictures, color and material swatches,
notes and the collection's own designs, pinned on a large board.

Stored as <project>/moodboard.json; pictures pinned from elsewhere are copied into the project's
Pictures folder first, so the project folder holds everything and can be moved or backed up whole.
"""
import json
import os
import uuid

FORMAT = "hearthmark-moodboard"
BOARD_W, BOARD_H = 1600, 1000          # board units (pixels at 100%)


def path_for(project_path):
    return os.path.join(project_path, "moodboard.json")


def new_item(kind, x=40, y=40, w=240, h=240, **kw):
    d = {"id": uuid.uuid4().hex[:8], "type": kind, "x": x, "y": y, "w": w, "h": h}
    d.update(kw)
    return d


def load(project_path):
    try:
        with open(path_for(project_path), encoding="utf-8") as f:
            d = json.load(f)
        if d.get("format") == FORMAT:
            return d
    except (OSError, ValueError):
        pass
    from . import project
    return {"format": FORMAT, "title": project.info(project_path)["name"], "background": "#f7f4ee", "items": []}


def save(project_path, board):
    board = dict(board, format=FORMAT)
    tmp = path_for(project_path) + ".saving"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(board, f, indent=1)
    os.replace(tmp, path_for(project_path))


def resolve(project_path, rel):
    return rel if os.path.isabs(rel) else os.path.join(project_path, rel)


def pin_picture(project_path, board, src, x=40, y=40):
    """Copy the picture into the project (if it is not already there) and pin it."""
    from . import project
    from PIL import Image
    src = os.path.abspath(src)
    if not src.startswith(os.path.abspath(project_path) + os.sep):
        src = project.add_file(project_path, src)
    rel = os.path.relpath(src, project_path)
    with Image.open(src) as im:
        w, h = im.size
    k = 280.0 / max(w, h)
    item = new_item("picture", x, y, round(w * k), round(h * k), path=rel)
    board["items"].append(item)
    return item


def render(project_path, board, scale=1.0):
    """The board as one picture (for export, the project page and the tech pack)."""
    from PIL import Image, ImageDraw
    from . import colors, materials, project
    from .render import _font
    W, H = int(BOARD_W * scale), int(BOARD_H * scale)
    img = Image.new("RGB", (W, H), colors.hex_to_rgb(board.get("background", "#f7f4ee")))
    d = ImageDraw.Draw(img)
    title_font = _font(int(42 * scale))
    d.text((int(40 * scale), int(24 * scale)), board.get("title", ""), fill=(43, 37, 32), font=title_font)
    for it in board["items"]:
        x, y, w, h = (int(v * scale) for v in (it["x"], it["y"], it["w"], it["h"]))
        if w < 2 or h < 2:
            continue
        t = it["type"]
        try:
            if t == "picture":
                with Image.open(resolve(project_path, it["path"])) as p:
                    img.paste(p.convert("RGB").resize((w, h)), (x, y))
            elif t == "design":
                data = project.preview(resolve(project_path, it["path"]))
                if data:
                    import io
                    with Image.open(io.BytesIO(data)) as p:
                        p = p.convert("RGB")
                        p.thumbnail((w, h))
                        img.paste(p, (x + (w - p.width) // 2, y + (h - p.height) // 2))
            elif t == "swatch":
                d.rectangle([x, y, x + w, y + h], fill=colors.hex_to_rgb(it["color"]))
                f = _font(max(10, int(16 * scale)))
                lab = "%s  %s" % (colors.thread_name(it["color"]), it["color"])
                d.rectangle([x, y + h - int(28 * scale), x + w, y + h], fill=(255, 255, 255))
                d.text((x + int(8 * scale), y + h - int(22 * scale)), lab, fill=(43, 37, 32), font=f)
            elif t == "material":
                rgb, hh, g = materials.builtin_maps(it["material"], 256)
                tile = Image.fromarray(materials.shade(rgb, hh, gloss=g), "RGB").resize((w, h))
                img.paste(tile, (x, y))
                f = _font(max(10, int(16 * scale)))
                d.rectangle([x, y + h - int(28 * scale), x + w, y + h], fill=(255, 255, 255))
                d.text((x + int(8 * scale), y + h - int(22 * scale)), it.get("name", ""), fill=(43, 37, 32), font=f)
            elif t == "note":
                d.rectangle([x, y, x + w, y + h], fill=(255, 246, 214), outline=(214, 196, 150))
                f = _font(max(10, int(18 * scale)))
                _wrap_text(d, it.get("text", ""), x + int(12 * scale), y + int(10 * scale), w - int(24 * scale), f)
        except (OSError, KeyError, ValueError):
            d.rectangle([x, y, x + w, y + h], outline=(200, 80, 80))
    return img


def _wrap_text(d, text, x, y, width, font):
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = (line + " " + word).strip()
            if d.textlength(trial, font=font) > width and line:
                d.text((x, y), line, fill=(43, 37, 32), font=font)
                y += font.size + 6
                line = word
            else:
                line = trial
        d.text((x, y), line, fill=(43, 37, 32), font=font)
        y += font.size + 6


def export(project_path, board, path):
    img = render(project_path, board, 1.5)
    if path.lower().endswith(".pdf"):
        img.save(path, "PDF", resolution=150)
    else:
        img.save(path)
    return path
