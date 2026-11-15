# Relay Desk

A PyQt6 desktop console for ESP32 relay nodes over local Wi-Fi and Bluetooth Low Energy. The computer acts as the master. The included firmware provides the same authenticated JSON RPC interface over HTTP and BLE GATT.

## Features

- Movable, named node cards, animated output toggles and pulsing connection LEDs.
- UDP and BLE discovery, manual address entry, and independently reconnecting nodes.
- SQLite storage for node names, zones, relay labels, floor-plan positions and one-shot schedules.
- OS credential storage through keyring, with session-only fallback when unavailable.
- Zone-wide OFF operations with per-command results in the schedule journal.
- Countdown timers and local date/time schedules, cancellable before sending.
- RSSI, request round-trip latency, and optional measured DC current / estimated DC power plots.
- A bounded, colour-coded packet console with authentication keys omitted.

## Run the desktop app

Use Python 3.11 or newer. From this desktop directory:

    python -m venv .venv

Activate it on Windows:

    .venv\Scripts\activate

Or on macOS/Linux:

    source .venv/bin/activate

Then:

    python -m pip install -r requirements.txt
    python app.py

requirements-tested.txt records the directly used versions tested during preparation. The SQLite file lives in ESP32RelayDesk under APPDATA on Windows or the home directory elsewhere. Set ESP_DESK_DATA to a dedicated directory to override it. A single-instance lock protects schedule execution.

The app imports registrations from the earlier nodes.json format on first use. Wi-Fi addresses migrate. Re-enter keys in Edit node. Firmware must be updated to this version for the new RPC protocol.

## Flash an ESP32

The provided PlatformIO environment targets the classic ESP32 Dev Module. The ESP32 must support BLE for Bluetooth operation. Confirm the exact board and usable GPIOs before uploading.

1. Copy firmware/RelayNode/config.example.h to config.h in the same folder.
2. Fill in SSID and password. Use a unique DEVICE_ID of 1–20 letters, digits, underscores or hyphens for each node.
3. Generate a key using python -c "import secrets; print(secrets.token_urlsafe(24))" and paste it into API_KEY.
4. Select output pins in PINS. Two channels use GPIO 26 and 27 by default. For 4 or 8 channels, extend the array using valid output GPIOs for the board. Avoid boot-strapping, flash and input-only pins. Confirm active-low polarity and 3.3 V logic compatibility.
5. Install PlatformIO and run from the firmware folder:

       pio run -e esp32dev
       pio run -e esp32dev --target upload

Arduino IDE is also supported. Open RelayNode.ino, install the Espressif ESP32 board package, ArduinoJson 7.4.2 and NimBLE-Arduino 2.3.6. Select an application partition large enough for Wi-Fi and BLE, such as Huge APP. Set the NimBLE maximum connection count to one for a single-controller deployment. The PlatformIO build specifies this automatically.

The example configuration is excluded from actual credentials. config.h is gitignored. Never commit your filled configuration.

## Connect and arrange nodes

Connect the computer and ESP32s to the same trusted LAN. Reserve each ESP32 IP in the router's DHCP settings. Enable client-to-client traffic. Permit outbound HTTP port 80 and UDP port 4210. Broadcast discovery works on the local subnet; manually enter an IPv4 address across routed subnets.

Click Discover nodes. Discovered devices start in Unassigned and require their key. Select a card title and click Edit selected, or use the card's Edit button. Set its name, zone, transport, address, key and comma-separated relay labels. Relay labels follow the pin-array order.

For BLE, enable the host's Bluetooth adapter and scanning permissions. Select ble and enter the BLE address on Windows/Linux or platform UUID on macOS. Discovery fills these automatically. The board advertises Relay: followed by its device ID. One transport is selected per node. Switch transport in Edit when no request is active.

Drag a card title to rearrange the floor plan. Positions save on release. Click a title to select its telemetry. Use the zone dropdown to filter cards.

## Commands, timers and failures

A switch moves only after the board acknowledges its GPIO state. Offline controls are disabled. An interrupted command has an unknown outcome until a subsequent status poll succeeds.

All relays OFF creates individual OFF jobs for visible online nodes. They are serialized per node; results appear in Timers & schedules. This operation is not electrically simultaneous across nodes.

