import argparse
import hmac
import json
import os
from pathlib import Path
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
import time

OFFLINE_AFTER = 12
ID = re.compile(r"[a-zA-Z0-9_-]{1,32}")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
}


class Hub(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status, value, content_type="application/json"):
        body = json.dumps(value).encode() if content_type == "application/json" else value
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        supplied = self.headers.get("Authorization", "").encode()
        if hmac.compare_digest(supplied, self.server.authorization):
            return True
        self.reply(401, {"error": "Enter the hub key."})
        return False

    def do_GET(self):
        if self.path in ASSETS:
            filename, content_type = ASSETS[self.path]
            body = Path(__file__).with_name(filename).read_bytes()
            self.reply(200, body, content_type + "; charset=utf-8")
        elif self.path == "/api/devices":
            if not self.authorized():
                return
            with self.server.lock:
                now = time.monotonic()
                devices = [
                    {"id": key, "online": now - board["seen"] < OFFLINE_AFTER,
                     "actual": board["actual"], "desired": board["desired"]}
                    for key, board in sorted(self.server.boards.items())
                ]
            self.reply(200, devices)
        else:
            self.reply(404, {"error": "Page not found."})

    def do_POST(self):
        if self.path not in ("/api/sync", "/api/relay"):
            self.reply(404, {"error": "Page not found."})
            return
        if not self.authorized():
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not ID.fullmatch(data["id"]):
                raise ValueError
        except (ValueError, UnicodeError, TimeoutError):
            self.reply(400, {"error": "Invalid request."})
            return
        if self.path == "/api/sync":
            self.sync(data)
        else:
            self.set_relay(data)

    def sync(self, data):
        actual = {key: data.get(key) for key in ("fan", "light")}
        if any(type(value) is not bool for value in actual.values()):
            self.reply(400, {"error": "Invalid relay state."})
            return
        with self.server.lock:
            now = time.monotonic()
            board = self.server.boards.get(data["id"])
            if board is None or now - board["seen"] >= OFFLINE_AFTER or data.get("reset") is True:
                board = {"desired": {"fan": False, "light": False}}
                self.server.boards[data["id"]] = board
            board.update(seen=now, actual=actual)
            desired = board["desired"]
            body = f"{int(desired['fan'])}{int(desired['light'])}\n".encode()
        self.reply(200, body, "text/plain; charset=ascii")

    def set_relay(self, data):
        relay, on = data.get("relay"), data.get("on")
        if relay not in ("fan", "light") or type(on) is not bool:
            self.reply(400, {"error": "Invalid relay command."})
            return
        with self.server.lock:
            board = self.server.boards.get(data["id"])
            online = board is not None and time.monotonic() - board["seen"] < OFFLINE_AFTER
            if online:
                board["desired"][relay] = on
        if online:
            self.reply(200, {"queued": True})
        else:
            self.reply(409, {"error": "This board is offline."})


def make_server(bind, port, key):
    server = ThreadingHTTPServer((bind, port), Hub)
    server.authorization = b"Bearer " + key.encode()
    server.boards = {}
    server.lock = Lock()
    return server


def main():
    parser = argparse.ArgumentParser(description="Run the local Wi-Fi relay dashboard.")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    key = os.environ.get("ESP_HUB_KEY", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,64}", key):
        parser.error("Set ESP_HUB_KEY to a unique 16–64 character key using letters, digits, _ or -.")
    with make_server(args.bind, args.port, key) as server:
        print(f"Dashboard running on port {args.port}. Press Ctrl+C to stop.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
