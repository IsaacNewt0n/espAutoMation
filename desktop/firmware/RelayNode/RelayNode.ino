#include <WiFi.h>
#include <WebServer.h>
#include <WiFiUdp.h>
#include <ArduinoJson.h>
#include "config.h"

WebServer server(80);
WiFiUDP udp;
constexpr size_t CHANNELS = sizeof(PINS) / sizeof(PINS[0]);
static_assert(CHANNELS >= 1 && CHANNELS <= 8, "Use 1 to 8 relays");
bool states[CHANNELS] = {};
unsigned long lastReconnect = 0;

void replyStatus() {
  JsonDocument doc;
  doc["device_id"] = DEVICE_ID;
  doc["ip"] = WiFi.localIP().toString();
  doc["mac"] = WiFi.macAddress();
  doc["rssi"] = WiFi.RSSI();
  JsonArray relays = doc["relays"].to<JsonArray>();
  for (size_t i = 0; i < CHANNELS; ++i) relays.add(states[i]);
  String body;
  serializeJson(doc, body);
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", body);
}
bool authorized() {
  if (server.header("Authorization") == String("Bearer ") + API_KEY) return true;
  server.send(401, "application/json", "{\"error\":\"Unauthorized\"}");
  return false;
}
void setup() {
  Serial.begin(115200);
  for (size_t i = 0; i < CHANNELS; ++i) {
    digitalWrite(PINS[i], ACTIVE_LOW ? HIGH : LOW);
    pinMode(PINS[i], OUTPUT);
  }
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(SSID, PASSWORD);
  const char* headers[] = {"Authorization"};
  server.collectHeaders(headers, 1);
  server.on("/status", HTTP_GET, []() {
    if (authorized()) replyStatus();
  });
  server.on("/relay", HTTP_POST, []() {
    if (!authorized()) return;
    JsonDocument doc;
    if (server.arg("plain").length() > 256 ||
        deserializeJson(doc, server.arg("plain")) ||
        !doc["relay"].is<int>() ||
        doc["device_id"].as<String>() != DEVICE_ID) {
      server.send(400, "application/json", "{\"error\":\"Invalid command\"}");
      return;
    }
    int channel = doc["relay"].as<int>() - 1;
    String value = doc["state"].as<String>();
    if (channel < 0 || channel >= CHANNELS || (value != "ON" && value != "OFF")) {
      server.send(400, "application/json", "{\"error\":\"Invalid relay or state\"}");
      return;
    }
    states[channel] = value == "ON";
    digitalWrite(PINS[channel], states[channel] != ACTIVE_LOW ? HIGH : LOW);
    replyStatus();
  });
  server.begin();
  udp.begin(4210);
}
void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastReconnect > 10000) {
      lastReconnect = millis();
      WiFi.reconnect();
    }
    delay(5);
    return;
  }
  server.handleClient();
  int size = udp.parsePacket();
  if (size) {
    char buffer[64];
    int count = udp.read(buffer, sizeof(buffer) - 1);
    if (count > 0) {
      buffer[count] = 0;
      if (strcmp(buffer, "ESP_RELAY_DISCOVER_V1") == 0) {
        JsonDocument doc;
        doc["device_id"] = DEVICE_ID;
        String body;
        serializeJson(doc, body);
        udp.beginPacket(udp.remoteIP(), udp.remotePort());
        udp.print(body);
        udp.endPacket();
      }
    }
  }
}
