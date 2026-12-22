"""Compare the open design with an earlier version, and bring one back (undoable)."""
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import render, versions


class VersionsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Compare versions")
        self.resize(1180, 640)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Earlier version:"))
        self.pick = QComboBox()
        for i, label in versions.versions(win.design):
            self.pick.addItem(label, i)
        self.pick.currentIndexChanged.connect(self.show_it)
        row.addWidget(self.pick, 1)
        lay.addLayout(row)
        self.pic = QLabel("Save the design a few times to have earlier versions to compare."
                          if self.pick.count() == 0 else "")
        self.pic.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.pic, 1)
        self.diff = QLabel("")
        self.diff.setWordWrap(True)
        lay.addWidget(self.diff)
        row = QHBoxLayout()
        row.addStretch(1)
        self.back = QPushButton("Bring this version back")
        self.back.setToolTip("You can undo this with Undo")
        self.back.clicked.connect(self.bring_back)
        self.back.setEnabled(self.pick.count() > 0)
        row.addWidget(self.back)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.show_it()

    def old(self):
        i = self.pick.currentData()
        return None if i is None else versions.restore(self.win.design, i)

    def show_it(self, *_a):
        old = self.old()
        if old is None:
            return
        img = versions.side_by_side(old, self.win.design)
        pm = QPixmap()
        pm.loadFromData(render.png_bytes(img))
        self.pic.setPixmap(pm.scaled(1140, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.diff.setText("\n".join(versions.differences(old, self.win.design)))

    def bring_back(self):
        from .app import Snapshot
        old = self.old()
        if old is None:
            return
        before, after = self.win.state(), json.dumps(old.to_json())
        self.win.load_state(after)                  # Snapshot applies nothing on its first push
        self.win.undo.push(Snapshot(self.win, before, after, "Bring back an earlier version"))
        self.win.plan = None
        self.win.dirty = True
        self.accept()
