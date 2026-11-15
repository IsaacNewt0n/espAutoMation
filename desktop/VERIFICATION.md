# Verification

Verified on Windows with Python 3.12.

- Seven automated tests pass using unittest discovery.
- Local HTTP transport tests use a real aiohttp server.
- BLE tests use a mocked Bleak client and validate request/response handling.
- Qt tests render the application offscreen with simulated nodes, exercise acknowledged toggle updates, offline controls, zone filtering and saved positions.
- Schedule tests cover dispatch, completion, offline failure, restart handling and cancellation on node removal.
- The network thread starts and shuts down successfully.
- PlatformIO esp32dev firmware compilation succeeds with ArduinoJson 7.4.2 and NimBLE-Arduino 2.3.6.
- Firmware size is 1,064,741 bytes of flash and 54,796 bytes of static RAM with the example two-channel configuration.

Windows build preparation required a shorter toolchain directory to avoid compiler process command-line limits. Keep the checkout and PlatformIO core paths short if encountering CreateProcess errors.

The screenshot is a rendered UI test using simulated nodes. Physical radio behaviour, relay-contact feedback, board power-up, watchdog timing under hardware faults, sensor calibration and sustained frame-rate performance require target-hardware acceptance testing. HTTP and BLE payload transport encryption are not configured.
