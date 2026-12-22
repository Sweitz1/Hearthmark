"""Camera assist: take or open a photo, measure it to true size, or read a fabric's colour."""
import io

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QVBoxLayout)

from .. import camera


def qimage_to_pil(qimg):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    qimg.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(ba))).convert("RGB")


def pil_to_pixmap(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    pm = QPixmap()
    pm.loadFromData(b.getvalue())
    return pm


class ClickPhoto(QLabel):
    clicked = Signal(float, float)       # in photo pixels

    def __init__(self):
        super().__init__("Take a photo or open one from your phone.")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(640, 420)
        self.k = 1.0
        self.img = None

    def set_image(self, img, marks=()):
        self.img = img
        show = img.copy()
        from PIL import ImageDraw
        dr = ImageDraw.Draw(show)
        r = max(4, img.width // 150)
        for x, y in marks:
            dr.ellipse((x - r, y - r, x + r, y + r), outline=(230, 40, 40), width=max(2, r // 2))
        if len(marks) == 2:
            dr.line(list(marks), fill=(230, 40, 40), width=max(2, r // 2))
        self.k = min(900 / img.width, 560 / img.height, 1.0)
        pm = pil_to_pixmap(show.resize((max(1, int(img.width * self.k)), max(1, int(img.height * self.k)))))
        self.setPixmap(pm)

    def mousePressEvent(self, e):
        if self.img is None or self.pixmap() is None:
            return
        pm = self.pixmap()
        ox = (self.width() - pm.width()) / 2
        oy = (self.height() - pm.height()) / 2
        x, y = (e.position().x() - ox) / self.k, (e.position().y() - oy) / self.k
        if 0 <= x < self.img.width and 0 <= y < self.img.height:
            self.clicked.emit(x, y)


class CameraDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Camera assist")
        self.marks = []
        self.scale = None
        self.colour = None
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.cam_btn = QPushButton("Take a photo")
        self.cam_btn.clicked.connect(self.take)
        self.cam = self._camera()
        self.cam_btn.setEnabled(self.cam is not None)
        if self.cam is None:
            self.cam_btn.setToolTip("No camera found. Take the photo with your phone and open it here.")
        row.addWidget(self.cam_btn)
        ob = QPushButton("Open a photo...")
        ob.clicked.connect(self.open_photo)
        row.addWidget(ob)
        row.addStretch(1)
        self.measure_rb = QRadioButton("Measure to true size")
        self.measure_rb.setChecked(True)
        self.colour_rb = QRadioButton("Fabric colour")
        row.addWidget(self.measure_rb)
        row.addWidget(self.colour_rb)
        lay.addLayout(row)
        if self.cam is not None:
            lay.addWidget(self.cam["view"], 1)
        self.photo = ClickPhoto()
        self.photo.clicked.connect(self.clicked)
        lay.addWidget(self.photo, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Reference:"))
        self.ref = QComboBox()
        for k, t, mm in camera.REFERENCES:
            self.ref.addItem(t, k)
        self.ref.currentIndexChanged.connect(self._ref)
        row.addWidget(self.ref, 1)
        self.length = QDoubleSpinBox()
        self.length.setRange(1, 3000)
        self.length.setValue(100)
        self.length.setSuffix(" mm")
        row.addWidget(self.length)
        lay.addLayout(row)
        self.info = QLabel("Hold the camera straight above. Then click both ends of the reference.")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        row = QHBoxLayout()
        row.addStretch(1)
        self.use_btn = QPushButton("Use the photo at true size")
        self.use_btn.setObjectName("primary")
        self.use_btn.setEnabled(False)
        self.use_btn.clicked.connect(self.use_photo)
        self.col_btn = QPushButton("Use this colour on the selected shapes")
        self.col_btn.setEnabled(False)
        self.col_btn.clicked.connect(self.use_colour)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        for b in (self.col_btn, self.use_btn, close):
            row.addWidget(b)
        lay.addLayout(row)

    def _camera(self):
        try:
            from PySide6.QtMultimedia import QCamera, QImageCapture, QMediaCaptureSession, QMediaDevices
            from PySide6.QtMultimediaWidgets import QVideoWidget
        except ImportError:
            return None
        devs = QMediaDevices.videoInputs()
        if not devs:
            return None
        cam = QCamera(devs[0])
        sess = QMediaCaptureSession()
        sess.setCamera(cam)
        cap = QImageCapture()
        sess.setImageCapture(cap)
        view = QVideoWidget()
        view.setMinimumHeight(240)
        sess.setVideoOutput(view)
        cap.imageCaptured.connect(lambda _i, q: self.set_photo(qimage_to_pil(q)))
        cam.start()
        return {"camera": cam, "session": sess, "capture": cap, "view": view}

    def take(self):
        if self.cam:
            self.cam["capture"].capture()

    def open_photo(self):
        import os
        path, _ = QFileDialog.getOpenFileName(self, "Open a photo", os.path.expanduser("~"),
                                              "Photos (*.jpg *.jpeg *.png *.heic *.webp)")
        if path:
            from .. import importers
            self.set_photo(importers.open_picture(path, max_px=4000).convert("RGB"))

    def set_photo(self, img):
        self.img = img
        self.marks = []
        self.scale = None
        self.photo.set_image(img)
        self.use_btn.setEnabled(False)

    def _ref(self, *_a):
        mm = camera.REFERENCES[self.ref.currentIndex()][2]
        if mm == "hoop":
            mm = self.win.design.hoop_size()[0]
        if mm:
            self.length.setValue(mm)
        self._update_scale()

    def clicked(self, x, y):
        if self.colour_rb.isChecked():
            self.colour = camera.swatch(self.img, x, y, max(3, self.img.width // 200))
            self.info.setText("Fabric colour %s, nearest thread: %s." % self.colour)
            self.info.setStyleSheet("background:%s; color:%s; padding:6px;" % (
                self.colour[0], "#fff" if sum(int(self.colour[0][i:i + 2], 16) for i in (1, 3, 5)) < 380 else "#000"))
            self.col_btn.setEnabled(True)
            return
        self.marks = (self.marks + [(x, y)])[-2:]
        self.photo.set_image(self.img, self.marks)
        self._update_scale()

    def _update_scale(self):
        if len(self.marks) < 2:
            return
        try:
            self.scale = camera.mm_per_px(self.marks[0], self.marks[1], self.length.value())
        except ValueError as e:
            self.info.setText(str(e))
            return
        w, h = self.img.width * self.scale, self.img.height * self.scale
        self.info.setStyleSheet("")
        self.info.setText("The photo covers %.0f x %.0f mm (%.2f mm per pixel)." % (w, h, self.scale))
        self.use_btn.setEnabled(True)

    def use_photo(self):
        self.win.use_true_size_photo(self.img, self.scale)
        self.accept()

    def use_colour(self):
        self.win.colour_selected(self.colour[0])
        self.accept()

    def done(self, r):
        if self.cam:
            self.cam["camera"].stop()
        super().done(r)
