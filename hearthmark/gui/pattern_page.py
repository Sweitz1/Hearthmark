"""Sewing patterns workspace: who it is for (standard sizes or a person's measurements), the
garment and its options, a true-scale preview, and the files for plotters and home printers."""
import datetime
import os

from PySide6.QtCore import QSettings, Qt, QRectF, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGraphicsScene, QGraphicsView, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QScrollArea, QSpinBox,
                               QTextEdit, QVBoxLayout, QWidget, QApplication)

from .. import project, scan, sewing

FABRIC_WIDTHS = [(1120, '112 cm (44")'), (1400, '140 cm (54")'), (1500, '150 cm (60")'), (2800, '280 cm (110") drapery')]
ROLL_WIDTHS = [(610, '61 cm (24")'), (914, '91 cm (36")'), (1067, '107 cm (42")'), (1118, '112 cm (44")'),
               (1524, '152 cm (60")')]
SEAMS = [(6.35, '6 mm (1/4")'), (10.0, "10 mm"), (15.9, '16 mm (5/8")'), (15.0, "15 mm"), (20.0, "20 mm"), (25.0, '25 mm (1")')]


def units():
    return QSettings("Hearthmark", "Hearthmark").value("units", "in")


def to_unit(mm, u=None):
    return mm / 25.4 if (u or units()) == "in" else mm / 10


def from_unit(v, u=None):
    return v * 25.4 if (u or units()) == "in" else v * 10


def unit_suffix(u=None):
    return " in" if (u or units()) == "in" else " cm"


# ------------------------------------------------------------------ measurements dialog

