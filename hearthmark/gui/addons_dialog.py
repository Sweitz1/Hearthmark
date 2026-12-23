"""Add-ons and AI: the edition, what is installed, the local AI shared with Tax Suite, and the
space used next to Tax Suite. Installing happens in a terminal (apt asks for the password)."""
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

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
        how = QLabel("To add them, open a terminal and run <b>fdesigner setup</b>. It shows what it will add and "
                     "its size, asks, then installs (apt asks for your password). The AI model is shared with "
                     "Tax Suite, never downloaded twice.")
        how.setWordWrap(True)
        lay.addWidget(how)
        pc = QHBoxLayout()
        pc.addWidget(QLabel("AI on another computer:"))
        self.addr = QLineEdit(stack.load_settings().get("ai_url", ""))
        self.addr.setPlaceholderText("your PC's address, such as 192.168.1.20 (empty = this computer)")
        pc.addWidget(self.addr, 1)
        use = QPushButton("Test and use")
        use.clicked.connect(self.use_pc)
        pc.addWidget(use)
        lay.addLayout(pc)
        self.pc_note = QLabel("On the PC, run fdesigner share-ai first.")
        self.pc_note.setWordWrap(True)
        lay.addWidget(self.pc_note)
        from PySide6.QtWidgets import QCheckBox
        from .. import privacy
        self.keep_scans = QCheckBox("Keep a private copy of body scans (off: only the measurements are kept)")
        self.keep_scans.setChecked(privacy.keep_scans())
        self.keep_scans.toggled.connect(privacy.set_keep_scans)
        lay.addWidget(self.keep_scans)
        bk = QHBoxLayout()
        bk.addWidget(QLabel("Backups of your work:"))
        now = QPushButton("Back up now")
        now.clicked.connect(self.backup_now)
        on = QPushButton("Every night")
        on.clicked.connect(self.backup_nightly)
        bk.addWidget(now)
        bk.addWidget(on)
        bk.addStretch(1)
        lay.addLayout(bk)
        row = QHBoxLayout()
        row.addStretch(1)
        cp = QPushButton("Copy the setup command")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText("fdesigner setup"))
        row.addWidget(cp)
        ok = QPushButton("Close")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addLayout(row)
        self.text = box

    def use_pc(self):
        said = []
        stack.use_ai(self.addr.text() or "local", out=said.append)
        self.pc_note.setText(" ".join(said))

    def backup_now(self):
        from .. import backup
        try:
            p = backup.run()
            self.pc_note.setText("Backed up to %s." % p)
        except OSError as e:
            self.pc_note.setText("Backup failed: %s" % e)

    def backup_nightly(self):
        from .. import backup
        ok = backup.install_timer() == 0
        self.pc_note.setText("Nightly backups at 02:30 into %s." % backup.default_target() if ok else
                             "Could not turn on the nightly timer.")
