"""One asyncio loop on a dedicated Qt thread. At most one request per node."""
import asyncio
import json
import socket
import time
import uuid
import aiohttp
from bleak import BleakClient, BleakScanner
from PyQt6.QtCore import QThread, pyqtSignal
from model import validate_status

SERVICE = "8f4c1000-9b3e-4d8a-a864-1b7c2d6f3900"
RPC = "8f4c1001-9b3e-4d8a-a864-1b7c2d6f3900"

class Network(QThread):
    result = pyqtSignal(str, object, str, float, object)
    found = pyqtSignal(object)
    log = pyqtSignal(str, str)
    ready = pyqtSignal()
    discovery_done = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.loop = None
        self.stop_requested = False
        self.clients = {}
        self.addresses = {}
        self.locks = {}
    def run(self):
        asyncio.run(self.main())
    async def main(self):
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        if self.stop_requested:
            self.stop_event.set()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as self.session:
            self.ready.emit()
            await self.stop_event.wait()
            tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.gather(*(self.disconnect(c) for c in self.clients.values()))
    async def disconnect(self, client):
        try:
            await asyncio.wait_for(client.disconnect(), timeout=3)
        except Exception:
            pass
    def stop(self):
        self.stop_requested = True
        if self.loop and hasattr(self, "stop_event"):
            self.loop.call_soon_threadsafe(self.stop_event.set)
    def submit(self, node, key, command=None, job=None):
        asyncio.run_coroutine_threadsafe(self.request(dict(node), key, command, job), self.loop)
    async def request(self, node, key, command, job):
        identity = node["id"]
        async with self.locks.setdefault(identity, asyncio.Lock()):
            started = time.perf_counter()
            request_id = uuid.uuid4().hex[:12]
            payload = {"request_id": request_id, "device_id": identity, "op": "set" if command else "status"}
            if command:
                payload.update(command)
            self.log.emit("info", identity + " TX " + json.dumps(payload))
            try:
                async with asyncio.timeout(8):
                    if node["transport"] == "wifi":
                        async with self.session.post("http://" + node["address"] + "/rpc", json=payload,
                                                     headers={"Authorization": "Bearer " + key}) as response:
                            if response.status != 200:
                                raise ValueError("HTTP " + str(response.status))
                            raw = await response.content.read(4097)
                    else:
                        client = self.clients.get(identity)
                        if client and self.addresses.get(identity) != node["address"]:
                            await self.disconnect(client)
                            client = None
                        if client is None or not client.is_connected:
                            client = BleakClient(node["address"], timeout=5)
                            self.clients[identity] = client
                            self.addresses[identity] = node["address"]
                            await client.connect()
                        wire = dict(payload, key=key)
                        encoded = json.dumps(wire, separators=(",", ":")).encode()
                        if len(encoded) > 512:
                            raise ValueError("BLE request too large")
                        await client.write_gatt_char(RPC, encoded, response=True)
                        raw = bytes(await client.read_gatt_char(RPC))
                    if len(raw) > 4096:
                        raise ValueError("Response too large")
                    value = validate_status(json.loads(raw), identity, request_id)
                    if command and value["relays"][command["relay"] - 1] != command["state"]:
                        raise ValueError("Output state differs from command")
                latency = (time.perf_counter() - started) * 1000
                self.log.emit("success", identity + " RX " + json.dumps(value))
                self.result.emit(identity, value, "", latency, job)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                client = self.clients.pop(identity, None)
                if client:
                    await self.disconnect(client)
                self.log.emit("error", identity + " " + str(error))
                self.result.emit(identity, None, str(error) or "Request timed out", 0, job)
    def discover(self):
        asyncio.run_coroutine_threadsafe(self.scan(), self.loop)
    async def scan(self):
        await asyncio.gather(self.scan_wifi(), self.scan_ble())
        self.discovery_done.emit()
    async def scan_wifi(self):
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            udp.setblocking(False)
            await self.loop.sock_sendto(udp, b"ESP_RELAY_DISCOVER_V2", ("255.255.255.255", 4210))
            async with asyncio.timeout(3):
                while True:
                    data, address = await self.loop.sock_recvfrom(udp, 512)
                    try:
                        packet = json.loads(data)
                        identity = packet["device_id"]
                        if not isinstance(identity, str) or not identity or len(identity) > 32:
                            continue
                        self.found.emit({"id": identity, "address": address[0], "transport": "wifi"})
                    except (ValueError, KeyError, TypeError):
                        continue
        except TimeoutError:
            pass
        except OSError as error:
            self.log.emit("warning", "Wi-Fi discovery: " + str(error))
        finally:
            udp.close()
    async def scan_ble(self):
        try:
            devices = await BleakScanner.discover(timeout=4, return_adv=True, service_uuids=[SERVICE])
            for device, advertisement in devices.values():
                name = advertisement.local_name or device.name or ""
                if name.startswith("Relay:"):
                    self.found.emit({"id": name[6:], "address": device.address, "transport": "ble"})
        except Exception as error:
            self.log.emit("warning", "BLE discovery: " + str(error))
