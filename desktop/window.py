import html
import time
from collections import defaultdict, deque
from datetime import datetime
import keyring
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QSplitter, QGraphicsScene, QGraphicsView, QDockWidget,
    QTextEdit, QTableWidget, QTableWidgetItem, QDialog, QMessageBox, QTabWidget,
    QGraphicsDropShadowEffect)
from network import Network
from widgets import NodeCard
from dialogs import NodeDialog, ScheduleDialog

class Window(QMainWindow):
    def __init__(self, store, start_network=True):
        super().__init__()
        self.store = store
        self.nodes = {node["id"]: node for node in store.nodes()}
        self.keys, self.states, self.health, self.busy = {}, {}, {}, {}
        self.history = defaultdict(lambda: deque(maxlen=180))
        self.cards, self.proxies = {}, {}
        self.selected = None
        self.ready = False
        self.closing = False
        self.network = Network()
        self.network.ready.connect(self.network_ready)
        self.network.result.connect(self.received)
        self.network.log.connect(self.log)
        self.network.found.connect(self.found)
        self.network.discovery_done.connect(lambda: self.discover_button.setEnabled(True))
        self.setWindowTitle("Relay Desk · Node control")
        self.resize(1420, 940)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 16)
        top = QHBoxLayout()
        title = QLabel("RELAY DESK")
        title.setStyleSheet("font-size:28px;font-weight:700;letter-spacing:3px;color:#6fffd2")
        top.addWidget(title)
        top.addStretch()
        self.summary = QLabel()
        top.addWidget(self.summary)
        layout.addLayout(top)
        subtitle = QLabel("Node control  /  Wi-Fi + Bluetooth")
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)
        actions = QHBoxLayout()
        self.zone = QComboBox()
        self.zone.currentTextChanged.connect(self.filter_zone)
        actions.addWidget(self.zone)
        self.discover_button = QPushButton("Discover nodes")
        self.discover_button.clicked.connect(self.discover)
        self.discover_button.setEnabled(False)
        actions.addWidget(self.discover_button)
        for text, callback in [("Add node", self.add_node), ("Edit selected", self.edit_selected),
                               ("Remove selected", self.remove_selected), ("All relays OFF", self.zone_off),
                               ("New timer / schedule", self.new_schedule)]:
            button = QPushButton(text)
            button.clicked.connect(callback)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        self.tabs = QTabWidget()
        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, 1500, 1200)
        self.view = QGraphicsView(self.scene)
        self.view.setBackgroundBrush(QColor("#0d1420"))
        self.view.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.view.setMinimumHeight(380)
        self.tabs.addTab(self.view, "Node floor plan")
        schedule_page = QWidget()
        schedule_layout = QVBoxLayout(schedule_page)
        self.jobs = QTableWidget(0, 6)
        self.jobs.setHorizontalHeaderLabels(["Node / relay", "Action", "Due (local)", "Status", "Detail", "Cancel"])
        self.jobs.horizontalHeader().setStretchLastSection(True)
        schedule_layout.addWidget(self.jobs)
        self.tabs.addTab(schedule_page, "Timers & schedules")
        layout.addWidget(self.tabs, 1)
        self.selection_label = QLabel("Select a node by clicking its title. Drag the title to arrange the floor plan.")
        self.selection_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.selection_label)
        graphs = QHBoxLayout()
        self.curves = {}
        for key, name, unit, color in [
            ("rssi", "Wi-Fi signal", "dBm", "#6fffd2"),
            ("latency", "Round-trip latency", "ms", "#78b9ff"),
            ("current_a", "Current · sensor optional", "A", "#e9b8ff"),
            ("power_w", "Power · sensor optional", "W", "#ffcc66")]:
            plot = pg.PlotWidget(background="#111e2d")
            plot.setTitle(name, color="#a8bed2", size="10pt")
            plot.setLabel("left", unit)
            plot.setLabel("bottom", "Seconds ago")
            plot.showGrid(x=True, y=True, alpha=.12)
            plot.setMaximumHeight(180)
            plot.setMenuEnabled(False)
            self.curves[key] = plot.plot(pen=pg.mkPen(color, width=2), connect="finite")
            graphs.addWidget(plot)
        layout.addLayout(graphs)
        self.setCentralWidget(root)
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.document().setMaximumBlockCount(1000)
        self.console.setStyleSheet("font-family:'Consolas';font-size:11px;background:#080f18")
        dock = QDockWidget("Packet console · keys redacted", self)
        dock.setWidget(self.console)
        dock.setMaximumHeight(150)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.menuBar().addMenu("View").addAction(dock.toggleViewAction())
        self.statusBar().showMessage("Ready")
        self.rebuild()
        QTimer.singleShot(0, self.reset_view)
        self.refresh_jobs()
        for identity in self.nodes:
            try:
                self.keys[identity] = keyring.get_password("ESP32RelayDesk", identity) or ""
            except Exception as error:
                self.log("warning", "Credential store unavailable; enter a session key in Edit node.")
                break
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.last_poll = 0
        if start_network:
            self.network.start()

    def log(self, level, text):
        colors = {"success": "#6fffd2", "warning": "#ffcc66", "error": "#ff708a", "info": "#78d9ff"}
        self.console.append('<span style="color:' + colors.get(level, "#cad8ea") + '">' +
                            datetime.now().strftime("%H:%M:%S") + "  " + html.escape(text) + "</span>")
    def network_ready(self):
        self.ready = True
        self.discover_button.setEnabled(True)
        self.discover()
        self.tick()
    def rebuild(self):
        selected_zone = self.zone.currentText()
        self.zone.blockSignals(True)
        self.zone.clear()
        self.zone.addItems(["All zones"] + sorted({n["zone"] for n in self.nodes.values()}))
        self.zone.setCurrentText(selected_zone if selected_zone else "All zones")
        self.zone.blockSignals(False)
        self.scene.clear()
        self.cards, self.proxies = {}, {}
        for node in self.nodes.values():
            card = NodeCard(node)
            proxy = self.scene.addWidget(card)
            proxy.setPos(node.get("x", 0), node.get("y", 0))
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(20)
            shadow.setOffset(0, 5)
            shadow.setColor(QColor(0, 0, 0, 100))
            proxy.setGraphicsEffect(shadow)
            self.cards[node["id"]], self.proxies[node["id"]] = card, proxy
            card.command.connect(self.command)
            card.edit.connect(self.edit_node)
            card.select.connect(self.select)
            card.move.connect(self.move_card)
            card.settled.connect(self.save_position)
            self.update_card(node["id"])
        self.filter_zone()
        self.update_summary()
    def filter_zone(self, *_):
        zone = self.zone.currentText()
        for identity, proxy in self.proxies.items():
            proxy.setVisible(zone == "All zones" or self.nodes[identity]["zone"] == zone)
    def reset_view(self):
        self.view.horizontalScrollBar().setValue(self.view.horizontalScrollBar().minimum())
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().minimum())
    def move_card(self, identity, delta):
        proxy = self.proxies[identity]
        proxy.setPos(max(0, min(1200, proxy.x() + delta.x())), max(0, min(950, proxy.y() + delta.y())))
    def save_position(self, identity):
        proxy = self.proxies[identity]
        self.nodes[identity].update(x=proxy.x(), y=proxy.y())
        self.store.save_node(self.nodes[identity])
        self.resize_scene()
    def resize_scene(self):
        bounds = self.scene.itemsBoundingRect()
        self.scene.setSceneRect(0, 0, max(1500, bounds.right() + 24), max(1200, bounds.bottom() + 24))
    def select(self, identity):
        self.selected = identity
        self.selection_label.setText(self.nodes[identity]["name"] + " · Reported GPIO outputs · Last 180 samples")
        self.draw_charts()
    def update_card(self, identity):
        health = self.health.get(identity, "Connecting" if self.keys.get(identity) else "Key required")
        self.cards[identity].update_state(health, self.states.get(identity), self.busy.get(identity) == "command")
        QTimer.singleShot(0, self.resize_scene)
    def update_summary(self):
        online = sum(v == "Online" for v in self.health.values())
        self.summary.setText(f"{online} ONLINE    /    {len(self.nodes)} NODES")
    def draw_charts(self):
        samples = self.history[self.selected] if self.selected else []
        now = time.monotonic()
        for metric, curve in self.curves.items():
            curve.setData([sample["time"] - now for sample in samples],
                          [sample.get(metric) if sample.get(metric) is not None else float("nan") for sample in samples])
    def discover(self):
        if self.ready:
            self.discover_button.setEnabled(False)
            self.network.discover()
    def found(self, node):
        identity = node["id"]
        if identity in self.nodes:
            return
        import re
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", identity):
            return
        count = len(self.nodes)
        node.update(name=identity, zone="Unassigned", labels=[], x=(count % 4) * 322, y=(count // 4) * 330)
        self.store.save_node(node)
        self.nodes[identity] = node
        self.rebuild()
        self.log("info", "Discovered " + identity + ". Configure its key before connecting.")
    def add_node(self):
        self.edit_node(None)
    def edit_selected(self):
        if self.selected:
            self.edit_node(self.selected)
    def edit_node(self, identity):
        if identity in self.busy:
            self.statusBar().showMessage("Wait for the request to finish.", 3000)
            return
        dialog = NodeDialog(self.nodes.get(identity), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        node = dialog.value()
        if identity is None and node["id"] in self.nodes:
            QMessageBox.warning(self, "Duplicate ID", "Edit the existing node with that ID.")
            return
        key = dialog.key.text()
        if key:
            self.keys[node["id"]] = key
            try:
                keyring.set_password("ESP32RelayDesk", node["id"], key)
            except Exception:
                self.log("warning", "Key is available for this session; credential storage failed.")
        if identity is None:
            node.update(x=(len(self.nodes) % 4) * 322, y=(len(self.nodes) // 4) * 330)
        self.store.save_node(node)
        self.nodes[node["id"]] = node
        self.states.pop(node["id"], None)
        self.health.pop(node["id"], None)
        self.rebuild()
        self.select(node["id"])
    def remove_selected(self):
        identity = self.selected
        if not identity or identity in self.busy:
            return
        if QMessageBox.question(self, "Remove node", "Remove this node and cancel its pending schedules?") != QMessageBox.StandardButton.Yes:
            return
        self.store.remove_node(identity)
        try:
            keyring.delete_password("ESP32RelayDesk", identity)
        except Exception:
            pass
        for mapping in (self.nodes, self.keys, self.states, self.health, self.history):
            mapping.pop(identity, None)
        self.selected = None
        self.rebuild()
        self.refresh_jobs()
    def command(self, identity, relay, on, job=None):
        reason = ""
        if identity not in self.nodes or self.health.get(identity) != "Online":
            reason = "Node is offline"
        elif identity in self.busy:
            reason = "Node has a request in progress"
        elif relay > len(self.states[identity]["relays"]):
            reason = "Relay channel unavailable"
        if reason:
            self.log("warning", reason)
            if job:
                self.store.finish_job(job, "Failed", reason)
            return False
        self.busy[identity] = "command"
        self.network.submit(self.nodes[identity], self.keys[identity], {"relay": relay, "state": bool(on)}, job)
        self.update_card(identity)
        return True
    def zone_off(self):
        ids = [i for i in self.nodes if self.proxies[i].isVisible() and self.health.get(i) == "Online"]
        if not ids:
            self.log("warning", "No online nodes in this zone.")
            return
        if QMessageBox.question(self, "Zone OFF", f"Schedule OFF for every relay on {len(ids)} online nodes?") != QMessageBox.StandardButton.Yes:
            return
        now = time.time()
        for identity in ids:
            for relay in range(1, len(self.states[identity]["relays"]) + 1):
                self.store.add_job(identity, relay, False, now + relay)
        self.refresh_jobs()
    def new_schedule(self):
        if not self.nodes:
            return
        dialog = ScheduleDialog(self.nodes, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.add_job(dialog.node.currentData(), dialog.relay.value(), dialog.state.currentText() == "ON", dialog.due())
            self.refresh_jobs()
            self.tabs.setCurrentIndex(1)
    def refresh_jobs(self):
        jobs = self.store.jobs()
        self.jobs.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            values = [job["node"] + f" / {job['relay']}", "ON" if job["state"] else "OFF",
                      datetime.fromtimestamp(job["due"]).strftime("%Y-%m-%d %H:%M:%S"), job["status"], job["detail"]]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.jobs.setItem(row, column, item)
            button = QPushButton("Cancel")
            button.setEnabled(job["status"] == "Pending")
            button.clicked.connect(lambda checked=False, identity=job["id"]: self.cancel_job(identity))
            self.jobs.setCellWidget(row, 5, button)
        self.jobs.resizeColumnsToContents()
    def cancel_job(self, identity):
        self.store.cancel_job(identity)
        self.refresh_jobs()
    def tick(self):
        if not self.ready or self.closing:
            return
        now = time.time()
        # Schedules get priority over polling. Busy nodes are handled in due_jobs.
        due_jobs = self.store.claim_due(now)
        for job, identity, relay, state, due in due_jobs:
            if now - due > 30:
                self.store.finish_job(job, "Missed", "More than 30 seconds overdue")
            elif identity in self.busy:
                # No send happened. Defer this job briefly, preserving its original due time.
                self.store.finish_job(job, "Pending")
            else:
                self.command(identity, relay, bool(state), job)
        if due_jobs:
            self.refresh_jobs()
        if time.monotonic() - self.last_poll >= 2.5:
            self.last_poll = time.monotonic()
            for identity, node in self.nodes.items():
                if identity not in self.busy and self.keys.get(identity):
                    self.busy[identity] = "poll"
                    self.network.submit(node, self.keys[identity])
                    self.update_card(identity)
        self.draw_charts()
    def received(self, identity, value, error, latency, job):
        self.busy.pop(identity, None)
        if identity not in self.nodes:
            return
        previous = self.health.get(identity)
        self.health[identity] = "Offline" if error else "Online"
        if error:
            if previous == "Online":
                self.statusBar().showMessage(self.nodes[identity]["name"] + " went offline", 12000)
                QApplication_beep()
            self.history[identity].append({"time": time.monotonic()})
        else:
            self.states[identity] = value
            self.history[identity].append(dict(value, latency=latency, time=time.monotonic()))
        if job:
            self.store.finish_job(job, "Unknown" if error else "Applied", error)
            self.refresh_jobs()
        self.update_card(identity)
        self.update_summary()
        if identity == self.selected:
            self.draw_charts()
    def closeEvent(self, event):
        if not self.closing:
            self.closing = True
            self.timer.stop()
            self.network.finished.connect(self.close)
            self.network.stop()
        if self.network.isRunning():
            self.statusBar().showMessage("Closing network connections…")
            event.ignore()
        else:
            event.accept()

def QApplication_beep():
    from PyQt6.QtWidgets import QApplication
    QApplication.beep()
