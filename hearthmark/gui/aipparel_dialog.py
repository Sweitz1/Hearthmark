"""Ask AIpparel for a sewing pattern: in words, from a photo or sketch, or as a change to a pattern."""
import os

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from .. import aipparel, project, sewing


class Worker(QThread):
    step = Signal(str)
    done = Signal(object, str)

    def __init__(self, kw):
        super().__init__()
        self.kw = kw

    def run(self):
        try:
            self.done.emit(aipparel.generate(progress=self.step.emit, **self.kw), "")
        except Exception as e:  # noqa: BLE001
            self.done.emit(None, str(e))


class AIpparelDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.result = None
        self.setWindowTitle("Ask AIpparel for a pattern (experimental)")
        self.resize(620, 300)
        lay = QVBoxLayout(self)
        intro = QLabel("AIpparel is an AI taught on 120,000 sewing patterns. It answers with a real pattern you "
                       "can grade, print and plot. Check every pattern with a toile before cutting good fabric.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.kind = QComboBox()
        for k, t in aipparel.KINDS:
            self.kind.addItem(t, k)
        self.kind.currentIndexChanged.connect(self._kind)
        lay.addWidget(self.kind)
        self.text = QLineEdit()
        self.text.setPlaceholderText("A knee-length wrap dress with flutter sleeves and a V neck")
        lay.addWidget(self.text)
        row = QHBoxLayout()
        self.image_btn = QPushButton("Choose a photo or sketch...")
        self.image_btn.clicked.connect(self.pick_image)
        self.image = None
        row.addWidget(self.image_btn)
        self.pattern = QComboBox()
        if win.project:
            for f in project.patterns(win.project):
                self.pattern.addItem(os.path.splitext(os.path.basename(f))[0], f)
        row.addWidget(self.pattern, 1)
        lay.addLayout(row)
        self.status = QLabel("" if aipparel.installed() else
                             "AIpparel is not added yet. On the PC with the NVIDIA card run:  fdesigner aipparel setup")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        self.go = QPushButton("Make the pattern")
        self.go.setObjectName("primary")
        self.go.setEnabled(aipparel.installed())
        self.go.clicked.connect(self.start)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        row.addWidget(self.go)
        lay.addLayout(row)
        self._kind()

    def _kind(self, *_a):
        k = self.kind.currentData()
        self.image_btn.setVisible(k == "image")
        self.pattern.setVisible(k == "editing")
        self.text.setVisible(k != "image")
        self.text.setPlaceholderText({"occasion": "A garden wedding in summer",
                                      "editing": "Make the skirt longer and add a slit at the back"}.get(
            k, "A knee-length wrap dress with flutter sleeves and a V neck"))

    def pick_image(self):
        p, _ = QFileDialog.getOpenFileName(self, "Photo or sketch of a garment", os.path.expanduser("~"),
                                           "Pictures (*.png *.jpg *.jpeg *.webp)")
        if p:
            self.image = p
            self.image_btn.setText(os.path.basename(p))

    def request(self):
        k = self.kind.currentData()
        kw = {"kind": k, "text": self.text.text().strip(), "image": self.image}
        if k == "editing":
            f = self.pattern.currentData()
            if not f:
                raise ValueError("This project has no sewing pattern to change yet.")
            kw["pattern"] = sewing.load_pattern(f)
        return kw

    def start(self):
        try:
            kw = self.request()
        except ValueError as e:
            self.status.setText(str(e))
            return
        self.go.setEnabled(False)
        self.status.setText("Starting AIpparel (the first pattern takes a few minutes)...")
        self.worker = Worker(kw)
        self.worker.step.connect(self.status.setText)
        self.worker.done.connect(self.finished_job)
        self.worker.start()

    def finished_job(self, pats, err):
        self.go.setEnabled(True)
        if err:
            self.status.setText(err.splitlines()[0])
            self.status.setToolTip(err)
            return
        self.result = self.win.save_ai_patterns(pats)
        self.accept()
