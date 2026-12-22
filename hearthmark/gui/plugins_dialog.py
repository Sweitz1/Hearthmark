"""Turn plugins on and off, see their licence, and open the plugins folder."""
import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import licensing, plugins


class PluginsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Plugins")
        self.resize(620, 420)
        self.lay = QVBoxLayout(self)
        t = QLabel("Plugins add exports, tools and templates. A plugin runs with your permissions, so only "
                   "turn on plugins you trust. Changes take effect straight away.")
        t.setWordWrap(True)
        self.lay.addWidget(t)
        self.boxes = {}
        self.list = QVBoxLayout()
        self.lay.addLayout(self.list)
        self.lay.addStretch(1)
        row = QHBoxLayout()
        ex = QPushButton("Add the example plugin")
        ex.clicked.connect(self.examples)
        fo = QPushButton("Open the plugins folder")
        fo.clicked.connect(lambda: (os.makedirs(plugins.folder(), exist_ok=True),
                                    QDesktopServices.openUrl(QUrl.fromLocalFile(plugins.folder()))))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for b in (ex, fo):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(close)
        self.lay.addLayout(row)
        self.fill()

    def fill(self):
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w:
                w.deleteLater()
        on = plugins.enabled()
        found = plugins.found()
        if not found:
            self.list.addWidget(QLabel("No plugins yet. Put plugin folders in %s." % plugins.folder()))
        for key, meta in found:
            lvl, lic = licensing.check_plugin(meta)
            cb = QCheckBox("%s %s \u2014 %s" % (meta.get("name"), meta.get("version", ""), meta.get("description", "")))
            cb.setChecked(key in on)
            cb.toggled.connect(lambda v, k=key: self.toggle(k, v))
            self.list.addWidget(cb)
            note = QLabel(("" if lvl == licensing.OK else "\u26a0 ") + lic +
                          ("\nIt failed to load: %s" % plugins.errors[key].strip().splitlines()[-1]
                           if key in plugins.errors else ""))
            note.setObjectName("subtitle")
            note.setWordWrap(True)
            self.list.addWidget(note)
            self.boxes[key] = cb

    def toggle(self, key, on):
        plugins.set_enabled(key, on)
        plugins.load(force=True)
        if hasattr(self.parent(), "refresh_plugins"):
            self.parent().refresh_plugins()

    def examples(self):
        plugins.install_examples()
        self.fill()
