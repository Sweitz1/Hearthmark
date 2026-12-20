"""Dialogs: starting an embroidery, adding text, exporting, playing the stitching, help."""
import os

from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QSlider, QTextBrowser, QVBoxLayout)

from .. import export, fabrics, hoops
from ..stitches import STITCH


def _big_list(entries, current):
    w = QListWidget()
    for key, label in entries:
        it = QListWidgetItem(label)
        it.setData(Qt.UserRole, key)
        w.addItem(it)
        if key == current:
            w.setCurrentItem(it)
    if w.currentItem() is None and w.count():
        w.setCurrentRow(0)
    return w


class StartEmbroidery(QDialog):
    """Step 1 of 'Embroider it': choose the hoop and the fabric."""

    def __init__(self, parent=None, hoop=None, fabric=None):
        super().__init__(parent)
        self.setWindowTitle("Embroider it")
        s = QSettings()
        lay = QVBoxLayout(self)
        t = QLabel("Which hoop, and which fabric?")
        t.setObjectName("title")
        lay.addWidget(t)
        row = QHBoxLayout()
        col1, col2 = QVBoxLayout(), QVBoxLayout()
        col1.addWidget(QLabel("Hoop (sewing area)"))
        self.hoops = _big_list([(k, label) for k, label, w, h in hoops.HOOPS], hoop or s.value("hoop", hoops.DEFAULT_HOOP))
        col1.addWidget(self.hoops)
        col2.addWidget(QLabel("Fabric"))
        self.fabrics = _big_list([(f.key, f.name) for f in fabrics.FABRICS.values()],
                                 fabric or s.value("fabric", fabrics.DEFAULT_FABRIC))
        col2.addWidget(self.fabrics)
        row.addLayout(col1)
        row.addLayout(col2)
        lay.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("subtitle")
        lay.addWidget(self.note)
        self.fabrics.currentItemChanged.connect(self._note)
        self._note()
        bb = QDialogButtonBox()
        go = bb.addButton("Start designing", QDialogButtonBox.AcceptRole)
        go.setObjectName("primary")
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(820, 520)

    def _note(self, *a):
        f = fabrics.get(self.fabric())
        self.note.setText(" ".join(f.notes))

    def hoop(self):
        return self.hoops.currentItem().data(Qt.UserRole)

    def fabric(self):
        return self.fabrics.currentItem().data(Qt.UserRole)

    def accept(self):
        s = QSettings()
        s.setValue("hoop", self.hoop())
        s.setValue("fabric", self.fabric())
        super().accept()


