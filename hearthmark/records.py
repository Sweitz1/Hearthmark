"""Studio records: what you bought, from whom, for how much, how much is left, and the digital library.

One SQLite database file (~/Fdesigner/Studio records.sqlite, readable only by you): no server, no
password. It is the main copy; spreadsheets are made from it and read back into it, so two copies
never drift apart. Receipts and library files are copied into ~/Fdesigner/Records and
~/Fdesigner/Library; the originals are never moved or deleted.
"""
import datetime
import hashlib
import os
import shutil
import sqlite3

from . import paths, sheets

KINDS = ["fabric", "thread", "leather", "stabilizer", "notion", "trim", "filament", "resin", "wood", "dye",
         "paper", "other"]
UNITS = ["m", "yd", "g", "kg", "ml", "spool", "piece", "sheet", "hide", "sq ft"]
LIB_KINDS = ["pattern", "design", "3D model", "texture", "picture", "font", "stitch file", "document", "other"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS suppliers (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, website TEXT DEFAULT '',
  contact TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS materials (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
  colour TEXT DEFAULT '', width_mm REAL, weight_gsm REAL, fibre TEXT DEFAULT '', unit TEXT NOT NULL DEFAULT 'm',
  left REAL NOT NULL DEFAULT 0, low_alert REAL DEFAULT 0, location TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS purchases (id INTEGER PRIMARY KEY, material_id INTEGER NOT NULL REFERENCES materials(id),
  supplier_id INTEGER REFERENCES suppliers(id), date TEXT NOT NULL, quantity REAL NOT NULL, unit_price REAL,
  total REAL, currency TEXT DEFAULT 'USD', order_ref TEXT DEFAULT '', receipt TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS used (id INTEGER PRIMARY KEY, material_id INTEGER NOT NULL REFERENCES materials(id),
  date TEXT NOT NULL, quantity REAL NOT NULL, for_what TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS library (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, path TEXT NOT NULL,
  original TEXT DEFAULT '', source TEXT DEFAULT '', license TEXT DEFAULT '', author TEXT DEFAULT '',
  tags TEXT DEFAULT '', added TEXT NOT NULL, sha256 TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS lib_sha ON library(sha256);
"""
# columns people see and edit in the tables, per table: (column, title)
COLUMNS = {
    "materials": [("id", "No."), ("kind", "Kind"), ("name", "Name"), ("colour", "Colour"), ("width_mm", "Width mm"),
                  ("weight_gsm", "Weight g/m\u00b2"), ("fibre", "Fibre"), ("unit", "Unit"), ("left", "Left"),
                  ("low_alert", "Warn below"), ("location", "Where it is"), ("notes", "Notes")],
    "purchases": [("id", "No."), ("date", "Date"), ("material_id", "Material no."), ("supplier_id", "Supplier no."),
                  ("quantity", "Quantity"), ("unit_price", "Price each"), ("total", "Total"), ("currency", "Currency"),
                  ("order_ref", "Order no."), ("receipt", "Receipt file"), ("notes", "Notes")],
    "suppliers": [("id", "No."), ("name", "Name"), ("website", "Website"), ("contact", "Contact"), ("notes", "Notes")],
    "used": [("id", "No."), ("date", "Date"), ("material_id", "Material no."), ("quantity", "Quantity"),
             ("for_what", "For")],
    "library": [("id", "No."), ("kind", "Kind"), ("title", "Title"), ("source", "Source"), ("license", "Licence"),
                ("author", "Author"), ("tags", "Tags"), ("added", "Added"), ("path", "File"), ("notes", "Notes")],
}
NUMERIC = {"id", "width_mm", "weight_gsm", "left", "low_alert", "material_id", "supplier_id", "quantity",
           "unit_price", "total"}


def db_path():
    return paths.sub("Studio records.sqlite")


def connect(path=None):
    path = path or db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    if new:
        os.chmod(path, 0o600)
    return con


def _copy_into(src, folder):
    os.makedirs(folder, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(src))
    dest, n = os.path.join(folder, base + ext), 2
    while os.path.exists(dest):
        dest, n = os.path.join(folder, "%s (%d)%s" % (base, n, ext)), n + 1
    shutil.copy2(src, dest)
    return dest


# ------------------------------------------------------------------ materials and purchases

def supplier(con, name, **kw):
    """The supplier's id, adding it when new."""
    name = name.strip()
    row = con.execute("SELECT id FROM suppliers WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
    if row:
        return row["id"]
    cols = ["name"] + [k for k in kw if k in ("website", "contact", "notes")]
    cur = con.execute("INSERT INTO suppliers (%s) VALUES (%s)" % (",".join(cols), ",".join("?" * len(cols))),
                      [name] + [kw[k] for k in cols[1:]])
    con.commit()
    return cur.lastrowid


def add_material(con, kind, name, unit="m", **kw):
    if kind not in KINDS:
        raise ValueError("Kind must be one of: %s" % ", ".join(KINDS))
    allowed = {c for c, _t in COLUMNS["materials"]} - {"id", "kind", "name", "unit"}
    cols = ["kind", "name", "unit"] + [k for k in kw if k in allowed]
    cur = con.execute("INSERT INTO materials (%s) VALUES (%s)" % (",".join(cols), ",".join("?" * len(cols))),
                      [kind, name, unit] + [kw[k] for k in cols[3:]])
    con.commit()
    return cur.lastrowid


def find_material(con, text, kind=None):
    q = "SELECT * FROM materials WHERE (name LIKE ? OR colour LIKE ?)" + (" AND kind = ?" if kind else "")
    args = ["%" + text + "%", "%" + text + "%"] + ([kind] if kind else [])
    return [dict(r) for r in con.execute(q + " ORDER BY name", args)]


def buy(con, material_id, quantity, unit_price=None, total=None, supplier_name=None, date=None, receipt=None,
        currency="USD", order_ref="", notes=""):
    """Record a purchase: adds the amount to what is left. A receipt file is copied into Records/Receipts."""
    if quantity <= 0:
        raise ValueError("The amount bought must be more than 0.")
    if total is None and unit_price is not None:
        total = round(unit_price * quantity, 2)
    if unit_price is None and total is not None:
        unit_price = round(total / quantity, 4)
    sid = supplier(con, supplier_name) if supplier_name else None
    rec = _copy_into(receipt, paths.sub("Records", "Receipts")) if receipt else ""
    cur = con.execute("INSERT INTO purchases (material_id, supplier_id, date, quantity, unit_price, total, currency, "
                      "order_ref, receipt, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (material_id, sid, date or sheets.today(), quantity, unit_price, total, currency, order_ref,
                       rec, notes))
    con.execute("UPDATE materials SET left = left + ? WHERE id = ?", (quantity, material_id))
    con.commit()
    return cur.lastrowid


def use(con, material_id, quantity, for_what="", date=None):
    """Take an amount off what is left (never below 0). Returns what is left."""
    con.execute("INSERT INTO used (material_id, date, quantity, for_what) VALUES (?,?,?,?)",
                (material_id, date or sheets.today(), quantity, for_what))
    con.execute("UPDATE materials SET left = MAX(0, left - ?) WHERE id = ?", (quantity, material_id))
    con.commit()
    return con.execute("SELECT left FROM materials WHERE id = ?", (material_id,)).fetchone()["left"]


def unit_cost(con, material_id):
    """Average price per unit over every purchase, or None."""
    r = con.execute("SELECT SUM(total) t, SUM(quantity) q FROM purchases WHERE material_id = ? AND total IS NOT NULL",
                    (material_id,)).fetchone()
    return round(r["t"] / r["q"], 4) if r["q"] else None


def low_stock(con):
    return [dict(r) for r in con.execute("SELECT * FROM materials WHERE low_alert > 0 AND left < low_alert ORDER BY kind, name")]


def enough(con, name, need, kind="fabric"):
    """(ok, line) whether the stock has `need` (in the material's unit) of a material named like `name`."""
    rows = find_material(con, name, kind)
    if not rows:
        return None, "No %s called \u201c%s\u201d in your records." % (kind, name)
    best = max(rows, key=lambda r: r["left"])
    ok = best["left"] >= need
    return ok, "%s: %.2f %s left, %.2f needed%s." % (best["name"], best["left"], best["unit"], need,
                                                     "" if ok else " \u2014 buy %.2f more" % (need - best["left"]))


def spending(con, year=None):
    year = year or datetime.date.today().year
    rows = con.execute("SELECT m.kind, SUM(p.total) t FROM purchases p JOIN materials m ON m.id = p.material_id "
                       "WHERE p.date LIKE ? GROUP BY m.kind ORDER BY t DESC", ("%d-%%" % year,))
    return [(r["kind"], round(r["t"] or 0, 2)) for r in rows]


# ------------------------------------------------------------------ digital library

EXT_KIND = {".hmp": "pattern", ".hmk": "design", ".json": "pattern", ".dxf": "pattern", ".svg": "design",
            ".stl": "3D model", ".obj": "3D model", ".3mf": "3D model", ".ply": "3D model", ".glb": "3D model",
            ".gltf": "3D model", ".jpg": "picture", ".jpeg": "picture", ".png": "picture", ".webp": "picture",
            ".ttf": "font", ".otf": "font", ".pes": "stitch file", ".dst": "stitch file", ".jef": "stitch file",
            ".exp": "stitch file", ".vp3": "stitch file", ".xxx": "stitch file", ".pdf": "document"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def library_add(con, src, kind=None, title=None, source="", license="", author="", tags="", notes="",
                is_body_scan=False):
    """Copy a file into ~/Fdesigner/Library/<kind> and record it. Returns the record id.

    A 3D scan of a person is refused here: measure it instead (privacy.py), which keeps only the
    measurements and a faceless base model."""
    if is_body_scan:
        raise ValueError("Scans of people are not kept in the library. Use Auto-measure from a scan: only the "
                         "measurements and a faceless base model are kept.")
    ext = os.path.splitext(src)[1].lower()
    kind = kind or EXT_KIND.get(ext, "other")
    if kind not in LIB_KINDS:
        raise ValueError("Kind must be one of: %s" % ", ".join(LIB_KINDS))
    digest = sha256(src)
    dup = con.execute("SELECT id FROM library WHERE sha256 = ?", (digest,)).fetchone()
    if dup:
        return dup["id"]
    dest = _copy_into(src, paths.sub("Library", kind.replace("3D model", "3D models").capitalize()))
    cur = con.execute("INSERT INTO library (kind, title, path, original, source, license, author, tags, added, "
                      "sha256, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (kind, title or os.path.splitext(os.path.basename(src))[0], dest, os.path.basename(src),
                       source, license, author, tags, sheets.today(), digest, notes))
    con.commit()
    return cur.lastrowid


def library_search(con, text="", kind=None):
    q, args = "SELECT * FROM library WHERE 1=1", []
    for word in text.split():
        q += " AND (title LIKE ? OR tags LIKE ? OR source LIKE ? OR author LIKE ? OR notes LIKE ? OR license LIKE ?)"
        args += ["%" + word + "%"] * 6
    if kind:
        q += " AND kind = ?"
        args.append(kind)
    return [dict(r) for r in con.execute(q + " ORDER BY added DESC, title", args)]


def library_forget(con, item_id):
    """Take an item out of the library list. Its file stays where it is (delete it yourself if you want)."""
    con.execute("DELETE FROM library WHERE id = ?", (item_id,))
    con.commit()


def library_check(con):
    """[(level, line)] for items with no licence, or a licence that may not allow selling."""
    from . import licensing
    out = []
    for r in con.execute("SELECT * FROM library ORDER BY title"):
        lic = (r["license"] or "").strip()
        if not lic:
            out.append((licensing.CHECK, "%s: no licence recorded. Add where it came from and its licence." % r["title"]))
        elif any(w in lic.lower() for w in ("personal", "non-commercial", "noncommercial", "nc")):
            out.append((licensing.STOP, "%s: %s \u2014 not for things you sell." % (r["title"], lic)))
        else:
            out.append((licensing.OK, "%s: %s" % (r["title"], lic)))
    return out


# ------------------------------------------------------------------ tables and spreadsheets

def rows(con, table):
    cols = [c for c, _t in COLUMNS[table]]
    return [[r[c] for c in cols] for r in con.execute("SELECT %s FROM %s ORDER BY id" % (",".join(cols), table))]


def update_cell(con, table, row_id, column, value):
    if column not in {c for c, _t in COLUMNS[table]} or column == "id":
        raise ValueError("That column cannot be changed.")
    if column in NUMERIC:
        value = None if str(value).strip() == "" else float(value)
    con.execute("UPDATE %s SET %s = ? WHERE id = ?" % (table, column), (value, row_id))
    con.commit()


def export_xlsx(con, path):
    """Every table as a sheet of one Excel file (opens in LibreOffice Calc, Excel, Google Sheets)."""
    return sheets.write_xlsx(path, [(t.capitalize(), [title for _c, title in COLUMNS[t]], rows(con, t))
                                    for t in ("materials", "purchases", "suppliers", "used", "library")])


def export_table(con, table, path):
    header = [title for _c, title in COLUMNS[table]]
    if path.lower().endswith(".csv"):
        return sheets.write_csv(path, header, rows(con, table))
    return sheets.write_xlsx(path, [(table.capitalize(), header, rows(con, table))])


def import_table(con, table, path):
    """Read a sheet back: rows with a No. that exists are updated, rows without one are added.
    Returns (added, updated). Nothing is ever deleted by an import."""
    header, data = sheets.read_table(path, table.capitalize())
    titles = {title.lower(): c for c, title in COLUMNS[table]}
    titles.update({c: c for c, _t in COLUMNS[table]})
    cols = [titles.get(h.lower()) for h in header]
    if "name" not in cols and "title" not in cols and table in ("materials", "suppliers", "library"):
        raise ValueError("The sheet needs a Name (or Title) column. Export once to see the layout.")
    added = updated = 0
    for r in data:
        rec = {}
        for c, v in zip(cols, r):
            if not c:
                continue
            v = str(v).strip()
            if c in NUMERIC:
                try:
                    rec[c] = float(v) if v else None
                except ValueError:
                    rec[c] = None
            else:
                rec[c] = v
        rid = rec.pop("id", None)
        if rid and con.execute("SELECT 1 FROM %s WHERE id = ?" % table, (int(rid),)).fetchone():
            for c, v in rec.items():
                con.execute("UPDATE %s SET %s = ? WHERE id = ?" % (table, c), (v, int(rid)))
            updated += 1
        elif rec:
            if table == "materials":
                rec.setdefault("kind", "other")
                rec.setdefault("unit", "m")
                rec["left"] = rec.get("left") or 0
            if table == "library":
                rec.setdefault("kind", "other")
                rec.setdefault("path", "")
                rec.setdefault("added", sheets.today())
            if table in ("purchases", "used"):
                rec.setdefault("date", sheets.today())
            keys = [k for k in rec if rec[k] is not None]
            con.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ",".join(keys), ",".join("?" * len(keys))),
                        [rec[k] for k in keys])
            added += 1
    con.commit()
    return added, updated
