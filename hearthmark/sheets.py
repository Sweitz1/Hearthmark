"""Spreadsheets without extra libraries: write and read Excel .xlsx and CSV tables."""
import csv
import datetime
import io
import zipfile
from xml.sax.saxutils import escape


def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets):
    """sheets: [(name, header, rows)]. Numbers stay numbers; everything else is text."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-'
                             'officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(len(sheets))) +
                   "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                   'Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' +
                   "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(n[:31]), i + 1, i + 1)
                           for i, (n, _h, _r) in enumerate(sheets)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
                   "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                           'worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1) for i in range(len(sheets))) +
                   "</Relationships>")
        for i, (_n, header, rows) in enumerate(sheets):
            out = ['<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/'
                   'spreadsheetml/2006/main"><sheetData>']
            for r, row in enumerate([header] + [list(x) for x in rows]):
                cells = []
                for c, v in enumerate(row):
                    ref = "%s%d" % (_col(c), r + 1)
                    if isinstance(v, bool) or v is None:
                        v = "" if v is None else str(v)
                    if isinstance(v, (int, float)):
                        cells.append('<c r="%s"><v>%s</v></c>' % (ref, repr(v) if isinstance(v, float) else v))
                    else:
                        cells.append('<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                                     % (ref, escape(str(v))))
                out.append('<row r="%d">%s</row>' % (r + 1, "".join(cells)))
            out.append("</sheetData></worksheet>")
            z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), "".join(out))
    return path


def read_xlsx(path, sheet=None):
    """Rows (lists of text) of the sheet called `sheet` (any case), or the first sheet."""
    import re
    from xml.etree import ElementTree as ET
    if sheet:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if "xl/_rels/workbook.xml.rels" in names else None
        target = None
        for sh in wb.iter():
            if sh.tag.endswith("}sheet") and sh.get("name", "").lower() == sheet.lower():
                rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), None)
                for rel in (rels if rels is not None else []):
                    if rel.get("Id") == rid:
                        target = "xl/" + rel.get("Target").lstrip("/").replace("xl/", "")
        if target:
            return _sheet_rows(path, target)
    from .scan import _xlsx_rows
    return _xlsx_rows(path)


def _sheet_rows(path, member):
    from xml.etree import ElementTree as ET
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si"):
                shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
        root = ET.fromstring(z.read(member))
    out = []
    for r in root.iter(ns + "row"):
        cells = []
        for c in r.iter(ns + "c"):
            v = c.find(ns + "v")
            t = c.get("t")
            if t == "s" and v is not None:
                cells.append(shared[int(v.text)])
            elif t == "inlineStr":
                cells.append("".join(x.text or "" for x in c.iter(ns + "t")))
            else:
                cells.append(v.text if v is not None else "")
        out.append(cells)
    return out


def read_table(path, sheet=None):
    """(header, rows) from .xlsx or .csv; the first row is the header."""
    if path.lower().endswith(".xlsx"):
        rows = read_xlsx(path, sheet)
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return [], []
    return [str(c).strip() for c in rows[0]], rows[1:]


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def today():
    return datetime.date.today().isoformat()
