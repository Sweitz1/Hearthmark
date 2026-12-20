"""The mood board of a project: drag pictures in, pin swatches and notes, move and resize them."""
import io
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QColorDialog, QFileDialog, QGraphicsItem, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from .. import colors, materials, moodboard, project

GRIP = 18


class BoardItem(QGraphicsRectItem):
    def __init__(self, page, data):
        super().__init__(0, 0, data["w"], data["h"])
        self.page, self.data = page, data
        self.setPos(data["x"], data["y"])
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setAcceptHoverEvents(True)
        self.pix = None
        self.resizing = False
        self._load()

    def _load(self):
        d, t = self.data, self.data["type"]
        p = self.page.path
        if t == "picture":
            self.pix = QPixmap(moodboard.resolve(p, d["path"]))
        elif t == "design":
            data = project.preview(moodboard.resolve(p, d["path"]))
            if data:
                self.pix = QPixmap()
                self.pix.loadFromData(data)
        elif t == "material":
            from .studio import to_pixmap
            from PIL import Image
            try:
                rgb, hh, g = materials.builtin_maps(d["material"], 256)
                self.pix = to_pixmap(Image.fromarray(materials.shade(rgb, hh, gloss=g), "RGB"))
            except (KeyError, ValueError):
                self.pix = None     # material no longer in the library: shows as an empty frame

    def paint(self, painter, option, widget=None):
        r = self.rect()
        t = self.data["type"]
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        if t == "swatch":
            painter.fillRect(r, QColor(self.data["color"]))
        elif t == "note":
            painter.fillRect(r, QColor("#fff6d6"))
            painter.setPen(QColor("#d6c496"))
            painter.drawRect(r)
            painter.setPen(QColor("#2b2520"))
            f = QFont()
            f.setPointSize(13)
            painter.setFont(f)
            painter.drawText(r.adjusted(12, 10, -12, -10), Qt.TextWordWrap, self.data.get("text", ""))
        elif self.pix is not None and not self.pix.isNull():
            if t == "design":
                painter.fillRect(r, QColor("#ffffff"))
                pm = self.pix.scaled(int(r.width()), int(r.height()), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                painter.drawPixmap(int((r.width() - pm.width()) / 2), int((r.height() - pm.height()) / 2), pm)
            else:
                painter.drawPixmap(r.toRect(), self.pix)
        else:
            painter.fillRect(r, QColor("#eeeeee"))
        if t in ("swatch", "material", "design"):
            label = {"swatch": "%s  %s" % (colors.thread_name(self.data.get("color", "#000")), self.data.get("color")),
                     "material": self.data.get("name", ""),
                     "design": os.path.splitext(os.path.basename(self.data.get("path", "")))[0]}[t]
            band = QRectF(r.left(), r.bottom() - 26, r.width(), 26)
            painter.fillRect(band, QColor(255, 255, 255, 230))
            painter.setPen(QColor("#2b2520"))
            painter.drawText(band.adjusted(8, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
        if self.isSelected():
            painter.setPen(QPen(QColor("#8c6d2c"), 2, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(r)
            painter.fillRect(QRectF(r.right() - GRIP, r.bottom() - GRIP, GRIP, GRIP), QColor("#8c6d2c"))

    def _on_grip(self, pos):
        r = self.rect()
        return pos.x() > r.right() - GRIP and pos.y() > r.bottom() - GRIP

    def hoverMoveEvent(self, e):
        self.setCursor(Qt.SizeFDiagCursor if self._on_grip(e.pos()) else Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        if self._on_grip(e.pos()):
            self.resizing = True
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.resizing:
            w, h = max(40, e.pos().x()), max(40, e.pos().y())
            if self.data["type"] in ("picture", "design", "material") and not (e.modifiers() & Qt.ShiftModifier):
                k = self.data["h"] / max(1, self.data["w"])
                h = w * k                     # keep the picture's shape (hold Shift to stretch)
            self.prepareGeometryChange()
            self.setRect(0, 0, w, h)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.resizing = False
        super().mouseReleaseEvent(e)
        self.page.item_changed(self)

    def mouseDoubleClickEvent(self, e):
        if self.data["type"] == "note":
            text, ok = QInputDialog.getMultiLineText(self.page, "Note", "Note:", self.data.get("text", ""))
            if ok:
                self.data["text"] = text
                self.update()
                self.page.item_changed(self)
        elif self.data["type"] == "design":
            self.page.win.open_path(moodboard.resolve(self.page.path, self.data["path"]))


class BoardView(QGraphicsView):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setAcceptDrops(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        p = self.mapToScene(e.position().toPoint())
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.page.add_pictures(files, p.x(), p.y())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fitInView(QRectF(0, 0, moodboard.BOARD_W, moodboard.BOARD_H), Qt.KeepAspectRatio)


class MoodBoardPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.path = None
        self.board = None
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        back = QPushButton("Back to the project")
        back.clicked.connect(win.go_project)
        top.addWidget(back)
        self.title = QLabel("")
        self.title.setObjectName("title")
        top.addWidget(self.title, 1)
        for label, fn in (("Add pictures...", self.pick_pictures), ("Color swatch...", self.add_swatch),
                          ("Material swatch...", self.add_material), ("Note", self.add_note),
                          ("Pin the collection's designs", self.add_designs), ("Remove", self.remove),
                          ("Save as picture or PDF...", self.export)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            top.addWidget(b)
        lay.addLayout(top)
        hint = QLabel("Drag pictures in from your file manager. Drag pinned items to move them; drag the corner "
                      "square to resize. Double-click a note to write in it, or a design to open it.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.scene = QGraphicsScene(0, 0, moodboard.BOARD_W, moodboard.BOARD_H)
        self.view = BoardView(self)
        self.view.setScene(self.scene)
        lay.addWidget(self.view, 1)

    def open(self, project_path):
        self.path = project_path
        self.board = moodboard.load(project_path)
        self.title.setText("Mood board: " + self.board.get("title", ""))
        self.reload()

    def reload(self):
        self.scene.clear()
        bg = self.scene.addRect(0, 0, moodboard.BOARD_W, moodboard.BOARD_H, QPen(QColor("#ddd6cb")),
                                QBrush(QColor(self.board.get("background", "#f7f4ee"))))
        bg.setZValue(-10)
        for i, it in enumerate(self.board["items"]):
            g = BoardItem(self, it)
            g.setZValue(i)
            self.scene.addItem(g)
        self.view.fitInView(QRectF(0, 0, moodboard.BOARD_W, moodboard.BOARD_H), Qt.KeepAspectRatio)

    def save(self):
        moodboard.save(self.path, self.board)

    def item_changed(self, g):
        g.data["x"], g.data["y"] = round(g.pos().x()), round(g.pos().y())
        g.data["w"], g.data["h"] = round(g.rect().width()), round(g.rect().height())
        self.save()

    def _spot(self):
        n = len(self.board["items"])
        return 60 + (n * 70) % 1200, 110 + (n * 50) % 600

    def _add(self, item):
        self.board["items"].append(item) if item not in self.board["items"] else None
        self.save()
        self.reload()

    def pick_pictures(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Pin pictures", os.path.expanduser("~"),
                                                "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)")
        self.add_pictures(files)

    def add_pictures(self, files, x=None, y=None):
        added = 0
        for f in files:
            if not f.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")):
                continue
            sx, sy = (x, y) if x is not None else self._spot()
            try:
                moodboard.pin_picture(self.path, self.board, f, sx + added * 30, sy + added * 30)
                added += 1
            except OSError as e:
                QMessageBox.warning(self, "Could not pin", "%s\n\n%s" % (f, e))
        if added:
            self.save()
            self.reload()

    def add_swatch(self):
        c = QColorDialog.getColor(QColor("#6d1a2a"), self, "Swatch color")
        if c.isValid():
            x, y = self._spot()
            self._add(moodboard.new_item("swatch", x, y, 160, 160, color=c.name()))

    def add_material(self):
        names = [m[1] for m in materials.BUILTIN]
        name, ok = QInputDialog.getItem(self, "Material swatch", "Material:", names, 0, False)
        if ok:
            key = materials.BUILTIN[names.index(name)][0]
            x, y = self._spot()
            self._add(moodboard.new_item("material", x, y, 200, 200, material=key, name=name))

    def add_note(self):
        text, ok = QInputDialog.getMultiLineText(self, "Note", "Note:")
        if ok and text.strip():
            x, y = self._spot()
            self._add(moodboard.new_item("note", x, y, 300, 180, text=text.strip()))

    def add_designs(self):
        have = {it.get("path") for it in self.board["items"] if it["type"] == "design"}
        for f in project.designs(self.path):
            rel = os.path.relpath(f, self.path)
            if rel not in have:
                x, y = self._spot()
                self.board["items"].append(moodboard.new_item("design", x, y, 240, 240, path=rel))
        self.save()
        self.reload()

    def remove(self):
        ids = {g.data["id"] for g in self.scene.selectedItems() if isinstance(g, BoardItem)}
        if ids:
            self.board["items"] = [it for it in self.board["items"] if it["id"] not in ids]
            self.save()
            self.reload()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save the mood board",
                                              os.path.join(self.path, "Outputs", self.board.get("title", "Mood board")),
                                              "PDF (*.pdf);;PNG picture (*.png)")
        if path:
            if not path.lower().endswith((".pdf", ".png")):
                path += ".pdf"
            moodboard.export(self.path, self.board, path)
            self.win.statusBar().showMessage("Saved %s" % path, 8000)
