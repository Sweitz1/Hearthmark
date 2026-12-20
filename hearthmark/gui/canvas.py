"""The canvas: the hoop, the artwork, the drawing tools, and the stitch view. 1 scene unit = 1 mm."""
import math

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsView)
from shapely.geometry import LineString, Polygon

from .. import hoops
from ..stitches import STITCH

TOOLS = ("select", "rect", "ellipse", "pen", "line")


def geometry_path(geom):
    """A QPainterPath for a shapely geometry (areas use the odd-even rule so holes show)."""
    path = QPainterPath()
    path.setFillRule(Qt.OddEvenFill)
    t = geom.geom_type
    parts = [geom] if t in ("Polygon", "LineString") else list(getattr(geom, "geoms", []))
    for g in parts:
        if g.geom_type == "Polygon":
            for ring in [g.exterior, *g.interiors]:
                path.addPolygon(QPolygonF([QPointF(x, y) for x, y in ring.coords]))
                path.closeSubpath()
        elif g.geom_type == "LineString":
            pts = list(g.coords)
            if pts:
                path.moveTo(*pts[0])
                for p in pts[1:]:
                    path.lineTo(*p)
    return path


class ShapeItem(QGraphicsPathItem):
    def __init__(self, shape, tile_pixmap=None):
        super().__init__(geometry_path(shape.geometry))
        self.shape_id = shape.id
        c = QColor(shape.color)
        if shape.is_area and (tile_pixmap is not None or shape.pattern):
            from .patterns_dialog import pixmap
            from PySide6.QtGui import QTransform
            pm = tile_pixmap if tile_pixmap is not None else pixmap(shape.pattern, 256)
            brush = QBrush(pm)
            k = shape.pattern_size / float(pm.width())
            brush.setTransform(QTransform.fromScale(k, k))
            self.setBrush(brush)
            self.setPen(QPen(QColor("#6b6158"), 0.2))
        elif shape.is_area:
            self.setBrush(QBrush(c))
            self.setPen(QPen(c.darker(130), 0.2))
        else:
            self.setBrush(Qt.NoBrush)
            pen = QPen(c, max(0.4, shape.line_width or 0.4))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            self.setPen(pen)
        self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable)

    def paint(self, painter, option, widget=None):
        super().paint(painter, option, widget)
        if self.isSelected():
            painter.setPen(QPen(QColor("#8c6d2c"), 0, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect())


def _scaled_tile(data, px=512):
    pm = QPixmap()
    pm.loadFromData(data)
    if pm.width() > px:
        pm = pm.scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return pm


class UnderlayItem(QGraphicsPixmapItem):
    """The picture to trace over. It can be dragged only while 'Move picture' is on."""

    def __init__(self, pixmap, place):
        super().__init__(pixmap)
        self.setTransformationMode(Qt.SmoothTransformation)
        k = place["width"] / max(1, pixmap.width())
        self.setScale(k)
        self.setPos(place["x"], place["y"])
        self.base = (place["x"], place["y"])
        self.setOpacity(place.get("opacity", 0.4))
        self.setZValue(-5)


class Canvas(QGraphicsView):
    """Emits `shapeDrawn(geometry)` when a drawing tool finishes, and `moved(dx, dy, ids)` after a drag."""
    shapeDrawn = Signal(object)
    moved = Signal(float, float, list)
    selectionChanged = Signal(list)
    underlayMoved = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor("#ece6dc"))
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.tool = "select"
        self.hoop_key = hoops.DEFAULT_HOOP
        self.items_by_id = {}
        self.stitch_items = []
        self._draft = None
        self._draft_pts = []
        self._press = None
        self._drag_start = None
        self.show_stitches = False
        self.underlay_item = None
        self.move_underlay = False
        self._pixmaps = {}          # picture key -> QPixmap, so 8K pictures are decoded once
        self._tiles = {}            # material key -> QPixmap tile
        self.scene_.selectionChanged.connect(self._sel_changed)

    # ------------------------------------------------------------- content
    def _tile_pixmap(self, design, sh):
        if not (sh.is_area and sh.material) or sh.material.get("key") not in design.textures:
            return None
        key = sh.material["key"]
        if key not in self._tiles:
            self._tiles[key] = _scaled_tile(design.textures[key])
        return self._tiles[key]

    def set_design(self, design, plan=None):
        self.scene_.blockSignals(True)
        selected = set(self.selected_ids())
        self.scene_.clear()
        self.items_by_id = {}
        self.stitch_items = []
        self.hoop_key = design.hoop
        hw, hh = hoops.size(design.hoop)
        fabric = QGraphicsRectItem(QRectF(0, 0, hw, hh))
        fabric.setBrush(QColor("#fbf9f4"))
        fabric.setPen(QPen(QColor("#a89a86"), 0.8))
        fabric.setZValue(-10)
        self.scene_.addItem(fabric)
        cross = QPen(QColor("#cfc5b5"), 0, Qt.DashLine)
        self.scene_.addLine(hw / 2, 0, hw / 2, hh, cross).setZValue(-9)
        self.scene_.addLine(0, hh / 2, hw, hh / 2, cross).setZValue(-9)
        self.underlay_item = None
        u = design.underlay
        if u and u.get("visible", True) and design.underlay_image:
            pm = self._pixmaps.get(u["key"])
            if pm is None:
                pm = QPixmap()
                pm.loadFromData(design.underlay_image)
                self._pixmaps = {u["key"]: pm}
            self.underlay_item = UnderlayItem(pm, u)
            self.scene_.addItem(self.underlay_item)
            self.set_move_underlay(self.move_underlay)
        for z, sh in enumerate(design.shapes):
            it = ShapeItem(sh, self._tile_pixmap(design, sh))
            it.setZValue(z)
            it.setOpacity(0.25 if (self.show_stitches and plan) else 1.0)
            self.scene_.addItem(it)
            self.items_by_id[sh.id] = it
            if sh.id in selected:
                it.setSelected(True)
        if plan is not None and self.show_stitches:
            self.add_stitches(plan)
        margin = 12
        self.scene_.setSceneRect(-margin, -margin, hw + 2 * margin, hh + 2 * margin)
        self.scene_.blockSignals(False)

    def add_stitches(self, plan, upto=None):
        count = 0
        for block in plan.blocks:
            path = QPainterPath()
            prev = None
            for x, y, cmd in block.points:
                if upto is not None and count >= upto:
                    break
                if cmd == STITCH:
                    if prev is None:
                        path.moveTo(x, y)
                    else:
                        path.lineTo(x, y)
                    prev = (x, y)
                    count += 1
                else:
                    prev = None
            c = QColor(block.color)
            pen = QPen(c, 0.35)
            pen.setCapStyle(Qt.RoundCap)
            it = self.scene_.addPath(path, pen)
            it.setZValue(1000)
            self.stitch_items.append(it)

    def set_move_underlay(self, on):
        self.move_underlay = on
        if self.underlay_item is not None:
            self.underlay_item.setFlag(QGraphicsItem.ItemIsMovable, on)
            self.underlay_item.setFlag(QGraphicsItem.ItemIsSelectable, on)
            self.underlay_item.setZValue(5000 if on else -5)
        for it in self.items_by_id.values():
            it.setFlag(QGraphicsItem.ItemIsMovable, not on)
            it.setFlag(QGraphicsItem.ItemIsSelectable, not on)

    def fit(self):
        self.fitInView(self.scene_.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def wheelEvent(self, e):
        k = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(k, k)

    def selected_ids(self):
        try:
            return [it.shape_id for it in self.scene_.selectedItems() if isinstance(it, ShapeItem)]
        except RuntimeError:
            return []

    def select_ids(self, ids):
        for sid, it in self.items_by_id.items():
            it.setSelected(sid in ids)

    def _sel_changed(self):
        self.selectionChanged.emit(self.selected_ids())

    # ------------------------------------------------------------- tools
    def set_tool(self, tool):
        self._cancel_draft()
        self.tool = tool
        self.setDragMode(QGraphicsView.RubberBandDrag if tool == "select" else QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.ArrowCursor if tool == "select" else Qt.CrossCursor)

    def _cancel_draft(self):
        if self._draft is not None:
            self.scene_.removeItem(self._draft)
        self._draft = None
        self._draft_pts = []
        self._press = None

    def _draft_item(self):
        if self._draft is None:
            self._draft = self.scene_.addPath(QPainterPath(), QPen(QColor("#6d1a2a"), 0, Qt.DashLine))
            self._draft.setZValue(2000)
        return self._draft

    def mousePressEvent(self, e):
        p = self.mapToScene(e.position().toPoint())
        if self.tool == "select":
            self._drag_start = p
            super().mousePressEvent(e)
            return
        if e.button() != Qt.LeftButton:
            self._cancel_draft()
            return
        if self.tool in ("rect", "ellipse"):
            self._press = p
        elif self.tool in ("pen", "line"):
            self._draft_pts.append((p.x(), p.y()))
            self._update_poly_draft(p)

    def mouseMoveEvent(self, e):
        p = self.mapToScene(e.position().toPoint())
        if self.tool == "select":
            super().mouseMoveEvent(e)
            return
        if self.tool in ("rect", "ellipse") and self._press is not None:
            r = QRectF(self._press, p).normalized()
            path = QPainterPath()
            if self.tool == "rect":
                path.addRect(r)
            else:
                path.addEllipse(r)
            self._draft_item().setPath(path)
        elif self.tool in ("pen", "line") and self._draft_pts:
            self._update_poly_draft(p)

    def _update_poly_draft(self, cursor):
        path = QPainterPath()
        pts = self._draft_pts + [(cursor.x(), cursor.y())]
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        self._draft_item().setPath(path)

    def mouseReleaseEvent(self, e):
        p = self.mapToScene(e.position().toPoint())
        if self.tool == "select":
            super().mouseReleaseEvent(e)
            u = self.underlay_item
            if self.move_underlay and u is not None:
                dx, dy = u.pos().x() - u.base[0], u.pos().y() - u.base[1]
                if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                    u.base = (u.pos().x(), u.pos().y())
                    self.underlayMoved.emit(dx, dy)
                return
            moved = [it for it in self.scene_.selectedItems() if isinstance(it, ShapeItem) and
                     (abs(it.pos().x()) > 1e-6 or abs(it.pos().y()) > 1e-6)]
            if moved:
                dx, dy = moved[0].pos().x(), moved[0].pos().y()
                self.moved.emit(dx, dy, [it.shape_id for it in moved])
            return
        if self.tool in ("rect", "ellipse") and self._press is not None:
            r = QRectF(self._press, p).normalized()
            self._cancel_draft()
            if r.width() < 1 or r.height() < 1:
                return
            if self.tool == "rect":
                g = Polygon([(r.left(), r.top()), (r.right(), r.top()), (r.right(), r.bottom()), (r.left(), r.bottom())])
            else:
                cx, cy, rx, ry = r.center().x(), r.center().y(), r.width() / 2, r.height() / 2
                g = Polygon([(cx + rx * math.cos(a * math.pi / 64), cy + ry * math.sin(a * math.pi / 64)) for a in range(128)])
            self.shapeDrawn.emit(g)

    def mouseDoubleClickEvent(self, e):
        if self.tool in ("pen", "line"):
            self.finish_draft()
        else:
            super().mouseDoubleClickEvent(e)

    def finish_draft(self):
        pts = []
        for q in self._draft_pts:
            if not pts or math.dist(pts[-1], q) > 0.3:
                pts.append(q)
        tool = self.tool
        self._cancel_draft()
        if tool == "pen" and len(pts) >= 3:
            g = Polygon(pts).buffer(0)
            if not g.is_empty:
                self.shapeDrawn.emit(g)
        elif tool == "line" and len(pts) >= 2:
            self.shapeDrawn.emit(LineString(pts))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.tool in ("pen", "line"):
            self.finish_draft()
        elif e.key() == Qt.Key_Escape:
            self._cancel_draft()
        else:
            super().keyPressEvent(e)
