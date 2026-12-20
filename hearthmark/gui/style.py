"""Look and feel: large, calm, readable."""

STYLE = """
QWidget { font-size: 11pt; }
QMainWindow, QWidget#page { background: #f7f4ee; }
QLabel#title { font-size: 20pt; font-weight: 600; color: #2b2520; }
QLabel#subtitle { font-size: 12pt; color: #6b6158; }
QLabel#hint { font-size: 12pt; color: #6b6158; padding: 8px; }
QPushButton { padding: 8px 14px; border: 1px solid #b9ae9f; border-radius: 8px; background: #fffdf9; }
QPushButton:hover { background: #fff6e8; border-color: #8c6d2c; }
QPushButton:pressed { background: #f1e6d2; }
QPushButton:disabled { color: #a9a195; background: #f2efe9; border-color: #ddd6cb; }
QPushButton#card { text-align: left; padding: 18px; font-size: 13pt; min-height: 90px; }
QPushButton#primary { background: #6d1a2a; color: white; border-color: #6d1a2a; font-weight: 600; padding: 10px 16px; }
QPushButton#primary:hover { background: #82263a; }
QPushButton#primary:disabled { background: #c9b5b9; border-color: #c9b5b9; }
QPushButton#tool { text-align: left; min-width: 200px; }
QPushButton#tool:checked { background: #f1e2c6; border-color: #8c6d2c; font-weight: 600; }
QGroupBox { font-weight: 600; border: 1px solid #ddd6cb; border-radius: 8px; margin-top: 14px; padding: 8px; background: #fffdf9; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QListWidget { background: #fffdf9; border: 1px solid #ddd6cb; border-radius: 8px; font-size: 12pt; }
QListWidget::item { padding: 8px; }
QListWidget::item:selected { background: #f1e2c6; color: #2b2520; }
QSlider::groove:horizontal { height: 6px; background: #e4ddd1; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #8c6d2c; border-radius: 3px; }
QSlider::handle:horizontal { background: #6d1a2a; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; }
"""
