"""Headless Qt smoke test and rendering. All displayed telemetry is simulated."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase, QFont
from PyQt6.QtTest import QTest
from model import Store
from window import Window
from network import Network
from widgets import STYLE

APP = QApplication.instance() or QApplication([])
if os.path.exists("C:/Windows/Fonts/segoeui.ttf"):
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    APP.setFont(QFont("Segoe UI", 10))
APP.setStyleSheet(STYLE)

class UiTests(unittest.TestCase):
    def test_network_thread_shutdown(self):
        network = Network()
        network.start()
        QTest.qWait(100)
        network.stop()
        self.assertTrue(network.wait(5000))

    def test_cards_telemetry_toggles_and_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            for i, name in enumerate(["Workshop ventilation", "Garage lighting", "Server room"]):
                store.save_node({"id": f"esp32_0{i}", "name": name, "zone": "Workshop" if i == 0 else "Garage",
                                 "transport": "wifi" if i < 2 else "ble", "address": f"192.168.1.{30+i}",
                                 "labels": ["Fan", "Work lights", "Exhaust", "Auxiliary"], "x": i * 322, "y": 0})
            with patch("window.keyring.get_password", return_value="test-key"):
                window = Window(store, start_network=False)
            window.network.submit = lambda *args: None
            window.show()
            for identity in window.nodes:
                window.health[identity] = "Online"
                window.states[identity] = {"relays": [True, False, False, True], "rssi": -52, "mac": "AA:BB:CC:DD:EE:FF"}
                for i in range(40):
                    window.history[identity].append({"time": time.monotonic() - 40 + i, "latency": 22 + i % 4, "rssi": -51 - i % 3})
                window.update_card(identity)
            window.select("esp32_00")
            window.update_summary()
            window.log("info", "UI test · simulated nodes and telemetry")
            QTest.qWait(250)
            toggle = window.cards["esp32_00"].toggles[0]
            self.assertTrue(toggle.isChecked())
            requested = []
            toggle.requested.connect(requested.append)
            toggle.click()
            self.assertEqual(requested, [False])
            self.assertTrue(toggle.isChecked())  # Wait for acknowledged state.
            window.received("esp32_00", {"relays": [False, False, False, True], "rssi": -52}, "", 20, None)
            self.assertFalse(toggle.isChecked())
            window.health["esp32_00"] = "Offline"
            window.update_card("esp32_00")
            self.assertFalse(toggle.isEnabled())
            window.health["esp32_00"] = "Online"
            window.update_card("esp32_00")
            window.proxies["esp32_00"].setPos(20, 30)
            window.save_position("esp32_00")
            self.assertEqual(store.nodes()[0]["x"], 20)
            window.zone.setCurrentText("Workshop")
            self.assertFalse(window.proxies["esp32_01"].isVisible())
            window.zone.setCurrentText("All zones")
            window.reset_view()
            window.draw_charts()
            QTest.qWait(100)
            output = os.environ.get("ESP_DESK_SCREENSHOT")
            if output:
                self.assertTrue(window.grab().save(output))
            window.close()
            APP.processEvents()
            store.db.close()

    def test_schedule_dispatch_and_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            store.save_node({"id": "board", "name": "Board", "zone": "Workshop", "transport": "wifi",
                             "address": "127.0.0.1", "labels": ["Fan"], "x": 0, "y": 0})
            with patch("window.keyring.get_password", return_value="test-key"):
                window = Window(store, start_network=False)
            window.ready = True
            window.health["board"] = "Online"
            window.states["board"] = {"relays": [True]}
            window.last_poll = time.monotonic()
            sent = []
            window.network.submit = lambda *args: sent.append(args)
            job = store.add_job("board", 1, False, time.time() - 1)
            window.tick()
            self.assertEqual(sent[0][2], {"relay": 1, "state": False})
            self.assertEqual(sent[0][3], job)
            self.assertEqual(store.jobs()[0]["status"], "Sending")
            window.tick()
            self.assertEqual(len(sent), 1)
            window.received("board", {"relays": [False]}, "", 1, job)
            self.assertEqual(store.jobs()[0]["status"], "Applied")
            window.health["board"] = "Offline"
            failed = store.add_job("board", 1, True, time.time() - 1)
            window.tick()
            self.assertEqual(next(j for j in store.jobs() if j["id"] == failed)["status"], "Failed")
            self.assertEqual(len(sent), 1)
            window.close()
            APP.processEvents()
            store.db.close()

if __name__ == "__main__":
    unittest.main()
