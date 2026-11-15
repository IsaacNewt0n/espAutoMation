# espAutoMation

ESP32 fan relay prototype. It toggles GPIO 26 every 5 seconds and logs the output state at 115200 baud. Relay polarity is active low.

Open this directory in VS Code with PlatformIO IDE and select Build, or run `pio run` from a PlatformIO terminal. The first build downloads dependencies. The `esp32dev` profile targets ESP32 Dev Module. Set `board` to the profile for your hardware before uploading.

After building, run `pio run --target upload` to flash a compatible board, and `pio device monitor` to view logs.

Based on IsaacNewt0n/espAutoMation commit c605bfb64b55eccbc87d2d23d6a27edbd7e611db.
