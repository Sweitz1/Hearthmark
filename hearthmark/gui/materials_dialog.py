"""Materials library: browse realistic surfaces (built in, downloaded, or from free online libraries)."""
import os
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                               QMessageBox, QProgressBar, QPushButton, QVBoxLayout)

from .. import materials

LIBRARIES = [("builtin", "Built-in (works offline)"), ("local", "My materials (downloaded)"),
             ("ambientcg", "ambientCG (free CC0, online)"), ("polyhaven", "Poly Haven (free CC0, online)")]
QUALITY = [("1K-JPG", "1K (1024 px, quick)"), ("2K-JPG", "2K (2048 px)"), ("4K-JPG", "4K (4096 px)"),
           ("8K-JPG", "8K (8192 px, big download)")]


def to_pixmap(img):
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    return QPixmap.fromImage(QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888).copy())


class MaterialDialog(QDialog):
    """Left: library, search and a grid of materials. Right: a lit preview and what to do with it."""

    def __init__(self, parent, embroidery=True, can_apply=True):
        super().__init__(parent)
        self.setWindowTitle("Materials")
        self.resize(1100, 720)
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.jobs = []                 # (future, callback) checked by a timer, so Qt is only touched here
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(80)
        self.items = []
        self.item = None
        self.maps = None               # (color PIL, height PIL or None, gloss) of the chosen material
        self.action = None
        self.generation = 0
        outer = QHBoxLayout(self)
        # ---- left: browse
        left = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Library"))
        self.library = QComboBox()
        for key, label in LIBRARIES:
            self.library.addItem(label, key)
        self.library.setCurrentIndex(int(QSettings().value("material_library", 0)))
        self.library.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.library, 1)
        left.addLayout(row)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search, for example: leather, velvet, brass, oak")
        self.search.returnPressed.connect(self.refresh)
        row.addWidget(self.search, 1)
        go = QPushButton("Search")
        go.clicked.connect(self.refresh)
        row.addWidget(go)
        left.addLayout(row)
        row = QHBoxLayout()
        self.category = ""
        for cat in ["All"] + materials.CATEGORIES:
            b = QPushButton(cat)
            b.setCheckable(True)
            b.setChecked(cat == "All")
            b.clicked.connect(lambda _=False, c=cat: self.set_category(c))
            row.addWidget(b)
            setattr(self, "cat_" + cat, b)
        left.addLayout(row)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(128, 128))
        self.grid.setGridSize(QSize(150, 170))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setWordWrap(True)
        self.grid.currentRowChanged.connect(self.choose)
        left.addWidget(self.grid, 1)
        self.status = QLabel("")
        self.status.setObjectName("subtitle")
        self.status.setWordWrap(True)
        left.addWidget(self.status)
        outer.addLayout(left, 3)
        # ---- right: preview and actions
        right = QVBoxLayout()
        self.preview = QLabel("Pick a material")
        self.preview.setFixedSize(320, 320)
        self.preview.setAlignment(Qt.AlignCenter)
        right.addWidget(self.preview)
        self.name = QLabel("")
        self.name.setObjectName("title")
        self.name.setWordWrap(True)
        right.addWidget(self.name)
        self.credit = QLabel("")
        self.credit.setObjectName("subtitle")
        self.credit.setWordWrap(True)
        self.credit.setOpenExternalLinks(True)
        right.addWidget(self.credit)
        self.lit = QCheckBox("Show with light and shadow")
        self.lit.setChecked(True)
        self.lit.toggled.connect(self.show_preview)
        right.addWidget(self.lit)
        row = QHBoxLayout()
        row.addWidget(QLabel("Download size"))
        self.quality = QComboBox()
        for key, label in QUALITY:
            self.quality.addItem(label, key)
        self.quality.setCurrentIndex(int(QSettings().value("material_quality", 1)))
        row.addWidget(self.quality, 1)
        right.addLayout(row)
        self.download_btn = QPushButton("Download to My materials")
        self.download_btn.clicked.connect(self.download)
        right.addWidget(self.download_btn)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        right.addWidget(self.progress)
        row = QHBoxLayout()
        row.addWidget(QLabel("One tile is"))
        self.tile = QDoubleSpinBox()
        self.tile.setRange(5, 300)
        self.tile.setValue(40)
        self.tile.setSuffix(" mm")
        row.addWidget(self.tile)
        row.addWidget(QLabel("across"))
        row.addStretch(1)
        right.addLayout(row)
        self.apply_btn = QPushButton("Turn selected shapes into stitch areas of this material" if embroidery
                                     else "Fill the selected shapes with it")
        self.apply_btn.setObjectName("primary")
        self.apply_btn.setToolTip("" if can_apply else "Select one or more filled shapes first.")
        self.can_apply = can_apply
        self.apply_btn.clicked.connect(lambda: self._finish("fill"))
        right.addWidget(self.apply_btn)
        self.trace_btn = QPushButton("Use it as the picture to trace over")
        self.trace_btn.clicked.connect(lambda: self._finish("trace"))
        right.addWidget(self.trace_btn)
        self.save_btn = QPushButton("Save as picture or height map...")
        self.save_btn.clicked.connect(self.save_picture)
        right.addWidget(self.save_btn)
        right.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        right.addWidget(close)
        outer.addLayout(right, 2)
        self._update_buttons()
        self.refresh()

    # ------------------------------------------------------------ background jobs
    def _run(self, fn, done, *args):
        self.jobs.append((self.pool.submit(fn, *args), done))

    def _poll(self):
        keep = []
        for fut, done in self.jobs:
            if fut.done():
                try:
                    done(fut.result(), None)
                except Exception as e:  # noqa: BLE001
                    done(None, e)
            else:
                keep.append((fut, done))
        self.jobs = keep

    def done(self, r):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        QSettings().setValue("material_library", self.library.currentIndex())
        QSettings().setValue("material_quality", self.quality.currentIndex())
        super().done(r)

    # ------------------------------------------------------------ browsing
    def source(self):
        return self.library.currentData()

    def set_category(self, cat):
        for c in ["All"] + materials.CATEGORIES:
            getattr(self, "cat_" + c).setChecked(c == cat)
        self.category = "" if cat == "All" else cat
        self.refresh()

    def refresh(self, *a):
        self.generation += 1
        gen = self.generation
        self.grid.clear()
        self.items = []
        src, text, cat = self.source(), self.search.text().strip(), self.category
        if src in ("builtin", "local"):
            found = materials.builtin_list() if src == "builtin" else materials.local_list()
            words = text.lower().split()
            found = [m for m in found if (not cat or (m.get("category") or "").lower() == cat.lower()
                                          or cat.lower() in (m.get("name") or "").lower())
                     and all(w in ((m.get("name") or "") + " " + (m.get("category") or "")).lower() for w in words)]
            self._show_found(found, gen)
            if src == "local" and not found:
                self.status.setText("No downloaded materials yet. Pick ambientCG or Poly Haven, choose one, "
                                    "and press Download. Downloads are kept in %s." % materials.folder())
            return
        self.status.setText("Searching %s..." % self.library.currentText())
        self._run(materials.search, lambda r, e: self._searched(r, e, gen), src, text, cat)

    def _searched(self, found, err, gen):
        if gen != self.generation:
            return
        if err is not None:
            self.status.setText("Could not reach the online library. Check the internet connection, "
                                "or use the built-in materials.\n(%s)" % err)
            return
        self._show_found(found, gen)

    def _show_found(self, found, gen):
        self.items = found
        self.status.setText("%d materials" % len(found) if found else "Nothing found. Try another word.")
        blank = QPixmap(128, 128)
        blank.fill(Qt.lightGray)
        for i, m in enumerate(found):
            it = QListWidgetItem(QIcon(blank), m.get("name") or m.get("id"))
            self.grid.addItem(it)
            self._run(self._thumb, lambda r, e, i=i: self._got_thumb(r, e, i, gen), m)

    @staticmethod
    def _thumb(m):
        if m.get("source") == "builtin" and not m.get("local"):
            return materials.builtin_preview(m["id"], 128)
        if m.get("local"):
            c, h, g = materials.open_item(m, 256)
            return materials.lit_image(c, h, g).resize((128, 128))
        return materials.thumbnail(m["thumb"]).resize((128, 128)) if m.get("thumb") else None

    def _got_thumb(self, img, err, i, gen):
        if gen != self.generation or img is None or i >= self.grid.count():
            return
        self.grid.item(i).setIcon(QIcon(to_pixmap(img)))

    # ------------------------------------------------------------ the chosen material
    def choose(self, row):
        self.maps = None
        self.item = self.items[row] if 0 <= row < len(self.items) else None
        self._update_buttons()
        if not self.item:
            return
        m = self.item
        self.name.setText(m.get("name") or m.get("id"))
        credit = m.get("credit")
        site = materials.SOURCES.get(m.get("source"), {}).get("site")
        text = "License: %s" % (m.get("license") or "")
        if credit:
            text += "<br>From: <a href='%s'>%s</a>" % (site or "", credit) if site else "<br>From: %s" % credit
        self.credit.setText(text)
        if m.get("source") == "builtin" or m.get("local"):
            self.preview.setText("Drawing the material...")
            self._run(materials.open_item, lambda r, e, m=m: self._got_maps(r, e, m), m, 1024)
        else:
            self.preview.setText("Loading preview...")
            local = self._already_downloaded(m)
            if local:
                self.item = local
                self._update_buttons()
                self._run(materials.open_item, lambda r, e, m=local: self._got_maps(r, e, m), local, 1024)
            elif m.get("thumb"):
                self._run(materials.thumbnail, lambda r, e, m=m: self._got_thumb_big(r, e, m), m["thumb"])

    @staticmethod
    def _already_downloaded(m):
        for d in materials.local_list():
            if d.get("source") == m.get("source") and d.get("id") == m.get("id"):
                return d
        return None

    def _got_thumb_big(self, img, err, m):
        if m is not self.item:
            return
        if img is None:
            self.preview.setText("No preview")
            return
        self.preview.setPixmap(to_pixmap(img.resize((320, 320))))

    def _got_maps(self, maps, err, m):
        if m is not self.item:
            return
        if err is not None:
            self.preview.setText("Could not open this material.\n%s" % err)
            return
        self.maps = maps
        self._update_buttons()
        self.show_preview()

    def show_preview(self, *a):
        if not self.maps:
            return
        c, h, g = self.maps
        img = materials.lit_image(c, h, g) if self.lit.isChecked() else c
        self.preview.setPixmap(to_pixmap(img.resize((320, 320))))

    def _update_buttons(self):
        m = self.item
        online = bool(m) and m.get("source") in materials.SOURCES and not m.get("local")
        self.download_btn.setVisible(online)
        self.quality.setEnabled(online)
        ready = self.maps is not None
        self.apply_btn.setEnabled(ready and self.can_apply)
        self.trace_btn.setEnabled(ready)
        self.save_btn.setEnabled(ready)

    def download(self):
        m = self.item
        if not m:
            return
        size = self.quality.currentData()
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.download_btn.setEnabled(False)
        self.got = [0, 0]

        def prog(got, total):
            self.got = [got, total]
        tick = QTimer(self)
        tick.timeout.connect(lambda: self._show_progress())
        tick.start(150)
        self._tick = tick
        self._run(materials.download, lambda r, e, m=m: self._downloaded(r, e, m), dict(m, category=self.category),
                  size, prog)

    def _show_progress(self):
        got, total = self.got
        if total:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(got * 100 / total))
        else:
            self.progress.setRange(0, 0)

    def _downloaded(self, path, err, m):
        self._tick.stop()
        self.progress.setVisible(False)
        self.download_btn.setEnabled(True)
        if err is not None:
            QMessageBox.warning(self, "Download failed", "The material could not be downloaded.\n\n%s" % err)
            return
        local = self._already_downloaded(m) or dict(m, local=path)
        self.status.setText("Saved to My materials: %s" % path)
        if m is self.item:
            self.item = local
            self._update_buttons()
            self._run(materials.open_item, lambda r, e, m=local: self._got_maps(r, e, m), local, 1024)

    def save_picture(self):
        from .dialogs import choose_picture_size
        m = self.item
        name = (m.get("name") or m.get("id") or "material").replace("/", "-")
        path, flt = QFileDialog.getSaveFileName(
            self, "Save material", os.path.join(__import__("hearthmark.paths", fromlist=["x"]).sub("Exports"), name),
            "Color picture with light and shadow (*.png);;Color picture, flat (*.png);;Height map, 16-bit (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        px = choose_picture_size(self)
        if not px:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if flt.startswith("Height"):
                materials.height_16bit(m, px).save(path)
            else:
                c, h, g = materials.open_item(m, px)
                (materials.lit_image(c, h, g) if "light" in flt else c).save(path)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Could not save", str(e))
            return
        QApplication.restoreOverrideCursor()

    def _finish(self, action):
        if self.maps is None:
            return
        self.action = action
        self.accept()

    def result_material(self):
        """(action, info dict, JPEG tile bytes for the design, tile size in mm, lit full picture for tracing)."""
        c, h, g = self.maps
        m = self.item
        tile = materials.tile_bytes(c, h, max_px=1024, lit=self.lit.isChecked(), gloss=g)
        info = {"name": m.get("name") or m.get("id"), "credit": m.get("credit") or "",
                "license": m.get("license") or ""}
        img = materials.lit_image(c, h, g) if self.lit.isChecked() else c
        return self.action, info, tile, self.tile.value(), img
