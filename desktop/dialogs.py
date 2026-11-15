import ipaddress
import re
import time
from PyQt6.QtCore import QDateTime
from PyQt6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QComboBox, QDialogButtonBox,
    QMessageBox, QSpinBox, QDateTimeEdit, QCheckBox)

class NodeDialog(QDialog):
    def __init__(self, node=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure node")
        self.resize(470, 430)
        node = node or {}
        self.original = node
        form = QFormLayout(self)
        self.identity = QLineEdit(node.get("id", ""))
        self.identity.setEnabled(not bool(node))
        self.name = QLineEdit(node.get("name", node.get("id", "")))
        self.zone = QLineEdit(node.get("zone", "Workshop"))
        self.transport = QComboBox()
        self.transport.addItems(["wifi", "ble"])
        self.transport.setCurrentText(node.get("transport", "wifi"))
        self.address = QLineEdit(node.get("address", ""))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Leave blank to use saved key")
        self.labels = QLineEdit(", ".join(node.get("labels", ["Fan", "Light"])))
        for label, widget in [("Device ID", self.identity), ("Display name", self.name), ("Zone", self.zone),
                              ("Transport", self.transport), ("IPv4 or BLE address / UUID", self.address),
                              ("Device key", self.key), ("Relay labels, comma separated", self.labels)]:
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
    def validate(self):
        try:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", self.identity.text()):
                raise ValueError("Use 1–20 letters, digits, hyphens or underscores for the device ID.")
            if self.transport.currentText() == "wifi":
                ipaddress.IPv4Address(self.address.text().strip())
            elif not self.address.text().strip():
                raise ValueError("Enter the Bluetooth address or platform UUID.")
            if not self.name.text().strip() or not self.zone.text().strip():
                raise ValueError("Enter a name and zone.")
            if self.key.text() and not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", self.key.text()):
                raise ValueError("Keys must be 16–64 letters, digits, hyphens or underscores.")
            if len(self.labels.text().split(",")) > 8:
                raise ValueError("Use at most eight relay labels.")
        except ValueError as error:
            QMessageBox.warning(self, "Check configuration", str(error))
            return
        self.accept()
    def value(self):
        return dict(self.original, id=self.identity.text(), name=self.name.text().strip(),
                    zone=self.zone.text().strip(), transport=self.transport.currentText(),
                    address=self.address.text().strip(),
                    labels=[v.strip() or f"Relay {i + 1}" for i, v in enumerate(self.labels.text().split(","))],
                    x=self.original.get("x", 0), y=self.original.get("y", 0))

class ScheduleDialog(QDialog):
    def __init__(self, nodes, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schedule relay command")
        form = QFormLayout(self)
        self.node = QComboBox()
        for node in nodes.values():
            self.node.addItem(node["name"], node["id"])
        self.relay = QSpinBox()
        self.relay.setRange(1, 8)
        self.state = QComboBox()
        self.state.addItems(["OFF", "ON"])
        self.mode = QComboBox()
        self.mode.addItems(["Countdown", "At local date and time"])
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 10080)
        self.minutes.setValue(10)
        self.date = QDateTimeEdit(QDateTime.currentDateTime().addSecs(600))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        for label, widget in [("Node", self.node), ("Relay", self.relay), ("Action", self.state),
                              ("Timing", self.mode), ("Minutes from now", self.minutes), ("Local date/time", self.date)]:
            form.addRow(label, widget)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.update_mode()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
    def update_mode(self):
        self.minutes.setEnabled(self.mode.currentIndex() == 0)
        self.date.setEnabled(self.mode.currentIndex() == 1)
    def due(self):
        return time.time() + 60 * self.minutes.value() if self.mode.currentIndex() == 0 else self.date.dateTime().toSecsSinceEpoch()
    def validate(self):
        if self.due() <= time.time():
            QMessageBox.warning(self, "Invalid time", "Choose a future time.")
        else:
            self.accept()
