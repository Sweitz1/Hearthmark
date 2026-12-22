"""See it move: the drafted garment on an animated body, with fabric weight, hem weights and
embroidery, and a side-by-side comparison of two settings."""
import os

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QProgressDialog,
                               QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from .. import motion, project
from .studio import to_pixmap


class Stage(QLabel):
    """Shows the rendered frame; drag to walk round the body, wheel to come closer."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(480, 520)
        self.setStyleSheet("background: #f4f1ea;")
        self._last = None

    def mousePressEvent(self, e):
        self._last = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self._last is None:
            return
        p = e.position().toPoint()
        d = p - self._last
        self._last = p
        cam = self.page.cam
        cam.yaw = (cam.yaw - d.x() * 0.5) % 360
        cam.pitch = max(-20.0, min(70.0, cam.pitch + d.y() * 0.3))
        self.page.redraw()

    def mouseReleaseEvent(self, e):
        self._last = None

    def wheelEvent(self, e):
        cam = self.page.cam
        cam.dist = max(1.2, min(8.0, cam.dist * (0.9 if e.angleDelta().y() > 0 else 1.1)))
        self.page.redraw()


class HemBox(QWidget):
    """None / weighted chain (g per metre) / small weights (g each, spacing)."""

    def __init__(self, page, title):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(title))
        self.group = QButtonGroup(self)
        row = QHBoxLayout()
        for i, (key, label) in enumerate((("none", "None"), ("chain", "Hem chain"), ("weights", "Small weights"))):
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            rb.setChecked(i == 0)
            self.group.addButton(rb)
            row.addWidget(rb)
        lay.addLayout(row)
        f = QFormLayout()
        self.gpm = QDoubleSpinBox()
        self.gpm.setRange(0.5, 200)
        self.gpm.setValue(10)
        self.gpm.setSuffix(" g per metre")
        self.gpm.setToolTip("Garment hem chain is a few grams per metre; drapery chain is 30 to 100 g/m.")
        f.addRow("Chain", self.gpm)
        self.each = QDoubleSpinBox()
        self.each.setRange(0.1, 50)
        self.each.setDecimals(1)
        self.each.setValue(1.0)
        self.each.setSuffix(" g each")
        f.addRow("Weights", self.each)
        self.spacing = QDoubleSpinBox()
        self.spacing.setRange(1, 100)
        self.spacing.setValue(10)
        self.spacing.setSuffix(" cm apart")
        f.addRow("Spacing", self.spacing)
        lay.addLayout(f)
        for w in (self.gpm, self.each, self.spacing):
            w.valueChanged.connect(page.settings_changed)
        self.group.buttonClicked.connect(page.settings_changed)

    def weight(self):
        b = self.group.checkedButton()
        return motion.HemWeight(b.property("key") if b else "none", self.gpm.value(), self.each.value(),
                                self.spacing.value())

    def set_kind(self, key):
        for b in self.group.buttons():
            b.setChecked(b.property("key") == key)


class MotionPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.pat = None
        self.sims = []
        self.cam = motion.Camera()
        self.color = ""
        self.embroidery = None
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        back = QPushButton("Back to the pattern")
        back.clicked.connect(self.go_back)
        top.addWidget(back)
        self.title = QLabel("")
        self.title.setObjectName("title")
        top.addWidget(self.title, 1)
        self.play_btn = QPushButton("Pause")
        self.play_btn.clicked.connect(self.toggle)
        top.addWidget(self.play_btn)
        for label, fn in (("Start again", self.rebuild), ("Save a video...", self.save_video),
                          ("Save this moment as 3D...", self.save_obj)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            top.addWidget(b)
        outer.addLayout(top)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        left = QWidget()
        L = QVBoxLayout(left)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(380)
        scroll.setMaximumWidth(440)
        body.addWidget(scroll)
        g = QGroupBox("Fabric")
        f = QFormLayout(g)
        self.fabric = QComboBox()
        for k, (label, gsm, _b, _c) in motion.FABRICS.items():
            self.fabric.addItem("%s (%d g/m\u00b2)" % (label, gsm), k)
        self.fabric.setCurrentIndex(self.fabric.findData("velvet"))
        self.fabric.activated.connect(self._fabric)
        f.addRow("Fabric", self.fabric)
        self.gsm = QDoubleSpinBox()
        self.gsm.setRange(10, 1200)
        self.gsm.setDecimals(0)
        self.gsm.setSuffix(" g/m\u00b2")
        self.gsm.valueChanged.connect(self._gsm_label)
        self.gsm.editingFinished.connect(self.settings_changed)
        f.addRow("Weight", self.gsm)
        self.oz = QLabel("")
        self.oz.setObjectName("subtitle")
        f.addRow("", self.oz)
        cb = QPushButton("Colour...")
        cb.clicked.connect(self._pick_color)
        f.addRow("", cb)
        L.addWidget(g)
        g = QGroupBox("Hem weight")
        gl = QVBoxLayout(g)
        self.hem_a = HemBox(self, "")
        gl.addWidget(self.hem_a)
        L.addWidget(g)
        g = QGroupBox("Embroidery on the garment")
        f = QFormLayout(g)
        self.design = QComboBox()
        self.design.activated.connect(self._design)
        f.addRow("Design", self.design)
        self.placement = QComboBox()
        for k, label in (("hem", "A border all round the hem"), ("front", "Front, at the hip line"),
                         ("waist", "A border below the waistband")):
            self.placement.addItem(label, k)
        self.placement.activated.connect(self._design)
        f.addRow("Where", self.placement)
        self.stab = QComboBox()
        for k, (label, _g) in motion.STABILIZERS.items():
            self.stab.addItem(label, k)
        self.stab.activated.connect(self._design)
        f.addRow("Stabilizer", self.stab)
        self.emb_note = QLabel("")
        self.emb_note.setWordWrap(True)
        self.emb_note.setObjectName("subtitle")
        f.addRow(self.emb_note)
        L.addWidget(g)
        g = QGroupBox("Motion")
        f = QFormLayout(g)
        self.motion = QComboBox()
        self.motion.activated.connect(self.rebuild)
        f.addRow("Motion", self.motion)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.25, 2.0)
        self.speed.setSingleStep(0.25)
        self.speed.setValue(1.0)
        self.speed.setSuffix(" \u00d7")
        self.speed.editingFinished.connect(self.rebuild)
        f.addRow("Speed", self.speed)
        self.quality = QComboBox()
        for k, label in (("draft", "Quick (for older computers)"), ("normal", "Normal"), ("fine", "Fine (slow)")):
            self.quality.addItem(label, k)
        from .. import gpu_cloth
        eng = motion.best_engine()
        if eng == "warp" and gpu_cloth.has_card():
            self.quality.addItem("Studio: 4 times the detail (graphics card)", "studio")
            where = "Runs on the graphics card (%s)." % gpu_cloth.device_name()
        elif eng == "warp":
            where = "Runs on the processor with the Warp engine (no graphics card found)."
        else:
            where = "Runs on the processor."
        self.quality.activated.connect(self.rebuild)
        f.addRow("Detail", self.quality)
        self.engine_note = QLabel(where)
        self.engine_note.setWordWrap(True)
        f.addRow("", self.engine_note)
        L.addWidget(g)
        g = QGroupBox("Compare side by side")
        gl = QVBoxLayout(g)
        self.compare = QCheckBox("Show a second version next to it")
        self.compare.toggled.connect(self.settings_changed)
        gl.addWidget(self.compare)
        self.hem_b = HemBox(self, "Second version's hem weight")
        self.hem_b.set_kind("chain")
        gl.addWidget(self.hem_b)
        self.b_no_emb = QCheckBox("Second version without the embroidery")
        self.b_no_emb.toggled.connect(self.settings_changed)
        gl.addWidget(self.b_no_emb)
        L.addWidget(g)
        L.addStretch(1)
        mid = QVBoxLayout()
        self.stage = Stage(self)
        mid.addWidget(self.stage, 1)
        self.numbers = QLabel("")
        self.numbers.setWordWrap(True)
        mid.addWidget(self.numbers)
        hint = QLabel("Drag the picture to walk round; scroll to come closer.")
        hint.setObjectName("subtitle")
        mid.addWidget(hint)
        body.addLayout(mid, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self._fabric(rebuild=False)

    # ---------------------------------------------------------------- open
    def open(self, pat):
        self.pat = pat
        self.cam = motion.camera_for(pat)
        self.title.setText("See it move: %s" % pat["name"])
        self.motion.clear()
        moves = motion.DRAPE_MOTIONS if pat["garment"] == "drapes" else motion.MOTIONS
        for k, label in moves.items():
            self.motion.addItem(label, k)
        if pat["garment"] == "drapes":
            self.fabric.setCurrentIndex(self.fabric.findData("drapery-velvet"))
            self._fabric(rebuild=False)
        self.design.clear()
        self.design.addItem("None", "")
        if self.win.project:
            for f in project.designs(self.win.project):
                self.design.addItem(os.path.splitext(os.path.basename(f))[0], f)
        self.design.addItem("Choose a design file...", "?")
        self.embroidery = None
        self.emb_note.setText("")
        chosen = pat.get("motion") or {}           # set by the assistant on the pattern page
        if chosen.get("fabric") and self.fabric.findData(chosen["fabric"]["key"]) >= 0:
            self.fabric.setCurrentIndex(self.fabric.findData(chosen["fabric"]["key"]))
            self._fabric(rebuild=False)
        h = chosen.get("hem")
        if h:
            for w in (self.hem_a.gpm, self.hem_a.each, self.hem_a.spacing):
                w.blockSignals(True)
            self.hem_a.set_kind(h["kind"])
            self.hem_a.gpm.setValue(h["grams_per_m"])
            self.hem_a.each.setValue(h["grams_each"])
            self.hem_a.spacing.setValue(h["spacing_cm"])
            for w in (self.hem_a.gpm, self.hem_a.each, self.hem_a.spacing):
                w.blockSignals(False)
        if chosen.get("move") and self.motion.findData(chosen["move"]) >= 0:
            self.motion.setCurrentIndex(self.motion.findData(chosen["move"]))
        if pat.get("colorways"):                   # the colorway shown on the pattern page
            from .. import techpack
            self.color = techpack.active(pat)["main"]
        self.rebuild()

    def go_back(self):
        self.timer.stop()
        self.win.stack.setCurrentWidget(self.win.pattern_page)

    # ---------------------------------------------------------------- settings
    def _fabric(self, *_a, rebuild=True):
        k = self.fabric.currentData()
        self.gsm.blockSignals(True)
        self.gsm.setValue(motion.FABRICS[k][1])
        self.gsm.blockSignals(False)
        self._gsm_label()
        self.color = ""
        if rebuild:
            self.settings_changed()

    def _gsm_label(self, *_a):
        self.oz.setText("%.1f oz per square yard" % (self.gsm.value() / motion.OZ_PER_YD2))

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.color or motion.FABRICS[self.fabric.currentData()][3]), self, "Fabric colour")
        if c.isValid():
            self.color = c.name()
            self.settings_changed()

    def _design(self, *_a):
        path = self.design.currentData()
        if path == "?":
            path, _ = QFileDialog.getOpenFileName(self, "Embroidery design", os.path.expanduser("~"),
                                                  "Fdesigner Studio designs (*.hmk)")
            if not path:
                self.design.setCurrentIndex(0)
                return
            self.design.insertItem(self.design.count() - 1, os.path.basename(path), path)
            self.design.setCurrentIndex(self.design.count() - 2)
        if not path:
            self.embroidery = None
            self.emb_note.setText("")
        else:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.embroidery = motion.embroidery_from_design(path, self.placement.currentData(),
                                                                self.stab.currentData())
            except Exception as e:  # noqa: BLE001
                QApplication.restoreOverrideCursor()
                QMessageBox.warning(self, "Embroidery", "Could not read the design:\n\n%s" % e)
                self.design.setCurrentIndex(0)
                self.embroidery = None
                return
            QApplication.restoreOverrideCursor()
            k = self.fabric.currentData()
            self.emb_note.setText(self.embroidery.describe(self.gsm.value(), motion.FABRICS[k][2]))
        self.settings_changed()

    def setup(self, second=False):
        hem = self.hem_b.weight() if second else self.hem_a.weight()
        emb = None if (second and self.b_no_emb.isChecked()) else self.embroidery
        return motion.Setup(self.fabric.currentData(), self.gsm.value(), hem, self.motion.currentData() or "walk",
                            self.speed.value(), emb, self.color)

    def settings_changed(self, *_a):
        if self.pat:
            self.rebuild()

    # ---------------------------------------------------------------- running
    def rebuild(self, *_a):
        if not self.pat:
            return
        self.timer.stop()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.numbers.setText("Letting the fabric settle...")
        QApplication.processEvents()
        q = self.quality.currentData()
        try:
            self.sims = [motion.simulation_for(self.pat, self.setup(), q)]
            if self.compare.isChecked():
                self.sims.append(motion.simulation_for(self.pat, self.setup(True), q))
            self.body = None
        except ValueError as e:
            self.sims = []
            self.body = motion.body_only(self.pat)
            self.numbers.setText(str(e))
        finally:
            QApplication.restoreOverrideCursor()
        self.redraw()
        if self.sims:
            self.play_btn.setText("Pause")
            self.timer.start(1000 // 30)

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("Play")
        elif self.sims:
            self.timer.start(1000 // 30)
            self.play_btn.setText("Pause")

    def tick(self):
        for s in self.sims:
            s.step()
        self.redraw()
        if self.sims and len(self.sims[0].history) % 10 == 0:
            self.show_numbers()

    def titles(self):
        out = []
        for i, s in enumerate(self.sims):
            st = s.setup
            t = st.weight.label()
            if st.embroidery:
                t += ", embroidered"
            out.append(("A: " if len(self.sims) > 1 and i == 0 else "B: " if i else "") + t)
        return out

    def frame(self, w=None, h=None):
        w = w or max(320, self.stage.width() // max(1, len(self.sims) or 1))
        h = h or max(360, self.stage.height())
        if not self.sims:
            return motion.render_image(body=getattr(self, "body", None), cam=self.cam, w=w, h=h)
        tiles = [motion.render_image(s, cam=self.cam, w=w, h=h, title=t) for s, t in zip(self.sims, self.titles())]
        if len(tiles) == 1:
            return tiles[0]
        from PIL import Image
        im = Image.new("RGB", (w * len(tiles) + 6, h), "#888")
        for i, t in enumerate(tiles):
            im.paste(t, (i * (w + 6), 0))
        return im

    def redraw(self):
        self.stage.setPixmap(to_pixmap(self.frame()))

    def show_numbers(self):
        lines = []
        for t, s in zip(self.titles(), self.sims):
            m = s.summary()
            if m:
                lines.append("%s: garment %.0f g, hem flares out %.1f cm on average (%.1f cm at most), hem "
                             "%.1f cm above the floor, flutter %.2f" % (t or "This version", m["weight_g"],
                                                                         m["flare_avg_cm"], m["flare_max_cm"],
                                                                         m["hem_height_cm"], m["flutter"]))
        lines.append("Flutter is how quickly the hem changes direction: lower is calmer. Heavier hems swing "
                     "further and settle more slowly.")
        self.numbers.setText("\n".join(lines))

    # ---------------------------------------------------------------- saving
    def save_video(self):
        if not self.pat:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save a video", os.path.join(
            self.win.project or os.path.expanduser("~"), self.pat["name"] + " moving.mp4"),
            "Video (*.mp4);;Animated picture (*.gif)")
        if not path:
            return
        seconds = 6
        sims = [motion.simulation_for(self.pat, self.setup(), "normal")]
        if self.compare.isChecked():
            sims.append(motion.simulation_for(self.pat, self.setup(True), "normal"))
        dlg = QProgressDialog("Making the video...", "Stop", 0, seconds * 30, self)
        dlg.setWindowModality(Qt.WindowModal)
        stop = []

        def prog(i, n):
            dlg.setValue(i)
            QApplication.processEvents()
            if dlg.wasCanceled():
                stop.append(1)
                raise KeyboardInterrupt
        try:
            frames = motion.record(sims, seconds, self.cam, 480, 600, self.titles(), prog)
        except KeyboardInterrupt:
            return
        finally:
            dlg.close()
        if path.lower().endswith(".gif"):
            motion.save_gif(frames, path)
        elif not motion.save_video(frames, path):
            path = os.path.splitext(path)[0] + ".gif"
            motion.save_gif(frames, path)
            QMessageBox.information(self, "Saved", "Videos need ffmpeg (sudo apt install ffmpeg), so this was saved "
                                    "as an animated picture:\n%s" % path)
            return
        QMessageBox.information(self, "Saved", "Saved %s" % path)

    def save_obj(self):
        if not self.sims:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save this moment as a 3D model", os.path.join(
            self.win.project or os.path.expanduser("~"), self.pat["name"] + " moment.obj"), "3D model (*.obj)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(motion.obj_text(self.sims[0]))
            self.win.statusBar().showMessage("Saved %s (opens in Blender)" % path, 8000)
