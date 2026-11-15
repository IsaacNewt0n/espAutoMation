# ESP32 Relay Desk

Python desktop controller for multiple ESP32 nodes. The host computer is the master and communicates directly with each ESP32 over local Wi-Fi. Nodes serve HTTP on port 80 and answer UDP discovery on port 4210. BLE and an Uno bridge are outside this implementation.

## Install and start

1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Run python -m venv .venv.
4. On Windows run .venv\\Scripts\\activate. On macOS/Linux run source .venv/bin/activate.
5. Run python -m pip install -r requirements.txt.
6. Run python app.py.

Use Discover, select a device, and choose Add / Configure to enter its key. You can enter a device ID and IPv4 address manually. Configure also changes an existing node's address. Remove forgets its registration. Devices are polled automatically every 2.5 seconds. Failed requests disable controls until polling succeeds. Commands use explicit ON/OFF values and feedback from the node.

Device addresses are saved atomically under ESP32RelayDesk in APPDATA on Windows or your home folder elsewhere. Keys are kept in memory and must be entered each session. Configuration failures appear in a startup dialog.

## Flash each node

1. Install the Espressif ESP32 board package in Arduino IDE and ArduinoJson version 7 through Library Manager.
2. Open firmware/RelayNode/RelayNode.ino.
3. Copy config.example.h to config.h in the same folder.
4. Enter SSID, password, unique device ID, and a different long random API key for each board.
5. Select relay output pins in PINS. The default is GPIO 26 and 27 for a classic ESP32. Configure 2, 4 or 8 channels with suitable output GPIOs for your exact board. Avoid flash pins, input-only pins and boot-strapping pins. Set ACTIVE_LOW to your module's polarity.
6. Select the exact ESP32 board and USB port, then compile and upload.
7. Connect the computer and nodes to the same trusted Wi-Fi network. Use DHCP reservations for stable IP addresses. Permit outbound HTTP and UDP discovery in the host firewall. If the router blocks broadcast or isolates wireless clients, enter the reserved address manually and enable client-to-client access.

Relays start OFF after boot and retain their last state on network loss. A power cycle returns them to OFF. Output initialization cannot guarantee hardware power-up behavior; use suitable pull resistors and relay hardware. GPIO state confirms the commanded output. Contact, fan operation or load current confirmation requires feedback sensors and additional firmware.

The API uses HTTP bearer keys over a trusted isolated LAN. It has no TLS. Do not expose it to the Internet. Confirm module logic voltage compatibility and test with loads disconnected. Mains wiring requires appropriately rated enclosure, isolation, protection and qualified installation.

## Protocol

GET /status requires Authorization with value Bearer followed by a space and the device key.

POST /relay uses the same header and application/json:
{"device_id":"esp32_01","relay":1,"state":"ON"}

Relay numbering starts at 1. Repeating an ON command keeps the output ON. Both endpoints return:
{"device_id":"esp32_01","ip":"192.168.1.30","mac":"AA:BB:CC:DD:EE:FF","rssi":-55,"relays":[true,false]}

A UDP broadcast containing ESP_RELAY_DISCOVER_V1 to port 4210 returns a JSON device_id from each node. Discovery is unauthenticated. The application validates identity through the authenticated status endpoint before enabling controls.

## Verification and deployment

Python syntax was checked during preparation. Physical boards, desktop rendering, network reconnection, relay wiring and firmware compilation still require validation on your target system. Treat this release as an integration candidate. Production acceptance should exercise multiple boards, wrong keys, node reboot, Wi-Fi interruption, repeated commands and application restart with your actual hardware.

PyQt6 licensing must suit your distribution model. Dependencies are version bounded; freeze validated versions for a deployment release.
