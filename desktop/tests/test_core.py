import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from aiohttp import web, ClientSession
from model import Store, validate_status
from network import Network

class PersistenceTests(unittest.TestCase):
    def test_recovery_never_replays_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            node = {"id": "board", "name": "Fan", "labels": ["Fan"], "zone": "Garage", "x": 10, "y": 30}
            store.save_node(node)
            claimed = store.add_job("board", 1, True, time.time() - 1)
            self.assertEqual(len(store.claim_due(time.time())), 1)
            missed = store.add_job("board", 1, True, time.time() - 1)
            future = store.add_job("board", 1, False, time.time() + 100)
            store.db.close()
            store = Store(directory)
            self.assertEqual(store.nodes(), [node])
            statuses = {job["id"]: job["status"] for job in store.jobs()}
            self.assertEqual(statuses, {claimed: "Unknown", missed: "Missed", future: "Pending"})
            store.remove_node("board")
            self.assertEqual(next(j for j in store.jobs() if j["id"] == future)["status"], "Cancelled")
            store.db.close()

    def test_status_validation(self):
        good = {"device_id": "board", "request_id": "r", "relays": [True, False], "rssi": -60}
        self.assertEqual(validate_status(good, "board", "r"), good)
        for invalid in [dict(good, relays=[1]), dict(good, request_id="old"),
                        dict(good, device_id="wrong"), dict(good, power_w=float("nan")),
                        dict(good, error="Unauthorized")]:
            with self.assertRaises(ValueError):
                validate_status(invalid, "board", "r")

class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.states = {"a": [False, False], "b": [False, False]}
        self.active = 0
        self.max_active = 0
        async def rpc(request):
            if request.headers.get("Authorization") != "Bearer test-key":
                return web.Response(status=401)
            data = await request.json()
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            await asyncio.sleep(.02)
            if data["op"] == "set":
                self.states[data["device_id"]][data["relay"] - 1] = data["state"]
            self.active -= 1
            return web.json_response({"device_id": data["device_id"], "request_id": data["request_id"],
                                      "relays": self.states[data["device_id"]], "rssi": -60})
        app = web.Application()
        app.router.add_post("/rpc", rpc)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await self.site.start()
        self.port = self.site._server.sockets[0].getsockname()[1]
        self.network = Network()
        self.network.session = ClientSession()
        self.results = []
        self.logs = []
        self.network.result.connect(lambda *args: self.results.append(args))
        self.network.log.connect(lambda level, value: self.logs.append(value))
    async def asyncTearDown(self):
        await self.network.session.close()
        await self.runner.cleanup()
    def node(self, identity):
        return {"id": identity, "address": f"127.0.0.1:{self.port}", "transport": "wifi"}
    async def test_commands_isolated_serialized_and_authenticated(self):
        await asyncio.gather(
            self.network.request(self.node("a"), "test-key", {"relay": 1, "state": True}, None),
            self.network.request(self.node("a"), "test-key", {"relay": 2, "state": True}, None))
        self.assertEqual(self.max_active, 1)
        await self.network.request(self.node("b"), "test-key", None, None)
        self.assertEqual(self.states, {"a": [True, True], "b": [False, False]})
        self.assertTrue(all(not result[2] for result in self.results))
        await self.network.request(self.node("a"), "wrong", {"relay": 1, "state": False}, "job")
        self.assertIn("401", self.results[-1][2])
        self.assertEqual(self.states["a"], [True, True])
        self.assertTrue(all("test-key" not in line for line in self.logs))
    async def test_ble_round_trip(self):
        class FakeClient:
            def __init__(self, address, timeout):
                self.is_connected = False
            async def connect(self):
                self.is_connected = True
            async def disconnect(self):
                self.is_connected = False
            async def write_gatt_char(self, characteristic, data, response):
                self.data = json.loads(data)
                assert response is True
                assert self.data["key"] == "test-key"
            async def read_gatt_char(self, characteristic):
                return json.dumps(dict(device_id="a", request_id=self.data["request_id"],
                                       relays=[True, False])).encode()
        with patch("network.BleakClient", FakeClient):
            await self.network.request({"id": "a", "address": "AA:BB", "transport": "ble"},
                                       "test-key", {"relay": 1, "state": True}, None)
        self.assertEqual(self.results[-1][2], "")
        self.assertTrue(self.results[-1][1]["relays"][0])
        self.assertTrue(all("test-key" not in line for line in self.logs))

if __name__ == "__main__":
    unittest.main()
