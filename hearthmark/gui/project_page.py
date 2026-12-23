"""The project explorer: projects on the left, the project's designs in the middle,
Make everything, Problems and Outputs on the right."""
import os

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListView,
                               QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import export, project

LEVEL = {"stop": "Must fix", "warn": "Look at", "info": "Good to know"}


class ProjectPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.path = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        # ---- left: projects
        left = QVBoxLayout()
        t = QLabel("My projects")
        t.setObjectName("title")
        left.addWidget(t)
        self.projects = QListWidget()
        self.projects.setMinimumWidth(220)
        self.projects.currentRowChanged.connect(self._pick_project)
        left.addWidget(self.projects, 1)
        b = QPushButton("New project...")
        b.setObjectName("primary")
        b.clicked.connect(self.new_project)
        left.addWidget(b)
        outer.addLayout(left, 1)
        # ---- middle: designs
        mid = QVBoxLayout()
        self.title = QLabel("")
        self.title.setObjectName("title")
        mid.addWidget(self.title)
        self.notes = QLabel("")
        self.notes.setObjectName("subtitle")
        self.notes.setWordWrap(True)
        mid.addWidget(self.notes)
        self.designs = QListWidget()
        self.designs.setViewMode(QListView.IconMode)
        self.designs.setIconSize(QSize(150, 150))
        self.designs.setGridSize(QSize(180, 210))
        self.designs.setResizeMode(QListView.Adjust)
        self.designs.setMovement(QListView.Static)
        self.designs.setWordWrap(True)
        self.designs.itemDoubleClicked.connect(lambda it: self.open_design(it.data(Qt.UserRole)))
        mid.addWidget(self.designs, 1)
        row = QHBoxLayout()
        self.design_buttons = []
        for label, key in (("New embroidery", "embroider"), ("New stamp or plate", "leather"),
                           ("New drawing", "draw"), ("New sewing pattern", "sew")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=key: self.win.new_in_project(k))
            row.addWidget(b)
            self.design_buttons.append(b)
        b = QPushButton("Ask AIpparel...")
        b.setToolTip("Experimental: an AI pattern maker (PC with an NVIDIA card). Describe a garment, show a photo, "
                     "or ask for a change to one of your patterns")
        b.clicked.connect(lambda: self.win.open_aipparel())
        row.addWidget(b)
        self.design_buttons.append(b)
        b = QPushButton("From a template...")
        b.setToolTip("Skirts, tops, trousers, drapes, monograms, appliqu\u00e9, tie-backs and leather stamps to start from")
        b.clicked.connect(lambda: self.win.new_from_template())
        row.addWidget(b)
        self.design_buttons.append(b)
        b = QPushButton("Can I sell this?")
        b.setToolTip("Checks every design in the project: fonts, materials, pictures, stitch files, brand names")
        b.clicked.connect(lambda: self.check_licences())
        row.addWidget(b)
        self.design_buttons.append(b)
        b = QPushButton("Portfolio PDF")
        b.setToolTip("One PDF of this project's work: mood board, designs and patterns")
        b.clicked.connect(self.portfolio)
        row.addWidget(b)
        self.design_buttons.append(b)
        b = QPushButton("Mood board")
        b.setToolTip("Pin pictures, color and material swatches, notes and this collection's designs on one board.")
        b.clicked.connect(lambda: self.win.open_moodboard(self.path))
        row.addWidget(b)
        self.design_buttons.append(b)
        for label, fn in (("Add a file...", self.add_file), ("Open", self.open_selected),
                          ("Show the folder", self.show_folder)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
            self.design_buttons.append(b)
        mid.addLayout(row)
        outer.addLayout(mid, 3)
        # ---- right: build, problems, outputs
        right = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Stitch files for"))
        self.machine = QComboBox()
        for key, label, _ext in export.MACHINES:
            self.machine.addItem(label, key)
        self.machine.activated.connect(self._set_machine)
        row.addWidget(self.machine, 1)
        right.addLayout(row)
        self.build_btn = QPushButton("Make everything")
        self.build_btn.setObjectName("primary")
        self.build_btn.setToolTip("Makes every design in this project for its craft: stitch files and thread sheets, "
                                  "stamps as STL and 3MF, drawings as SVG and PNG.")
        self.build_btn.clicked.connect(self.build)
        right.addWidget(self.build_btn)
        self.send_btn = QPushButton("Send the newest outputs to my machines")
        self.send_btn.clicked.connect(self.send_outputs)
        right.addWidget(self.send_btn)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        right.addWidget(self.progress)
        row = QHBoxLayout()
        t = QLabel("Problems")
        t.setObjectName("title")
        row.addWidget(t)
        row.addStretch(1)
        b = QPushButton("Check again")
        b.clicked.connect(self.check)
        row.addWidget(b)
        right.addLayout(row)
        self.problems = QTreeWidget()
        self.problems.setHeaderHidden(True)
        self.problems.setWordWrap(True)
        self.problems.itemDoubleClicked.connect(self._problem_clicked)
        right.addWidget(self.problems, 2)
        t = QLabel("Made so far")
        t.setObjectName("title")
        right.addWidget(t)
        self.outputs = QListWidget()
        self.outputs.itemDoubleClicked.connect(
            lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(Qt.UserRole))))
        right.addWidget(self.outputs, 1)
        hint = QLabel("Double-click a problem to open its design, or a folder to open it.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        right.addWidget(hint)
        outer.addLayout(right, 2)

    # ------------------------------------------------------------ projects
    def reload(self, select=None):
        select = select or self.path
        self.projects.blockSignals(True)
        self.projects.clear()
        row = -1
        for i, p in enumerate(project.list_projects()):
            it = QListWidgetItem(project.info(p)["name"])
            it.setData(Qt.UserRole, p)
            self.projects.addItem(it)
            if select and os.path.samefile(p, select):
                row = i
        self.projects.blockSignals(False)
        if row < 0 and self.projects.count():
            row = 0
        self.projects.setCurrentRow(row)
        self._pick_project(row)

    def _pick_project(self, row):
        it = self.projects.item(row) if row >= 0 else None
        self.path = it.data(Qt.UserRole) if it else None
        self.win.project = self.path
        for b in self.design_buttons + [self.build_btn, self.machine, self.send_btn]:
            b.setEnabled(bool(self.path))
        if not self.path:
            self.title.setText("No projects yet")
            self.notes.setText("A project keeps one job together: its designs, pictures and everything made from "
                               "them. Press \u201cNew project\u201d to start one.")
            self.designs.clear()
            self.problems.clear()
            self.outputs.clear()
            return
        inf = project.info(self.path)
        self.title.setText(inf["name"])
        self.notes.setText(inf.get("notes") or "Double-click a design to open it.")
        self.machine.setCurrentIndex(max(0, self.machine.findData(inf.get("machine", "dst"))))
        self.fill_designs()
        self.fill_outputs()
        self.check()

    def new_project(self):
        name, ok = QInputDialog.getText(self, "New project", "Name for the project (for example: Burgundy drapes):")
        if not ok or not name.strip():
            return
        notes, _ = QInputDialog.getText(self, "New project", "A short note about it (optional):")
        try:
            p = project.create(name, notes.strip())
        except FileExistsError as e:
            QMessageBox.information(self, "New project", str(e))
            return
        self.reload(p)

    def _set_machine(self, i):
        if self.path:
            inf = project.info(self.path)
            inf["machine"] = self.machine.itemData(i)
            project.write_info(self.path, inf)

    # ------------------------------------------------------------ designs
    def fill_designs(self):
        self.designs.clear()
        for f in project.designs(self.path):
            pm = QPixmap()
            data = project.preview(f)
            if data:
                pm.loadFromData(data)
            if pm.isNull():
                pm = QPixmap(150, 150)
                pm.fill(Qt.white)
            it = QListWidgetItem(QIcon(pm.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)),
                                 os.path.splitext(os.path.basename(f))[0])
            it.setData(Qt.UserRole, f)
            self.designs.addItem(it)
        for f in project.patterns(self.path):
            pm = QPixmap()
            data = project.pattern_preview(f)
            if data:
                pm.loadFromData(data)
            if pm.isNull():
                pm = QPixmap(150, 150)
                pm.fill(Qt.white)
            it = QListWidgetItem(QIcon(pm.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)),
                                 "Pattern: " + os.path.splitext(os.path.basename(f))[0])
            it.setData(Qt.UserRole, f)
            self.designs.addItem(it)
        for f in project.pictures(self.path):
            it = QListWidgetItem(QIcon(QPixmap(f).scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)),
                                 "Picture: " + os.path.basename(f))
            it.setData(Qt.UserRole, f)
            self.designs.addItem(it)

    def open_selected(self):
        it = self.designs.currentItem()
        if it:
            self.open_design(it.data(Qt.UserRole))

    def open_design(self, path):
        if path.lower().endswith((".hmk", ".hmp")):
            self.win.open_path(path)
        else:
            self.win.new_in_project("draw", picture=path)

    def add_file(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add to the project", os.path.expanduser("~"),
            "Designs and pictures (*.hmk *.hmp *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp *.svg)")
        for p in paths:
            project.add_file(self.path, p)
        if paths:
            self.fill_designs()
            self.check()

    def show_folder(self):
        if self.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))

    # ------------------------------------------------------------ check and build
    def _progress(self, i, n, name):
        self.progress.setVisible(True)
        self.progress.setRange(0, max(1, n))
        self.progress.setValue(i)
        self.progress.setFormat("%s (%d of %d)" % (name, i + 1, n))
        QApplication.processEvents()

    def check(self):
        if not self.path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            items = project.check_all(self.path, self._progress)
        finally:
            QApplication.restoreOverrideCursor()
            self.progress.setVisible(False)
        self.show_items(items)

    def show_items(self, items):
        self.problems.clear()
        total = 0
        for it in items:
            shown = [p for p in it.problems if p.level != "info"]
            top = QTreeWidgetItem(["%s  (%s)" % (it.name, project.KIND_NAMES.get(it.kind, it.kind))])
            top.setData(0, Qt.UserRole, it.path)
            if it.error:
                c = QTreeWidgetItem(["Not made: " + it.error.replace("Not made: ", "")])
                c.setData(0, Qt.UserRole, it.path)
                top.addChild(c)
            for p in shown:
                c = QTreeWidgetItem(["%s: %s" % (LEVEL[p.level], p.message)])
                c.setData(0, Qt.UserRole, it.path)
                c.setToolTip(0, p.message)
                top.addChild(c)
                total += 1
            if not shown and not it.error:
                top.addChild(QTreeWidgetItem(["No problems."]))
            self.problems.addTopLevelItem(top)
            top.setExpanded(bool(shown) or bool(it.error))
        return total

    def _problem_clicked(self, item, col):
        p = item.data(0, Qt.UserRole)
        if p:
            self.open_design(p)

    def fill_outputs(self):
        self.outputs.clear()
        for run in project.output_runs(self.path):
            n = len([f for f in os.listdir(run) if f != "report.txt"])
            it = QListWidgetItem("%s  (%d files)" % (os.path.basename(run), n))
            it.setData(Qt.UserRole, run)
            self.outputs.addItem(it)

    def send_outputs(self):
        from .. import devices
        from .machines_dialog import SendDialog
        runs = project.output_runs(self.path) if self.path else []
        if not runs:
            QMessageBox.information(self, "Send", "Press Make everything first.")
            return
        files = [os.path.join(runs[0], f) for f in sorted(os.listdir(runs[0]))]
        stitch = [f for f in files if f.lower().endswith(export.MACHINE_EXTS)]
        models = [f for f in files if f.lower().endswith(".stl")]
        done = []
        for kind, group, what in (("embroidery", stitch, "%d stitch files"), ("printer", models, "%d models")):
            if not group:
                continue
            dlg = SendDialog(self, kind, what % len(group))
            dlg.start.setChecked(False)
            dlg.start.setVisible(False)          # several files: start them on the machine itself
            if not dlg.exec():
                continue
            m = dlg.machine()
            for f in group:
                try:
                    done.append(devices.send(m, f))
                except Exception as e:  # noqa: BLE001
                    done.append("%s: not sent (%s)" % (os.path.basename(f), e))
        if done:
            QMessageBox.information(self, "Send", "\n".join(done))

    def build(self):
        if not self.path:
            return
        if not project.designs(self.path):
            QMessageBox.information(self, "Make everything", "This project has no designs yet.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            run, items = project.build(self.path, self._progress)
        finally:
            QApplication.restoreOverrideCursor()
            self.progress.setVisible(False)
        self.show_items(items)
        self.fill_outputs()
        made = sum(len(i.files) for i in items)
        missed = [i.name for i in items if i.error]
        msg = "Made %d files from %d designs.\n\nThey are in:\n%s" % (made, len(items) - len(missed), run)
        if missed:
            msg += "\n\nNot made: %s. See the Problems list." % ", ".join(missed)
        self.last_run = run
        QMessageBox.information(self, "Make everything", msg)

    def portfolio(self, path=None):
        from PySide6.QtWidgets import QApplication, QMessageBox
        from .. import portfolio
        path = path or os.path.join(self.path, "Outputs", os.path.basename(self.path) + " portfolio.pdf")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = portfolio.make_pdf(self.path, path)
        finally:
            QApplication.restoreOverrideCursor()
        if self.isVisible():
            QMessageBox.information(self, "Portfolio", "Saved %s (%d pages)." % (path, n))
        return path

    def check_licences(self):
        from PySide6.QtWidgets import QMessageBox
        from .. import licensing
        rows = licensing.check_project(self.path)
        if self.isVisible():
            mark = {licensing.OK: "\u2714", licensing.CHECK: "\u26a0", licensing.STOP: "\u2716"}
            QMessageBox.information(self, "Can I sell this?", ("\n\n".join("%s %s" % (mark[l], t) for l, t in rows)
                                                               or "No designs yet.") + "\n\nA reminder, not legal advice.")
        return rows
