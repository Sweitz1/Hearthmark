"""Studio records: materials, purchases, suppliers, what was used, and the digital library.

Each tab is a simple table you can type in (changes are saved straight away). Excel export and import
go through the same database, so there is only ever one main copy.
"""
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import records

TABS = [("materials", "Materials"), ("purchases", "Purchases"), ("suppliers", "Suppliers"), ("used", "Used"),
        ("library", "Library")]


class Table(QTableWidget):
    def __init__(self, dlg, table):
        super().__init__()
        self.dlg, self.table = dlg, table
        self.cols = records.COLUMNS[table]
        self.setColumnCount(len(self.cols))
        self.setHorizontalHeaderLabels([t for _c, t in self.cols])
        self.horizontalHeader().setStretchLastSection(True)
        self.itemChanged.connect(self.changed)
        self.cellDoubleClicked.connect(self.open_file)
        self._loading = False

    def load(self, data=None):
        self._loading = True
        data = records.rows(self.dlg.con, self.table) if data is None else data
        self.setRowCount(len(data))
        for r, row in enumerate(data):
            for c, v in enumerate(row):
                it = QTableWidgetItem("" if v is None else ("%g" % v if isinstance(v, float) else str(v)))
                if self.cols[c][0] in ("id", "path", "receipt") or (self.table in ("purchases", "used") and
                                                                     self.cols[c][0] == "quantity"):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)   # amounts change through Buy and Use
                self.setItem(r, c, it)
        self.resizeColumnsToContents()
        self._loading = False

    def changed(self, it):
        if self._loading:
            return
        rid = int(self.item(it.row(), 0).text())
        try:
            records.update_cell(self.dlg.con, self.table, rid, self.cols[it.column()][0], it.text())
        except ValueError as e:
            self.dlg.note.setText(str(e))
            self.load()

    def open_file(self, r, c):
        if self.cols[c][0] in ("path", "receipt"):
            p = self.item(r, c).text()
            if p and os.path.exists(p):
                QDesktopServices.openUrl(QUrl.fromLocalFile(p))


class BuyDialog(QDialog):
    def __init__(self, parent, con):
        super().__init__(parent)
        self.setWindowTitle("Record a purchase")
        self.con = con
        f = QFormLayout(self)
        self.material = QComboBox()
        self.material.setEditable(True)
        for r in records.find_material(con, ""):
            self.material.addItem("%s (%s)" % (r["name"], r["kind"]), r["id"])
        self.kind = QComboBox()
        self.kind.addItems(records.KINDS)
        self.unit = QComboBox()
        self.unit.addItems(records.UNITS)
        self.qty = QDoubleSpinBox()
        self.qty.setRange(0.01, 100000)
        self.qty.setValue(1)
        self.price = QDoubleSpinBox()
        self.price.setRange(0, 1000000)
        self.price.setPrefix("$")
        self.supplier = QLineEdit()
        self.receipt = None
        rb = QPushButton("Attach the receipt...")
        rb.clicked.connect(self.pick)
        self.rb = rb
        f.addRow("Material (pick, or type a new one)", self.material)
        f.addRow("Kind (for a new one)", self.kind)
        f.addRow("Unit (for a new one)", self.unit)
        f.addRow("Amount bought", self.qty)
        f.addRow("Total paid", self.price)
        f.addRow("Shop or supplier", self.supplier)
        f.addRow(rb)
        row = QHBoxLayout()
        ok = QPushButton("Save")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        f.addRow(row)

    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Receipt", os.path.expanduser("~"),
                                           "Receipts (*.pdf *.jpg *.jpeg *.png *.heic)")
        if p:
            self.receipt = p
            self.rb.setText(os.path.basename(p))

    def save(self):
        mid = self.material.currentData()
        text = self.material.currentText().strip()
        if mid is None or self.material.itemText(self.material.currentIndex()) != text:
            if not text:
                raise ValueError("Name the material.")
            mid = records.add_material(self.con, self.kind.currentText(), text, self.unit.currentText())
        return records.buy(self.con, mid, self.qty.value(), total=self.price.value() or None,
                           supplier_name=self.supplier.text().strip() or None, receipt=self.receipt)


