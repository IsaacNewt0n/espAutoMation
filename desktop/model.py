"""Persistent configuration and schedule journal. Network state stays in memory."""
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

class Store:
    def __init__(self, directory=None, recover=True):
        root = Path(directory or os.environ.get("ESP_DESK_DATA", Path(os.environ.get("APPDATA", Path.home())) / "ESP32RelayDesk"))
        root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "relaydesk.sqlite3")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY, config TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, node TEXT NOT NULL, relay INTEGER,
          state INTEGER, due REAL, status TEXT, detail TEXT);
        """)
        # An interrupted send may already have reached a board. Never replay it.
        if recover:
            self.recover_jobs()
        legacy = root / "nodes.json"
        if not self.nodes() and legacy.exists():
            for identity, old in json.loads(legacy.read_text()).items():
                self.save_node({"id": identity, "name": identity, "zone": "Workshop", "transport": "wifi",
                                "address": old.get("ip", ""), "labels": [], "x": 0, "y": 0})
    def nodes(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT config FROM nodes ORDER BY id")]
    def recover_jobs(self):
        with self.db:
            self.db.execute("UPDATE jobs SET status='Unknown',detail='Application stopped during command' WHERE status='Sending'")
            self.db.execute("UPDATE jobs SET status='Missed',detail='Application was closed at due time' WHERE status='Pending' AND due<=?", (time.time(),))
    def save_node(self, node):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO nodes VALUES (?,?)", (node["id"], json.dumps(node)))
    def remove_node(self, identity):
        with self.db:
            self.db.execute("DELETE FROM nodes WHERE id=?", (identity,))
            self.db.execute("UPDATE jobs SET status='Cancelled',detail='Node removed' WHERE node=? AND status='Pending'", (identity,))
    def add_job(self, node, relay, state, due):
        identity = uuid.uuid4().hex
        with self.db:
            self.db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,'Pending','')", (identity, node, relay, int(state), due))
        return identity
    def jobs(self):
        keys = ("id", "node", "relay", "state", "due", "status", "detail")
        return [dict(zip(keys, row)) for row in self.db.execute("SELECT * FROM jobs ORDER BY due DESC LIMIT 200")]
    def claim_due(self, now):
        with self.db:
            rows = list(self.db.execute("SELECT id,node,relay,state,due FROM jobs WHERE status='Pending' AND due<=?", (now,)))
            for identity, *_ in rows:
                self.db.execute("UPDATE jobs SET status='Sending' WHERE id=?", (identity,))
        return rows
    def finish_job(self, identity, status, detail=""):
        with self.db:
            self.db.execute("UPDATE jobs SET status=?,detail=? WHERE id=?", (status, detail, identity))
    def cancel_job(self, identity):
        with self.db:
            self.db.execute("UPDATE jobs SET status='Cancelled' WHERE id=? AND status='Pending'", (identity,))

def validate_status(value, identity, request_id):
    if not isinstance(value, dict) or value.get("request_id") != request_id:
        raise ValueError("Unmatched response")
    if value.get("error"):
        raise ValueError(str(value["error"]))
    if value.get("device_id") != identity:
        raise ValueError("Device identity mismatch")
    relays = value.get("relays")
    if not isinstance(relays, list) or not 1 <= len(relays) <= 8 or any(type(v) is not bool for v in relays):
        raise ValueError("Invalid relay states")
    for metric in ("rssi", "current_a", "power_w"):
        v = value.get(metric)
        if v is not None and (type(v) not in (int, float) or not -1e9 < v < 1e9):
            raise ValueError("Invalid telemetry")
    return value
