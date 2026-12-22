"""My machines (set up once) and Send to machine."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from .. import devices, export


class MachinesDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("My machines")
        self.resize(820, 520)
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(QLabel("Your machines"))
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._pick)
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        for label, kind in (("Add embroidery machine", "embroidery"), ("Add 3D printer", "printer"),
                            ("Add plotter", "plotter")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=kind: self._new(k))
            row.addWidget(b)
        left.addLayout(row)
        rm = QPushButton("Remove")
        rm.clicked.connect(self._remove)
        left.addWidget(rm)
        outer.addLayout(left, 1)
        # ---- editor
        self.form_box = QWidget()
        form = QFormLayout(self.form_box)
        self.name = QLineEdit()
        form.addRow("Name", self.name)
        self.kind_label = QLabel("")
        form.addRow("Type", self.kind_label)
        self.method_box = QWidget()
        self.method_lay = QVBoxLayout(self.method_box)
        self.method_lay.setContentsMargins(0, 0, 0, 0)
        self.methods = QButtonGroup(self)
        self.methods.buttonClicked.connect(lambda b: self._show_fields())
        form.addRow("Connects by", self.method_box)
        self.address = QLineEdit()
        self.address_row = QHBoxLayout()
        self.address_row.addWidget(self.address, 1)
        self.browse = QPushButton("Choose...")
        self.browse.clicked.connect(self._browse_folder)
        self.address_row.addWidget(self.browse)
        self.address_label = QLabel("Address")
        form.addRow(self.address_label, self.address_row)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("from OctoPrint: Settings > Application Keys (kept only on this computer)")
        self.key_label = QLabel("API key")
        form.addRow(self.key_label, self.api_key)
        self.user = QLineEdit()
        self.user_label = QLabel("User name")
        form.addRow(self.user_label, self.user)
        srow = QHBoxLayout()
        self.port = QComboBox()
        self.port.setEditable(True)
        srow.addWidget(self.port, 1)
        self.baud = QComboBox()
        for b in (115200, 250000, 57600, 230400, 9600, 19200, 38400):
            self.baud.addItem("%d" % b, b)
        srow.addWidget(self.baud)
        self.port_label = QLabel("USB port and speed")
        form.addRow(self.port_label, srow)
        self.fmt = QComboBox()
        for key, label, ext in export.MACHINES:
            self.fmt.addItem(label, key)
        self.fmt_label = QLabel("File format")
        form.addRow(self.fmt_label, self.fmt)
        prow = QHBoxLayout()
        self.profile = QLineEdit()
        self.profile.setPlaceholderText("PrusaSlicer profile .ini (File > Export > Export Config)")
        prow.addWidget(self.profile, 1)
        pb = QPushButton("Choose...")
        pb.clicked.connect(self._browse_profile)
        prow.addWidget(pb)
        self.profile_label = QLabel("Printer profile")
        form.addRow(self.profile_label, prow)
        self.help = QLabel("")
        self.help.setWordWrap(True)
        self.help.setObjectName("subtitle")
        form.addRow(self.help)
        brow = QHBoxLayout()
        t = QPushButton("Test the connection")
        t.clicked.connect(self._test)
        brow.addWidget(t)
        sv = QPushButton("Save")
        sv.setObjectName("primary")
        sv.clicked.connect(self._save)
        brow.addWidget(sv)
        form.addRow(brow)
        outer.addWidget(self.form_box, 2)
        self.current = None
        self._reload()

    def _reload(self, select_id=None):
        self.list.clear()
        self.machines = devices.load()
        row = 0
        for i, m in enumerate(self.machines):
            it = QListWidgetItem("%s  (%s)" % (m.name, devices.KIND_NAMES.get(m.kind, m.kind)))
            self.list.addItem(it)
            if m.id == select_id:
                row = i
        self.form_box.setEnabled(bool(self.machines))
        if self.machines:
            self.list.setCurrentRow(row)
        else:
            self.help.setText("Add your embroidery machine, 3D printer or plotter, then Fdesigner Studio can send work to it.")

    def _new(self, kind):
        m = devices.Machine(name="My " + devices.KIND_NAMES[kind].split(" or ")[0], kind=kind,
                            method=devices.KINDS[kind][0][0])
        if kind == "plotter":
            m.file_format, m.baud = "pdf", 9600
        devices.add(m)
        self._reload(m.id)

    def _remove(self):
        if self.current and QMessageBox.question(self, "Remove", "Remove \u201c%s\u201d?" % self.current.name) \
                == QMessageBox.Yes:
            devices.remove(self.current.id)
            self._reload()

    def _pick(self, row):
        if row < 0 or row >= len(self.machines):
            return
        m = self.current = self.machines[row]
        self.name.setText(m.name)
        self.kind_label.setText(devices.KIND_NAMES.get(m.kind, m.kind).capitalize())
        for b in self.methods.buttons():
            self.methods.removeButton(b)
            b.setParent(None)
        for key, label in devices.KINDS[m.kind]:
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            rb.setChecked(key == m.method)
            self.methods.addButton(rb)
            self.method_lay.addWidget(rb)
        self.address.setText(m.address)
        self.api_key.setText(m.api_key)
        self.fmt.clear()
        fmts = ([("plt", "HP-GL plot file (.plt)", ""), ("pdf", "Full-size PDF", "")] if m.kind == "plotter"
                else export.MACHINES)
        for key, label, _ext in fmts:
            self.fmt.addItem(label, key)
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(m.file_format)))
        self.profile.setText(m.profile)
        self.user.setText(m.user)
        self.port.clear()
        self.port.addItems((devices.serial_ports() + (devices.plotter_ports() if m.kind == "plotter" else []))
                           or ["/dev/ttyUSB0"])
        if m.port:
            self.port.setCurrentText(m.port)
        self.baud.setCurrentIndex(max(0, self.baud.findData(m.baud or 115200)))
        if self.baud.findData(m.baud) < 0 and m.baud:
            self.baud.addItem("%d" % m.baud, m.baud)
            self.baud.setCurrentIndex(self.baud.count() - 1)
        self._show_fields()

    def method(self):
        b = self.methods.checkedButton()
        return b.property("key") if b else None

    def _show_fields(self):
        m = self.current
        meth = self.method()
        net = meth in devices.NETWORK
        self.address_label.setVisible(net or meth in ("folder", "queue"))
        self.address.setVisible(net or meth in ("folder", "queue"))
        self.browse.setVisible(meth == "folder")
        self.address_label.setText({"folder": "Folder", "queue": "Printer name"}.get(meth, "Address"))
        self.address.setPlaceholderText({"folder": "/mnt/machine-share", "bambu": "the printer's IP, e.g. 192.168.1.50",
                                         "ftp": "192.168.1.60", "prusalink": "http://prusa-mk4.local",
                                         "duet": "http://duet.local", "network": "192.168.1.70 (port 9100)",
                                         "queue": "empty = the default printer; see Settings > Printers"
                                         }.get(meth, "http://octopi.local"))
        self.key_label.setText({"bambu": "Access code", "ftp": "Password", "duet": "Board password"}.get(meth, "API key"))
        self.api_key.setPlaceholderText({"octoprint": "OctoPrint: Settings > Application Keys",
                                         "prusalink": "on the printer: Settings > Network > PrusaLink",
                                         "bambu": "on the printer: Settings > LAN only mode",
                                         "duet": "leave empty if none was set"}.get(meth, ""))
        self.user_label.setVisible(meth == "ftp")
        self.user.setVisible(meth == "ftp")
        self.port_label.setVisible(meth in ("serial", "cable"))
        self.port.setVisible(meth in ("serial", "cable"))
        self.baud.setVisible(meth in ("serial", "cable"))
        self.key_label.setVisible(net and meth != "network")
        self.api_key.setVisible(net and meth != "network")
        emb = m.kind in ("embroidery", "plotter")
        self.fmt_label.setVisible(emb)
        self.fmt.setVisible(emb)
        slices = meth in devices.NEEDS_GCODE
        self.profile_label.setVisible(slices)
        self.profile.setVisible(slices)
        self.profile.parentWidget()
        tips = {
            "usb": "Fdesigner Studio copies the stitch file to the USB stick that is plugged in. Put the stick in the machine.",
            "folder": "For machines linked to a shared network folder: pick that folder.",
            "octoprint": "Uploads to OctoPrint. Models are sliced first with PrusaSlicer and your printer profile.",
            "moonraker": "For Klipper printers (Mainsail or Fluidd). Models are sliced first with PrusaSlicer "
                         "and your printer profile. Leave the API key empty unless you turned on logins.",
            "card": "Slices with PrusaSlicer and copies the G-code to the printer's SD card or USB stick.",
            "ftp": "Uploads the stitch file by FTP to the machine or its network box.",
            "prusalink": "For Prusa MK4, MK3.9, XL, MINI and Core One on your network. Sliced first with PrusaSlicer.",
            "duet": "For Duet boards (RepRapFirmware). Sliced first with PrusaSlicer.",
            "bambu": "Bambu Lab in LAN mode: uploads a file sliced in Bambu Studio or OrcaSlicer (.gcode.3mf) "
                     "to the printer's card. Start it on the printer.",
            "serial": "A USB cable straight to the printer (Marlin: Creality, Prusa MK3, Anycubic, Artillery...). "
                      "Sliced with PrusaSlicer, then sent line by line. Keep Fdesigner Studio open while it prints.",
            "slicer": "Opens the model in your slicer (PrusaSlicer, Cura, OrcaSlicer...) to slice and print there.",
            "queue": "For wide-format printers and plotters already set up on this computer (HP DesignJet, Canon "
                     "imagePROGRAF, Epson SureColor...). Sends the full-size PDF at 100 %, never shrunk to fit.",
            "network": "Sends the HP-GL plot file straight to the plotter's network port (usually 9100).",
            "cable": "Pen plotters, vinyl cutters and pattern cutters on a USB or serial cable that take HP-GL "
                     "(most do; check the plotter's speed setting, often 9600). Plotting starts as it arrives.",
        }
        if m.kind == "plotter":
            tips["usb"] = "Copies the plot file to the USB stick; print it from the plotter's own panel."
            tips["folder"] = "For plotters with a network hot folder: pick that folder."
        self.help.setText(tips.get(meth, ""))

    def _browse_folder(self):
        p = QFileDialog.getExistingDirectory(self, "The folder the machine reads", self.address.text() or "/")
        if p:
            self.address.setText(p)

    def _browse_profile(self):
        p, _ = QFileDialog.getOpenFileName(self, "PrusaSlicer printer profile", os.path.expanduser("~"),
                                           "PrusaSlicer profile (*.ini)")
        if p:
            self.profile.setText(p)

    def _collect(self):
        m = self.current
        m.name = self.name.text().strip() or m.name
        m.method = self.method() or m.method
        m.address = self.address.text().strip()
        m.api_key = self.api_key.text().strip()
        m.file_format = self.fmt.currentData()
        m.profile = self.profile.text().strip()
        m.user = self.user.text().strip()
        m.port = self.port.currentText().strip()
        m.baud = int(self.baud.currentData() or 115200)
        return m

    def _save(self):
        if not self.current:
            return
        devices.add(self._collect())
        self._reload(self.current.id)

    def _test(self):
        if not self.current:
            return
        try:
            msg = devices.test(self._collect())
            QMessageBox.information(self, "Connection", msg)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Connection", "That did not work:\n\n%s" % e)


class SendDialog(QDialog):
    """Pick which machine; for printers, whether to start printing straight away."""

    def __init__(self, parent, kind, what):
        super().__init__(parent)
        self.setWindowTitle("Send to my machine")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Send %s to:" % what))
        self.machines = devices.for_kind(kind)
        self.group = QButtonGroup(self)
        for i, m in enumerate(self.machines):
            rb = QRadioButton("%s  (%s)" % (m.name, dict(devices.KINDS[kind]).get(m.method, m.method)))
            rb.setChecked(i == 0)
            self.group.addButton(rb, i)
            lay.addWidget(rb)
        if not self.machines:
            lay.addWidget(QLabel("No %s is set up yet." % devices.KIND_NAMES.get(kind, kind)))
        setup = QPushButton("My machines...")
        setup.clicked.connect(self._setup)
        lay.addWidget(setup)
        self.start = QCheckBox("Start printing as soon as it arrives")
        self.start.setVisible(kind == "printer")
        lay.addWidget(self.start)
        row = QHBoxLayout()
        row.addStretch(1)
        c = QPushButton("Cancel")
        c.clicked.connect(self.reject)
        row.addWidget(c)
        self.ok = QPushButton("Send")
        self.ok.setObjectName("primary")
        self.ok.setEnabled(bool(self.machines))
        self.ok.clicked.connect(self._ok)
        row.addWidget(self.ok)
        lay.addLayout(row)
        self.kind = kind

    def _setup(self):
        MachinesDialog(self).exec()
        self.reject()
        self.reopen = True

    def _ok(self):
        if self.start.isChecked() and QMessageBox.question(
                self, "Start printing?", "The printer will start as soon as the file arrives. "
                "Is the bed clear and the filament loaded?") != QMessageBox.Yes:
            return
        self.accept()

    def machine(self):
        i = self.group.checkedId()
        return self.machines[i] if 0 <= i < len(self.machines) else None