class TextDialog(QDialog):
    """Type a monogram or a name."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add text")
        f = QFormLayout(self)
        self.text = QLineEdit()
        self.text.setPlaceholderText("For example: AW, or Rose Hall")
        f.addRow("Text", self.text)
        self.font = QComboBox()
        fams = QFontDatabase.families()
        prefer = [x for x in ("DejaVu Serif", "Liberation Serif", "Noto Serif", "Serif") if x in fams]
        self.font.addItems(prefer + [x for x in fams if x not in prefer])
        f.addRow("Lettering", self.font)
        self.height = QDoubleSpinBox()
        self.height.setRange(4, 300)
        self.height.setValue(30)
        self.height.setSuffix(" mm tall")
        f.addRow("Size", self.height)
        self.bold = QCheckBox("Bold")
        self.bold.setChecked(True)
        f.addRow("", self.bold)
        hint = QLabel("Letters under 6 mm tall don't stitch well. Bold lettering sews best on velvet.")
        hint.setWordWrap(True)
        hint.setObjectName("subtitle")
        f.addRow(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Add text")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class ExportDialog(QDialog):
    """'Export for my machine': who it is for, where it goes."""

    def __init__(self, parent, default_name):
        super().__init__(parent)
        self.setWindowTitle("Export for my machine")
        s = QSettings()
        lay = QVBoxLayout(self)
        t = QLabel("Who is this file for?")
        t.setObjectName("title")
        lay.addWidget(t)
        self.machines = _big_list([(k, label) for k, label, ext in export.MACHINES], s.value("machine", "dst"))
        lay.addWidget(self.machines)
        lay.addWidget(QLabel("Where should it go?"))
        self.where = QComboBox()
        for usb in export.usb_folders():
            self.where.addItem("USB stick: %s" % os.path.basename(usb), usb)
        exports = os.path.expanduser("~/Hearthmark/Exports")
        self.where.addItem("Hearthmark Exports folder (%s)" % exports, exports)
        self.where.addItem("Choose another folder...", "")
        self.where.activated.connect(self._choose)
        lay.addWidget(self.where)
        row = QHBoxLayout()
        row.addWidget(QLabel("File name"))
        self.name = QLineEdit(default_name)
        row.addWidget(self.name)
        lay.addLayout(row)
        self.sheet = QCheckBox("Also save a thread sheet (PDF) to print and keep by the machine")
        self.sheet.setChecked(True)
        lay.addWidget(self.sheet)
        bb = QDialogButtonBox()
        go = bb.addButton("Save the file", QDialogButtonBox.AcceptRole)
        go.setObjectName("primary")
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(620, 560)

    def _choose(self, i):
        if self.where.itemData(i) == "":
            d = QFileDialog.getExistingDirectory(self, "Choose a folder")
            if d:
                self.where.insertItem(0, d, d)
                self.where.setCurrentIndex(0)

    def target(self):
        key = self.machines.currentItem().data(Qt.UserRole)
        ext = dict((k, e) for k, label, e in export.MACHINES)[key]
        folder = self.where.currentData() or os.path.expanduser("~/Hearthmark/Exports")
        name = "".join(c for c in self.name.text().strip() if c not in '/\\:*?"<>|') or "design"
        QSettings().setValue("machine", key)
        return os.path.join(folder, name + ext)


class Simulator(QDialog):
    """Plays the stitching in order, needle by needle."""

    def __init__(self, parent, plan, hoop_key):
        super().__init__(parent)
        self.setWindowTitle("Play stitching")
        self.plan = plan
        self.segs = []
        for b in plan.blocks:
            prev = None
            for x, y, c in b.points:
                if c == STITCH:
                    if prev is not None:
                        self.segs.append((prev, (x, y), b.color, b.needle))
                    prev = (x, y)
                else:
                    prev = None
        lay = QVBoxLayout(self)
        self.scene = QGraphicsScene(self)
        hw, hh = hoops.size(hoop_key)
        self.scene.addRect(0, 0, hw, hh, QPen(QColor("#a89a86"), 0.8), QColor("#fbf9f4"))
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.Antialiasing)
        lay.addWidget(self.view)
        self.status = QLabel()
        lay.addWidget(self.status)
        row = QHBoxLayout()
        self.play = QPushButton("Pause")
        self.play.clicked.connect(self._toggle)
        row.addWidget(self.play)
        row.addWidget(QLabel("Speed"))
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 100)
        self.speed.setValue(30)
        row.addWidget(self.speed)
        restart = QPushButton("Start again")
        restart.clicked.connect(self._restart)
        row.addWidget(restart)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.i = 0
        self.items = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)
        self.resize(760, 820)

    def showEvent(self, e):
        super().showEvent(e)
        self.view.fitInView(self.scene.itemsBoundingRect(), Qt.KeepAspectRatio)

    def _toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText("Play")
        else:
            self.timer.start(30)
            self.play.setText("Pause")

    def _restart(self):
        for it in self.items:
            self.scene.removeItem(it)
        self.items = []
        self.i = 0
        if not self.timer.isActive():
            self._toggle()

    def _tick(self):
        if self.i >= len(self.segs):
            self.timer.stop()
            self.play.setText("Play")
            self.status.setText("Done: {:,} stitches.".format(len(self.segs)))
            return
        n = max(1, self.speed.value() ** 2 // 10)
        batch = self.segs[self.i:self.i + n]
        path = QPainterPath()
        for a, b, color, needle in batch:
            path.moveTo(*a)
            path.lineTo(*b)
        pen = QPen(QColor(batch[0][2]), 0.35)
        pen.setCapStyle(Qt.RoundCap)
        self.items.append(self.scene.addPath(path, pen))
        self.i += n
        self.status.setText("Needle %d  ·  stitch {:,} of {:,}".format(min(self.i, len(self.segs)), len(self.segs))
                            % batch[-1][3])

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


HELP = """
<h2>Hearthmark in five steps</h2>
<ol>
<li><b>Embroider it</b> on the start screen. Pick your hoop and fabric.</li>
<li><b>Add artwork</b>: a picture (it is traced to 8 colors or fewer), an SVG drawing,
typed text, or shapes you draw with the tools on the left.</li>
<li>Press <b>Make stitches</b>. Click any shape to change its color or stitch type.</li>
<li>Read the <b>Check</b> list. Each problem has a Fix button where one is possible.</li>
<li>Press <b>Export for my machine</b>, choose your machine, and save to the USB stick.</li>
</ol>
<h3>Handy keys</h3>
<p>Ctrl+Z undo, Ctrl+Shift+Z redo, Delete removes the selected shape, Ctrl+S saves.
With the Pen or Line tool, click to add points and double-click (or press Enter) to finish.
Scroll the mouse wheel to zoom.</p>
<h3>Before stitching good fabric</h3>
<p>Always stitch a test on a scrap of the same fabric. On velvet, use water-soluble topping
on top and cut-away stabilizer underneath.</p>
<p>Hearthmark is free software under the GNU GPL version 3, provided with no warranty.</p>
"""


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Help")
        lay = QVBoxLayout(self)
        b = QTextBrowser()
        b.setHtml(HELP)
        lay.addWidget(b)
        ok = QPushButton("Close")
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)
        self.resize(640, 560)
