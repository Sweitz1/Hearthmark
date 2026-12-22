"""Seed patterns: grow a pattern, pick the child you like, keep going, and save favorites."""
import os
import random

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSlider, QVBoxLayout)

from .. import patterns, render


def pixmap(recipe, size):
    im = patterns.image(recipe, size)
    data = im.tobytes("raw", "RGB")
    q = QImage(data, im.width, im.height, im.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(q)


class PatternDialog(QDialog):
    """Left: pattern books. Middle: the chosen pattern. Right: twelve children to pick from."""

    def __init__(self, parent, embroidery=True, can_apply=True):
        super().__init__(parent)
        self.setWindowTitle("Seed patterns")
        self.rng = random.Random()
        self.current = patterns.random_recipe(self.rng)
        self.history = []
        self.kids = []
        outer = QHBoxLayout(self)
        # ---- books
        left = QVBoxLayout()
        left.addWidget(QLabel("Pattern book"))
        self.book = QComboBox()
        self.book.currentIndexChanged.connect(self._load_book)
        left.addWidget(self.book)
        self.saved = QListWidget()
        self.saved.setIconSize(QSize(48, 48))
        self.saved.itemClicked.connect(lambda it: self.choose(it.data(Qt.UserRole), keep_history=True))
        left.addWidget(self.saved, 1)
        row = QHBoxLayout()
        nb = QPushButton("New book")
        nb.clicked.connect(self._new_book)
        row.addWidget(nb)
        rm = QPushButton("Remove")
        rm.clicked.connect(self._remove_saved)
        row.addWidget(rm)
        left.addLayout(row)
        outer.addLayout(left)
        # ---- current
        mid = QVBoxLayout()
        t = QLabel("Your pattern")
        t.setObjectName("title")
        mid.addWidget(t)
        self.big = QLabel()
        self.big.setFixedSize(300, 300)
        mid.addWidget(self.big)
        self.name = QLabel()
        self.name.setObjectName("subtitle")
        mid.addWidget(self.name)
        more = QPushButton("Grow more like this")
        more.setObjectName("primary")
        more.clicked.connect(self.grow)
        mid.addWidget(more)
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Small changes"))
        self.strength = QSlider(Qt.Horizontal)
        self.strength.setRange(5, 100)
        self.strength.setValue(45)
        r2.addWidget(self.strength)
        r2.addWidget(QLabel("Big changes"))
        mid.addLayout(r2)
        r3 = QHBoxLayout()
        rnd = QPushButton("Surprise me (all new)")
        rnd.clicked.connect(self.surprise)
        r3.addWidget(rnd)
        self.back_btn = QPushButton("Back")
        self.back_btn.clicked.connect(self.back)
        r3.addWidget(self.back_btn)
        mid.addLayout(r3)
        r4 = QHBoxLayout()
        sv = QPushButton("Save to book")
        sv.clicked.connect(self._save)
        r4.addWidget(sv)
        cp = QPushButton("Copy code")
        cp.clicked.connect(lambda: QApplication.clipboard().setText(patterns.code(self.current)))
        r4.addWidget(cp)
        ps = QPushButton("Paste code")
        ps.clicked.connect(self._paste)
        r4.addWidget(ps)
        mid.addLayout(r4)
        pic = QPushButton("Save as picture or height map...")
        pic.clicked.connect(self._save_picture)
        mid.addWidget(pic)
        mid.addStretch(1)
        r5 = QHBoxLayout()
        r5.addWidget(QLabel("Tile size"))
        self.tile = QDoubleSpinBox()
        self.tile.setRange(3, 300)
        self.tile.setValue(25)
        self.tile.setSuffix(" mm")
        r5.addWidget(self.tile)
        mid.addLayout(r5)
        self.apply_btn = QPushButton("Turn selected shapes into this pattern's stitch areas" if embroidery
                                     else "Fill the selected shapes with it")
        self.apply_btn.setObjectName("primary")
        self.apply_btn.setEnabled(can_apply)
        self.apply_btn.clicked.connect(self.accept)
        mid.addWidget(self.apply_btn)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        mid.addWidget(close)
        outer.addLayout(mid)
        # ---- children
        right = QVBoxLayout()
        right.addWidget(QLabel("Pick the one you like best:"))
        grid = QGridLayout()
        self.kid_btns = []
        for i in range(12):
            b = QPushButton()
            b.setFixedSize(QSize(132, 132))
            b.setIconSize(QSize(120, 120))
            b.clicked.connect(lambda _=False, k=i: self.pick(k))
            grid.addWidget(b, i // 3, i % 3)
            self.kid_btns.append(b)
        right.addLayout(grid)
        right.addStretch(1)
        outer.addLayout(right)
        self._fill_books()
        self.grow()
        self.resize(1180, 720)

    # ---- breeding
    def show_current(self):
        self.big.setPixmap(pixmap(self.current, 300))
        self.name.setText(patterns.describe(self.current))
        self.back_btn.setEnabled(bool(self.history))

    def grow(self):
        self.kids = patterns.children(self.current, 12, self.strength.value() / 100.0, self.rng.random())
        self._show_kids()
        self.show_current()

    def surprise(self):
        self.history.append(self.current)
        self.current = patterns.random_recipe(self.rng)
        self.kids = [patterns.random_recipe(self.rng) for _ in range(12)]
        self._show_kids()
        self.show_current()

    def _show_kids(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for b, r in zip(self.kid_btns, self.kids):
                b.setIcon(QIcon(pixmap(r, 120)))
                b.setToolTip(patterns.describe(r))
        finally:
            QApplication.restoreOverrideCursor()

    def pick(self, i):
        self.choose(self.kids[i], keep_history=True)

    def choose(self, recipe, keep_history=True):
        if keep_history:
            self.history.append(self.current)
        self.current = recipe
        self.grow()

    def back(self):
        if self.history:
            self.current = self.history.pop()
            self.grow()

    # ---- books
    def _fill_books(self, select=None):
        self.book.blockSignals(True)
        self.book.clear()
        for p in patterns.list_books():
            self.book.addItem(os.path.splitext(os.path.basename(p))[0], p)
        if select:
            self.book.setCurrentIndex(max(0, self.book.findData(select)))
        self.book.blockSignals(False)
        self._load_book()

    def _load_book(self, *a):
        self.saved.clear()
        path = self.book.currentData()
        if not path:
            return
        try:
            entries = patterns.load_book(path)
        except Exception:  # noqa: BLE001
            entries = []
        for e in entries:
            it = QListWidgetItem(QIcon(pixmap(e["recipe"], 48)), e.get("name", "Pattern"))
            it.setData(Qt.UserRole, e["recipe"])
            self.saved.addItem(it)

    def _new_book(self):
        name, ok = QInputDialog.getText(self, "New pattern book", "Name for the new book:")
        name = "".join(c for c in name if c not in '/\\:*?"<>|').strip()
        if ok and name:
            path = os.path.join(patterns.books_folder(), name + ".json")
            if not os.path.exists(path):
                patterns.save_book(path, [])
            self._fill_books(path)

    def _save(self):
        path = self.book.currentData()
        if not path:
            return
        name, ok = QInputDialog.getText(self, "Save to book", "Name for this pattern:", text=patterns.describe(self.current))
        if ok and name.strip():
            patterns.add_to_book(path, name.strip(), self.current)
            self._load_book()

    def _remove_saved(self):
        path, row = self.book.currentData(), self.saved.currentRow()
        if not path or row < 0:
            return
        entries = patterns.load_book(path)
        name = entries[row].get("name", "this pattern")
        if QMessageBox.question(self, "Remove", "Remove \u201c%s\u201d from the book?" % name) == QMessageBox.Yes:
            del entries[row]
            patterns.save_book(path, entries)
            self._load_book()

    def _paste(self):
        try:
            self.choose(patterns.from_code(QApplication.clipboard().text()))
        except Exception:  # noqa: BLE001
            QMessageBox.information(self, "Paste code", "The clipboard doesn't hold a Fdesigner Studio pattern code.")

    def _save_picture(self):
        from .dialogs import choose_picture_size
        path, flt = QFileDialog.getSaveFileName(
            self, "Save pattern", os.path.join(__import__("hearthmark.paths", fromlist=["x"]).sub("Exports"), patterns.describe(self.current)),
            "Color picture, one tile (*.png);;Height map, 16-bit, one tile (*.png)")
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
                patterns.height_image(self.current, px).save(path)
            else:
                patterns.image(self.current, px).save(path)
        finally:
            QApplication.restoreOverrideCursor()

    def result_recipe(self):
        return self.current, self.tile.value()
