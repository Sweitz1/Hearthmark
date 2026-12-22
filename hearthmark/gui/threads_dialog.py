"""My threads (the spools at home) and My prices, with a check of the open design."""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QHeaderView)

from .. import colors, inventory


class ThreadsDialog(QDialog):
    def __init__(self, parent, plan=None):
        super().__init__(parent)
        self.setWindowTitle("My threads and prices")
        self.resize(760, 620)
        self.plan = plan
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("The spools you have at home. Fdesigner Studio matches each needle to the nearest one."))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Thread", "Colour", "Metres left"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._edited)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = QPushButton("Add a spool...")
        add.clicked.connect(self.add)
        rem = QPushButton("Remove")
        rem.clicked.connect(self.remove)
        row.addWidget(add)
        row.addWidget(rem)
        if plan is not None:
            fill = QPushButton("Add this design's colours")
            fill.clicked.connect(self.add_design_colours)
            row.addWidget(fill)
            used = QPushButton("I sewed it: take the thread off")
            used.clicked.connect(self.sewed)
            row.addWidget(used)
        row.addStretch(1)
        lay.addLayout(row)
        self.report = QLabel("")
        self.report.setWordWrap(True)
        lay.addWidget(self.report)
        f = QFormLayout()
        p = inventory.prices()
        self.currency = QLineEdit(p["currency"])
        self.currency.setMaximumWidth(60)
        self.thread_price = self._money(p["thread_per_1000m"])
        self.stab_price = self._money(p["stabilizer_per_m"])
        self.zip_price = self._money(p["zip"])
        f.addRow("Currency", self.currency)
        f.addRow("Thread, per 1,000 m", self.thread_price)
        f.addRow("Stabilizer, per metre (50 cm roll)", self.stab_price)
        f.addRow("Zip", self.zip_price)
        lay.addLayout(f)
        ok = QPushButton("Save and close")
        ok.setObjectName("primary")
        ok.clicked.connect(self.done_)
        lay.addWidget(ok)
        self.items = inventory.spools()
        self.fill()

    def _money(self, v):
        s = QDoubleSpinBox()
        s.setRange(0, 10000)
        s.setDecimals(2)
        s.setValue(float(v))
        return s

    def fill(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.items))
        for r, sp in enumerate(self.items):
            self.table.setItem(r, 0, QTableWidgetItem(sp["name"]))
            c = QTableWidgetItem(sp["color"])
            c.setBackground(QColor(sp["color"]))
            c.setForeground(QColor("white" if QColor(sp["color"]).lightnessF() < 0.5 else "black"))
            self.table.setItem(r, 1, c)
            self.table.setItem(r, 2, QTableWidgetItem("%.0f" % sp.get("metres", 0)))
        self.table.blockSignals(False)
        self.check()

    def _edited(self, item):
        r = item.row()
        if item.column() == 0:
            self.items[r]["name"] = item.text()
        elif item.column() == 2:
            try:
                self.items[r]["metres"] = max(0.0, float(item.text()))
            except ValueError:
                pass
        self.check()

    def add(self, color=None):
        c = color or QColorDialog.getColor(QColor("#8a1c2b"), self, "Thread colour")
        if not isinstance(c, str):
            if not c.isValid():
                return
            c = c.name()
        self.items.append({"name": colors.thread_name(c), "color": c, "metres": 1000.0, "brand": ""})
        self.fill()

    def add_design_colours(self):
        for needle, (col, _m, _n) in inventory.thread_use(self.plan).items():
            hit = inventory.nearest_spool(col, self.items)
            if not hit or hit[0] > inventory.CLOSE:
                self.items.append({"name": colors.thread_name(col), "color": col, "metres": 1000.0, "brand": ""})
        self.fill()

    def remove(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.items):
            self.items.pop(r)
            self.fill()

    def sewed(self):
        inventory.use_up(self.plan, self.items)
        self.fill()

    def check(self):
        if self.plan is None:
            self.report.setText("")
            return
        lines = ["%s %s" % ("\u2713" if ok else "\u26a0", t) for ok, t in inventory.check(self.plan, self.items)]
        total, _rows = inventory.embroidery_cost(self.plan, p=self._prices())
        lines.append("Thread and stabilizer for one sewing: about %s." % inventory.money(total, self._prices()))
        self.report.setText("\n".join(lines))

    def _prices(self):
        p = inventory.prices()
        p.update(currency=self.currency.text() or "$", thread_per_1000m=self.thread_price.value(),
                 stabilizer_per_m=self.stab_price.value(), zip=self.zip_price.value())
        return p

    def done_(self):
        inventory.save_spools(self.items)
        inventory.save_prices(self._prices())
        self.accept()