class RecordsDialog(QDialog):
    def __init__(self, win, con=None):
        super().__init__(win)
        self.win = win
        self.con = con or records.connect()
        self.setWindowTitle("Studio records")
        self.resize(1100, 620)
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tables = {}
        for key, title in TABS:
            page = QWidget()
            pl = QVBoxLayout(page)
            if key == "library":
                row = QHBoxLayout()
                self.search = QLineEdit()
                self.search.setPlaceholderText("Search titles, tags, sources, licences...")
                self.search.textChanged.connect(self.find)
                row.addWidget(self.search, 1)
                self.lib_kind = QComboBox()
                self.lib_kind.addItem("Everything", None)
                for k in records.LIB_KINDS:
                    self.lib_kind.addItem(k.capitalize(), k)
                self.lib_kind.currentIndexChanged.connect(self.find)
                row.addWidget(self.lib_kind)
                pl.addLayout(row)
            t = Table(self, key)
            pl.addWidget(t)
            self.tables[key] = t
            self.tabs.addTab(page, title)
        lay.addWidget(self.tabs, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        for label, fn in (("Record a purchase...", self.buy), ("Use some...", self.use_some),
                          ("New material", self.new_material), ("Add to the library...", self.add_library),
                          ("Check licences", self.check_library), ("Save as Excel...", self.export),
                          ("Read from Excel...", self.import_sheet)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, f=fn: f())
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.reload()

    def reload(self):
        for t in self.tables.values():
            t.load()
        low = records.low_stock(self.con)
        self.note.setText(("Running low: " + ", ".join("%s (%g %s left)" % (m["name"], m["left"], m["unit"])
                                                        for m in low)) if low else
                          "Your records are kept in %s, readable only by you." % records.db_path())

    def current(self):
        return TABS[self.tabs.currentIndex()][0]

    def buy(self):
        d = BuyDialog(self, self.con)
        if d.exec():
            try:
                d.save()
            except ValueError as e:
                QMessageBox.warning(self, "Purchase", str(e))
            self.reload()

    def new_material(self, kind="fabric", name="New material"):
        records.add_material(self.con, kind, name)
        self.tabs.setCurrentIndex(0)
        self.reload()

    def use_some(self, material_id=None, qty=None, for_what=""):
        if material_id is None:
            t = self.tables["materials"]
            r = t.currentRow()
            if r < 0:
                self.note.setText("Pick a material on the Materials tab first.")
                return None
            material_id = int(t.item(r, 0).text())
            from PySide6.QtWidgets import QInputDialog
            qty, ok = QInputDialog.getDouble(self, "Use some", "How much did you use?", 1.0, 0.01, 100000, 2)
            if not ok:
                return None
        left = records.use(self.con, material_id, qty, for_what)
        self.reload()
        return left

    def add_library(self, path=None, **kw):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Add a file to the library", os.path.expanduser("~"))
            if not path:
                return None
            if path.lower().endswith((".obj", ".ply", ".stl", ".glb", ".gltf")) and QMessageBox.question(
                    self, "3D model", "Is this a 3D scan of a person?") == QMessageBox.Yes:
                QMessageBox.information(self, "Scans stay private",
                                        "Scans of people are not kept in the library. Open a sewing pattern, choose "
                                        "Measurements > Auto-measure from a scan: only the measurements and a "
                                        "faceless base model are kept.")
                return None
        rid = records.library_add(self.con, path, **kw)
        self.tabs.setCurrentIndex(len(TABS) - 1)
        self.reload()
        return rid

    def find(self, *_a):
        t = self.tables["library"]
        cols = [c for c, _t in records.COLUMNS["library"]]
        t.load([[r[c] for c in cols] for r in records.library_search(self.con, self.search.text(),
                                                                     self.lib_kind.currentData())])

    def check_library(self):
        rows = records.library_check(self.con)
        mark = {"ok": "\u2714", "check": "\u26a0", "stop": "\u2716"}
        text = "\n".join("%s %s" % (mark[l], t) for l, t in rows) or "The library is empty."
        if self.isVisible():
            QMessageBox.information(self, "Library licences", text)
        return rows

    def export(self, path=None):
        path = path or QFileDialog.getSaveFileName(self, "Save as Excel", os.path.expanduser("~/Studio records.xlsx"),
                                                   "Excel (*.xlsx)")[0]
        if path:
            records.export_xlsx(self.con, path)
            self.note.setText("Saved %s. Change it in LibreOffice Calc or Excel, then Read from Excel." % path)
        return path

    def import_sheet(self, path=None, table=None):
        table = table or self.current()
        path = path or QFileDialog.getOpenFileName(self, "Read %s from a spreadsheet" % table, os.path.expanduser("~"),
                                                   "Spreadsheets (*.xlsx *.csv)")[0]
        if not path:
            return None
        try:
            added, updated = records.import_table(self.con, table, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Read from Excel", str(e))
            return None
        self.reload()
        self.note.setText("%s: %d added, %d updated. Nothing was deleted." % (table.capitalize(), added, updated))
        return added, updated
