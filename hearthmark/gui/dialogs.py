"""Dialogs: starting an embroidery, adding text, exporting, playing the stitching, help."""
import os

from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPen
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QRadioButton, QSlider,
                               QSpinBox, QTextBrowser, QVBoxLayout)

from .. import export, fabrics, hoops, importers, render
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
        exports = __import__("hearthmark.paths", fromlist=["x"]).sub("Exports")
        self.where.addItem("Fdesigner Studio Exports folder (%s)" % exports, exports)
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
        folder = self.where.currentData() or __import__("hearthmark.paths", fromlist=["x"]).sub("Exports")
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


class PictureDialog(QDialog):
    """What to do with a picture: extract color areas, extract a line drawing, or only place it as a guide."""

    def __init__(self, parent, picture_png, size_px, allow_guide=True, max_colors=8):
        super().__init__(parent)
        self.setWindowTitle("Use a picture")
        s = QSettings()
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        pm = QPixmap()
        pm.loadFromData(picture_png)
        prev = QLabel()
        prev.setPixmap(pm.scaled(360, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        left.addWidget(prev)
        info = QLabel("%d x %d pixels" % size_px)
        info.setObjectName("subtitle")
        left.addWidget(info)
        left.addStretch(1)
        lay.addLayout(left)
        right = QVBoxLayout()
        t = QLabel("What should Fdesigner Studio do with it?")
        t.setObjectName("title")
        right.addWidget(t)
        self.mode = QButtonGroup(self)
        choices = [("areas", "Make stitchable color areas from it", "Best for logos, clip art, paintings and bold pictures."),
                   ("lines", "Make stitch lines from a line drawing", "Best for sketches, outlines and coloring pages (redwork look)."),
                   ("guide", "Only place it under the design as a guide", "Draw over it yourself with the Pen and Line tools.")]
        for i, (key, label, note) in enumerate(choices):
            if key == "guide" and not allow_guide:
                continue
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            self.mode.addButton(rb, i)
            right.addWidget(rb)
            n = QLabel(note)
            n.setObjectName("subtitle")
            n.setContentsMargins(26, 0, 0, 6)
            right.addWidget(n)
        want = s.value("picture_mode", "areas")
        for b in self.mode.buttons():
            b.setChecked(b.property("key") == want)
        if self.mode.checkedButton() is None:
            self.mode.buttons()[0].setChecked(True)
        form = QFormLayout()
        self.colors = QSpinBox()
        self.colors.setRange(1, max_colors)
        self.colors.setValue(min(max_colors, int(s.value("picture_colors", 6))))
        form.addRow("Colors (needles)", self.colors)
        self.detail = QComboBox()
        for key, label, px in importers.DETAIL_LEVELS:
            self.detail.addItem(label, px)
        self.detail.setCurrentIndex(max(0, self.detail.findData(int(s.value("picture_detail", 700)))))
        form.addRow("Detail", self.detail)
        self.background = QCheckBox("Leave out the background")
        self.background.setChecked(True)
        form.addRow("", self.background)
        self.line_style = QComboBox()
        self.line_style.addItem("Single running stitch (fine)", 0.0)
        self.line_style.addItem("Triple stitch (bolder)", 0.6)
        self.line_style.addItem("Narrow satin, 1.5 mm", 1.5)
        form.addRow("Lines", self.line_style)
        self.keep_guide = QCheckBox("Keep the picture underneath as a guide")
        self.keep_guide.setChecked(True)
        form.addRow("", self.keep_guide)
        right.addLayout(form)
        right.addStretch(1)
        bb = QDialogButtonBox()
        go = bb.addButton("Go", QDialogButtonBox.AcceptRole)
        go.setObjectName("primary")
        bb.addButton("Cancel", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        lay.addLayout(right)
        self.mode.buttonToggled.connect(self._update)
        self._update()
        self.resize(900, 520)

    def _update(self, *a):
        k = self.key()
        self.colors.setEnabled(k == "areas")
        self.background.setEnabled(k == "areas")
        self.detail.setEnabled(k != "guide")
        self.line_style.setEnabled(k == "lines")
        self.keep_guide.setEnabled(k != "guide")

    def key(self):
        b = self.mode.checkedButton()
        return b.property("key") if b else "areas"

    def accept(self):
        s = QSettings()
        s.setValue("picture_mode", self.key())
        s.setValue("picture_colors", self.colors.value())
        s.setValue("picture_detail", self.detail.currentData())
        super().accept()


class ReliefPreview(QDialog):
    """The tool as it will be printed, and the leather after pressing, side by side."""

    def __init__(self, parent, tool_img, leather_img, kind):
        super().__init__(parent)
        self.setWindowTitle("Light and shadow preview")
        from .materials_dialog import to_pixmap
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        for title, img in (("The %s, as it will be printed" % ("stamp" if kind == "stamp" else
                                                               "plate" if kind == "plate" else "relief"), tool_img),
                           ("The leather after pressing" if kind != "relief" else "Seen the right way round",
                            leather_img)):
            col = QVBoxLayout()
            t = QLabel(title)
            t.setObjectName("title")
            col.addWidget(t)
            pic = QLabel()
            pm = to_pixmap(img)
            pic.setPixmap(pm.scaled(480, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            col.addWidget(pic)
            row.addLayout(col)
        lay.addLayout(row)
        note = QLabel("Stamps and plates are mirrored, so the leather reads the right way. "
                      "Always test on a scrap of the same leather, cased (damp) as you will use it.")
        note.setWordWrap(True)
        note.setObjectName("subtitle")
        lay.addWidget(note)
        b = QPushButton("Close")
        b.clicked.connect(self.accept)
        lay.addWidget(b)


def choose_picture_size(parent):
    """Ask how big a saved picture should be. Returns pixels across the longest side, or None."""
    from PySide6.QtWidgets import QInputDialog
    labels = [label for key, label, px in render.SIZES]
    s = QSettings()
    cur = int(s.value("picture_size", 1))
    label, ok = QInputDialog.getItem(parent, "Picture size", "How big should the picture be?", labels, cur, False)
    if not ok:
        return None
    i = labels.index(label)
    s.setValue("picture_size", i)
    return render.SIZES[i][2]


HELP = """
<h2>Fdesigner Studio in five steps</h2>
<ol>
<li><b>Embroider it</b> on the start screen. Pick your hoop and fabric.</li>
<li><b>Add artwork</b>: a picture (it is traced to 8 colors or fewer), an SVG drawing,
typed text, or shapes you draw with the tools on the left.</li>
<li>Press <b>Make stitches</b>. Click any shape to change its color or stitch type.</li>
<li>Read the <b>Check</b> list. Each problem has a Fix button where one is possible.</li>
<li>Press <b>Export for my machine</b>, choose your machine, and save to the USB stick.</li>
</ol>
<h3>Working from a picture</h3>
<p><b>Use a picture</b> takes photos, scans and drawings, including 4K and 8K pictures.
It can make color areas from it, make stitch lines from a line drawing, or just place it
under your design so you can draw over it. The <b>Picture to trace over</b> panel changes
how see-through it is, moves it, resizes it, and can extract a design from it later.</p>
<h3>Seed patterns and materials</h3>
<p><b>Seed patterns</b> grows a pattern: pick the child you like best and keep going.
<b>Materials</b> shows realistic surfaces: leather, suede, velvet, linen, denim, felt, brass,
pewter, wood, cork, 3D print layers and casting sand are built in and work offline.
With an internet connection you can also browse two free libraries, ambientCG and Poly Haven
(CC0, free for any use), and download materials up to 8K into <i>My materials</i>.
Select a shape first, then fill it with the material (in a drawing) or turn it into stitch
areas (in embroidery). A material can also be the picture you trace over.</p>
<h3>Leather stamps and emboss plates</h3>
<p>Pick <b>Emboss or tool leather</b> on the start screen. Draw or bring in your design,
then choose in the <b>Stamp or plate</b> panel: a <b>stamp</b> presses the design into the
leather, an <b>emboss plate</b> makes it rise, and a <b>relief</b> is not mirrored (tiles,
prototypes, casting patterns). <b>See it in light and shadow</b> shows the printed tool and
the leather after pressing. <b>Export for 3D printing</b> saves STL, 3MF or OBJ.
Shapes filled with a seed pattern or material get that texture on top.</p>
<h3>Projects</h3>
<p><b>My projects</b> keeps one job together, for example a set of drapes with matching
tie-backs: its designs, its pictures and everything made from them. <b>Make everything</b>
makes every design for its craft in one press (stitch files and thread sheets, stamps as STL
and 3MF, drawings as SVG and PNG) into a dated folder under <i>Outputs</i>, with a report.
The <b>Problems</b> list shows what to look at in every design; double-click one to open it.</p>
<h3>Sewing patterns</h3>
<p><b>Sew clothing or drapes</b> drafts pattern pieces: a fitted top with sleeves, a straight or A-line
skirt, trousers, or drapes with lining and tie-backs. Choose <b>standard sizes</b> (tick several to grade
a set; <i>All sizes</i> shows them nested) or <b>made to measure</b> for one person. Each piece has its
seam allowance, grain line, notches, darts and cutting instructions. <i>Cutting layout</i> shows how
much fabric to buy for your fabric width; tick the velvet box so every piece points the same way.</p>
<p><b>Measurements:</b> press <i>New person</i>, then type each measurement (hover a line for how to
measure), or press <b>Auto-measure from a 3D body scan</b> and pick the scan (OBJ, PLY or STL, standing in
an A-pose) or the measurement file the scanner or its app exports (CSV or JSON). Lines the scan cannot
give are marked <i>estimated: check with a tape</i>. Measurements stay only on this computer.</p>
<p><b>Make the files</b> writes, at true scale: a full-size PDF for a plotter or print shop, a home
printer PDF on Letter or A4 pages (print at 100 %, measure the 10 cm and 4 inch squares, tape pages
together by their letters and numbers), an HP-GL plot file, SVG, DXF for other pattern software and the
cutting layout. <b>Send to my plotter</b> sends it to a plotter set up in <i>My machines</i>. These are
basic blocks: sew a test garment in cheap fabric before cutting good fabric.</p>
<h3>Appliqué, cut files and threads</h3>
<p>Set an area's stitch to <b>Appliqué</b>: the machine sews a placement line and stops (lay the patch
fabric), sews the tack-down and stops (trim close), then covers the edge with satin. <b>Cutter or laser
file</b> saves outlines as SVG, DXF or PLT at true size, for laser, vinyl and fabric cutters.
<b>My threads and prices</b> keeps your spools and prices, checks what each needle needs, and estimates
the cost of thread and stabilizer.</p>
<h3>Colorways and tech packs</h3>
<p>Under <b>Colorways</b> on a sewing pattern, add colorways and click a colour to change the main fabric,
lining, contrast or thread. The colorway shown is used by See it move. <b>Tech pack PDF</b> saves a
four-page tech pack: cover and colorways, spec sheet for every size, bill of materials, and cut list with
construction notes.</p>
<h3>Ask the sewing assistant</h3>
<p>On a sewing pattern, type a question (<i>How much ease for velvet?</i>) or a request
(<i>A-line, 12 cm flare in chiffon, add a 15 g per metre hem chain, show me a twirl</i>). Questions
are answered from Fdesigner Studio's sewing notes, or by the local AI when it is installed. Requests become
a list of steps; untick any you don't want and press <b>Do it</b>. Nothing changes before that.</p>
<h3>Add-ons and AI</h3>
<p>The <b>Add-ons and AI</b> button shows your edition (Light or Full), what is installed, and the
space used next to Tax Suite. To add the extras, run <b>fdesigner setup</b> in a terminal: it lists
everything with sizes and asks first. The AI model is the same one Tax Suite uses, so it is never
downloaded twice.</p>
<p><b>Studio</b> is the edition for a PC with an NVIDIA graphics card: a bigger AI, 250 materials at 4K
and 2K, Krita, MeshLab and OpenSCAD, and more body-scan formats (GLB, glTF, 3MF). The PC can lend its AI
to the Pi: run <b>fdesigner share-ai</b> on the PC, then type the PC's address under
<b>AI on another computer</b> on the Pi and press <b>Test and use</b>.</p>
<h3>See it move</h3>
<p>In a sewing pattern, <b>See it move</b> puts the garment on a body built from the same measurements
and animates it: stand, walk, turn round, twirl or sway (drapes: still air, breeze, an open window).
Drag the picture to walk round it. Choose the <b>fabric</b> and its weight in g/m² (ounces per square
yard are shown too), a <b>hem weight</b> (a hem chain in grams per metre, or small weights in grams each
at a spacing), and <b>embroidery</b> from the project: Fdesigner Studio counts its stitches and thread, adds
the thread and the stabilizer that stays in, makes the embroidered area stiffer and draws it in a
little, as real stitching does. Tick <b>Compare side by side</b> to see a second hem weight (or no
embroidery) next to it, with the garment's weight, how far the hem flares and how much it flutters.
Save a video (MP4 with ffmpeg, otherwise an animated GIF) or the moment as a 3D model for Blender.
Skirts, drapes, tops with sleeves and trousers all move. With a graphics card (Studio edition) it runs
there, and a finer <b>Studio</b> detail appears.</p>
<h3>Mood board</h3>
<p>Each project has a <b>Mood board</b> for the collection: pin pictures (or drag them in from
the file manager), color swatches, material swatches, notes and the project's own designs.
Drag to move, drag the corner square to resize, double-click a note to write in it or a design to
open it. <b>Save as picture or PDF</b> makes a page to print or share. Pictures you pin are copied
into the project, so the board keeps working if the original is moved.</p>
<h3>Simple view and Studio view</h3>
<p>The two buttons at the right of the toolbar switch views. <b>Simple view</b> has big buttons
and one panel. <b>Studio view</b> has a dark theme and panels you can move, close and bring back
from the bar on the left: <b>Parts</b> (ready-made shapes and tools), <b>Layers</b>,
<b>Properties</b> (position and size in mm, turn and scale sliders, align to the hoop),
<b>Assistant</b> (type what you want, read the steps, press Do it; with <b>Use local AI</b> on it asks
the AI model on this computer through Ollama, if one is installed, and otherwise uses its built-in rules) and <b>Try it on</b>
(the design on velvet or linen, on leather, or on the 3D printer bed, with a light slider).
<b>Design / Blueprint / Split</b> above the canvas shows a measured blueprint.</p>
<h3>Sending to your machines</h3>
<p>Set up your machines once in <b>My machines</b> on the toolbar, then use <b>Send to my
embroidery machine</b> or <b>Send to my 3D printer</b>. Embroidery machines: a USB stick or card,
the machine itself when its USB cable makes it show up as a drive, a shared network folder, or FTP.
3D printers: OctoPrint, Klipper (Moonraker), Prusa (PrusaLink), Duet, Bambu Lab in LAN mode,
a USB cable (Marlin), the SD card, or your slicer. Models are sliced with PrusaSlicer and your
printer profile first. A print only starts if you tick <b>Start printing</b> and confirm.</p>
<h3>Handy keys</h3>
<p>Ctrl+Z undo, Ctrl+Shift+Z redo, Delete removes the selected shape, Ctrl+S saves.
With the Pen or Line tool, click to add points and double-click (or press Enter) to finish.
Scroll the mouse wheel to zoom.</p>
<h3>Before stitching good fabric</h3>
<p>Always stitch a test on a scrap of the same fabric. On velvet, use water-soluble topping
on top and cut-away stabilizer underneath.</p>
<p>Fdesigner Studio is free software under the GNU GPL version 3, provided with no warranty.</p>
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