class MeasurementsDialog(QDialog):
    """One person's measurements: typed with a tape, or auto-measured from a 3D body scan."""

    def __init__(self, parent, profile):
        super().__init__(parent)
        self.p = profile
        self.u = profile.get("units", units())
        self.estimated = set(profile.get("estimated", []))
        self.setWindowTitle("Measurements: %s" % profile["name"])
        self.resize(760, 760)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.name = QLineEdit(profile["name"])
        top.addWidget(QLabel("Name"))
        top.addWidget(self.name, 1)
        self.unit_box = QComboBox()
        self.unit_box.addItem("inches", "in")
        self.unit_box.addItem("cm", "cm")
        self.unit_box.setCurrentIndex(0 if self.u == "in" else 1)
        self.unit_box.currentIndexChanged.connect(self._units)
        top.addWidget(self.unit_box)
        lay.addLayout(top)
        row = QHBoxLayout()
        b = QPushButton("Auto-measure from a 3D body scan...")
        b.setObjectName("primary")
        b.setToolTip("A scan file (OBJ, PLY or STL) taken standing in an A-pose, or the measurement export (CSV or "
                     "JSON) from a body scanner or scanning app.")
        b.clicked.connect(self.auto_measure)
        row.addWidget(b)
        self.chart = QComboBox()
        for k, (label, _) in sewing.SIZE_CHARTS.items():
            self.chart.addItem(label, k)
        self.chart.setCurrentIndex(max(0, self.chart.findData(profile.get("chart", "women"))))
        row.addWidget(self.chart)
        bm = QPushButton("Save the base model...")
        bm.setToolTip("A plain mannequin made from these measurements: no face and no scan detail")
        bm.clicked.connect(lambda: self.save_base_model())
        row.addWidget(bm)
        fill = QPushButton("Start from the nearest size")
        fill.clicked.connect(self.fill_nearest)
        row.addWidget(fill)
        lay.addLayout(row)
        self.source = QLabel(profile.get("source_note", ""))
        self.source.setWordWrap(True)
        self.source.setObjectName("subtitle")
        lay.addWidget(self.source)
        box = QWidget()
        grid = QGridLayout(box)
        self.spins = {}
        self.flags = {}
        for i, (key, label, how) in enumerate(sewing.MEASURES):
            lab = QLabel(label)
            lab.setToolTip(how)
            grid.addWidget(lab, i, 0)
            sp = QDoubleSpinBox()
            sp.setDecimals(2 if self.u == "in" else 1)
            sp.setRange(0, 1000)
            sp.setSingleStep(0.25 if self.u == "in" else 0.5)
            sp.setToolTip(how)
            sp.valueChanged.connect(lambda _v, k=key: self._edited(k))
            grid.addWidget(sp, i, 1)
            fl = QLabel("")
            fl.setObjectName("subtitle")
            grid.addWidget(fl, i, 2)
            help_ = QLabel(how)
            help_.setWordWrap(True)
            help_.setObjectName("subtitle")
            grid.addWidget(help_, i, 3)
            self.spins[key] = sp
            self.flags[key] = fl
        grid.setColumnStretch(3, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(box)
        lay.addWidget(scroll, 1)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #a3341f;")
        lay.addWidget(self.warn)
        self.notes = QLineEdit(profile.get("notes", ""))
        self.notes.setPlaceholderText("Notes (posture, preferences, who measured)")
        lay.addWidget(self.notes)
        row = QHBoxLayout()
        row.addWidget(QLabel("Measured on"))
        self.taken = QLineEdit(profile.get("taken", datetime.date.today().isoformat()))
        self.taken.setMaximumWidth(120)
        row.addWidget(self.taken)
        row.addStretch(1)
        c = QPushButton("Cancel")
        c.clicked.connect(self.reject)
        row.addWidget(c)
        ok = QPushButton("Save")
        ok.setObjectName("primary")
        ok.clicked.connect(self._save)
        row.addWidget(ok)
        lay.addLayout(row)
        self._loading = False
        self.set_measures(profile["measures"])

    def set_measures(self, m):
        self._loading = True
        for k, sp in self.spins.items():
            sp.setValue(round(to_unit(m.get(k, 0), self.u), 2))
            sp.setSuffix(unit_suffix(self.u))
            self.flags[k].setText("estimated: check with a tape" if k in self.estimated else "")
        self._loading = False
        self._check()

    def measures(self):
        return {k: round(from_unit(sp.value(), self.u), 1) for k, sp in self.spins.items()}

    def _edited(self, key):
        if self._loading:
            return
        self.estimated.discard(key)
        self.flags[key].setText("")
        self._check()

    def _check(self):
        w = sewing.check_measures(self.measures())
        self.warn.setText("\n".join(w))

    def _units(self):
        m = self.measures()
        self.u = self.unit_box.currentData()
        for sp in self.spins.values():
            sp.setDecimals(2 if self.u == "in" else 1)
            sp.setSingleStep(0.25 if self.u == "in" else 0.5)
        self.set_measures(m)

    def fill_nearest(self):
        chart = self.chart.currentData()
        size = sewing.nearest_size(self.measures(), chart) if self.measures()["bust"] > 0 else "12"
        sizes = list(sewing.SIZE_CHARTS[chart][1])
        size, ok = QInputDialog.getItem(self, "Start from a size", "Size:", sizes, sizes.index(size) if size in sizes else 0,
                                        False)
        if ok:
            self.estimated = set(sewing.MEASURE_KEYS)
            self.set_measures(sewing.standard_size(chart, size))
            self.source.setText("Started from size %s. Measure and correct each line." % size)

    def auto_measure(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Body scan or measurement export", os.path.expanduser("~"),
                                                  "Body scans and exports (*.obj *.ply *.stl *.glb *.gltf *.3mf *.off *.dae *.csv *.txt *.json *.xlsx *.pdf);;"
                                                  "All files (*)")
        if not path:
            return
        try:
            m, got, est, notes = scan.measure_file(path, self.chart.currentData())
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Auto-measure", "Could not measure from that file:\n\n%s" % e)
            return
        self.estimated = set(est)
        self.set_measures(m)
        notes.append("%d measured, %d estimated (marked)." % (len(got), len(est)))
        from .. import privacy
        self.p["scan"] = privacy.scan_note(path)
        if privacy.keep_scans():
            privacy.keep_copy(path, self.name.text().strip() or self.p["name"])
            notes.append("A private copy of the scan is in Measurements/Scans.")
        else:
            notes.append(privacy.NOTE)
        self.source.setText(" ".join(notes))
        return m

    def save_base_model(self, path=None):
        """The faceless mannequin for these measurements, as OBJ or STL."""
        from .. import privacy
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Save the base model", os.path.expanduser(
                "~/%s base model.obj" % sewing._safe(self.name.text().strip() or "Person")),
                "OBJ for Blender and 3D programs (*.obj);;STL to 3D-print a dress form (*.stl)")
        if not path:
            return None
        return privacy.write_base_model(self.measures(), path)

    def _save(self):
        scan_was = str(self.p.get("scan") or "")
        if scan_was and not scan_was.startswith(("3D scan", "scanner report")):
            self.p["scan"] = "a scan"              # older profiles kept the scan's file name
        self.p["name"] = self.name.text().strip() or self.p["name"]
        self.p["units"] = self.u
        self.p["chart"] = self.chart.currentData()
        self.p["measures"] = self.measures()
        self.p["estimated"] = sorted(self.estimated)
        self.p["notes"] = self.notes.text()
        self.p["taken"] = self.taken.text().strip()
        self.p["source_note"] = self.source.text()
        sewing.save_profile(self.p)
        self.accept()


# ------------------------------------------------------------------ preview

