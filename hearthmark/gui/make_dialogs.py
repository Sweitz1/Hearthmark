"""Small dialogs for laser engraving and CNC carving settings."""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel

from .. import cnc, engrave


class LaserDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Laser engrave or cut")
        f = QFormLayout(self)
        self.mat = QComboBox()
        for k, v in engrave.MATERIALS.items():
            self.mat.addItem(v[0], k)
        self.mode = QComboBox()
        for k, t in (("engrave", "Engrave the design"), ("cut", "Cut out the shapes"),
                     ("both", "Engrave, then cut out")):
            self.mode.addItem(t, k)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.mat.currentIndexChanged.connect(self._note)
        f.addRow("Material", self.mat)
        f.addRow("What to do", self.mode)
        f.addRow(self.note)
        warn = QLabel(engrave.NEVER)
        warn.setWordWrap(True)
        warn.setStyleSheet("color:#a33;")
        f.addRow(warn)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self._note()

    def _note(self, *_a):
        m = engrave.material(self.mat.currentData())
        self.note.setText("Starting point for a 5-10 W diode: engrave %d%% at %d mm/min, cut %d%% at %d mm/min, "
                          "%d pass(es). %s Test on a scrap first." % (m["engrave_power"], m["engrave_speed"],
                                                                      m["cut_power"], m["cut_speed"], m["passes"], m["note"]))

    def values(self):
        return {"mat": self.mat.currentData(), "mode": self.mode.currentData()}


class CncDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("CNC carving")
        f = QFormLayout(self)
        self.rough = QComboBox()
        self.finish = QComboBox()
        for k, v in cnc.TOOLS.items():
            (self.finish if v[2] else self.rough).addItem(v[0], k)
        self.finish.setCurrentIndex(1)
        f.addRow("Roughing bit", self.rough)
        f.addRow("Finishing bit", self.finish)
        t = QLabel("The machine stops before each bit so you can change it and zero Z on the stock top. "
                   "Z0 is the top of the stock and X0 Y0 the bottom-left corner.")
        t.setWordWrap(True)
        f.addRow(t)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {"rough": self.rough.currentData(), "finish": self.finish.currentData()}
