#pragma once

char wifiSsid[] = "YOUR_WIFI_NAME";
char wifiPassword[] = "YOUR_WIFI_PASSWORD";
constexpr char hubHost[] = "192.168.1.10";
constexpr int hubPort = 8080;
constexpr char hubKey[] = "YOUR_HUB_KEY";
constexpr char deviceId[] = "workshop-01";

#if defined(ARDUINO_ARCH_ESP32)
constexpr int fanPin = 26;
constexpr int lightPin = 27;
#else
constexpr int fanPin = 5;
constexpr int lightPin = 6;
#endif

constexpr bool fanActiveLow = true;
constexpr bool lightActiveLow = true;