class PatternView(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setBackgroundBrush(QBrush(QColor("#e9e4da")))
        self.scene_ = QGraphicsScene()
        self.setScene(self.scene_)

    def show_drawing(self, d):
        s = self.scene_
        s.clear()
        s.addRect(0, 0, d.width, d.height, QPen(QColor("#bbb")), QBrush(Qt.white))
        for i, (pen, pts, closed) in enumerate(d.paths):
            path = QPainterPath()
            path.moveTo(*pts[0])
            for p in pts[1:]:
                path.lineTo(*p)
            if closed:
                path.closeSubpath()
            col = QColor(d.colors.get(i, "#000000" if pen in ("cut", "notch") else "#555555"))
            qp = QPen(col, 0.6 if pen == "cut" else 0.35)
            if pen == "seam":
                qp.setDashPattern([8, 4])
            elif pen == "inner":
                qp.setDashPattern([3, 3])
            s.addPath(path, qp)
        for x, y, size, t in d.texts:
            item = s.addSimpleText(t)
            f = QFont("DejaVu Sans")
            f.setPixelSize(max(1, int(round(size * 1.0))))
            item.setFont(f)
            item.setPos(x, y - size)
        s.setSceneRect(QRectF(-20, -20, d.width + 40, d.height + 40))
        self.fit()

    def fit(self):
        self.fitInView(self.scene_.sceneRect(), Qt.KeepAspectRatio)

    def wheelEvent(self, e):
        k = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(k, k)


# ------------------------------------------------------------------ the page

class PatternPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.pat = None
        self.path = None
        self._busy = False
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        self.back = QPushButton("Back")
        self.back.clicked.connect(self.go_back)
        top.addWidget(self.back)
        self.title = QLabel("")
        self.title.setObjectName("title")
        top.addWidget(self.title, 1)
        self.unit_btns = QButtonGroup(self)
        for key, label in (("in", "inches"), ("cm", "cm")):
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            rb.setChecked(units() == key)
            self.unit_btns.addButton(rb)
            top.addWidget(rb)
        self.unit_btns.buttonClicked.connect(self._set_units)
        move = QPushButton("See it move...")
        move.setToolTip("The garment on an animated body, with fabric weight, hem weights and embroidery.")
        move.clicked.connect(self.see_it_move)
        top.addWidget(move)
        for label, fn in (("Save", self.save), ("Make the files", self.make_files),
                          ("Tech pack PDF", self.make_techpack), ("Send to my plotter...", self.send_plotter)):
            b = QPushButton(label)
            if label == "Make the files":
                b.setObjectName("primary")
            b.clicked.connect(fn)
            top.addWidget(b)
        outer.addLayout(top)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        # ---- left: settings
        left = QWidget()
        self.left = QVBoxLayout(left)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(380)
        scroll.setMaximumWidth(460)
        body.addWidget(scroll)
        g = QGroupBox("Garment")
        gl = QVBoxLayout(g)
        self.name = QLineEdit()
        self.name.editingFinished.connect(self._changed)
        gl.addWidget(self.name)
        self.garments = QButtonGroup(self)
        for key, (label, _fn) in sewing.GARMENTS.items():
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            self.garments.addButton(rb)
            gl.addWidget(rb)
            if key == "imported":                      # shown only for a pattern that came from a file
                rb.setVisible(False)
                rb.setEnabled(False)
                self.imported_rb = rb
        self.garments.buttonClicked.connect(self._garment)
        self.left.addWidget(g)
        g = QGroupBox("Who it is for")
        gl = QVBoxLayout(g)
        self.src_size = QRadioButton("Standard sizes (graded set)")
        self.src_person = QRadioButton("Made to measure for one person")
        for rb in (self.src_size, self.src_person):
            rb.toggled.connect(self._source)
            gl.addWidget(rb)
        self.size_box = QWidget()
        sl = QVBoxLayout(self.size_box)
        sl.setContentsMargins(16, 0, 0, 0)
        self.chart = QComboBox()
        for k, (label, _) in sewing.SIZE_CHARTS.items():
            self.chart.addItem(label, k)
        self.chart.activated.connect(self._chart)
        sl.addWidget(self.chart)
        self.size_checks_w = QWidget()
        self.size_checks = QGridLayout(self.size_checks_w)
        self.size_checks.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(self.size_checks_w)
        self.main_size = QComboBox()
        self.main_size.activated.connect(self._changed)
        r = QHBoxLayout()
        r.addWidget(QLabel("Show size"))
        r.addWidget(self.main_size, 1)
        sl.addLayout(r)
        gl.addWidget(self.size_box)
        self.person_box = QWidget()
        pl = QVBoxLayout(self.person_box)
        pl.setContentsMargins(16, 0, 0, 0)
        self.person = QComboBox()
        self.person.activated.connect(self._person)
        pl.addWidget(self.person)
        r = QHBoxLayout()
        for label, fn in (("New person...", self.new_person), ("Measurements...", self.edit_person),
                          ("Auto-measure from a scan...", self.scan_person)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            r.addWidget(b)
        pl.addLayout(r)
        self.person_note = QLabel("")
        self.person_note.setWordWrap(True)
        self.person_note.setObjectName("subtitle")
        pl.addWidget(self.person_note)
        gl.addWidget(self.person_box)
        self.left.addWidget(g)
        self.opt_group = QGroupBox("Fit and style")
        self.opt_form = QFormLayout(self.opt_group)
        self.left.addWidget(self.opt_group)
        g = QGroupBox("Fabric and output")
        f = QFormLayout(g)
        self.sa = QComboBox()
        for v, label in SEAMS:
            self.sa.addItem(label, v)
        self.sa.activated.connect(self._changed)
        f.addRow("Seam allowance", self.sa)
        self.fabric = QComboBox()
        for v, label in FABRIC_WIDTHS:
            self.fabric.addItem(label, v)
        self.fabric.activated.connect(self._changed)
        f.addRow("Fabric width", self.fabric)
        self.nap = QCheckBox("Velvet, corduroy or another fabric with a pile or nap")
        self.nap.toggled.connect(self._changed)
        f.addRow(self.nap)
        self.roll = QComboBox()
        for v, label in ROLL_WIDTHS:
            self.roll.addItem(label, v)
        self.roll.activated.connect(self._changed)
        f.addRow("Plotter paper roll", self.roll)
        self.paper = QComboBox()
        for k, (_w, _h, label) in sewing.PAPERS.items():
            self.paper.addItem(label, k)
        self.paper.activated.connect(self._changed)
        f.addRow("Home printer paper", self.paper)
        self.left.addWidget(g)
        self._build_colorways()
        self._build_ask()
        self.left.addStretch(1)
        # ---- middle: preview
        mid = QVBoxLayout()
        row = QHBoxLayout()
        self.views = QButtonGroup(self)
        for i, label in enumerate(("Pattern pieces", "All sizes", "Cutting layout")):
            rb = QRadioButton(label)
            rb.setChecked(i == 0)
            self.views.addButton(rb, i)
            row.addWidget(rb)
        self.views.idClicked.connect(lambda _i: self.refresh())
        row.addStretch(1)
        fit = QPushButton("Fit")
        fit.clicked.connect(lambda: self.view.fit())
        row.addWidget(fit)
        mid.addLayout(row)
        self.view = PatternView()
        mid.addWidget(self.view, 1)
        self.report = QLabel("")
        self.report.setWordWrap(True)
        mid.addWidget(self.report)
        body.addLayout(mid, 1)
        self.last_folder = None

    # ---------------------------------------------------------------- colorways and tech pack
    def _build_colorways(self):
        from .. import techpack
        g = QGroupBox("Colorways")
        lay = QVBoxLayout(g)
        row = QHBoxLayout()
        self.cw_combo = QComboBox()
        self.cw_combo.setEditable(True)
        self.cw_combo.activated.connect(self._cw_pick)
        self.cw_combo.lineEdit().editingFinished.connect(self._cw_rename)
        row.addWidget(self.cw_combo, 1)
        add = QPushButton("Add")
        add.clicked.connect(self._cw_add)
        rem = QPushButton("Remove")
        rem.clicked.connect(self._cw_remove)
        row.addWidget(add)
        row.addWidget(rem)
        lay.addLayout(row)
        grid = QGridLayout()
        self.cw_btns = {}
        for i, (k, label) in enumerate(techpack.ROLES):
            b = QPushButton(label)
            b.setMinimumHeight(30)
            b.clicked.connect(lambda _c=False, key=k: self._cw_color(key))
            grid.addWidget(b, i // 2, i % 2)
            self.cw_btns[k] = b
        lay.addLayout(grid)
        note = QLabel("The colorway shown is used by See it move and the tech pack.")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.left.addWidget(g)

    def _cw_fill(self):
        from .. import techpack
        if not self.pat:
            return
        cw = techpack.colorways(self.pat)
        self.cw_combo.blockSignals(True)
        self.cw_combo.clear()
        for c in cw:
            self.cw_combo.addItem(c["name"])
        self.cw_combo.setCurrentIndex(self.pat.get("colorway", 0))
        self.cw_combo.blockSignals(False)
        act = techpack.active(self.pat)
        for k, b in self.cw_btns.items():
            col = QColor(act.get(k, "#ffffff"))
            fg = "white" if col.lightnessF() < 0.5 else "black"
            b.setStyleSheet("background:%s; color:%s;" % (col.name(), fg))

    def _cw_pick(self, i):
        self.pat["colorway"] = i
        self._cw_fill()
        self._changed()

    def _cw_rename(self):
        from .. import techpack
        t = self.cw_combo.currentText().strip()
        if self.pat and t:
            techpack.active(self.pat)["name"] = t
            self._cw_fill()
            self._changed()

    def _cw_add(self):
        from .. import techpack
        techpack.add_colorway(self.pat)
        self._cw_fill()
        self._changed()

    def _cw_remove(self):
        from .. import techpack
        techpack.remove_colorway(self.pat, self.pat.get("colorway", 0))
        self._cw_fill()
        self._changed()

    def _cw_color(self, key):
        from PySide6.QtWidgets import QColorDialog
        from .. import techpack
        act = techpack.active(self.pat)
        c = QColorDialog.getColor(QColor(act.get(key, "#ffffff")), self, dict(techpack.ROLES)[key])
        if c.isValid():
            self.set_colorway_color(key, c.name())

    def set_colorway_color(self, key, color):
        from .. import techpack
        techpack.active(self.pat)[key] = color
        self._cw_fill()
        self._changed()

    def make_techpack(self, quiet=False):
        from .. import techpack
        self._collect()
        folder = self.output_folder()
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, sewing._safe(self.pat["name"]) + " - tech pack.pdf")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = techpack.make_pdf(self.pat, path, "in" if units() == "in" else "cm")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Tech pack", str(e))
            return None
        finally:
            QApplication.restoreOverrideCursor()
        if not quiet:
            QMessageBox.information(self, "Tech pack made", "Saved %s (%d pages): cover with colorways, spec sheet, "
                                    "bill of materials, cut list and construction notes." % (path, n))
        return path

    # ---------------------------------------------------------------- the sewing assistant
    def _build_ask(self):
        g = QGroupBox("Ask the sewing assistant")
        lay = QVBoxLayout(g)
        row = QHBoxLayout()
        self.ask_box = QLineEdit()
        self.ask_box.setPlaceholderText("e.g. How much ease for a velvet top?  or  A-line, 10 cm flare, chiffon")
        self.ask_box.returnPressed.connect(self.ask)
        row.addWidget(self.ask_box, 1)
        self.ask_btn = QPushButton("Ask")
        self.ask_btn.clicked.connect(self.ask)
        row.addWidget(self.ask_btn)
        lay.addLayout(row)
        self.use_ai = QCheckBox("Use the local AI (shared with Tax Suite) when it is installed")
        self.use_ai.setChecked(QSettings("Hearthmark", "Hearthmark").value("pattern_ai", True, type=bool))
        self.use_ai.toggled.connect(lambda v: QSettings("Hearthmark", "Hearthmark").setValue("pattern_ai", v))
        lay.addWidget(self.use_ai)
        self.answer = QLabel("")
        self.answer.setWordWrap(True)
        self.answer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.answer)
        self.steps_box = QWidget()
        self.steps_lay = QVBoxLayout(self.steps_box)
        self.steps_lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.steps_box)
        self.do_btn = QPushButton("Do it")
        self.do_btn.setObjectName("primary")
        self.do_btn.setVisible(False)
        self.do_btn.clicked.connect(self.do_steps)
        lay.addWidget(self.do_btn)
        self.left.addWidget(g)
        self._pending = None
        self._steps = []
        from concurrent.futures import ThreadPoolExecutor
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._check_answer)

    def ask(self):
        q = self.ask_box.text().strip()
        if not q or not self.pat or self._pending:
            return
        from .. import fashion
        self._collect()
        self.answer.setText("Thinking... (the local AI can take a minute on a Pi)" if self.use_ai.isChecked() else "")
        self.ask_btn.setEnabled(False)
        self._pending = self._pool.submit(fashion.ask, q, dict(self.pat, options=dict(self.pat["options"])),
                                          self.use_ai.isChecked())
        self._poll.start(150)

    def _check_answer(self):
        if not self._pending or not self._pending.done():
            return
        self._poll.stop()
        fut, self._pending = self._pending, None
        self.ask_btn.setEnabled(True)
        try:
            text, steps, source = fut.result()
        except Exception as e:  # noqa: BLE001
            self.answer.setText("Something went wrong: %s" % e)
            return
        self.show_answer(text, steps, source)

    def show_answer(self, text, steps, source):
        self.answer.setText("%s\n\n(from %s)" % (text, source))
        while self.steps_lay.count():
            w = self.steps_lay.takeAt(0).widget()
            w.setParent(None)
        self._steps = []
        for s in steps:
            cb = QCheckBox(s.label)
            cb.setChecked(not s.done)
            cb.setEnabled(not s.done)
            self.steps_lay.addWidget(cb)
            self._steps.append((cb, s))
        self.do_btn.setVisible(any(not s.done for s in steps))

    def do_steps(self):
        from .. import fashion
        self._collect()
        move = files = False
        for cb, s in self._steps:
            if not cb.isChecked() or s.done:
                continue
            if s.action == "move":
                self.pat.setdefault("motion", {})["move"] = s.args["motion"]
                move = True
            elif s.action == "files":
                files = True
            fashion.apply(self.pat, s)
            cb.setEnabled(False)
        self._load_widgets()
        self.refresh()
        self.do_btn.setVisible(False)
        if files:
            self.make_files()
        if move:
            self.see_it_move()

    # ---------------------------------------------------------------- open and save
    def open(self, path=None, pat=None, back_to=None):
        self.path = path
        self.pat = pat or (sewing.load_pattern(path) if path else sewing.new_pattern("New pattern"))
        self.back_to = back_to
        self._load_widgets()
        self.refresh()

    def go_back(self):
        if self.path:
            self.save()
        if self.win.project:
            self.win.go_project()
        else:
            self.win.go_home_now()

    def save(self):
        if not self.pat:
            return
        self._collect()
        if not self.path:
            folder = os.path.join(self.win.project, "Designs") if self.win.project else os.path.expanduser("~")
            path, _ = QFileDialog.getSaveFileName(self, "Save the pattern", os.path.join(folder, self.pat["name"] + ".hmp"),
                                                  "Fdesigner Studio sewing pattern (*.hmp)")
            if not path:
                return
            if not path.endswith(".hmp"):
                path += ".hmp"
            self.path = path
        sewing.save_pattern(self.path, self.pat)
        self.win.statusBar().showMessage("Saved %s" % self.path, 5000)

    def _load_widgets(self):
        p = self.pat
        self._busy = True
        self.title.setText("Sewing pattern: " + p["name"])
        self.name.setText(p["name"])
        for b in self.garments.buttons():
            b.setChecked(b.property("key") == p["garment"])
        self.imported_rb.setVisible(p["garment"] == "imported")
        self._cw_fill()
        self.chart.setCurrentIndex(max(0, self.chart.findData(p.get("chart", "women"))))
        self._fill_sizes()
        self._fill_people()
        (self.src_person if p.get("source") == "profile" else self.src_size).setChecked(True)
        self.size_box.setVisible(p.get("source") != "profile")
        self.person_box.setVisible(p.get("source") == "profile")
        self.sa.setCurrentIndex(max(0, min(range(self.sa.count()), key=lambda i: abs(self.sa.itemData(i) - p["sa"]))))
        self.fabric.setCurrentIndex(max(0, min(range(self.fabric.count()),
                                               key=lambda i: abs(self.fabric.itemData(i) - p["fabric_width"]))))
        self.roll.setCurrentIndex(max(0, self.roll.findData(p.get("roll_width", 914))))
        self.paper.setCurrentIndex(max(0, self.paper.findData(p.get("paper", "letter"))))
        self.nap.setChecked(bool(p.get("nap")))
        self._build_options()
        self._busy = False

    def _fill_sizes(self):
        while self.size_checks.count():
            w = self.size_checks.takeAt(0).widget()
            w.setParent(None)
        self.size_cb = {}
        sizes = list(sewing.SIZE_CHARTS[self.pat.get("chart", "women")][1])
        chosen = [s for s in self.pat.get("sizes", []) if s in sizes] or [sizes[len(sizes) // 2]]
        for i, s in enumerate(sizes):
            cb = QCheckBox(s)
            cb.setChecked(s in chosen)
            cb.toggled.connect(self._changed)
            self.size_checks.addWidget(cb, i // 4, i % 4)
            self.size_cb[s] = cb
        self.main_size.clear()
        self.main_size.addItems(sizes)
        self.main_size.setCurrentText(self.pat.get("size") if self.pat.get("size") in sizes else chosen[0])

    def _fill_people(self):
        self.person.clear()
        people = sewing.list_profiles()
        self.person.addItems(people)
        if self.pat.get("profile") in people:
            self.person.setCurrentText(self.pat["profile"])
        self._person_note()

    def _person_note(self):
        name = self.person.currentText()
        if not name:
            self.person_note.setText("No one yet: press New person, then measure with a tape or a 3D scan.")
            return
        try:
            p = sewing.load_profile(name)
        except (OSError, ValueError):
            self.person_note.setText("")
            return
        est = p.get("estimated") or []
        bits = ["Measured %s." % p.get("taken", "")]
        if p.get("scan"):
            bits.append("From the scan %s." % p["scan"])
        if est:
            bits.append("%d measurements are estimated; check them with a tape." % len(est))
        warn = sewing.check_measures(p["measures"])
        self.person_note.setText(" ".join(bits + warn))

    def _build_options(self):
        while self.opt_form.rowCount():
            self.opt_form.removeRow(0)
        self.opt_widgets = {}
        for key, label, default, lo, hi, kind in sewing.OPTIONS[self.pat["garment"]]:
            v = self.pat["options"].get(key, default)
            if kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(v))
                w.toggled.connect(self._changed)
            elif kind == "n":
                w = QSpinBox()
                w.setRange(int(lo), int(hi))
                w.setValue(int(v))
                w.valueChanged.connect(self._changed)
            elif kind == "x":
                w = QDoubleSpinBox()
                w.setRange(lo, hi)
                w.setSingleStep(0.25)
                w.setSuffix(" times")
                w.setValue(float(v))
                w.valueChanged.connect(self._changed)
            else:
                w = QDoubleSpinBox()
                w.setKeyboardTracking(False)
                w.setDecimals(2 if units() == "in" else 1)
                w.setRange(to_unit(lo), to_unit(hi))
                w.setSingleStep(0.25 if units() == "in" else 0.5)
                w.setSuffix(unit_suffix())
                w.setValue(to_unit(v or 0))
                w.valueChanged.connect(self._changed)
            self.opt_widgets[key] = (w, kind)
            self.opt_form.addRow(label, w)

    def _collect(self):
        p = self.pat
        p["name"] = self.name.text().strip() or p["name"]
        b = self.garments.checkedButton()
        p["garment"] = b.property("key") if b else p["garment"]
        p["source"] = "profile" if self.src_person.isChecked() else "size"
        p["chart"] = self.chart.currentData()
        p["sizes"] = [s for s, cb in getattr(self, "size_cb", {}).items() if cb.isChecked()]
        p["size"] = self.main_size.currentText()
        if p["size"] not in p["sizes"] and p["sizes"]:
            p["size"] = p["sizes"][0]
        p["profile"] = self.person.currentText()
        p["measures"] = None
        p["sa"] = self.sa.currentData()
        p["fabric_width"] = self.fabric.currentData()
        p["roll_width"] = self.roll.currentData()
        p["paper"] = self.paper.currentData()
        p["nap"] = self.nap.isChecked()
        for key, (w, kind) in getattr(self, "opt_widgets", {}).items():
            if kind == "bool":
                p["options"][key] = w.isChecked()
            elif kind in ("n", "x"):
                p["options"][key] = w.value()
            else:
                p["options"][key] = round(from_unit(w.value()), 1)
        self.title.setText("Sewing pattern: " + p["name"])

    # ---------------------------------------------------------------- reactions
    def _changed(self, *_a):
        if self._busy or not self.pat:
            return
        self._collect()
        self.refresh()

    def _garment(self, b):
        if self._busy:
            return
        self._collect()
        self.pat["options"] = sewing.default_options(self.pat["garment"])
        self._busy = True
        self._build_options()
        self._busy = False
        self.refresh()

    def _source(self, *_a):
        if self._busy:
            return
        self.size_box.setVisible(self.src_size.isChecked())
        self.person_box.setVisible(self.src_person.isChecked())
        self._changed()

    def _chart(self):
        self._collect()
        self.pat["sizes"] = []
        self._busy = True
        self._fill_sizes()
        self._busy = False
        self._changed()

    def _person(self):
        self._person_note()
        self._changed()

    def _set_units(self, b):
        QSettings("Hearthmark", "Hearthmark").setValue("units", b.property("key"))
        self._busy = True
        self._build_options()
        self._busy = False
        self.refresh()

    def new_person(self):
        name, ok = QInputDialog.getText(self, "New person", "Name (only kept on this computer):")
        if not ok or not name.strip():
            return
        if name.strip() in sewing.list_profiles():
            QMessageBox.information(self, "New person", "There is already someone called %s." % name)
            return
        p = sewing.new_profile(name.strip(), self.chart.currentData() or "women")
        p["units"] = units()
        p["estimated"] = list(sewing.MEASURE_KEYS)
        p["source_note"] = "Started from a standard size. Measure and correct each line, or auto-measure from a scan."
        if MeasurementsDialog(self, p).exec():
            self.pat["profile"] = p["name"]
            self._fill_people()
            self._changed()

    def edit_person(self, auto_path=None):
        name = self.person.currentText()
        if not name:
            self.new_person()
            return None
        p = sewing.load_profile(name)
        dlg = MeasurementsDialog(self, p)
        if auto_path:
            dlg.auto_measure(auto_path)
        if dlg.exec():
            self.pat["profile"] = p["name"]
            self._fill_people()
            self._changed()
        return dlg

    def scan_person(self):
        if not self.person.currentText():
            self.new_person()
            return
        path, _ = QFileDialog.getOpenFileName(self, "Body scan or measurement export", os.path.expanduser("~"),
                                              "Body scans and exports (*.obj *.ply *.stl *.glb *.gltf *.3mf *.off *.dae *.csv *.txt *.json *.xlsx *.pdf)")
        if path:
            self.edit_person(path)

    # ---------------------------------------------------------------- preview and files
    def refresh(self):
        if not self.pat:
            return
        p = self.pat
        try:
            pieces = sewing.pieces_for(p)
        except (OSError, ValueError, KeyError) as e:
            self.report.setText("Could not draft: %s" % e)
            self.view.scene_.clear()
            return
        view = self.views.checkedId()
        lines = []
        if view == 1 and p.get("source") != "profile" and len(p.get("sizes") or []) > 1 and p["garment"] != "drapes":
            d = sewing.nest_drawing(sewing.graded(p), p["name"])
        elif view == 2:
            fw = p.get("fabric_width", 1500)
            need, placed, wide = sewing.fabric_needed([pc for pc in pieces if pc.fabric == "main"], fw)
            d = sewing.drawing_for(placed, fw, need - 50, "Cutting layout on %s fabric" % self.fabric.currentText())
        else:
            if view == 1:
                lines.append("All sizes shows when two or more standard sizes are ticked.")
            placed, used, wide = sewing.layout(pieces, p.get("roll_width", 914) - 30, for_cutting=False)
            d = sewing.drawing_for(placed, p.get("roll_width", 914) - 30, used,
                                   "%s - %s" % (p["name"], pieces[0].size if pieces else ""))
        self.view.show_drawing(d)
        for fabric, what in (("main", "Fabric"), ("lining", "Lining")):
            group = [pc for pc in pieces if pc.fabric == fabric]
            if group:
                need, _pl, wide = sewing.fabric_needed(group, p.get("fabric_width", 1500))
                lines.append("%s to buy: %.1f m (%.1f yards) of %s." % (what, need / 1000, need / 914.4,
                                                                        self.fabric.currentText()))
                lines += ["%s is wider than the fabric." % n for n in wide]
        if p.get("source") == "profile":
            try:
                lines += sewing.check_measures(sewing.measures_for(p)[0])
            except (OSError, ValueError):
                lines.append("Choose a person, or press New person.")
        lines.append("A basic block: sew a test garment in cheap fabric before cutting good fabric.")
        self.report.setText("\n".join(lines))

    def see_it_move(self):
        if not self.pat:
            return
        self._collect()
        self.win.open_motion(self.pat)

    def output_folder(self):
        if self.win.project:
            stamp = datetime.datetime.now().strftime("%Y-%m-%d %H%M")
            return os.path.join(self.win.project, "Outputs", "%s %s" % (stamp, sewing._safe(self.pat["name"])))
        return __import__("hearthmark.paths", fromlist=["x"]).sub("Patterns", sewing._safe(self.pat["name"]))

    def make_files(self, quiet=False):
        self._collect()
        folder = self.output_folder()
        try:
            files, report = sewing.outputs(self.pat, folder)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Make the files", str(e))
            return None
        self.last_folder = folder
        self.last_files = files
        if not quiet:
            QMessageBox.information(self, "Files made", "Saved in %s:\n\n%s\n\n%s\n\nPrint the home printer PDF at "
                                    "100 %% (Actual size) and measure the test squares first." % (
                                        folder, "\n".join(os.path.basename(f) for f in files), "\n".join(report)))
        return files

    def send_plotter(self):
        from .. import devices
        from .machines_dialog import SendDialog
        dlg = SendDialog(self, "plotter", "the pattern")
        if not dlg.exec():
            if getattr(dlg, "reopen", False):
                self.send_plotter()
            return
        m = dlg.machine()
        if not m:
            return
        files = self.make_files(quiet=True)
        if not files:
            return
        want = {"queue": "pdf", "network": "plt", "cable": "plt"}.get(m.method, m.file_format or "pdf")
        pick = [f for f in files if f.endswith(".plt")] if want == "plt" else \
            [f for f in files if f.endswith("full size.pdf")]
        try:
            msg = devices.send(m, pick[0])
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Send to my plotter", "That did not work:\n\n%s" % e)
            return
        QMessageBox.information(self, "Send to my plotter", msg)
        if hasattr(self.win, "_watch_job"):
            self.win._watch_job()
