"""Add-ons and AI: the edition, what is installed, the local AI shared with Tax Suite, and the
space used next to Tax Suite. Installing happens in a terminal (apt asks for the password)."""
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from .. import stack


class AddonsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add-ons and AI")
        self.resize(860, 640)
        lay = QVBoxLayout(self)
        ed = stack.edition()
        sug = stack.suggested_edition()
        head = QLabel("Edition: %s" % (stack.EDITIONS[ed]["label"] if ed in stack.EDITIONS else
                                       "not chosen yet (suggested for this card: %s)" % stack.EDITIONS[sug]["label"]))
        head.setObjectName("title")
        lay.addWidget(head)
        for k, e in stack.EDITIONS.items():
            missing, model, mb, notes = stack.plan(k, stack.ollama_models() or [], stack.taxsuite_info())
            t = QLabel("<b>%s</b>: %s Adds about %.1f GB here%s." % (
                e["label"], e["about"], mb / 1024, "" if not notes else " (" + notes[0].rstrip(".") + ")"))
            t.setWordWrap(True)
            lay.addWidget(t)
        box = QPlainTextEdit()
        box.setReadOnly(True)
        f = QFont("DejaVu Sans Mono")
        f.setPointSize(9)
        box.setFont(f)
        lines = []
        for good, label, detail in stack.doctor_lines():
            mark = "--" if good and "missing" in detail else ("OK" if good else "FIX")
            lines.append("%-4s %s: %s" % (mark, label, detail))
        lines += ["", stack.compare_text()]
        box.setPlainText("\n".join(lines))
        lay.addWidget(box, 1)
        how = QLabel("To add them, open a terminal and run <b>hearthmark setup</b>. It shows what it will add and "
                     "its size, asks, then installs (apt asks for your password). The AI model is shared with "
                     "Tax Suite, never downloaded twice.")
        how.setWordWrap(True)
        lay.addWidget(how)
        row = QHBoxLayout()
        row.addStretch(1)
        cp = QPushButton("Copy the setup command")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText("hearthmark setup"))
        row.addWidget(cp)
        ok = QPushButton("Close")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addLayout(row)
        self.text = box
