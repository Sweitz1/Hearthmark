"""Studio view: docked panels around the canvas, for bigger design jobs.

Simple view (the default) stays as it is. Studio view adds, all as panels that can be moved,
closed and brought back from the activity bar on the left:
  Parts        a palette of ready-made shapes and the drawing tools, by category
  Layers       every shape in sewing / stacking order, top first
  Properties   position and size in mm, align to the hoop or plate, plus every setting of Simple view
  Assistant    type a request in plain words, read the steps, press Do it
  Try it on    the design on fabric, on leather or on the 3D printer bed
and a Design / Blueprint / Split switch above the canvas.
"""
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QBrush, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QDockWidget, QDoubleSpinBox, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QRadioButton, QSizePolicy, QTextBrowser, QToolBar, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import assistant, colors, parts, relief, render

STUDIO_STYLE = """
QWidget { font-size: 10.5pt; color: #dfe1e5; }
QMainWindow, QWidget#page, QDockWidget > QWidget { background: #1e1f22; }
QDockWidget { color: #dfe1e5; font-weight: 600; }
QDockWidget::title { background: #2b2d30; padding: 6px 8px; border-bottom: 1px solid #393b40; }
QToolBar { background: #2b2d30; border: none; spacing: 4px; padding: 3px; }
QToolBar QToolButton { color: #dfe1e5; padding: 6px 10px; border-radius: 6px; }
QToolBar QToolButton:checked { background: #3d4b6b; color: #ffffff; }
QToolBar QToolButton:hover { background: #393b40; }
QLabel#title { font-size: 15pt; font-weight: 600; color: #f0f1f3; }
QLabel#subtitle, QLabel#hint { color: #9da0a8; }
QLabel#section { color: #9da0a8; font-weight: 600; text-transform: uppercase; padding-top: 6px; }
QPushButton { padding: 6px 12px; border: 1px solid #43454a; border-radius: 6px; background: #2b2d30; color: #dfe1e5; }
QPushButton:hover { background: #35373b; border-color: #5a6b8c; }
QPushButton:checked { background: #3d4b6b; border-color: #5d7bb5; color: #ffffff; }
QPushButton:disabled { color: #6f737a; background: #26282b; border-color: #333539; }
QPushButton#card { text-align: left; padding: 16px; font-size: 12pt; min-height: 80px; }
QPushButton#primary { background: #8a2a3c; border-color: #8a2a3c; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background: #a1344a; }
QPushButton#primary:disabled { background: #4a3237; border-color: #4a3237; color: #9a8f91; }
QPushButton#tool { text-align: left; min-width: 160px; }
QPushButton#seg { border-radius: 0px; padding: 5px 14px; }
QGroupBox { font-weight: 600; border: 1px solid #393b40; border-radius: 6px; margin-top: 14px; padding: 8px;
            background: #25272a; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #b9bcc3; }
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox { background: #1e1f22; border: 1px solid #43454a; border-radius: 5px;
            padding: 4px 6px; color: #dfe1e5; selection-background-color: #3d4b6b; }
QComboBox QAbstractItemView { background: #2b2d30; color: #dfe1e5; selection-background-color: #3d4b6b; }
QListWidget, QTreeWidget, QTextBrowser { background: #1e1f22; border: 1px solid #393b40; border-radius: 6px;
            color: #dfe1e5; }
QListWidget::item, QTreeWidget::item { padding: 4px; }
QListWidget::item:selected, QTreeWidget::item:selected { background: #3d4b6b; color: #ffffff; }
QScrollArea { border: none; background: #1e1f22; }
QScrollBar:vertical { background: #1e1f22; width: 10px; }
QScrollBar::handle:vertical { background: #43454a; border-radius: 5px; min-height: 24px; }
QRadioButton, QCheckBox { spacing: 8px; }
QHeaderView::section { background: #2b2d30; color: #b9bcc3; border: none; padding: 4px; }
QTabBar::tab { background: #2b2d30; color: #b9bcc3; padding: 6px 12px; border: 1px solid #393b40; }
QTabBar::tab:selected { background: #3d4b6b; color: #ffffff; }
QMainWindow::separator { background: #2b2d30; width: 4px; height: 4px; }
QSlider::groove:horizontal { height: 6px; background: #393b40; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #5d7bb5; border-radius: 3px; }
QSlider::handle:horizontal { background: #dfe1e5; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }
QStatusBar { background: #2b2d30; color: #9da0a8; }
QProgressBar { background: #1e1f22; border: 1px solid #43454a; border-radius: 5px; color: #dfe1e5; text-align: center; }
QProgressBar::chunk { background: #5d7bb5; border-radius: 4px; }
"""


