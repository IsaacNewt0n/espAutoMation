from PyQt6.QtCore import Qt, pyqtSignal, pyqtProperty, QPropertyAnimation, QEasingCurve, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QWidget, QAbstractButton, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QGraphicsDropShadowEffect, QGraphicsObject)

class Toggle(QAbstractButton):
    requested = pyqtSignal(bool)
    def __init__(self):
        super().__init__()
        self.setFixedSize(56, 30)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._position = 0.
        self.animation = QPropertyAnimation(self, b"position", self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    @pyqtProperty(float)
    def position(self):
        return self._position
    @position.setter
    def position(self, value):
        self._position = value
        self.update()
    def nextCheckState(self):
        self.requested.emit(not self.isChecked())
    def confirmed(self, value):
        self.setChecked(value)
        self.animation.stop()
        self.animation.setStartValue(self.position)
        self.animation.setEndValue(float(value))
        self.animation.start()
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1 if self.isEnabled() else .45)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#146957" if self.isChecked() else "#29384c"))
        painter.drawRoundedRect(2, 3, 52, 24, 12, 12)
        painter.setBrush(QColor("#6fffd2" if self.isChecked() else "#a8b5c9"))
        painter.drawEllipse(int(5 + 26 * self.position), 6, 18, 18)
        if self.hasFocus():
            painter.setPen(QPen(QColor("#d9ffff"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(0, 0, 55, 29, 10, 10)

class Led(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(24, 24)
        self.status = "Offline"
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pulse)
        self.timer.start(100)
    def pulse(self):
        if self.status == "Connecting":
            self.phase = (self.phase + 1) % 12
            self.update()
    def set_status(self, status):
        self.status = status
        self.update()
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor({"Online": "#60f6bb", "Connecting": "#ffcc66"}.get(self.status, "#ff687d"))
        painter.setPen(Qt.PenStyle.NoPen)
        color.setAlpha(30 + (self.phase * 7 if self.status == "Connecting" else 15))
        painter.setBrush(color)
        painter.drawEllipse(1, 1, 22, 22)
        color.setAlpha(255)
        painter.setBrush(color)
        painter.drawEllipse(8, 8, 8, 8)

class DragHeader(QLabel):
    moved = pyqtSignal(object)
    released = pyqtSignal()
    selected = pyqtSignal()
    def mousePressEvent(self, event):
        self.origin = event.globalPosition()
        self.selected.emit()
    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition() - self.origin
            self.origin = event.globalPosition()
            self.moved.emit(delta)
    def mouseReleaseEvent(self, event):
        self.released.emit()

class NodeCard(QFrame):
    command = pyqtSignal(str, int, bool)
    edit = pyqtSignal(str)
    select = pyqtSignal(str)
    move = pyqtSignal(str, object)
    settled = pyqtSignal(str)
    def __init__(self, node):
        super().__init__()
        self.node = node
        self.setObjectName("nodeCard")
        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 18)
        top = QHBoxLayout()
        self.led = Led()
        self.title = DragHeader(node["name"])
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet("font-size:18px;font-weight:600")
        self.title.setCursor(Qt.CursorShape.SizeAllCursor)
        self.title.moved.connect(lambda d: self.move.emit(node["id"], d))
        self.title.released.connect(lambda: self.settled.emit(node["id"]))
        self.title.selected.connect(lambda: self.select.emit(node["id"]))
        top.addWidget(self.led)
        top.addWidget(self.title, 1)
        edit = QPushButton("Edit")
        edit.clicked.connect(lambda: self.edit.emit(node["id"]))
        top.addWidget(edit)
        layout.addLayout(top)
        self.metadata = QLabel(node["zone"] + " · " + node["transport"].upper())
        self.metadata.setTextFormat(Qt.TextFormat.PlainText)
        self.metadata.setObjectName("muted")
        layout.addWidget(self.metadata)
        self.health = QLabel("Connecting")
        layout.addWidget(self.health)
        self.address = QLabel(node["address"])
        self.address.setTextFormat(Qt.TextFormat.PlainText)
        self.address.setObjectName("muted")
        self.address.setWordWrap(True)
        layout.addWidget(self.address)
        self.rows = QVBoxLayout()
        layout.addLayout(self.rows)
        self.toggles = []
        self.labels = []
    def update_state(self, status, value, pending=False):
        self.led.set_status(status)
        self.health.setText(status + (" · Applying command" if pending else ""))
        if value:
            self.address.setText(f"{self.node['address']}\n{value.get('mac', 'Unknown MAC')}  ·  {value.get('rssi', '—')} dBm")
            count = len(value["relays"])
            if count != len(self.toggles):
                while self.rows.count():
                    row = self.rows.takeAt(0)
                    while row.count():
                        row.takeAt(0).widget().deleteLater()
                self.toggles, self.labels = [], []
                for i in range(count):
                    row = QHBoxLayout()
                    label = QLabel(self.node["labels"][i] if i < len(self.node["labels"]) else f"Relay {i + 1}")
                    label.setTextFormat(Qt.TextFormat.PlainText)
                    toggle = Toggle()
                    toggle.setAccessibleName(self.node["name"] + " " + label.text())
                    toggle.requested.connect(lambda on, channel=i: self.command.emit(self.node["id"], channel + 1, on))
                    row.addWidget(label, 1)
                    row.addWidget(toggle)
                    self.rows.addLayout(row)
                    self.toggles.append(toggle)
                self.adjustSize()
            for toggle, on in zip(self.toggles, value["relays"]):
                toggle.confirmed(on)
        for toggle in self.toggles:
            toggle.setEnabled(status == "Online" and not pending)

STYLE = """
QWidget {background:#0d1420;color:#e3edf9;font-family:'Segoe UI';font-size:13px;}
QMainWindow,QDialog {background:#0d1420;}
QFrame#nodeCard {background:#152233;border:1px solid #2b455b;border-radius:14px;}
QFrame#nodeCard QLabel {background:transparent;border:0;}
QLabel#muted {color:#91a8bd;}
QPushButton {background:#20334b;border:1px solid #34536c;border-radius:7px;padding:8px 12px;}
QPushButton:hover {background:#2b4762;border-color:#4cd6cd;}
QPushButton:disabled {color:#63778d;}
QLineEdit,QComboBox,QSpinBox,QDateTimeEdit,QTableWidget,QListWidget,QPlainTextEdit {
background:#111e2d;border:1px solid #30475d;border-radius:5px;padding:6px;selection-background-color:#225958;}
QHeaderView::section {background:#1b2c40;color:#a8becf;padding:8px;border:0;}
QDockWidget {color:#a8becf;} QSplitter::handle {background:#24374b;}
"""
