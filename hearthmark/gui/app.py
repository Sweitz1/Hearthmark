"""The Fdesigner Studio window: start screen and workspace."""
import json
import os
import sys

from PySide6.QtCore import Qt, QSettings, QSize
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QSlider, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)
from shapely import affinity

from .. import __version__, checks, colors, export, fabrics, hoops, importers, project, relief, render, sewing, stitches
from ..model import Design, Shape, encode_underlay
from . import dialogs
from .canvas import Canvas
from .materials_dialog import MaterialDialog
from .patterns_dialog import PatternDialog
from .project_page import ProjectPage
from .moodboard_page import MoodBoardPage
from .pattern_page import PatternPage
from .motion_page import MotionPage
from .style import STYLE

CARDS = [
    ("embroider", "Embroider it", "A stitch file for the 8-needle machine", True),
    ("leather", "Emboss or tool leather", "Stamps and emboss plates to 3D-print (STL, 3MF)", True),
    ("print", "Print a tool or prototype", "Coming in a later version", False),
    ("casting", "Make a casting pattern", "Coming in a later version", False),
    ("sew", "Sew clothing or drapes", "Patterns from sizes or a person's measurements; plotter and printer files", True),
    ("draw", "Just draw", "Shapes, text and pictures; save as SVG or PNG", True),
    ("open", "Open a design", "A design, drawing, picture or stitch file", True),
    ("projects", "My projects", "One folder per job; make everything at once", True),
]

STITCH_LABELS = [("auto", "Automatic"), ("fill", "Fill"), ("satin", "Satin"), ("outline", "Outline only"),
                 ("applique", "Appliqu\u00e9 (a fabric patch)")]

OPEN_FILTER = ("Everything Fdesigner Studio opens (*.hmk *.hmp *.json *.svg *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp %s);;"
               "Fdesigner Studio designs (*.hmk);;Sewing patterns (*.hmp);;GarmentCode patterns (*.json);;Drawings (*.svg);;Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;"
               "Embroidery files (%s)") % (" ".join("*" + e for e in importers.STITCH_TYPES),
                                            " ".join("*" + e for e in importers.STITCH_TYPES))


def home_folder(*parts):
    p = __import__("hearthmark.paths", fromlist=["x"]).sub(*parts)
    os.makedirs(p, exist_ok=True)
    return p


def paths_home_designs():
    from .. import paths
    return paths.sub("AI patterns")


class Snapshot(QUndoCommand):
    """Undo step: the whole design before and after a change (designs are small, so this is simple and safe)."""

    def __init__(self, win, before, after, label):
        super().__init__(label)
        self.win, self.before, self.after = win, before, after
        self.first = True

    def redo(self):
        if self.first:
            self.first = False
            return
        self.win.load_state(self.after)

    def undo(self):
        self.win.load_state(self.before)


class StartPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 40, 48, 40)
        t = QLabel("What would you like to make?")
        t.setObjectName("title")
        lay.addWidget(t)
        sub = QLabel("Fdesigner Studio %s  ·  fashion designer engineering studio suite  ·  pick a card to begin" % __version__)
        sub.setObjectName("subtitle")
        lay.addWidget(sub)
        grid = QGridLayout()
        grid.setSpacing(16)
        for i, (key, name, line, enabled) in enumerate(CARDS):
            b = QPushButton("%s\n%s" % (name, line))
            b.setObjectName("card")
            b.setEnabled(enabled)
            b.setMinimumSize(QSize(260, 100))
            b.clicked.connect(lambda _=False, k=key: win.start(k))
            grid.addWidget(b, i // 3, i % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        row = QHBoxLayout()
        samples = QPushButton("Open a sample design")
        samples.clicked.connect(win.open_sample)
        row.addWidget(samples)
        helpb = QPushButton("Help")
        helpb.clicked.connect(lambda: dialogs.HelpDialog(win).exec())
        row.addWidget(helpb)
        row.addStretch(1)
        lay.addLayout(row)


class Workspace(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        outer = QHBoxLayout(self)
        self.outer = outer
        # ---- left: tools
        self.left_panel = QWidget()
        left = QVBoxLayout(self.left_panel)
        left.setContentsMargins(0, 0, 0, 0)
        self.tool_buttons = {}
        for key, label in (("select", "Select and move"), ("rect", "Rectangle"), ("ellipse", "Oval"),
                           ("pen", "Pen (click points)"), ("line", "Line")):
            b = QPushButton(label)
            b.setObjectName("tool")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
            left.addWidget(b)
            self.tool_buttons[key] = b
        left.addSpacing(12)
        self.add_buttons = []
        for label, fn in (("Use a picture", win.add_picture), ("Add a drawing (SVG)", win.add_artwork),
                          ("Add text", win.add_text), ("Seed patterns", win.open_patterns),
                          ("Materials", win.open_materials)):
            b = QPushButton(label)
            b.setObjectName("tool")
            b.clicked.connect(fn)
            left.addWidget(b)
            self.add_buttons.append(b)
        left.addStretch(1)
        outer.addWidget(self.left_panel)
        # ---- middle: canvas + hint
        mid = QVBoxLayout()
        from .studio import Segmented
        self.studio_bar = QWidget()
        sb = QHBoxLayout(self.studio_bar)
        sb.setContentsMargins(0, 0, 0, 0)
        self.center_switch = Segmented([("design", "Design"), ("blueprint", "Blueprint"), ("split", "Split")])
        self.center_switch.changed.connect(self.set_center)
        sb.addWidget(self.center_switch)
        sb.addStretch(1)
        self.studio_bar.setVisible(False)
        mid.addWidget(self.studio_bar)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        mid.addWidget(self.hint)
        canvas_row = QHBoxLayout()
        self.canvas = Canvas()
        canvas_row.addWidget(self.canvas, 1)
        self.blueprint = QLabel()
        self.blueprint.setAlignment(Qt.AlignCenter)
        self.blueprint.setMinimumWidth(200)
        self.blueprint.setStyleSheet("background: #0e3460; border-radius: 6px;")
        self.blueprint.setVisible(False)
        canvas_row.addWidget(self.blueprint, 1)
        mid.addLayout(canvas_row, 1)
        view_row = QHBoxLayout()
        self.view_art = QPushButton("Show artwork")
        self.view_st = QPushButton("Show stitches")
        for b in (self.view_art, self.view_st):
            b.setCheckable(True)
            view_row.addWidget(b)
        self.view_art.setChecked(True)
        self.view_art.clicked.connect(lambda: win.set_view(False))
        self.view_st.clicked.connect(lambda: win.set_view(True))
        fit = QPushButton("Zoom to hoop")
        fit.clicked.connect(self.canvas.fit)
        view_row.addWidget(fit)
        view_row.addStretch(1)
        self.size_label = QLabel()
        view_row.addWidget(self.size_label)
        mid.addLayout(view_row)
        outer.addLayout(mid, 1)
        # ---- right: panels
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(420)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel = QWidget()
        panel.setObjectName("page")
        self.right = QVBoxLayout(panel)
        scroll.setWidget(panel)
        outer.addWidget(scroll)
        self.right_scroll = scroll
        self._build_design_box()
        self._build_picture_box()
        self._build_shape_box()
        self._build_needle_box()
        self._build_check_box()
        self._build_relief_box()
        self._build_actions()
        self.right.addStretch(1)
        for cb in panel.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(12)
        self.set_tool("select")

    # ---- studio centre: design, blueprint or both
    def set_center(self, which):
        self.center_switch.set(which)
        self.canvas.setVisible(which in ("design", "split"))
        self.blueprint.setVisible(which in ("blueprint", "split"))
        self.refresh_blueprint()

    def refresh_blueprint(self):
        if not self.blueprint.isVisible():
            return
        from .studio import to_pixmap
        d = self.win.design
        hw, hh = d.hoop_size()
        k = max(2.0, min(6.0, 900.0 / max(hw, hh)))
        img = render.blueprint_image(d, k, set(self.canvas.selected_ids()))
        pm = to_pixmap(img)
        self.blueprint.setPixmap(pm.scaled(max(50, self.blueprint.width() - 8), max(50, self.blueprint.height() - 8),
                                           Qt.KeepAspectRatio, Qt.SmoothTransformation))

    # ---- panels
    def _build_design_box(self):
        g = QGroupBox("Your design")
        f = QVBoxLayout(g)
        self.name = QLineEdit()
        self.name.editingFinished.connect(lambda: self.win.change("Rename", lambda d: setattr(d, "name", self.name.text().strip() or d.name)))
        f.addWidget(self.name)
        self.hoop = QComboBox()
        for k, label, w, h in hoops.HOOPS:
            self.hoop.addItem("Hoop: " + label, k)
        self.hoop.activated.connect(lambda i: self.win.change("Change hoop", lambda d: setattr(d, "hoop", self.hoop.itemData(i))))
        f.addWidget(self.hoop)
        self.fabric = QComboBox()
        for fab in fabrics.FABRICS.values():
            self.fabric.addItem("Fabric: " + fab.name, fab.key)
        self.fabric.activated.connect(lambda i: self.win.change("Change fabric", lambda d: setattr(d, "fabric", self.fabric.itemData(i))))
        f.addWidget(self.fabric)
        row = QHBoxLayout()
        b = QPushButton("Fit to hoop")
        self.fit_btn = b
        b.clicked.connect(lambda: self.win.change("Fit to hoop", lambda d: d.fit_to_hoop()))
        row.addWidget(b)
        self.longest = QDoubleSpinBox()
        self.longest.setRange(5, 400)
        self.longest.setDecimals(0)
        self.longest.setSuffix(" mm (longest side)")
        self.longest.setKeyboardTracking(False)
        self.longest.valueChanged.connect(lambda v: self.win.change("Resize", lambda d: d.scale_to(v)))
        row.addWidget(self.longest)
        f.addLayout(row)
        self.right.addWidget(g)
        self.design_box = g

    def _build_picture_box(self):
        g = QGroupBox("Picture to trace over")
        f = QVBoxLayout(g)
        self.pic_place = QPushButton("Place a picture...")
        self.pic_place.clicked.connect(self.win.add_picture)
        f.addWidget(self.pic_place)
        self.pic_controls = QWidget()
        c = QVBoxLayout(self.pic_controls)
        c.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.pic_visible = QCheckBox("Show it")
        self.pic_visible.clicked.connect(lambda on: self.win.change_underlay("Show picture", visible=on))
        row.addWidget(self.pic_visible)
        row.addWidget(QLabel("See-through"))
        self.pic_opacity = QSlider(Qt.Horizontal)
        self.pic_opacity.setRange(10, 100)
        self.pic_opacity.valueChanged.connect(self.win.preview_opacity)
        self.pic_opacity.sliderReleased.connect(lambda: self.win.change_underlay(
            "Picture opacity", opacity=self.pic_opacity.value() / 100.0))
        row.addWidget(self.pic_opacity)
        c.addLayout(row)
        row2 = QHBoxLayout()
        self.pic_move = QPushButton("Move picture")
        self.pic_move.setCheckable(True)
        self.pic_move.toggled.connect(self.win.toggle_move_picture)
        row2.addWidget(self.pic_move)
        for label, k in (("Bigger", 1.1), ("Smaller", 1 / 1.1)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, kk=k: self.win.scale_underlay(kk))
            row2.addWidget(b)
        c.addLayout(row2)
        row3 = QHBoxLayout()
        ex = QPushButton("Extract a design from it...")
        ex.setObjectName("primary")
        ex.clicked.connect(self.win.extract_from_underlay)
        row3.addWidget(ex)
        rm = QPushButton("Remove")
        rm.clicked.connect(lambda: self.win.change("Remove picture", lambda d: setattr(d, "underlay", None)))
        row3.addWidget(rm)
        c.addLayout(row3)
        f.addWidget(self.pic_controls)
        self.right.addWidget(g)
        self.picture_box = g

    def _build_shape_box(self):
        g = QGroupBox("Selected shape")
        f = QVBoxLayout(g)
        self.shape_info = QLabel("Click a shape on the canvas.")
        self.shape_info.setWordWrap(True)
        f.addWidget(self.shape_info)
        row = QHBoxLayout()
        self.color_btn = QPushButton("Thread color")
        self.color_btn.clicked.connect(self.win.pick_shape_color)
        row.addWidget(self.color_btn)
        self.stitch_kind = QComboBox()
        for k, label in STITCH_LABELS:
            self.stitch_kind.addItem("Stitch: " + label, k)
        self.stitch_kind.activated.connect(lambda i: self.win.change_selected("Change stitch",
                                                                             stitch=self.stitch_kind.itemData(i)))
        row.addWidget(self.stitch_kind)
        f.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Fill direction"))
        self.angle = QSpinBox()
        self.angle.setRange(0, 179)
        self.angle.setSuffix("°")
        self.angle.setKeyboardTracking(False)
        self.angle.valueChanged.connect(lambda v: self.win.change_selected("Fill direction", angle=float(v)))
        row2.addWidget(self.angle)
        f.addLayout(row2)
        row3 = QHBoxLayout()
        for label, fn in (("Rotate 15°", lambda: self.win.transform_selected("rotate", 15)),
                          ("Bigger", lambda: self.win.transform_selected("scale", 1.1)),
                          ("Smaller", lambda: self.win.transform_selected("scale", 1 / 1.1))):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row3.addWidget(b)
        f.addLayout(row3)
        row4 = QHBoxLayout()
        for label, fn in (("Sew earlier", lambda: self.win.reorder_selected(-1)),
                          ("Sew later", lambda: self.win.reorder_selected(1)),
                          ("Delete", self.win.delete_selected)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row4.addWidget(b)
        f.addLayout(row4)
        self.right.addWidget(g)
        self.shape_box = g

    def _build_needle_box(self):
        g = QGroupBox("Needles (8)")
        f = QGridLayout(g)
        self.needle_btns = []
        for n in range(1, colors.NEEDLES + 1):
            b = QPushButton("%d" % n)
            b.setFixedSize(QSize(44, 34))
            b.clicked.connect(lambda _=False, k=n: self.win.pick_needle_color(k))
            lab = QLabel("not used")
            f.addWidget(b, n - 1, 0)
            f.addWidget(lab, n - 1, 1)
            self.needle_btns.append((b, lab))
        self.merge_btn = QPushButton("Merge to 8 colors")
        self.merge_btn.clicked.connect(lambda: self.win.change("Merge colors", lambda d: d.merge_to_needles()))
        f.addWidget(self.merge_btn, colors.NEEDLES, 0, 1, 2)
        self.right.addWidget(g)
        self.needle_box = g

    def _build_check_box(self):
        g = QGroupBox("Check")
        self.check_lay = QVBoxLayout(g)
        self.right.addWidget(g)
        self.check_box = g

    def _build_relief_box(self):
        g = QGroupBox("Stamp or plate")
        f = QVBoxLayout(g)
        self.relief_kind = QComboBox()
        for k, label in relief.KINDS:
            self.relief_kind.addItem(label, k)
        self.relief_kind.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.relief_kind.setMinimumContentsLength(12)
        self.relief_kind.activated.connect(lambda i: self.win.set_relief(kind=self.relief_kind.itemData(i)))
        f.addWidget(self.relief_kind)
        self.relief_spins = {}
        from .studio import SliderSpin
        for key, label, lo, hi in (("depth", "Design height", 0.3, 10), ("bevel", "Edge slope", 0.1, 5),
                                   ("base", "Block thickness", 1, 20), ("texture", "Texture depth", 0, 2)):
            f.addWidget(QLabel(label))
            sp = SliderSpin(lo, hi, relief.DEFAULTS[key], " mm", 1)
            sp.committed.connect(lambda v, k=key: self.win.set_relief(**{k: round(v, 2)}))
            f.addWidget(sp)
            self.relief_spins[key] = sp
        row = QHBoxLayout()
        row.addWidget(QLabel("Detail"))
        self.relief_detail = QComboBox()
        for k, label, mm in relief.DETAIL:
            self.relief_detail.addItem(label, mm)
        row.addWidget(self.relief_detail)
        f.addLayout(row)
        b = QPushButton("See it in light and shadow")
        b.clicked.connect(self.win.relief_preview)
        f.addWidget(b)
        self.relief_export = QPushButton("Export for 3D printing (STL, 3MF, OBJ)")
        self.relief_export.setObjectName("primary")
        self.relief_export.clicked.connect(self.win.export_relief)
        f.addWidget(self.relief_export)
        self.send_printer = QPushButton("Send to my 3D printer")
        self.send_printer.clicked.connect(self.win.send_to_printer)
        f.addWidget(self.send_printer)
        b = QPushButton("CNC carving (G-code)")
        b.setToolTip("Carve it in wood, MDF or wax on a router: roughing, then a ball-nose finish")
        b.clicked.connect(lambda: self.win.export_cnc())
        f.addWidget(b)
        b = QPushButton("Mold to cast it (STL)")
        b.setToolTip("An open mold for silicone, resin, plaster, soap or wax, with how much to mix")
        b.clicked.connect(lambda: self.win.export_mold())
        f.addWidget(b)
        b = QPushButton("Two-part mold from a 3D model or scan...")
        b.clicked.connect(lambda: self.win.export_two_part())
        f.addWidget(b)
        b = QPushButton("Save the height map (16-bit PNG)")
        b.clicked.connect(lambda: self.win.export_relief(height_map=True))
        f.addWidget(b)
        self.right.addWidget(g)
        self.relief_box = g

    def _build_actions(self):
        self.make_btn = QPushButton("Make stitches")
        self.make_btn.setObjectName("primary")
        self.make_btn.clicked.connect(self.win.make_stitches)
        self.play_btn = QPushButton("Play stitching")
        self.play_btn.clicked.connect(self.win.play)
        self.export_btn = QPushButton("Export for my machine")
        self.export_btn.setObjectName("primary")
        self.export_btn.clicked.connect(self.win.export_machine)
        self.stitch_picture = QPushButton("Save a picture of the stitches (up to 8K)")
        self.stitch_picture.clicked.connect(self.win.export_stitch_picture)
        self.draw_export = QPushButton("Save as picture (SVG, or PNG up to 8K)")
        self.draw_export.setObjectName("primary")
        self.draw_export.clicked.connect(self.win.export_picture)
        self.send_machine = QPushButton("Send to my embroidery machine")
        self.send_machine.clicked.connect(self.win.send_to_embroidery)
        self.cut_btn = QPushButton("Cutter or laser file (SVG, DXF, PLT)")
        self.cut_btn.setToolTip("Outlines for a vinyl, fabric or laser cutter; appliqu\u00e9 patches can be cut before stitching")
        self.cut_btn.clicked.connect(self.win.export_cut_file)
        self.laser_btn = QPushButton("Laser engrave or cut (G-code)")
        self.laser_btn.setToolTip("For GRBL diode and CO2 lasers: LaserGRBL, LightBurn, xTool, Sculpfun, Ortur...")
        self.laser_btn.clicked.connect(lambda: self.win.export_laser())
        self.sell_btn = QPushButton("Can I sell this?")
        self.sell_btn.setToolTip("Checks fonts, materials, pictures, stitch files and brand names")
        self.sell_btn.clicked.connect(lambda: self.win.check_licences())
        self.plugin_btn = QPushButton("Plugin tools")
        from PySide6.QtWidgets import QMenu
        self.plugin_menu = QMenu(self.plugin_btn)
        self.plugin_btn.setMenu(self.plugin_menu)
        self.plugin_btn.setVisible(False)
        self.threads_btn = QPushButton("My threads and prices")
        self.threads_btn.setToolTip("Spools at home, what this design needs, and what it costs")
        self.threads_btn.clicked.connect(self.win.open_threads)
        for b in (self.make_btn, self.play_btn, self.export_btn, self.send_machine, self.stitch_picture, self.draw_export,
                  self.cut_btn, self.laser_btn, self.threads_btn, self.sell_btn, self.plugin_btn):
            self.right.addWidget(b)

    def set_tool(self, key):
        for k, b in self.tool_buttons.items():
            b.setChecked(k == key)
        self.canvas.set_tool(key)
        tips = {"select": "Click a shape to change it. Drag to move it.",
                "rect": "Drag on the hoop to draw a rectangle.",
                "ellipse": "Drag on the hoop to draw an oval or circle.",
                "pen": "Click to place corners. Double-click to close the shape.",
                "line": "Click to place points. Double-click to finish the line."}
        self.hint.setText(tips[key])

    def show_checks(self, problems):
        while self.check_lay.count():
            it = self.check_lay.takeAt(0)
            if it.widget():
                it.widget().setParent(None)
        if not problems:
            self.check_lay.addWidget(QLabel("No problems found."))
        mark = {"stop": "Must fix: ", "warn": "Look at: ", "info": "Good to know: "}
        for p in problems:
            box = QWidget()
            row = QHBoxLayout(box)
            row.setContentsMargins(0, 0, 0, 0)
            lab = QLabel(mark[p.level] + p.message)
            lab.setWordWrap(True)
            if p.level == "stop":
                lab.setStyleSheet("color: #8a1c1c;")
            row.addWidget(lab, 1)
            if p.fix:
                b = QPushButton(p.fix_label)
                b.clicked.connect(lambda _=False, fx=p.fix: self.win.apply_fix(fx))
                row.addWidget(b)
            self.check_lay.addWidget(box)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Fdesigner Studio")
        self.design = Design()
        self.plan = None
        self.locked_plan = False       # True when showing a stitch file opened from disk
        self.mode = "embroider"
        self.path = None
        self.dirty = False
        self.undo = QUndoStack(self)
        self.undo.setUndoLimit(0)      # unlimited
        self.images = {}               # picture key -> encoded picture, so undo can bring pictures back
        self.textures = {}             # material key -> tile, so undo can bring materials back
        self.project = None            # folder of the project being worked on, if any
        self.stack = QStackedWidget()
        self.start_page = StartPage(self)
        self.work = Workspace(self)
        self.project_page = ProjectPage(self)
        self.stack.addWidget(self.start_page)
        self.stack.addWidget(self.work)
        self.stack.addWidget(self.project_page)
        self.moodboard_page = MoodBoardPage(self)
        self.stack.addWidget(self.moodboard_page)
        self.pattern_page = PatternPage(self)
        self.stack.addWidget(self.pattern_page)
        self.motion_page = MotionPage(self)
        self.stack.addWidget(self.motion_page)
        self.setCentralWidget(self.stack)
        from .studio import Studio
        self.studio = Studio(self)
        self._menus()
        try:
            self.refresh_plugins()
        except Exception:  # noqa: BLE001 - a broken plugin must never stop the app
            pass
        self.stack.currentChanged.connect(lambda i: self.studio.update_visibility())
        c = self.work.canvas
        c.shapeDrawn.connect(self.add_drawn)
        c.moved.connect(self.moved)
        c.selectionChanged.connect(self.selection_changed)
        c.underlayMoved.connect(self.underlay_moved)
        self.resize(1360, 860)
        if QSettings().value("studio", False) in (True, "true"):
            self.studio_act.setChecked(True)
            self.studio.set_on(True)

    # ------------------------------------------------------------ menus
    def _menus(self):
        tb = self.addToolBar("Main")
        tb.setMovable(False)
        def act(label, fn, key=None):
            a = QAction(label, self)
            a.triggered.connect(fn)
            if key:
                a.setShortcut(QKeySequence(key))
            tb.addAction(a)
            return a
        act("Home", self.go_home)
        self.project_act = act("Project", self.go_project)
        self.project_act.setToolTip("The project explorer: designs, Make everything, Problems")
        act("Open", self.open_dialog, QKeySequence.Open)
        act("Save", self.save, QKeySequence.Save)
        act("Save as", self.save_as, QKeySequence.SaveAs)
        tb.addSeparator()
        u = self.undo.createUndoAction(self, "Undo")
        u.setShortcut(QKeySequence.Undo)
        r = self.undo.createRedoAction(self, "Redo")
        r.setShortcut(QKeySequence.Redo)
        tb.addAction(u)
        tb.addAction(r)
        tb.addSeparator()
        act("Camera", self.open_camera).setToolTip("Measure a photo to true size, or read a fabric's colour")
        act("Records", self.open_records).setToolTip("Materials bought, suppliers, what is left, and the library")
        act("Versions", self.open_versions).setToolTip("Compare with an earlier save, and bring one back")
        act("My machines", self.open_machines)
        act("Add-ons and AI", self.open_addons)
        act("Plugins", self.open_plugins)
        act("Help", lambda: dialogs.HelpDialog(self).exec(), QKeySequence.HelpContents)
        tb.addSeparator()
        from PySide6.QtGui import QActionGroup
        grp = QActionGroup(self)
        grp.setExclusive(True)
        self.simple_act = QAction("Simple view", self, checkable=True)
        self.studio_act = QAction("Studio view", self, checkable=True)
        self.simple_act.setToolTip("Big buttons, one panel: the easiest way to work")
        self.studio_act.setToolTip("Docked panels: parts, layers, properties, assistant, try it on, blueprint")
        for a in (self.simple_act, self.studio_act):
            grp.addAction(a)
            tb.addAction(a)
        self.simple_act.setChecked(True)
        self.simple_act.triggered.connect(lambda: self.studio.set_on(False))
        self.studio_act.triggered.connect(lambda: self.studio.set_on(True))
        d = QAction(self)
        d.setShortcut(QKeySequence.Delete)
        d.triggered.connect(self.delete_selected)
        self.addAction(d)

    # ------------------------------------------------------------ navigation
    def go_home(self):
        if self.maybe_save():
            self.stack.setCurrentWidget(self.start_page)

    def go_project(self):
        if self.stack.currentWidget() is self.work and not self.maybe_save():
            return
        self.project_page.reload(self.project)
        self.stack.setCurrentWidget(self.project_page)

    def go_home_now(self):
        self.stack.setCurrentWidget(self.start_page)

    def open_pattern(self, path=None, pat=None):
        """Show the sewing patterns workspace with a pattern file, or a new pattern."""
        if self.stack.currentWidget() is self.work and not self.maybe_save():
            return
        if path:
            self.project = project.project_of(path) or self.project
        self.pattern_page.open(path, pat)
        self.stack.setCurrentWidget(self.pattern_page)

    def open_addons(self):
        from .addons_dialog import AddonsDialog
        AddonsDialog(self).exec()

    def open_motion(self, pat):
        """See the pattern's garment move on an animated body."""
        self.stack.setCurrentWidget(self.motion_page)
        self.motion_page.open(pat)

    def open_moodboard(self, project_path=None):
        """Show the mood board of a project (the current one if none is given)."""
        path = project_path or self.project
        if not path:
            return
        if self.stack.currentWidget() is self.work and not self.maybe_save():
            return
        self.project = path
        self.moodboard_page.open(path)
        self.stack.setCurrentWidget(self.moodboard_page)

    def new_from_template(self, key=None):
        """Make a file from a template in the current project and open it."""
        from .. import templates
        if not self.project or not self.maybe_save():
            return None
        if key is None:
            from .templates_dialog import TemplatesDialog
            dlg = TemplatesDialog(self)
            if not dlg.exec():
                return None
            key = dlg.key()
        kind, obj = templates.make(key)
        folder = os.path.join(self.project, "Designs")
        ext = ".hmp" if kind == "sew" else ".hmk"
        base = sewing._safe(obj["name"] if kind == "sew" else obj.name)
        path, n = os.path.join(folder, base + ext), 2
        while os.path.exists(path):
            path, n = os.path.join(folder, "%s %d%s" % (base, n, ext)), n + 1
        self.dirty = False
        if kind == "sew":
            obj["name"] = os.path.splitext(os.path.basename(path))[0]
            sewing.save_pattern(path, obj)
            self.open_pattern(path)
        else:
            obj.name = os.path.splitext(os.path.basename(path))[0]
            obj.save(path)
            self.open_path(path)
        return path

    # ---- camera, plugins, licences -------------------------------------
    def open_camera(self):
        from .camera_dialog import CameraDialog
        dlg = CameraDialog(self)
        dlg.exec()
        return dlg

    def use_true_size_photo(self, img, scale):
        from .. import camera
        data, key, size = encode_underlay(img)
        self.images[key] = data
        k = img.width / size[0]                 # the stored picture may be smaller than the photo
        before = self.state()
        self.design.underlay = camera.placement(size, scale * k, self.design.hoop_size(), key)
        self.design.underlay_image = data
        self.design.sources.append({"kind": "photo", "name": "camera photo (yours)"})
        self._push(before, "Photo at true size")

    def colour_selected(self, hex_color):
        sel = self.selected_shapes() if self.stack.currentWidget() is self.work else []
        if not sel:
            QApplication.clipboard().setText(hex_color)
            self.statusBar().showMessage("Colour %s copied; select shapes first to colour them." % hex_color, 8000)
            return
        ids = {s.id for s in sel}

        def fn(d):
            for sh in d.shapes:
                if sh.id in ids:
                    sh.color = hex_color
        self.change("Fabric colour from the camera", fn)

    def open_plugins(self):
        from .plugins_dialog import PluginsDialog
        dlg = PluginsDialog(self)
        dlg.exec()
        self.refresh_plugins()
        return dlg

    def refresh_plugins(self):
        from .. import plugins
        m = self.work.plugin_menu
        m.clear()
        for title, func in plugins.tools():
            m.addAction(title, lambda f=func, t=title: self.run_plugin_tool(f, t))
        for title, ext, func in plugins.exports():
            m.addAction("Save: " + title, lambda f=func, e=ext, t=title: self.run_plugin_export(f, e, t))
        self.work.plugin_btn.setVisible(not m.isEmpty())

    def run_plugin_tool(self, func, title):
        try:
            self.change(title, func)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Plugin", "The plugin tool failed: %s" % e)

    def run_plugin_export(self, func, ext, title, path=None):
        path = path or self._save_as(title, self.design.name + ext, "*%s" % ext)
        if not path:
            return None
        try:
            func(self.design, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Plugin", "The plugin export failed: %s" % e)
            return None
        self.statusBar().showMessage("Saved %s" % path, 8000)
        return path

    def check_licences(self, show=True):
        from .. import licensing
        rows = licensing.check(self.design)
        if show and self.isVisible():
            mark = {licensing.OK: "✔", licensing.CHECK: "⚠", licensing.STOP: "✖"}
            QMessageBox.information(self, "Can I sell this?", "\n\n".join("%s %s" % (mark[l], t) for l, t in rows) +
                                    "\n\nA reminder, not legal advice.")
        return rows

    def open_aipparel(self):
        from .aipparel_dialog import AIpparelDialog
        dlg = AIpparelDialog(self)
        dlg.exec()
        return dlg

    def save_ai_patterns(self, pats):
        """Save AI-made patterns in the project (never over a file) and open the first. Returns the paths."""
        folder = os.path.join(self.project or paths_home_designs(), "Designs")
        os.makedirs(folder, exist_ok=True)
        out = []
        for pat in pats:
            base = sewing._safe(pat["name"])
            path, n = os.path.join(folder, base + ".hmp"), 2
            while os.path.exists(path):
                path, n = os.path.join(folder, "%s %d.hmp" % (base, n)), n + 1
            pat["name"] = os.path.splitext(os.path.basename(path))[0]
            sewing.save_pattern(path, pat)
            out.append(path)
        if out and self.maybe_save():
            self.dirty = False
            self.open_pattern(out[0])
        return out

    def open_records(self):
        from .records_dialog import RecordsDialog
        dlg = RecordsDialog(self)
        dlg.exec()
        return dlg

    def open_versions(self):
        from .versions_dialog import VersionsDialog
        dlg = VersionsDialog(self)
        dlg.exec()
        return dlg

    def new_in_project(self, kind, picture=None):
        """Start a new design inside the current project, saved there straight away."""
        proj = self.project
        if not proj:
            return
        if not self.maybe_save():
            return
        self.dirty = False
        if kind == "sew":
            from .. import sewing
            names = {os.path.basename(f).lower() for f in project.patterns(proj)}
            n = 1
            while ("pattern %d.hmp" % n) in names:
                n += 1
            path = os.path.join(proj, "Designs", "Pattern %d.hmp" % n)
            pat = sewing.new_pattern("Pattern %d" % n)
            sewing.save_pattern(path, pat)
            self.project = proj
            self.open_pattern(path)
            return
        self.start(kind)
        if self.stack.currentWidget() is not self.work:
            return                      # the person cancelled the start dialog
        self.project = proj
        names = {os.path.basename(f).lower() for f in project.designs(proj)}
        base = {"embroider": "Embroidery", "leather": "Stamp", "draw": "Drawing"}[kind]
        n = 1
        while ("%s %d.hmk" % (base, n)).lower() in names:
            n += 1
        self.design.name = "%s %d" % (base, n)
        self.path = os.path.join(proj, "Designs", self.design.name + ".hmk")
        self.save()
        if picture:
            self.add_picture_path(picture)

    def start(self, key):
        if key == "projects":
            self.go_project()
            return
        if key == "open":
            self.open_dialog()
            return
        if not self.maybe_save():
            return
        if key == "embroider":
            dlg = dialogs.StartEmbroidery(self)
            if not dlg.exec():
                return
            self.new_design(Design(name="New embroidery", hoop=dlg.hoop(), fabric=dlg.fabric()), "embroider")
        elif key == "draw":
            self.new_design(Design(name="New drawing", hoop="8x8", kind="draw"), "draw")
        elif key == "sew":
            self.open_pattern()
        elif key == "leather":
            self.new_design(Design(name="New stamp", hoop=hoops.DEFAULT_PLATE, kind="leather",
                                   relief=dict(relief.DEFAULTS)), "leather")

    def new_design(self, design, mode, path=None):
        self.design = design
        design.kind = mode
        if mode == "leather" and not design.relief:
            design.relief = dict(relief.DEFAULTS)
        if design.underlay and design.underlay_image:
            self.images[design.underlay["key"]] = design.underlay_image
        self.textures.update(design.textures)
        self.mode = mode
        self.path = path
        self.plan = None
        self.locked_plan = False
        self.dirty = False
        self.undo.clear()
        self.stack.setCurrentWidget(self.work)
        self.set_view(False)
        self.refresh()
        self.work.canvas.fit()
        if not design.shapes:
            self.work.hint.setText("Add artwork: press \u201cUse a picture\u201d, \u201cAdd a drawing\u201d or \u201cAdd text\u201d, "
                                   "or draw with the shape tools on the left.")

    # ------------------------------------------------------------ state + undo
    def state(self):
        return json.dumps(self.design.to_json())

    def load_state(self, text):
        hist = self.design.history
        self.design = Design.from_json(json.loads(text))
        self.design.history = hist
        self.design.textures = dict(self.textures)
        if self.design.underlay:
            self.design.underlay_image = self.images.get(self.design.underlay.get("key"))
        self.plan = None
        self.dirty = True
        self.refresh()

    def change(self, label, fn):
        before = self.state()
        fn(self.design)
        after = self.state()
        if after == before:
            self.refresh()
            return
        self.undo.push(Snapshot(self, before, after, label))
        self.plan = None
        self.dirty = True
        self.refresh()

    def selected_shapes(self):
        ids = set(self.work.canvas.selected_ids())
        return [s for s in self.design.shapes if s.id in ids]

    def change_selected(self, label, **attrs):
        if not self.selected_shapes():
            return
        ids = set(self.work.canvas.selected_ids())

        def fn(d):
            for s in d.shapes:
                if s.id in ids:
                    for k, v in attrs.items():
                        setattr(s, k, v)
        self.change(label, fn)

    # ------------------------------------------------------------ refresh
    def refresh(self):
        w = self.work
        d = self.design
        emb = self.mode == "embroider"
        if self.plan is None and self.locked_plan:
            self.locked_plan = False
        w.canvas.show_stitches = w.view_st.isChecked() and self.plan is not None
        w.canvas.set_design(d, self.plan)
        w.name.setText(d.name)
        areas = hoops.PLATES if self.mode == "leather" else hoops.HOOPS
        if w.hoop.count() != len(areas) or w.hoop.itemData(0) != areas[0][0]:
            w.hoop.clear()
            for k, label, _, _ in areas:
                w.hoop.addItem(("Size: " if self.mode == "leather" else "Hoop: ") + label, k)
        w.hoop.setCurrentIndex(max(0, w.hoop.findData(d.hoop)))
        w.relief_box.setVisible(self.mode == "leather")
        w.fit_btn.setText("Fit to plate" if self.mode == "leather" else "Fit to hoop")
        w.color_btn.setText("Thread color" if emb else "Color")
        if self.mode == "leather":
            rs = relief.settings(d)
            w.relief_kind.setCurrentIndex(max(0, w.relief_kind.findData(rs["kind"])))
            for k, sp in w.relief_spins.items():
                sp.set(float(rs[k]))
            w.relief_export.setEnabled(bool(d.shapes))
        w.fabric.setCurrentIndex(max(0, w.fabric.findData(d.fabric)))
        w.fabric.setVisible(emb)
        b = d.bounds()
        w.longest.blockSignals(True)
        if b:
            longest = max(b[2] - b[0], b[3] - b[1])
            w.longest.setValue(longest)
            w.size_label.setText("Design size: %.0f x %.0f mm (%.1f x %.1f in)" % (
                b[2] - b[0], b[3] - b[1], (b[2] - b[0]) / 25.4, (b[3] - b[1]) / 25.4))
        else:
            w.size_label.setText("")
        w.longest.setEnabled(bool(b))
        w.longest.blockSignals(False)
        for box in (w.needle_box, w.make_btn, w.play_btn, w.export_btn, w.send_machine):
            box.setVisible(emb)
        w.check_box.setVisible(emb or self.mode == "leather")
        if self.mode == "leather":
            w.show_checks(checks.check_relief(d))
        w.draw_export.setVisible(not emb)
        w.stitch_picture.setVisible(emb)
        u = d.underlay
        w.picture_box.setVisible(not self.locked_plan)
        w.pic_controls.setVisible(bool(u))
        w.pic_place.setText("Replace the picture..." if u else "Place a picture...")
        if u:
            w.pic_visible.setChecked(u.get("visible", True))
            w.pic_opacity.blockSignals(True)
            w.pic_opacity.setValue(int(u.get("opacity", 0.4) * 100))
            w.pic_opacity.blockSignals(False)
        elif w.pic_move.isChecked():
            w.pic_move.setChecked(False)
        w.view_st.setVisible(emb)
        w.view_art.setVisible(emb)
        w.shape_box.setVisible(not self.locked_plan)
        w.longest.setVisible(not self.locked_plan)
        for b in list(w.tool_buttons.values()) + w.add_buttons:
            b.setEnabled(not self.locked_plan)
        if emb:
            if not self.locked_plan:
                d.assign_needles()
            for n, (btn, lab) in enumerate(w.needle_btns, start=1):
                col = d.needles.get(n)
                if col:
                    btn.setStyleSheet("background: %s; color: %s;" % (col, "#000" if sum(colors.hex_to_rgb(col)) > 380 else "#fff"))
                    lab.setText("%s  %s" % (colors.thread_name(col), col))
                else:
                    btn.setStyleSheet("")
                    lab.setText("not used")
            w.merge_btn.setVisible(len(d.colors_used()) > colors.NEEDLES)
            w.show_checks(checks.check(d, self.plan) if not self.locked_plan else [])
            w.play_btn.setEnabled(self.plan is not None)
            w.export_btn.setEnabled(bool(d.shapes) or self.locked_plan)
            w.send_machine.setEnabled(bool(d.shapes) or self.locked_plan)
            w.make_btn.setEnabled(bool(d.shapes))
        self.selection_changed(w.canvas.selected_ids())
        title = "%s%s - Fdesigner Studio" % ("*" if self.dirty else "", d.name)
        self.setWindowTitle(title)
        self.studio.refresh()

    def selection_changed(self, ids):
        w = self.work
        if hasattr(self, "studio"):
            self.studio.selection(ids)
        sel = [s for s in self.design.shapes if s.id in set(ids)]
        for wid in (w.color_btn, w.stitch_kind, w.angle):
            wid.setEnabled(bool(sel))
        if not sel:
            w.shape_info.setText("Click a shape on the canvas.")
            w.color_btn.setStyleSheet("")
            return
        s = sel[0]
        x0, y0, x1, y1 = s.geometry.bounds
        what = "area" if s.is_area else "line"
        if s.material:
            look = "material: %s" % s.material.get("name", "")
            if s.material.get("credit"):
                look += " (from %s, %s)" % (s.material["credit"], s.material.get("license", ""))
        elif s.pattern:
            look = "seed pattern"
        else:
            look = "%s (%s)" % (colors.thread_name(s.color), s.color)
        w.shape_info.setText("%d selected. %s, %.0f x %.0f mm, %s." % (
            len(sel), what.capitalize(), x1 - x0, y1 - y0, look))
        w.color_btn.setStyleSheet("background: %s; color: %s;" % (s.color, "#000" if sum(colors.hex_to_rgb(s.color)) > 380 else "#fff"))
        w.stitch_kind.setCurrentIndex(max(0, w.stitch_kind.findData(s.stitch)))
        w.angle.blockSignals(True)
        w.angle.setValue(int(s.angle) % 180)
        w.angle.blockSignals(False)

    def set_view(self, stitches_view):
        w = self.work
        w.view_art.setChecked(not stitches_view)
        w.view_st.setChecked(stitches_view)
        if self.locked_plan:
            w.view_art.setChecked(False)
            w.view_st.setChecked(True)
        if stitches_view and self.plan is None and self.design.shapes:
            self.make_stitches()
            return
        self.refresh()

    # ------------------------------------------------------------ editing
    def add_shapes(self, shapes, label, fit=False):
        if not shapes:
            QMessageBox.information(self, "Nothing found", "No shapes were found to add.")
            return
        def fn(d):
            if fit and not d.shapes:
                d.shapes.extend(shapes)
                d.fit_to_hoop(0.8)
            elif fit:
                tmp = Design(hoop=d.hoop, shapes=shapes)
                tmp.fit_to_hoop(0.6)
                d.shapes.extend(tmp.shapes)
            else:
                d.shapes.extend(shapes)
        self.change(label, fn)
        self.work.canvas.select_ids({s.id for s in shapes})
        self.work.set_tool("select")

    def add_drawn(self, geom):
        cols = self.design.colors_used()
        color = cols[-1] if cols else "#1b2a4a"
        self.add_shapes([Shape(geometry=geom, color=color, name="Drawn shape")], "Draw shape")

    def add_artwork(self):
        path, _ = QFileDialog.getOpenFileName(self, "Add a drawing", home_folder(),
                                              "Drawings (*.svg);;Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)")
        if not path:
            return
        self._add_svg(path)

    def _add_svg(self, path):
        if not path.lower().endswith(".svg"):
            return self.add_picture_path(path)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if path.lower().endswith(".svg"):
                shapes = importers.load_svg(path)
                self.design.sources.append({"kind": "drawing", "name": os.path.basename(path)})
            else:
                limit = colors.NEEDLES if self.mode == "embroider" else 16
                hw, hh = self.design.hoop_size()
                shapes = importers.trace_image(path, max_colors=limit, width_mm=min(hw, hh) * 0.8)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not add it", "Fdesigner Studio could not read this file.\n\n%s" % e)
            return
        QApplication.restoreOverrideCursor()
        self.add_shapes(shapes, "Add artwork", fit=True)

    # ------------------------------------------------------------ pictures
    def add_picture(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Use a picture", home_folder(),
            "Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;Drawings (*.svg)")
        if path:
            self.add_picture_path(path)

    def add_picture_path(self, path):
        if path.lower().endswith(".svg"):
            self._add_svg(path)
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            img = importers.open_picture(path, max_px=7680)
            data, key, size = encode_underlay(img)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not open the picture", "Fdesigner Studio could not read this picture.\n\n%s" % e)
            return
        QApplication.restoreOverrideCursor()
        self.images[key] = data
        dlg = dialogs.PictureDialog(self, data, size, allow_guide=True,
                                    max_colors=colors.NEEDLES if self.mode == "embroider" else 16)
        if not dlg.exec():
            return
        hw, hh = self.design.hoop_size()
        k = min(hw * 0.9 / size[0], hh * 0.9 / size[1])
        place = {"key": key, "width": size[0] * k, "x": (hw - size[0] * k) / 2, "y": (hh - size[1] * k) / 2,
                 "opacity": 0.4, "visible": True}
        before = self.state()
        self.design.underlay = place
        self.design.underlay_image = data
        self.design.sources.append({"kind": "picture", "name": os.path.basename(path)})
        if dlg.key() != "guide":
            shapes = self._extract(dlg, data, place)
            self.design.shapes.extend(shapes)
            if not dlg.keep_guide.isChecked():
                self.design.underlay = None
            else:
                place["opacity"] = 0.3
        self._push(before, "Use a picture")

    def _extract(self, dlg, data, place):
        """Run the chosen extraction on a stored picture and line it up with where the picture sits."""
        import io
        from PIL import Image
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            img = Image.open(io.BytesIO(data))
            if dlg.key() == "lines":
                cols = self.design.colors_used()
                shapes = importers.trace_lines(img, width_mm=place["width"], detail=dlg.detail.currentData(),
                                               color=cols[0] if cols else "#1b2a4a")
                for s_ in shapes:
                    s_.line_width = dlg.line_style.currentData()
            else:
                shapes = importers.trace_image(img, max_colors=dlg.colors.value(), width_mm=place["width"],
                                               drop_background=dlg.background.isChecked(),
                                               detail=dlg.detail.currentData())
        finally:
            QApplication.restoreOverrideCursor()
        for s_ in shapes:
            s_.geometry = affinity.translate(s_.geometry, place["x"], place["y"])
        if not shapes:
            QMessageBox.information(self, "Nothing found", "No shapes were found. Try more detail, or the other mode.")
        else:
            self.statusBar().showMessage("Extracted %d shapes from the picture." % len(shapes), 8000)
        return shapes

    def extract_from_underlay(self):
        u = self.design.underlay
        if not u or not self.design.underlay_image:
            return
        from PIL import Image
        import io
        size = Image.open(io.BytesIO(self.design.underlay_image)).size
        dlg = dialogs.PictureDialog(self, self.design.underlay_image, size, allow_guide=False,
                                    max_colors=colors.NEEDLES if self.mode == "embroider" else 16)
        if not dlg.exec():
            return
        before = self.state()
        self.design.shapes.extend(self._extract(dlg, self.design.underlay_image, u))
        if not dlg.keep_guide.isChecked():
            self.design.underlay = None
        self._push(before, "Extract from picture")

    def _push(self, before, label):
        after = self.state()
        if after != before:
            self.undo.push(Snapshot(self, before, after, label))
            self.plan = None
            self.dirty = True
        self.refresh()

    def change_underlay(self, label, **attrs):
        if not self.design.underlay:
            return

        def fn(d):
            d.underlay = dict(d.underlay, **attrs)
        self.change(label, fn)

    def preview_opacity(self, v):
        it = self.work.canvas.underlay_item
        if it is not None:
            it.setOpacity(v / 100.0)
        if not self.work.pic_opacity.isSliderDown():
            self.change_underlay("Picture opacity", opacity=v / 100.0)

    def toggle_move_picture(self, on):
        self.work.set_tool("select")
        self.work.canvas.set_move_underlay(on)
        self.work.hint.setText("Drag the picture to line it up. Press Move picture again when done."
                               if on else "Click a shape to change it. Drag to move it.")

    def underlay_moved(self, dx, dy):
        u = self.design.underlay
        if u:
            self.change_underlay("Move picture", x=u["x"] + dx, y=u["y"] + dy)

    def scale_underlay(self, k):
        u = self.design.underlay
        if not u:
            return
        w = u["width"]
        # keep the middle of the picture where it is
        it = self.work.canvas.underlay_item
        h = (it.pixmap().height() * it.scale()) if it is not None else w
        self.change_underlay("Resize picture", width=w * k, x=u["x"] - (w * k - w) / 2, y=u["y"] - (h * k - h) / 2)

    # ------------------------------------------------------------ seed patterns
    def open_patterns(self):
        sel = [s for s in self.selected_shapes() if s.is_area]
        dlg = PatternDialog(self, embroidery=self.mode == "embroider", can_apply=bool(sel))
        if not dlg.exec():
            return
        recipe, tile = dlg.result_recipe()
        ids = {s.id for s in sel}
        emb = self.mode == "embroider"

        def fn(d):
            from .. import patterns
            new = []
            for s in d.shapes:
                if s.id in ids:
                    s.pattern, s.pattern_size, s.material = recipe, tile, None
                    if emb:
                        n = min(colors.NEEDLES, len(recipe.get("palette", [])) + 1)
                        new.extend(patterns.to_areas(s, max_colors=n))
                        continue
                new.append(s)
            d.shapes = new
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.change("Seed pattern", fn)
        finally:
            QApplication.restoreOverrideCursor()

    # ------------------------------------------------------------ materials
    def open_materials(self):
        import hashlib
        sel = [s for s in self.selected_shapes() if s.is_area]
        dlg = MaterialDialog(self, embroidery=self.mode == "embroider", can_apply=bool(sel))
        if not dlg.exec():
            return
        action, info, tile, size_mm, img = dlg.result_material()
        if action == "trace":
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                data, key, size = encode_underlay(img)
            finally:
                QApplication.restoreOverrideCursor()
            self.images[key] = data
            hw, hh = self.design.hoop_size()
            w = min(hw, hh) * 0.9
            place = {"key": key, "width": w, "x": (hw - w) / 2, "y": (hh - w * size[1] / size[0]) / 2,
                     "opacity": 0.5, "visible": True}
            before = self.state()
            self.design.underlay = place
            self.design.underlay_image = data
            self._push(before, "Use a material as the picture")
            return
        key = hashlib.sha1(tile).hexdigest()[:16]
        self.textures[key] = tile
        self.design.textures[key] = tile
        ids = {s.id for s in sel}
        emb = self.mode == "embroider"
        mat = dict(info, key=key)

        def fn(d):
            from .. import checks
            d.textures[key] = tile
            new = []
            for s in d.shapes:
                if s.id in ids:
                    s.material, s.pattern, s.pattern_size = dict(mat), None, size_mm
                    if emb:
                        new.extend(checks.areas_for(d, s))
                        continue
                new.append(s)
            d.shapes = new
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.change("Material", fn)
        finally:
            QApplication.restoreOverrideCursor()

    # ------------------------------------------------------------ machines
    def open_machines(self):
        from .machines_dialog import MachinesDialog
        MachinesDialog(self).exec()

    def _send(self, kind, path, what):
        from .. import devices
        from .machines_dialog import SendDialog
        while True:
            dlg = SendDialog(self, kind, what)
            ok = dlg.exec()
            if getattr(dlg, "reopen", False):
                continue
            if not ok:
                return None
            break
        m = dlg.machine()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            msg = devices.send(m, path, start=dlg.start.isChecked())
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not send", "It did not reach %s.\n\n%s" % (m.name, e))
            return None
        QApplication.restoreOverrideCursor()
        if devices.LAST_JOB is not None and not devices.LAST_JOB.done:
            self._watch_job(devices.LAST_JOB)
        QMessageBox.information(self, "Sent", msg)
        return msg

    def _watch_job(self, job):
        from PySide6.QtCore import QTimer
        t = QTimer(self)

        def tick():
            if job.done:
                t.stop()
                self.statusBar().showMessage("Printing over USB: %s" % (job.error or "finished."), 0)
            else:
                self.statusBar().showMessage("Printing over USB: %d%% sent. Keep Fdesigner Studio open." %
                                             (job.progress() * 100), 0)
        t.timeout.connect(tick)
        t.start(2000)
        self._job_timer = t

    def send_to_embroidery(self):
        from .. import devices
        machines = devices.for_kind("embroidery")
        fmt = machines[0].file_format if machines else "dst"
        if self.plan is None:
            self.make_stitches()
        if self.plan is None:
            return
        stops = [p for p in checks.check(self.design, self.plan) if p.level == "stop"]
        if stops and not self.locked_plan:
            QMessageBox.warning(self, "Fix this first", "\n".join(p.message for p in stops))
            return
        folder = os.path.join(self.project, "Outputs") if self.project else home_folder("Exports")
        os.makedirs(folder, exist_ok=True)
        # the chosen machine decides the format, so write after it is picked
        from .machines_dialog import SendDialog
        dlg = SendDialog(self, "embroidery", "\u201c%s\u201d" % self.design.name)
        if not dlg.exec():
            if getattr(dlg, "reopen", False):
                return self.send_to_embroidery()
            return
        m = dlg.machine()
        path = os.path.join(folder, "%s.%s" % (self.design.name, m.file_format or fmt))
        try:
            export.write_machine_file(self.plan, self.design, path)
            msg = devices.send(m, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Could not send", "It did not reach %s.\n\n%s" % (m.name, e))
            return
        QMessageBox.information(self, "Sent", msg)

    def send_to_printer(self):
        if not self.design.shapes:
            return
        folder = os.path.join(self.project, "Outputs") if self.project else home_folder("Exports")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, self.design.name + ".stl")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            relief.export(self.design, path, step_mm=self.work.relief_detail.currentData())
        finally:
            QApplication.restoreOverrideCursor()
        self._send("printer", path, "\u201c%s\u201d" % self.design.name)

    # ------------------------------------------------------------ assistant steps that use the window
    def run_assistant_action(self, step):
        a = step.action
        if a == "stitches":
            if self.mode != "embroider":
                return "Stitches are for embroidery designs."
            self.make_stitches()
            return "%s stitches." % "{:,}".format(self.plan.stitch_count()) if self.plan else ""
        if a == "export":
            if self.mode == "embroider":
                self.export_machine()
            elif self.mode == "leather":
                self.export_relief()
            else:
                self.export_picture()
            return ""
        if a == "send":
            if self.mode == "leather":
                self.send_to_printer()
            elif self.mode == "embroider":
                self.send_to_embroidery()
            else:
                return "Drawings can't be sent to a machine; turn them into a stamp or embroidery first."
            return ""
        if a == "build":
            if not self.project:
                return "Open a project first (My projects), then ask again."
            if self.dirty and self.path:
                self.save()
            run, items = project.build(self.project)
            return "Made %d files in %s." % (sum(len(i.files) for i in items), os.path.basename(run))
        if a == "preview":
            if self.mode == "leather":
                self.relief_preview()
            else:
                self.studio.docks["tryon"].show()
                self.studio.docks["tryon"].raise_()
            return ""
        if a == "stamp":
            r = dict(relief.DEFAULTS, kind=step.args["kind"])
            if step.args.get("depth"):
                r["depth"] = step.args["depth"]
            if self.mode == "leather":
                self.change("Stamp settings", lambda d: setattr(d, "relief", dict(relief.settings(d), **{
                    k: v for k, v in r.items() if k in ("kind",) or (k == "depth" and step.args.get("depth"))})))
                return "Changed the stamp settings."
            if not self.maybe_save():
                return "Kept the current design."
            src = self.design
            d = Design(name=src.name + " stamp", hoop=hoops.DEFAULT_PLATE, kind="leather", relief=r,
                       shapes=[s.copy() for s in src.shapes], textures=dict(src.textures))
            proj = self.project
            self.new_design(d, "leather")
            self.project = proj
            if proj:
                self.path = os.path.join(proj, "Designs", d.name + ".hmk")
            self.change("Fit to plate", lambda dd: dd.fit_to_hoop(0.85))
            return "Made a new stamp design from it (the original is unchanged)."
        return ""

    # ------------------------------------------------------------ leather stamps and plates
    def set_relief(self, **kw):
        def fn(d):
            r = dict(relief.settings(d))
            r.update(kw)
            d.relief = r
        self.change("Stamp settings", fn)

    def relief_preview(self):
        if not self.design.shapes:
            QMessageBox.information(self, "Nothing to show", "Add a shape, some text or a picture first.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            b = self.design.bounds()
            k = max(2.0, min(10.0, 900.0 / max(b[2] - b[0], b[3] - b[1], 1)))
            tool, leather = relief.leather_preview(self.design, k)
        finally:
            QApplication.restoreOverrideCursor()
        dialogs.ReliefPreview(self, tool, leather, relief.settings(self.design)["kind"]).exec()

    def export_relief(self, height_map=False):
        if not self.design.shapes:
            return
        if height_map:
            flt = "Height map, 16-bit (*.png)"
        else:
            flt = "STL for any 3D printer (*.stl);;3MF for PrusaSlicer, Cura, Bambu Studio (*.3mf);;OBJ for Blender (*.obj)"
        path, chosen = QFileDialog.getSaveFileName(self, "Export the stamp or plate",
                                                   os.path.join(home_folder("Exports"), self.design.name), flt)
        if not path:
            return
        ext = "." + chosen.split("*.")[-1].rstrip(")")
        if not path.lower().endswith((".stl", ".3mf", ".obj", ".png")):
            path += ext
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            msg = relief.export(self.design, path, step_mm=self.work.relief_detail.currentData())
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not export", str(e))
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Saved %s: %s" % (path, msg), 12000)
        QMessageBox.information(self, "Saved", "Saved %s\n\n%s\n\nOpen it in your 3D printer's slicer. "
                                "Print the face up, with 0.1 or 0.12 mm layers for fine detail." % (path, msg)
                                if not height_map else "Saved %s\n\n%s" % (path, msg))

    def add_text(self):
        dlg = dialogs.TextDialog(self)
        if not dlg.exec() or not dlg.text.text().strip():
            return
        cols = self.design.colors_used()
        shapes = importers.text_shapes(dlg.text.text().strip(), dlg.font.currentText(), dlg.height.value(),
                                       color=cols[0] if cols else "#1b2a4a", bold=dlg.bold.isChecked())
        hw, hh = self.design.hoop_size()
        for s in shapes:
            x0, y0, x1, y1 = s.geometry.bounds
            s.geometry = affinity.translate(s.geometry, hw / 2 - (x0 + x1) / 2, hh / 2 - (y0 + y1) / 2)
        self.add_shapes(shapes, "Add text")

    def moved(self, dx, dy, ids):
        ids = set(ids)

        def fn(d):
            for s in d.shapes:
                if s.id in ids:
                    s.geometry = affinity.translate(s.geometry, dx, dy)
        self.change("Move", fn)
        self.work.canvas.select_ids(ids)

    def transform_selected(self, kind, amount):
        ids = set(self.work.canvas.selected_ids())
        if not ids:
            return
        sel = [s for s in self.design.shapes if s.id in ids]
        xs0, ys0, xs1, ys1 = zip(*(s.geometry.bounds for s in sel))
        c = ((min(xs0) + max(xs1)) / 2, (min(ys0) + max(ys1)) / 2)

        def fn(d):
            for s in d.shapes:
                if s.id in ids:
                    if kind == "rotate":
                        s.geometry = affinity.rotate(s.geometry, amount, origin=c)
                    else:
                        s.geometry = affinity.scale(s.geometry, amount, amount, origin=c)
                        if s.line_width:
                            s.line_width *= amount
        self.change("Rotate" if kind == "rotate" else "Resize", fn)
        self.work.canvas.select_ids(ids)

    def reorder_selected(self, step):
        ids = set(self.work.canvas.selected_ids())
        if not ids:
            return

        def fn(d):
            order = list(d.shapes)
            idx = [i for i, s in enumerate(order) if s.id in ids]
            for i in (idx if step < 0 else reversed(idx)):
                j = i + step
                if 0 <= j < len(order) and order[j].id not in ids:
                    order[i], order[j] = order[j], order[i]
            d.shapes = order
        self.change("Change sewing order", fn)
        self.work.canvas.select_ids(ids)

    def delete_selected(self):
        ids = set(self.work.canvas.selected_ids())
        if ids:
            self.change("Delete", lambda d: setattr(d, "shapes", [s for s in d.shapes if s.id not in ids]))

    def pick_shape_color(self):
        sel = self.selected_shapes()
        if not sel:
            return
        c = QColorDialog.getColor(QColor(sel[0].color), self, "Thread color")
        if c.isValid():
            self.change_selected("Change color", color=c.name(), pattern=None, material=None)

    def pick_needle_color(self, n):
        old = self.design.needles.get(n)
        if not old:
            return
        c = QColorDialog.getColor(QColor(old), self, "Thread on needle %d" % n)
        if not c.isValid():
            return
        new = c.name()

        def fn(d):
            for s in d.shapes:
                if s.color.lower() == old.lower():
                    s.color = new
            d.needles[n] = new
        self.change("Change needle %d" % n, fn)

    def apply_fix(self, fix):
        msg = []
        self.change("Fix", lambda d: msg.append(checks.apply_fix(d, fix)))
        if fix == "lighten" or self.work.view_st.isChecked():
            self.make_stitches()
        if msg and msg[0]:
            self.statusBar().showMessage(msg[0], 8000)

    # ------------------------------------------------------------ stitches
    def make_stitches(self):
        if not self.design.shapes:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.plan = stitches.plan(self.design)
        finally:
            QApplication.restoreOverrideCursor()
        w = self.work
        w.view_st.setChecked(True)
        w.view_art.setChecked(False)
        self.refresh()
        self.statusBar().showMessage("{:,} stitches, about {} minutes to sew.".format(
            self.plan.stitch_count(), max(1, round(self.plan.minutes()))), 10000)

    def play(self):
        if self.plan is None:
            self.make_stitches()
        if self.plan is not None:
            dialogs.Simulator(self, self.plan, self.design.hoop).exec()

    def export_machine(self):
        if self.plan is None:
            self.make_stitches()
        if self.plan is None:
            return
        problems = checks.check(self.design, self.plan)
        stops = [p for p in problems if p.level == "stop"]
        if stops and not self.locked_plan:
            QMessageBox.warning(self, "Fix this first", "\n".join(p.message for p in stops) +
                                "\n\nUse the Fix buttons in the Check list.")
            return
        home_folder("Exports")
        dlg = dialogs.ExportDialog(self, self.design.name)
        if not dlg.exec():
            return
        target = dlg.target()
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            export.write_machine_file(self.plan, self.design, target)
            done = [target]
            if dlg.sheet.isChecked():
                sheet = os.path.splitext(target)[0] + "-thread-sheet.pdf"
                export.thread_sheet_pdf(self.plan, self.design, sheet)
                done.append(sheet)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Could not save", "The file could not be saved.\n\n%s" % e)
            return
        QMessageBox.information(self, "Saved", "Saved:\n" + "\n".join(done) +
                                "\n\nIf this is a USB stick, eject it safely before unplugging it.")

    def open_threads(self):
        from .threads_dialog import ThreadsDialog
        plan = None
        if self.design and self.design.shapes:
            try:
                plan = stitches.plan(self.design)
            except Exception:  # noqa: BLE001
                plan = None
        dlg = ThreadsDialog(self, plan)
        dlg.exec()
        return dlg

    def export_cut_file(self, path=None, which=None):
        from .. import cutfile
        if which is None:
            has_app = any(sh.stitch == "applique" for sh in self.design.shapes)
            which = "applique" if has_app and QMessageBox.question(
                self, "Cut file", "Cut only the appliqu\u00e9 patches (to cut the fabric before stitching)?") == \
                QMessageBox.Yes else "areas"
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Cutter or laser file", os.path.join(home_folder("Exports"), self.design.name + " cut.svg"),
                "Laser and craft cutters (*.svg);;CAD and laser (*.dxf);;Vinyl and pattern cutters, HP-GL (*.plt)")
            if not path:
                return None
        try:
            path, n = cutfile.write(self.design, path, which, "laser" if path.lower().endswith((".svg", ".dxf")) else "blade")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Cut file", str(e))
            return None
        self.statusBar().showMessage("Saved %s: %d cut lines at true size." % (os.path.basename(path), n), 8000)
        return path

    def _save_as(self, title, name, flt):
        path, _ = QFileDialog.getSaveFileName(self, title, os.path.join(home_folder("Exports"), name), flt)
        return path or None

    def export_laser(self, path=None, mat=None, mode=None):
        from .. import engrave
        if not self.design.shapes:
            return None
        if mat is None:
            from .make_dialogs import LaserDialog
            dlg = LaserDialog(self)
            if not dlg.exec():
                return None
            mat, mode = dlg.values()["mat"], dlg.values()["mode"]
        path = path or self._save_as("Laser file", self.design.name + " laser.gcode", "G-code (*.gcode *.nc)")
        if not path:
            return None
        try:
            info = engrave.write(self.design, path, mode=mode or "engrave", mat=mat)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Laser file", str(e))
            return None
        self.statusBar().showMessage("Saved %s: %.0f x %.0f mm, about %d minutes. Frame it and test on scrap first."
                                     % (os.path.basename(path), info["width"], info["height"],
                                        max(1, round(info["minutes"]))), 12000)
        return path

    def export_cnc(self, path=None, tools=None):
        from .. import cnc
        if not self.design.shapes:
            return None
        if tools is None:
            from .make_dialogs import CncDialog
            dlg = CncDialog(self)
            if not dlg.exec():
                return None
            tools = dlg.values()
        path = path or self._save_as("CNC carving", self.design.name + " carve.nc", "G-code (*.nc *.gcode)")
        if not path:
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            info = cnc.write(self.design, path, **tools)
        except (OSError, ValueError) as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "CNC carving", str(e))
            return None
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Saved %s: stock %.0f x %.0f mm, %.1f mm deep, about %d minutes."
                                     % (os.path.basename(path), info["width"], info["height"], info["depth"],
                                        max(1, round(info["minutes"]))), 12000)
        return path

    def export_mold(self, path=None):
        from .. import molds
        if not self.design.shapes:
            return None
        path = path or self._save_as("Mold", self.design.name + " mold.stl", "STL (*.stl);;3MF (*.3mf)")
        if not path:
            return None
        if not path.lower().endswith((".stl", ".3mf")):
            path += ".stl"
        try:
            info = molds.box_mold(self.design, path, step_mm=self.work.relief_detail.currentData())
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Mold", str(e))
            return None
        msg = ("Saved %s\n\n%.0f x %.0f mm, %.1f mm tall. Mix about %.0f ml of silicone, resin or plaster "
               "(a little extra for spills). Print it in PETG or resin; for chocolate or skin, make a "
               "food-safe silicone mold from a print instead." % (path, info["width"], info["depth"],
                                                                 info["height"], info["ml"]))
        self.statusBar().showMessage(msg.split("\n\n")[1], 12000)
        if self.isVisible():
            QMessageBox.information(self, "Mold", msg)
        return path

    def export_two_part(self, model=None, out_base=None):
        from .. import molds
        if model is None:
            model, _ = QFileDialog.getOpenFileName(self, "3D model or scan to mold", os.path.expanduser("~"),
                                                   "3D files (*.stl *.3mf *.obj *.ply *.glb)")
            if not model:
                return None
        out_base = out_base or os.path.join(home_folder("Exports"), os.path.splitext(os.path.basename(model))[0] + " mold")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            paths = molds.two_part(model, out_base)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Two-part mold", str(e))
            return None
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Saved %s" % ", ".join(os.path.basename(p) for p in paths), 12000)
        return paths

    def export_picture(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save as picture", os.path.join(home_folder("Exports"), self.design.name),
                                              "SVG drawing (*.svg);;PNG picture (*.png)")
        if not path:
            return
        if not path.lower().endswith((".svg", ".png")):
            path += ".svg"
        if path.lower().endswith(".svg"):
            with open(path, "w", encoding="utf-8") as f:
                f.write(export.design_svg(self.design))
        else:
            px = dialogs.choose_picture_size(self)
            if not px:
                return
            hw, hh = self.design.hoop_size()
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                render.design_image(self.design, px_per_mm=render.px_per_mm_for(hw, hh, px)).save(path)
            finally:
                QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Saved %s" % path, 8000)

    def export_stitch_picture(self):
        if self.plan is None:
            self.make_stitches()
        if self.plan is None:
            return
        px = dialogs.choose_picture_size(self)
        if not px:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save a picture of the stitches",
                                              os.path.join(home_folder("Exports"), self.design.name + " stitches.png"),
                                              "PNG picture (*.png);;JPEG picture (*.jpg)")
        if not path:
            return
        if not path.lower().endswith((".png", ".jpg", ".jpeg")):
            path += ".png"
        hw, hh = self.design.hoop_size()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            img = render.stitches_image(self.plan, self.design.hoop, px_per_mm=render.px_per_mm_for(hw, hh, px))
            img.save(path, quality=92) if path.lower().endswith((".jpg", ".jpeg")) else img.save(path)
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage("Saved %s (%d x %d pixels)" % (path, img.width, img.height), 10000)

    # ------------------------------------------------------------ files
    def open_sample(self):
        from ..cli import _data_dir
        path, _ = QFileDialog.getOpenFileName(self, "Open a sample design", _data_dir("samples"), "Samples (*.svg *.hmk)")
        if path:
            self.open_path(path)

    def open_dialog(self):
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open", home_folder("Designs"), OPEN_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path):
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".hmp":
                self.open_pattern(path)
                return
            if ext == ".json":                          # a GarmentCode sewing pattern
                from .. import garmentcode
                pat = garmentcode.import_file(path)
                folder = os.path.join(self.project, "Designs") if self.project else os.path.dirname(path)
                dest = os.path.join(folder, sewing._safe(pat["name"]) + ".hmp")
                k = 2
                while os.path.exists(dest):
                    dest = os.path.join(folder, "%s %d.hmp" % (sewing._safe(pat["name"]), k))
                    k += 1
                sewing.save_pattern(dest, pat)
                self.open_pattern(dest)
                return
            if ext == ".hmk":
                d = Design.load(path)
                self.project = project.project_of(path) or self.project
                self.new_design(d, d.kind if d.kind in ("embroider", "draw", "leather") else "embroider", path)
            elif ext in importers.STITCH_TYPES:
                blocks = importers.load_stitch_file(path)
                d = Design(name=os.path.splitext(os.path.basename(path))[0])
                d.sources.append({"kind": "stitch file", "name": os.path.basename(path)})
                plan = stitches.StitchPlan()
                xs = [x for c, segs in blocks for seg in segs for x, y in seg]
                ys = [y for c, segs in blocks for seg in segs for x, y in seg]
                if not xs:
                    raise ValueError("The file has no stitches.")
                # choose the smallest hoop that holds it, and centre it
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                for k, label, hw, hh in hoops.HOOPS:
                    if w <= hw and h <= hh:
                        d.hoop = k
                        break
                hw, hh = hoops.size(d.hoop)
                dx, dy = hw / 2 - (max(xs) + min(xs)) / 2, hh / 2 - (max(ys) + min(ys)) / 2
                for i, (col, segs) in enumerate(blocks):
                    needle = (i % colors.NEEDLES) + 1
                    b = stitches.Block(color=col, needle=needle)
                    for seg in segs:
                        if b.points:
                            b.points.append((b.points[-1][0], b.points[-1][1], stitches.TRIM))
                        b.points.append((seg[0][0] + dx, seg[0][1] + dy, stitches.JUMP))
                        b.points += [(x + dx, y + dy, stitches.STITCH) for x, y in seg]
                    plan.blocks.append(b)
                    d.needles.setdefault(needle, col)
                needles = dict(d.needles)
                self.new_design(d, "embroider")
                d.needles = needles
                self.plan = plan
                self.locked_plan = True
                self.work.view_st.setChecked(True)
                self.work.view_art.setChecked(False)
                self.refresh()
                self.work.export_btn.setEnabled(True)
                self.work.hint.setText("This is a stitch file. You can play it, or export it for another machine. "
                                       "Its shapes can't be edited.")
            else:
                d = Design(name=os.path.splitext(os.path.basename(path))[0], hoop=QSettings().value("hoop", "5x7"),
                           fabric=QSettings().value("fabric", "cotton"))
                self.new_design(d, "embroider")
                if ext == ".svg":
                    self._add_svg(path)
                    self.work.canvas.select_ids(set())
                else:
                    self.add_picture_path(path)
                self.undo.clear()
                self.dirty = False
                self.refresh()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Could not open", "Fdesigner Studio could not open this file.\n\n%s" % e)

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            prev = render.png_bytes(render.design_image(self.design, px_per_mm=2))
            self.design.save(self.path, preview_png=prev)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Could not save", str(e))
            return False
        self.dirty = False
        self.refresh()
        self.statusBar().showMessage("Saved %s" % self.path, 6000)
        return True

    def save_as(self):
        folder = os.path.join(self.project, "Designs") if self.project else home_folder("Designs")
        path, _ = QFileDialog.getSaveFileName(self, "Save design", os.path.join(folder, self.design.name + ".hmk"),
                                              "Fdesigner Studio design (*.hmk)")
        if not path:
            return False
        if not path.lower().endswith(".hmk"):
            path += ".hmk"
        self.path = path
        return self.save()

    def maybe_save(self):
        if not self.dirty or not self.design.shapes:
            return True
        r = QMessageBox.question(self, "Save changes?", "Save the changes to \u201c%s\u201d?" % self.design.name,
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return bool(self.save())
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        if self.maybe_save():
            e.accept()
        else:
            e.ignore()


def run(path=None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setOrganizationName("Hearthmark")
    app.setApplicationName("Hearthmark")
    app.setApplicationVersion(__version__)
    app.setApplicationDisplayName("Fdesigner Studio")
    app.setDesktopFileName("fdesigner-studio")
    app.setStyleSheet(STYLE)
    icon = "/usr/share/icons/hicolor/scalable/apps/hearthmark.svg"
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    home_folder("Designs")
    win = MainWindow()
    win.show()
    if path:
        win.open_path(path)
    return app.exec()
