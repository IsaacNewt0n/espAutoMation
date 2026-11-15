# espAutoMation Wi-Fi dashboard

One dashboard controls the fan and light relays on each connected board. Run the hub on a computer that stays on while you use the controls. The computer, boards, and phones or browsers must be able to reach each other on the same local network. Use a trusted LAN and keep port 8080 off the public Internet. The local connection uses HTTP.

## 1. Run the hub

Install Python 3.10 or newer. From this folder in PowerShell, generate a key once, copy it for use in the browser and board configuration, and run the hub:

    $env:ESP_HUB_KEY = python -c "import secrets; print(secrets.token_urlsafe(24))"
    $env:ESP_HUB_KEY
    python hub.py

Reuse your saved key when restarting the hub. For macOS or Linux, set the same variable with: export ESP_HUB_KEY='your-saved-key'

Open http://localhost:8080 on the hub and enter the key. Run ipconfig on Windows to find the hub's Wi-Fi IPv4 address. From another device, use http://HUB_IP:8080. If Windows asks, allow Python on the private network.

## 2. Add a board

Copy firmware/include/config.example.h to firmware/include/config.h. Enter the Wi-Fi network, password, hub IPv4 address, and hub key. Set a unique deviceId for each board. IDs use 1–32 letters, digits, hyphens, or underscores.

The included profiles are ESP32 Dev Module and Arduino Uno WiFi Rev2. An Arduino board without networking needs compatible Wi-Fi hardware and a matching firmware profile.

| Profile | Fan output | Light output |
| --- | --- | --- |
| esp32dev | GPIO 26 | GPIO 27 |
| uno_wifi_rev2 | D5 | D6 |

Match each pin and its active-low setting to the relay module. Check your relay module's input compatibility with the board before connecting it. Check operation with the fan and light loads disconnected first.

Open the firmware folder in PlatformIO or compile from there:

    pio run -e esp32dev
    pio run -e esp32dev -t upload

For the Arduino Uno WiFi Rev2, use uno_wifi_rev2 in both commands. Set a different ID and upload again for each additional board.

## 3. Use the dashboard

The board appears after its first successful check-in. Use the Fan and Light buttons independently for each board. An On or Off indicator reflects the last output state reported by the board. It does not measure electrical current or verify that a relay contact moved.

Both outputs start off. Firmware attempts to turn both off after about 12 seconds without a valid hub reply. Network calls can delay that timeout. Boards check in again after reconnecting. The hub holds its device list and commands in memory.

Project based on IsaacNewt0n/espAutoMation. See LICENSE.
