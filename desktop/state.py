import json
import os
from pathlib import Path

PATH = Path(os.environ.get("APPDATA", Path.home())) / "ESP32RelayDesk" / "nodes.json"

def load():
    if not PATH.exists():
        return {}
    data = json.loads(PATH.read_text())
    if not isinstance(data, dict):
        raise ValueError("Invalid device configuration")
    return data

def save(nodes):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(nodes, indent=2))
    temporary.replace(PATH)
