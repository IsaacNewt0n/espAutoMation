import ipaddress
import sys
from PyQt6.QtCore import QThreadPool, QTimer
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QListWidget, QInputDialog, QMessageBox)
import state
from network import RequestTask, Discovery

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ESP32 Relay Desk")
        self.resize(950, 650)
        self.nodes = state.load()
        self.statuses = {}
        self.busy = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(12)
        root = QWidget()
        layout = QVBoxLayout(root)
        title = QLabel("ESP32 Relay Desk")
        title.setStyleSheet("font-size:28px;font-weight:600")
        layout.addWidget(title)
        toolbar = QHBoxLayout()
        for label, callback in [("Discover", self.discover), ("Add / Configure", self.configure), ("Remove", self.remove)]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        layout.addLayout(toolbar)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.render)
        layout.addWidget(self.list)
        self.info = QLabel("Select a device")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.controls = QHBoxLayout()
        layout.addLayout(self.controls)
        self.message = QLabel("Credentials are kept in memory for this session.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.setCentralWidget(root)
        self.refresh_list()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(2500)
        self.poll()

    def selected(self):
        item = self.list.currentItem()
        return item.text() if item else None

    def refresh_list(self):
        selected = self.selected()
        self.list.clear()
        self.list.addItems(sorted(self.nodes))
        if selected in self.nodes:
            self.list.setCurrentRow(sorted(self.nodes).index(selected))

    def persist(self):
        state.save({identity: {"ip": n["ip"]} for identity, n in self.nodes.items()})

    def configure(self):
        identity, ok = QInputDialog.getText(self, "Device", "Unique device ID", text=self.selected() or "")
        if not ok or not identity:
            return
        if len(identity) > 32 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in identity):
            self.message.setText("Use 1–32 letters, digits, underscores or hyphens.")
            return
        if identity in self.busy:
            self.message.setText("Wait for the current request to finish.")
            return
        ip, ok = QInputDialog.getText(self, "Address", "IPv4 address", text=self.nodes.get(identity, {}).get("ip", ""))
        if not ok:
            return
        try:
            ipaddress.IPv4Address(ip)
        except ValueError:
            self.message.setText("Enter a valid IPv4 address.")
            return
        from PyQt6.QtWidgets import QLineEdit
        key, ok = QInputDialog.getText(self, "Authorization", "Device key", QLineEdit.EchoMode.Password)
        if not ok or not key:
            return
        self.nodes[identity] = {"ip": ip, "key": key}
        self.statuses.pop(identity, None)
        self.persist()
        self.refresh_list()
        self.poll()

    def remove(self):
        identity = self.selected()
        if not identity or identity in self.busy:
            return
        if QMessageBox.question(self, "Remove device", "Remove " + identity + "?") != QMessageBox.StandardButton.Yes:
            return
        self.nodes.pop(identity)
        self.statuses.pop(identity, None)
        self.persist()
        self.refresh_list()

    def discover(self):
        task = Discovery()
        task.signals.done.connect(self.found)
        self.pool.start(task)

    def found(self, identity, value, error):
        if error:
            self.message.setText(error)
        elif identity not in self.nodes:
            self.nodes[identity] = value
            self.persist()
            self.refresh_list()
            self.message.setText("Discovered " + identity + ". Select it and configure its key.")

    def poll(self):
        for identity, node in self.nodes.items():
            if node.get("key") and identity not in self.busy:
                self.submit(identity)

    def submit(self, identity, command=None):
        if identity in self.busy:
            return
        self.busy.add(identity)
        task = RequestTask(identity, dict(self.nodes[identity]), command)
        task.signals.done.connect(self.finished)
        self.pool.start(task)
        self.render()

    def finished(self, identity, value, error):
        self.busy.discard(identity)
        if identity not in self.nodes:
            return
        self.statuses[identity] = value
        if error:
            self.message.setText(identity + " — " + error)
        self.render()

    def render(self, *_):
        while self.controls.count():
            self.controls.takeAt(0).widget().deleteLater()
        identity = self.selected()
        if not identity:
            self.info.setText("Select a device")
            return
        node = self.nodes[identity]
        value = self.statuses.get(identity)
        status = "Online" if value else "Connecting" if identity in self.busy else "Offline"
        if not node.get("key"):
            status = "Key required"
        self.info.setText(f"{identity}  •  {node['ip']}  •  {status}")
        if value:
            self.info.setText(self.info.text() + f"\nMAC {value.get('mac', 'Unknown')}  •  RSSI {value.get('rssi', '?')} dBm")
            for channel, on in enumerate(value["relays"]):
                button = QPushButton(f"Relay {channel + 1}\n{'ON' if on else 'OFF'}")
                button.setStyleSheet("background:#217b68" if on else "")
                button.setEnabled(identity not in self.busy)
                button.clicked.connect(lambda checked=False, c=channel, s=not on:
                    self.submit(identity, {"device_id": identity, "relay": c + 1, "state": "ON" if s else "OFF"}))
                self.controls.addWidget(button)

    def closeEvent(self, event):
        self.timer.stop()
        self.pool.clear()
        self.pool.waitForDone()
        event.accept()

app = QApplication(sys.argv)
app.setStyleSheet("""
QWidget {background:#151c27;color:#edf2fa;font-size:14px;}
QPushButton {background:#28384c;border:1px solid #43536a;border-radius:8px;padding:13px;}
QPushButton:disabled {color:#87909e;}
QListWidget,QLineEdit {background:#101620;border:1px solid #43536a;padding:8px;}
QListWidget::item:selected {background:#285767;}
""")
try:
    window = Window()
    window.show()
    sys.exit(app.exec())
except Exception as error:
    QMessageBox.critical(None, "Startup failed", str(error))
    sys.exit(1)