New timer / schedule creates a one-shot command. Choose a countdown or a local date/time. Schedules require the desktop application to remain running. Pending jobs more than 30 seconds late are marked Missed. A restart marks already-overdue jobs Missed and interrupted sends Unknown. Neither is replayed. An offline node causes its due job to fail. Cancel is available while a job is Pending.

The firmware starts all outputs OFF. An independent FreeRTOS watchdog turns them OFF after FAILSAFE_MS without an authenticated request, default 30 seconds. The watchdog runs separately from HTTP handling. Reconnecting does not restore previous ON outputs. Both Wi-Fi and BLE requests refresh this deadline.

## Telemetry and sensors

RSSI reports Wi-Fi signal in dBm, even when the selected transport is BLE. Latency measures an authenticated RPC round trip, including BLE connection setup when needed. Blank sensor plots indicate unavailable data.

To add a calibrated analog DC current sensor, set CURRENT_ADC_PIN to a suitable ADC1 input, CURRENT_ZERO_MV and CURRENT_MV_PER_AMP to its calibrated characteristics, and FIXED_VOLTAGE to the load voltage. Sensor voltage must stay within the ESP32 ADC input range. The firmware reports current in amperes and estimates power as current times fixed voltage. This measurement path is for DC loads. AC power metering needs appropriate hardware and signal processing.

GPIO feedback cannot prove a mechanical contact switched or a load operates. Add contact/current feedback appropriate to your installation for that requirement. Relay power-up transients also depend on module circuitry and pull resistors.

## Protocol

Wi-Fi sends POST /rpc with Authorization set to Bearer followed by a space and the node key. Body:

    {"request_id":"unique-id","device_id":"esp32_01","op":"set","relay":1,"state":true}

For status use op=status and omit relay/state. Relays are numbered from 1. Set commands carry absolute states. Response:

    {"request_id":"unique-id","device_id":"esp32_01","mac":"AA:BB:CC:DD:EE:FF","ip":"192.168.1.30","rssi":-55,"relays":[true,false],"uptime_ms":50000}

The application checks request ID, device ID and state types. Errors contain error and request_id when available. Requests are limited to 512 bytes in firmware. BLE uses service 8f4c1000-9b3e-4d8a-a864-1b7c2d6f3900 and read/write characteristic 8f4c1001-9b3e-4d8a-a864-1b7c2d6f3900. Write the same JSON plus a key property with response=True, then read the matching response. The single BLE controller serializes exchanges.

UDP broadcast ESP_RELAY_DISCOVER_V2 to port 4210 returns device_id. Discovery is advisory and does not enable control until an authenticated response validates identity.

## Styling and architecture

widgets.py contains the colour palette, card layout, LED painting and the 180 ms toggle animation. window.py composes the floor plan, graphs, console and schedule controls. dialogs.py handles configuration forms. model.py owns SQLite state and payload validation. network.py runs asyncio and BLE on a dedicated Qt thread, with per-node locks and request deadlines.

Change STYLE in widgets.py to adjust colours and fonts. Plot colours are specified where window.py constructs the four PlotWidgets. Charts retain the latest 180 samples and the console retains 1,000 text blocks. One-second GUI maintenance and 2.5-second network polling keep network work off the GUI thread. A specific 60 FPS guarantee requires profiling on the deployment hardware.

## Testing and deployment

From the desktop directory:

    python -m unittest discover -s tests -v

The tests use an actual local HTTP test server, a mocked BLE client, temporary SQLite databases and offscreen Qt rendering. They check independent commands, authentication rejection, state validation, restart handling and UI behaviour. Physical BLE radio behaviour, Wi-Fi reconnection, relay power-up and sensor calibration require bench testing.

HTTP and application-key BLE access are intended for a trusted local network / controlled radio environment. Transport encryption and BLE bonding are not configured in this build. Use an isolated control network and do not publish the HTTP endpoint to the Internet. An installation that needs authenticated encrypted transport must add and validate TLS or bonded BLE before deployment.

Hardware acceptance should cover board reboot, dropped Wi-Fi, lost BLE connection, stalled desktop, watchdog expiry, wrong keys, repeated relay commands, all configured channels and sensor calibration. Match mains-rated relays, enclosure and protection to your loads and use qualified installation.

Review PyQt6 GPL/commercial licensing before distributing a proprietary application. Keep a validated dependency set for each target operating system.
