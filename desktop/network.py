import json
import socket
from urllib.request import Request, build_opener, ProxyHandler
from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

class Signals(QObject):
    done = pyqtSignal(str, object, str)

class RequestTask(QRunnable):
    def __init__(self, identity, node, command=None):
        super().__init__()
        self.signals = Signals()
        self.identity, self.node, self.command = identity, node, command

    def run(self):
        try:
            body = json.dumps(self.command).encode() if self.command is not None else None
            path = "/relay" if body else "/status"
            request = Request("http://" + self.node["ip"] + path, body,
                              {"Authorization": "Bearer " + self.node["key"],
                               "Content-Type": "application/json"})
            with build_opener(ProxyHandler({})).open(request, timeout=2) as reply:
                value = json.loads(reply.read(4097))
            if value["device_id"] != self.identity:
                raise ValueError("Device identity mismatch")
            states = value["relays"]
            if not isinstance(states, list) or not 1 <= len(states) <= 8 or any(type(s) is not bool for s in states):
                raise ValueError("Invalid relay status")
            self.signals.done.emit(self.identity, value, "")
        except Exception as error:
            self.signals.done.emit(self.identity, None, str(error))

class Discovery(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = Signals()

    def run(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                udp.settimeout(2)
                udp.sendto(b"ESP_RELAY_DISCOVER_V1", ("255.255.255.255", 4210))
                for _ in range(128):
                    try:
                        data, address = udp.recvfrom(512)
                    except socket.timeout:
                        break
                    try:
                        value = json.loads(data)
                        identity = value["device_id"]
                        if not isinstance(identity, str) or not identity or len(identity) > 32:
                            continue
                        self.signals.done.emit(identity, {"ip": address[0]}, "")
                    except (ValueError, KeyError):
                        continue
        except OSError as error:
            self.signals.done.emit("", None, str(error))
