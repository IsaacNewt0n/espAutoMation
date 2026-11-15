#pragma once
constexpr char SSID[] = "YOUR_WIFI";
constexpr char PASSWORD[] = "YOUR_PASSWORD";
constexpr char DEVICE_ID[] = "esp32_01"; // 1–20 ASCII letters, digits, underscore or hyphen.
constexpr char API_KEY[] = "REPLACE_WITH_A_RANDOM_KEY"; // 16–64 ASCII characters.
constexpr int PINS[] = {26, 27}; // Classic ESP32 only; select pins for your exact board.
constexpr bool ACTIVE_LOW = true;
// Relay outputs turn OFF after this interval without an authenticated request.
constexpr unsigned long FAILSAFE_MS = 30000;
// Optional analog current sensor. Supply calibrated values for your sensor.
// Disabled with -1. Values describe DC current and power at FIXED_VOLTAGE.
constexpr int CURRENT_ADC_PIN = -1;
constexpr float CURRENT_ZERO_MV = 1650.0f;
constexpr float CURRENT_MV_PER_AMP = 100.0f;
constexpr float FIXED_VOLTAGE = 12.0f;