def to_pixmap(img):
    from PySide6.QtGui import QImage
    if img.mode == "RGBA":
        data = img.tobytes("raw", "RGBA")
        q = QImage(data, img.width, img.height, img.width * 4, QImage.Format_RGBA8888).copy()
    else:
        img = img.convert("RGB")
        data = img.tobytes("raw", "RGB")
        q = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(q)


class Switch(QAbstractButton):
    """An on/off switch, drawn as a pill with a knob."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(46 + fm.horizontalAdvance(self.text()) + 10, max(24, fm.height() + 6))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = 18
        y = (self.height() - h) / 2
        on = self.isChecked()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#5d7bb5" if on else "#55585e"))
        if not self.isEnabled():
            p.setBrush(QColor("#3a3c40"))
        p.drawRoundedRect(QRectF(0, y, 36, h), h / 2, h / 2)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(20 if on else 2, y + 2, h - 4, h - 4))
        p.setPen(self.palette().windowText().color())
        p.drawText(QRectF(46, 0, self.width() - 46, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Segmented(QWidget):
    """A row of buttons where exactly one is on (like radio buttons, drawn as one control)."""
    changed = Signal(str)

    def __init__(self, items, current=None):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for key, label in items:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            row.addWidget(b)
            self.buttons[key] = b
        self.set(current or items[0][0])

    def set(self, key):
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def value(self):
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return None


class SliderSpin(QWidget):
    """A slider and a number box that move together. Fires `committed` when the person lets go
    (or types a number), so one drag is one undo step."""
    committed = Signal(float)
    moving = Signal(float)

    def __init__(self, lo, hi, value, suffix="", decimals=1, step=None):
        super().__init__()
        from PySide6.QtWidgets import QSlider
        self.k = 10 ** decimals
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(lo * self.k), int(hi * self.k))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(lo, hi)
        self.spin.setDecimals(decimals)
        self.spin.setSuffix(suffix)
        self.spin.setSingleStep(step or (1 if decimals == 0 else 0.1))
        self.spin.setKeyboardTracking(False)
        self.spin.setFixedWidth(96)
        row.addWidget(self.slider, 1)
        row.addWidget(self.spin)
        self._busy = False
        self.set(value)
        self.slider.valueChanged.connect(self._slid)
        self.slider.sliderReleased.connect(lambda: self.committed.emit(self.value()))
        self.spin.valueChanged.connect(self._typed)

    def value(self):
        return self.spin.value()

    def set(self, v):
        self._busy = True
        self.spin.setValue(v)
        self.slider.setValue(int(round(v * self.k)))
        self._busy = False

    def _slid(self, iv):
        if self._busy:
            return
        self._busy = True
        self.spin.setValue(iv / self.k)
        self._busy = False
        self.moving.emit(iv / self.k)
        if not self.slider.isSliderDown():
            self.committed.emit(iv / self.k)        # keyboard or click on the track

    def _typed(self, v):
        if self._busy:
            return
        self._busy = True
        self.slider.setValue(int(round(v * self.k)))
        self._busy = False
        self.committed.emit(v)


class AlignPad(QWidget):
    """A small drawing of the hoop: click an edge to line the selection up with it, or the middle to centre it."""
    clicked = Signal(str)
    SPOTS = {"left": (0.12, 0.5), "right": (0.88, 0.5), "top": (0.5, 0.12), "bottom": (0.5, 0.88), "centre": (0.5, 0.5),
             "hcentre": (0.5, 0.3), "vcentre": (0.3, 0.5)}

    def __init__(self):
        super().__init__()
        self.setFixedSize(150, 150)
        self.setToolTip("Click an edge dot to line the selection up with that edge of the hoop, "
                        "or the middle to centre it.")
        self.hover = None
        self.setMouseTracking(True)

    def _hit(self, pos):
        for k, (fx, fy) in self.SPOTS.items():
            if k in ("hcentre", "vcentre"):
                continue
            if (QPointF(fx * self.width(), fy * self.height()) - QPointF(pos)).manhattanLength() < 14:
                return k
        return None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        if h != self.hover:
            self.hover = h
            self.update()

    def mousePressEvent(self, e):
        h = self._hit(e.position())
        if h:
            self.clicked.emit(h)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#5d7bb5"), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(w * 0.12, h * 0.12, w * 0.76, h * 0.76))
        p.setPen(QPen(QColor("#9da0a8"), 1, Qt.DashLine))
        p.drawRect(QRectF(w * 0.34, h * 0.34, w * 0.32, h * 0.32))
        for k in ("left", "right", "top", "bottom", "centre"):
            fx, fy = self.SPOTS[k]
            c = QPointF(fx * w, fy * h)
            p.setPen(QPen(QColor("#dfe1e5"), 1))
            p.setBrush(QColor("#c9a227" if k == self.hover else "#5d7bb5"))
            p.drawEllipse(c, 6, 6)
        p.setPen(QColor("#9da0a8"))
        p.drawText(QRectF(0, h - 14, w, 14), Qt.AlignCenter, "align to the hoop")


# ------------------------------------------------------------------ panels

class PartsPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.cats = QListWidget()
        self.cats.setFixedWidth(110)
        lay.addWidget(self.cats)
        self.items = QListWidget()
        self.items.itemActivated.connect(self._use)
        self.items.itemClicked.connect(self._use)
        lay.addWidget(self.items, 1)
        self.groups = [("Tools", [("tool:select", "Select and move"), ("tool:rect", "Rectangle"),
                                  ("tool:ellipse", "Oval"), ("tool:pen", "Pen"), ("tool:line", "Line")])]
        for cat in parts.CATEGORIES:
            self.groups.append((cat, [("part:" + k, label) for k, label, c, fn in parts.PARTS if c == cat]))
        self.groups.append(("Add", [("add:text", "Text..."), ("add:picture", "Picture..."),
                                    ("add:svg", "Drawing (SVG)..."), ("add:pattern", "Seed pattern..."),
                                    ("add:material", "Material...")]))
        for name, _ in self.groups:
            self.cats.addItem(name)
        self.cats.currentRowChanged.connect(self._show)
        self.cats.setCurrentRow(0)

    def _show(self, row):
        self.items.clear()
        if row < 0:
            return
        for key, label in self.groups[row][1]:
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, key)
            self.items.addItem(it)

    def _use(self, it):
        key = it.data(Qt.UserRole)
        w = self.win
        kind, name = key.split(":", 1)
        if kind == "tool":
            w.work.set_tool(name)
        elif kind == "part":
            hw, hh = w.design.hoop_size()
            cols = w.design.colors_used()
            sh = parts.make(name, round(min(hw, hh) * 0.4), (hw / 2, hh / 2), cols[0] if cols else "#6d1a2a")
            w.add_shapes([sh], "Add " + sh.name.lower())
        else:
            {"text": w.add_text, "picture": w.add_picture, "svg": w.add_artwork, "pattern": w.open_patterns,
             "material": w.open_materials}[name]()


class LayersPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self._busy = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Shape", "Size"])
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setColumnWidth(0, 170)
        self.tree.itemSelectionChanged.connect(self._picked)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for label, fn in (("Up", lambda: win.reorder_selected(1)), ("Down", lambda: win.reorder_selected(-1)),
                          ("Delete", win.delete_selected)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)

    def refresh(self, design, selected):
        self._busy = True
        self.tree.clear()
        for s in reversed(design.shapes):          # top of the stack first, like layers
            x0, y0, x1, y1 = s.geometry.bounds
            what = "material" if s.material else "pattern" if s.pattern else colors.thread_name(s.color)
            it = QTreeWidgetItem(["%s  \u00b7  %s" % (s.name or ("Area" if s.is_area else "Line"), what),
                                  "%.0f x %.0f" % (x1 - x0, y1 - y0)])
            pm = QPixmap(14, 14)
            pm.fill(QColor(s.color))
            it.setIcon(0, QIcon(pm))
            it.setData(0, Qt.UserRole, s.id)
            self.tree.addTopLevelItem(it)
            it.setSelected(s.id in selected)
        self._busy = False

    def select(self, ids):
        self._busy = True
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            it.setSelected(it.data(0, Qt.UserRole) in ids)
        self._busy = False

    def _picked(self):
        if self._busy:
            return
        ids = {it.data(0, Qt.UserRole) for it in self.tree.selectedItems()}
        self.win.work.canvas.select_ids(ids)


class PlacementPanel(QWidget):
    """Position and size of the selection (or the whole design) in millimetres, and alignment."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self._busy = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        t = QLabel("Position and size")
        t.setObjectName("section")
        lay.addWidget(t)
        self.scope = QLabel("")
        self.scope.setObjectName("subtitle")
        lay.addWidget(self.scope)
        grid = QGridLayout()
        self.spins = {}
        for i, (key, label) in enumerate((("x", "X"), ("y", "Y"), ("w", "Width"), ("h", "Height"))):
            sp = QDoubleSpinBox()
            sp.setRange(-1000 if key in "xy" else 1, 1000)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.setKeyboardTracking(False)
            sp.valueChanged.connect(lambda v, k=key: self._edit(k, v))
            grid.addWidget(QLabel(label), i // 2, (i % 2) * 2)
            grid.addWidget(sp, i // 2, (i % 2) * 2 + 1)
            self.spins[key] = sp
        lay.addLayout(grid)
        self.keep = Switch("Keep proportions")
        self.keep.setChecked(True)
        lay.addWidget(self.keep)
        t = QLabel("Turn and scale")
        t.setObjectName("section")
        lay.addWidget(t)
        grid2 = QGridLayout()
        grid2.addWidget(QLabel("Turn"), 0, 0)
        self.turn = SliderSpin(-180, 180, 0, "\u00b0", 0)
        self.turn.committed.connect(self._turn)
        grid2.addWidget(self.turn, 0, 1)
        grid2.addWidget(QLabel("Scale"), 1, 0)
        self.scale = SliderSpin(25, 400, 100, " %", 0)
        self.scale.committed.connect(self._scale)
        grid2.addWidget(self.scale, 1, 1)
        lay.addLayout(grid2)
        hint = QLabel("Drag a slider and let go: each move is one undo step.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        self.pad = AlignPad()
        self.pad.clicked.connect(self._align)
        row.addWidget(self.pad)
        col = QVBoxLayout()
        col.addWidget(QLabel("Gap from the edge"))
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 100)
        self.margin.setValue(10)
        self.margin.setSuffix(" mm")
        col.addWidget(self.margin)
        col.addStretch(1)
        row.addLayout(col)
        lay.addLayout(row)

    def _targets(self):
        sel = self.win.selected_shapes()
        return sel or list(self.win.design.shapes)

    def refresh(self):
        self._busy = True
        sel = self.win.selected_shapes()
        shapes = self._targets()
        self.scope.setText("%d selected" % len(sel) if sel else "Whole design (nothing selected)")
        for sp in self.spins.values():
            sp.setEnabled(bool(shapes))
        if shapes:
            xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in shapes))
            b = (min(xs0), min(ys0), max(xs1), max(ys1))
            for k, v in (("x", b[0]), ("y", b[1]), ("w", b[2] - b[0]), ("h", b[3] - b[1])):
                self.spins[k].setValue(v)
        self._busy = False

    def _edit(self, key, value):
        if self._busy:
            return
        from shapely import affinity
        ids = {s.id for s in self._targets()}
        keep = self.keep.isChecked()

        def fn(d):
            shapes = [s for s in d.shapes if s.id in ids]
            if not shapes:
                return
            xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in shapes))
            x0, y0, x1, y1 = min(xs0), min(ys0), max(xs1), max(ys1)
            w, h = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
            if key in ("x", "y"):
                dx, dy = (value - x0, 0) if key == "x" else (0, value - y0)
                for s in shapes:
                    s.geometry = affinity.translate(s.geometry, dx, dy)
                return
            kx = value / w if key == "w" else (value / h if keep else 1.0)
            ky = value / h if key == "h" else (value / w if keep else 1.0)
            for s in shapes:
                s.geometry = affinity.scale(s.geometry, kx, ky, origin=(x0, y0))
                if s.line_width:
                    s.line_width *= (kx + ky) / 2
        self.win.change("Change position or size", fn)
        self.win.work.canvas.select_ids({s.id for s in self.win.selected_shapes()} or set())

    def _turn(self, angle):
        """Turn relative to where the slider was last left (it goes back to 0 after each turn)."""
        if self._busy or not angle:
            return
        from shapely import affinity
        ids = {s.id for s in self._targets()}
        keep_sel = {s.id for s in self.win.selected_shapes()}

        def fn(d):
            shapes = [s for s in d.shapes if s.id in ids]
            if not shapes:
                return
            xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in shapes))
            c = ((min(xs0) + max(xs1)) / 2, (min(ys0) + max(ys1)) / 2)
            for s in shapes:
                s.geometry = affinity.rotate(s.geometry, angle, origin=c)
        self.win.change("Turn %.0f\u00b0" % angle, fn)
        self.win.work.canvas.select_ids(keep_sel)
        self.turn.set(0)

    def _scale(self, pct):
        if self._busy or abs(pct - 100) < 0.5:
            return
        from shapely import affinity
        ids = {s.id for s in self._targets()}
        keep_sel = {s.id for s in self.win.selected_shapes()}
        k = pct / 100.0

        def fn(d):
            shapes = [s for s in d.shapes if s.id in ids]
            if not shapes:
                return
            xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in shapes))
            c = ((min(xs0) + max(xs1)) / 2, (min(ys0) + max(ys1)) / 2)
            for s in shapes:
                s.geometry = affinity.scale(s.geometry, k, k, origin=c)
                if s.line_width:
                    s.line_width *= k
        self.win.change("Scale %.0f%%" % pct, fn)
        self.win.work.canvas.select_ids(keep_sel)
        self.scale.set(100)

    def _align(self, where):
        from shapely import affinity
        ids = {s.id for s in self._targets()}
        keep_sel = {s.id for s in self.win.selected_shapes()}
        m = self.margin.value()

        def fn(d):
            hw, hh = d.hoop_size()
            shapes = [s for s in d.shapes if s.id in ids]
            if not shapes:
                return
            xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in shapes))
            x0, y0, x1, y1 = min(xs0), min(ys0), max(xs1), max(ys1)
            dx = dy = 0.0
            if where == "left":
                dx = m - x0
            elif where == "right":
                dx = hw - m - x1
            elif where == "top":
                dy = m - y0
            elif where == "bottom":
                dy = hh - m - y1
            else:
                dx, dy = hw / 2 - (x0 + x1) / 2, hh / 2 - (y0 + y1) / 2
            for s in shapes:
                s.geometry = affinity.translate(s.geometry, dx, dy)
        self.win.change("Align", fn)
        self.win.work.canvas.select_ids(keep_sel)


class AssistantPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.steps = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        top = QHBoxLayout()
        self.engine = QLabel("Looking for the local AI...")
        self.engine.setObjectName("subtitle")
        self.engine.setWordWrap(True)
        top.addWidget(self.engine, 1)
        self.use_ai = Switch("Use local AI")
        self.use_ai.setChecked(QSettings().value("assistant_ai", True) in (True, "true"))
        self.use_ai.toggled.connect(lambda v: (QSettings().setValue("assistant_ai", v), self._find_ai()))
        top.addWidget(self.use_ai)
        lay.addLayout(top)
        self.log = QTextBrowser()
        self.log.setOpenLinks(False)
        lay.addWidget(self.log, 1)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Ask the assistant, e.g.: add a star 30 mm and fill it with burgundy velvet")
        self.entry.returnPressed.connect(self.make_plan)
        lay.addWidget(self.entry)
        row = QHBoxLayout()
        b = QPushButton("Plan it")
        b.clicked.connect(self.make_plan)
        row.addWidget(b)
        self.do_btn = QPushButton("Do it")
        self.do_btn.setObjectName("primary")
        self.do_btn.setEnabled(False)
        self.do_btn.clicked.connect(self.run)
        row.addWidget(self.do_btn)
        c = QPushButton("Clear")
        c.clicked.connect(self.clear)
        row.addWidget(c)
        lay.addLayout(row)
        self.history = []
        from concurrent.futures import ThreadPoolExecutor
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.model = None
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._check_job)
        self.clear()
        self._find_ai()

    def _find_ai(self):
        if not self.use_ai.isChecked():
            self.model = None
            self.engine.setText("Using the built-in rules (local AI switched off).")
            return
        try:
            self.model = assistant.pick_model(assistant.ollama_models(), QSettings().value("assistant_model"))
        except Exception:  # noqa: BLE001
            self.model = None
        self.engine.setText("Using %s on this computer (offline; nothing leaves the house)." % self.model
                            if self.model else "Using the built-in rules. Install Ollama with a model for a "
                            "smarter assistant.")

    def _check_job(self):
        if not self.job or not self.job.done():
            return
        self.poll.stop()
        text = self.pending
        try:
            steps, source = self.job.result()
        except Exception:  # noqa: BLE001
            steps, source = assistant.plan(text, self.win.mode), "built-in rules"
        self.job = None
        self.history[-1] = (text, steps)
        self.steps = steps
        self.sources[-1] = source
        self.entry.setEnabled(True)
        self.do_btn.setEnabled(any(s.action and not s.done for _, st in self.history for s in (st or [])))
        self._render()

    def clear(self):
        self.history = []
        self.sources = []
        self.steps = []
        self.do_btn.setEnabled(False)
        self._render()

    def _render(self):
        html = ["<div style='color:#9da0a8'>Works offline. Nothing changes until you press <b>Do it</b>, "
                "and every step can be undone.</div>"]
        for i, (prompt, steps) in enumerate(self.history):
            html.append("<div style='background:#2b2d30;border-radius:6px;padding:8px;margin-top:10px'>"
                        "<b>Request</b><br>%s</div>" % _esc(prompt))
            src = self.sources[i] if i < len(self.sources) else ""
            if steps is None:
                html.append("<div style='margin-top:6px;color:#9da0a8'>Thinking with %s... (on a Raspberry Pi "
                            "this can take a minute)</div>" % _esc(src))
                continue
            html.append("<div style='margin-top:6px;color:#9da0a8'><b>Steps</b> <i>(planned by %s)</i></div>"
                        % _esc(src))
            for s in steps:
                if not s.action:
                    mark, colr = "\u2717", "#e08a8a"
                elif s.done:
                    mark, colr = "\u2713", "#7fc98f"
                else:
                    mark, colr = "\u25cb", "#dfe1e5"
                note = (" <span style='color:#9da0a8'>(%s)</span>" % _esc(s.note)) if s.note else ""
                html.append("<div style='color:%s'>%s&nbsp; %s%s</div>" % (colr, mark, _esc(s.label), note))
        self.log.setHtml("".join(html))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def make_plan(self):
        text = self.entry.text().strip()
        if not text or self.job:
            return
        self.entry.clear()
        if self.model:
            self.pending = text
            self.history.append((text, None))
            self.sources.append(self.model)
            self.entry.setEnabled(False)
            self.do_btn.setEnabled(False)
            self.job = self.pool.submit(assistant.smart_plan, text, self.win.mode, self.model)
            self.poll.start(200)
            self._render()
            return
        self.steps = assistant.plan(text, self.win.mode)
        self.history.append((text, self.steps))
        self.sources.append("built-in rules")
        self.do_btn.setEnabled(any(s.action and not s.done for _, st in self.history for s in (st or [])))
        self._render()

    def run(self):
        self.do_btn.setEnabled(False)
        w = self.win
        sel = list(w.work.canvas.selected_ids())
        for s in [st for _, steps in self.history for st in (steps or [])]:
            if not s.action or s.done:
                continue
            try:
                if s.action in assistant.APP_ACTIONS:
                    s.note = w.run_assistant_action(s) or ""
                else:
                    out = {}

                    def fn(d, s=s, out=out):
                        out["r"] = assistant.apply(d, s, sel)
                    w.change(s.label, fn)
                    msg, ids = out.get("r", ("", None))
                    s.note = msg
                    if ids:
                        sel = ids
                        w.work.canvas.select_ids(set(ids))
                s.done = True
            except Exception as e:  # noqa: BLE001
                s.note = "Stopped: %s" % e
                self._render()
                return
            self._render()
        self._render()


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class TryOnPanel(QWidget):
    """The 'emulator': how the design will look on the real thing."""
    FABRIC_LOOKS = [("velvet-burgundy", "Burgundy velvet"), ("velvet-navy", "Navy velvet"),
                    ("velvet-emerald", "Emerald velvet"), ("linen-natural", "Natural linen"),
                    ("denim", "Denim"), ("wool-felt-gray", "Gray wool felt")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.where = Segmented([("fabric", "On fabric"), ("leather", "On leather"), ("bed", "On the print bed")])
        self.where.changed.connect(lambda k: self.update_soon())
        lay.addWidget(self.where)
        row = QHBoxLayout()
        self.fabric = QComboBox()
        for k, label in self.FABRIC_LOOKS:
            self.fabric.addItem(label, k)
        self.fabric.currentIndexChanged.connect(lambda i: self.update_soon())
        row.addWidget(self.fabric, 1)
        self.stitch_look = Switch("Show stitches")
        self.stitch_look.setChecked(True)
        self.stitch_look.toggled.connect(lambda v: self.update_soon())
        row.addWidget(self.stitch_look)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Light from"))
        self.light = SliderSpin(0, 360, 135, "\u00b0", 0)
        self.light.setToolTip("Where the lamp is: 135\u00b0 is the top left, 45\u00b0 the top right.")
        self.light.committed.connect(lambda v: self.update_soon())
        row.addWidget(self.light, 1)
        lay.addLayout(row)
        self.pic = QLabel("")
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setMinimumSize(280, 280)
        self.pic.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay.addWidget(self.pic, 1)
        self.caption = QLabel("")
        self.caption.setObjectName("subtitle")
        self.caption.setWordWrap(True)
        lay.addWidget(self.caption)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.draw)
        self._img = None

    def update_soon(self):
        self.fabric.setVisible(self.where.value() == "fabric")
        self.stitch_look.setVisible(self.where.value() == "fabric")
        if self.isVisible():
            self.timer.start(350)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._img is not None:
            self._show(self._img)

    def _show(self, img):
        self._img = img
        pm = to_pixmap(img)
        self.pic.setPixmap(pm.scaled(self.pic.width(), self.pic.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def draw(self):
        from PySide6.QtWidgets import QApplication
        w = self.win
        d = w.design
        if not d.shapes:
            self.pic.setText("Add something to the design to try it on.")
            self.caption.setText("")
            self._img = None
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._show(self.render(self.where.value()))
        except Exception as e:  # noqa: BLE001
            self.pic.setText("Could not draw the preview:\n%s" % e)
        finally:
            QApplication.restoreOverrideCursor()

    def render(self, where):
        from PIL import Image
        from .. import materials, stitches
        w = self.win
        d = w.design
        hw, hh = d.hoop_size()
        k = max(1.5, min(5.0, 700.0 / max(hw, hh)))
        if where == "fabric":
            if self.stitch_look.isChecked() and d.kind != "leather":
                plan = w.plan if w.plan is not None else stitches.plan(d)
                art = render.cutout(lambda bg: render.stitches_image(plan, d.hoop, px_per_mm=k, background=bg,
                                                                     fabric_texture=False, show_hoop=False))
            else:
                art = render.cutout(lambda bg: render.design_image(d, k, bg))
            key = self.fabric.currentData()
            rgb, h, g = materials.builtin_maps(key, 256)
            tile = Image.fromarray(materials.shade(rgb, h, gloss=g, light=relief.light_from(self.light.value())), "RGB")
            base = Image.new("RGB", art.size)
            for yy in range(0, art.height, 256):
                for xx in range(0, art.width, 256):
                    base.paste(tile, (xx, yy))
            # a soft shadow under the work makes it sit on the cloth
            from PIL import ImageFilter
            shadow = Image.new("RGBA", art.size, (0, 0, 0, 0))
            shadow.putalpha(art.getchannel("A").point(lambda v: v * 0.45).filter(ImageFilter.GaussianBlur(k * 0.5)))
            base = base.convert("RGBA")
            base.alpha_composite(shadow, (int(k * 0.4), int(k * 0.5)))
            base.alpha_composite(art)
            self.caption.setText("On %s, %d x %d mm hoop area. Colors on screen are close, not exact: "
                                 "stitch a test on a scrap first." % (self.fabric.currentText().lower(), hw, hh))
            return base.convert("RGB")
        tool, leather = relief.leather_preview(d, k, relief.light_from(self.light.value()))
        if where == "leather":
            self.caption.setText("The leather after pressing, using the %s settings." % (
                "stamp" if d.kind == "leather" else "default stamp"))
            return leather
        # print bed: the tool on a dark textured bed with a 10 mm grid
        bed_mm = 220
        kk = tool.width / max(1.0, (tool.width / k))
        W = int(bed_mm * kk)
        bed = Image.new("RGB", (W, W), (32, 34, 38))
        from PIL import ImageDraw
        dr = ImageDraw.Draw(bed)
        for i in range(0, bed_mm + 1, 10):
            c = (52, 55, 60) if i % 50 else (70, 74, 80)
            dr.line([(i * kk, 0), (i * kk, W)], fill=c)
            dr.line([(0, i * kk), (W, i * kk)], fill=c)
        bed.paste(tool, ((W - tool.width) // 2, (W - tool.height) // 2))
        r = relief.settings(d)
        self.caption.setText("On a 220 x 220 mm printer bed: %.0f x %.0f mm, %.1f mm tall. Print face up, "
                             "0.1 to 0.12 mm layers, 100%% infill." % (tool.width / k, tool.height / k,
                                                                     r["base"] + r["depth"]))
        return bed


# ------------------------------------------------------------------ the studio itself

class Studio:
    """Installs the docked panels into the main window and switches them on and off."""
    DOCKS = [("parts", "Parts", Qt.LeftDockWidgetArea), ("layers", "Layers", Qt.LeftDockWidgetArea),
             ("props", "Properties", Qt.RightDockWidgetArea), ("assistant", "Assistant", Qt.RightDockWidgetArea),
             ("tryon", "Try it on", Qt.RightDockWidgetArea)]

    def __init__(self, win):
        self.win = win
        self.on = False
        self.docks = {}
        self.parts = PartsPanel(win)
        self.layers = LayersPanel(win)
        self.placement = PlacementPanel(win)
        self.assistant = AssistantPanel(win)
        self.tryon = TryOnPanel(win)
        props = QWidget()
        self.props_lay = QVBoxLayout(props)
        self.props_lay.setContentsMargins(0, 0, 0, 0)
        self.props_lay.addWidget(self.placement)
        widgets = {"parts": self.parts, "layers": self.layers, "props": props, "assistant": self.assistant,
                   "tryon": self.tryon}
        for key, title, area in self.DOCKS:
            dk = QDockWidget(title, win)
            dk.setObjectName("dock-" + key)
            dk.setWidget(widgets[key])
            dk.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable |
                           QDockWidget.DockWidgetFloatable)
            dk.setMinimumWidth(300 if key in ("parts", "layers") else 380)
            win.addDockWidget(area, dk)
            dk.hide()
            self.docks[key] = dk
        win.splitDockWidget(self.docks["parts"], self.docks["layers"], Qt.Vertical)
        win.tabifyDockWidget(self.docks["props"], self.docks["assistant"])
        win.tabifyDockWidget(self.docks["assistant"], self.docks["tryon"])
        self.docks["tryon"].visibilityChanged.connect(lambda v: v and self.tryon.update_soon())
        # the activity bar
        self.bar = QToolBar("Panels")
        self.bar.setObjectName("activity")
        self.bar.setMovable(False)
        self.bar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        win.addToolBar(Qt.LeftToolBarArea, self.bar)
        for key, title, area in self.DOCKS:
            a = self.docks[key].toggleViewAction()
            a.setText(title)
            self.bar.addAction(a)
        self.bar.hide()

    def set_on(self, on):
        from PySide6.QtWidgets import QApplication
        from .style import STYLE
        self.on = on
        w = self.win.work
        QApplication.instance().setStyleSheet(STUDIO_STYLE if on else STYLE)
        w.left_panel.setVisible(not on)
        w.studio_bar.setVisible(on)
        if on:
            w.outer.removeWidget(w.right_scroll)
            self.props_lay.addWidget(w.right_scroll, 1)
        else:
            self.props_lay.removeWidget(w.right_scroll)
            w.outer.addWidget(w.right_scroll)
            w.set_center("design")
        w.right_scroll.setMinimumWidth(340 if on else 420)
        self.update_visibility()
        self.refresh()
        QSettings().setValue("studio", on)

    def update_visibility(self):
        show = self.on and self.win.stack.currentWidget() is self.win.work
        self.bar.setVisible(show)
        for key, dk in self.docks.items():
            if show:
                if not dk.property("closed_by_person"):
                    dk.show()
            else:
                dk.hide()
        if show:
            self.docks["props"].raise_()

    def refresh(self):
        if not self.on:
            return
        w = self.win
        sel = set(w.work.canvas.selected_ids())
        self.layers.refresh(w.design, sel)
        self.placement.refresh()
        w.work.refresh_blueprint()
        self.tryon.update_soon()

    def selection(self, ids):
        if not self.on:
            return
        self.layers.select(set(ids))
        self.placement.refresh()
        self.win.work.refresh_blueprint()
