"""New from a template: sewing patterns and small designs to start from."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from .. import templates

KIND = {"sew": "Sewing pattern", "embroider": "Embroidery", "leather": "Stamp or plate", "draw": "Drawing"}


class TemplatesDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New from a template")
        self.resize(620, 480)
        lay = QVBoxLayout(self)
        self.list = QListWidget()
        for key, title, desc, kind in templates.all_templates():
            it = QListWidgetItem("%s  \u2014  %s\n%s" % (title, KIND.get(kind, kind), desc))
            it.setData(Qt.UserRole, key)
            self.list.addItem(it)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = QPushButton("Make it")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def key(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None
