#include <Arduino.h>
#if defined(ARDUINO_ARCH_ESP32)
#include <WiFi.h>
#else
#include <WiFiNINA.h>
#endif
#include <ArduinoHttpClient.h>
#include "config.h"

namespace {
constexpr unsigned long pollInterval = 2000;
constexpr unsigned long reconnectInterval = 8000;
constexpr unsigned long offlineAfter = 12000;
WiFiClient transport;
bool fanOn = false;
bool lightOn = false;
bool resetPending = true;
unsigned long lastSync = 0;
unsigned long lastPoll = 0;
unsigned long lastReconnect = 0;

void applyRelays(bool fan, bool light) {
  digitalWrite(fanPin, fan != fanActiveLow ? HIGH : LOW);
  digitalWrite(lightPin, light != lightActiveLow ? HIGH : LOW);
  fanOn = fan;
  lightOn = light;
}

void enforceTimeout() {
  if (millis() - lastSync >= offlineAfter && !resetPending) {
    applyRelays(false, false);
    resetPending = true;
  }
}

void syncRelays() {
  char status[112];
  snprintf(status, sizeof(status), "{\"id\":\"%s\",\"fan\":%s,\"light\":%s,\"reset\":%s}",
           deviceId, fanOn ? "true" : "false", lightOn ? "true" : "false",
           resetPending ? "true" : "false");
  HttpClient http(transport, hubHost, hubPort);
  http.setHttpResponseTimeout(1800);
  http.beginRequest();
  http.post("/api/sync");
  http.sendHeader("Content-Type", "application/json");
  http.sendHeader("Content-Length", static_cast<int>(strlen(status)));
  const String authorization = String("Bearer ") + hubKey;
  http.sendHeader("Authorization", authorization.c_str());
  http.beginBody();
  http.print(status);
  http.endRequest();

  if (http.responseStatusCode() == 200 && http.contentLength() == 3) {
    String command = http.responseBody();
    if (command.length() == 3 && command[2] == '\n' &&
        (command[0] == '0' || command[0] == '1') &&
        (command[1] == '0' || command[1] == '1')) {
      applyRelays(command[0] == '1', command[1] == '1');
      lastSync = millis();
      resetPending = false;
    }
  }
  http.stop();
}
}

void setup() {
  Serial.begin(115200);
  applyRelays(false, false);
  pinMode(fanPin, OUTPUT);
  pinMode(lightPin, OUTPUT);
  applyRelays(false, false);
  lastReconnect = millis();
  WiFi.begin(wifiSsid, wifiPassword);
}

void loop() {
  enforceTimeout();
  const unsigned long now = millis();
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastReconnect >= reconnectInterval) {
      lastReconnect = now;
      WiFi.begin(wifiSsid, wifiPassword);
    }
    return;
  }
  if (now - lastPoll >= pollInterval) {
    lastPoll = now;
    syncRelays();
  }
}
