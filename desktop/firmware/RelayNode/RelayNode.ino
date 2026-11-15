#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <WiFiUdp.h>
#include <ArduinoJson.h>
#include <NimBLEDevice.h>
#include <driver/gpio.h>
#include "config.h"

constexpr char SERVICE[] = "8f4c1000-9b3e-4d8a-a864-1b7c2d6f3900";
constexpr char RPC[] = "8f4c1001-9b3e-4d8a-a864-1b7c2d6f3900";
constexpr size_t CHANNELS = sizeof(PINS) / sizeof(PINS[0]);
static_assert(CHANNELS >= 1 && CHANNELS <= 8, "Configure 1–8 relay channels");
WebServer server(80);
WiFiUDP udp;
SemaphoreHandle_t relayMutex;
bool states[CHANNELS] = {};
unsigned long lastContact = 0;
unsigned long lastReconnect = 0;
float currentA = NAN;
String wifiMac;

void setOutput(size_t channel, bool on) {
  states[channel] = on;
  digitalWrite(PINS[channel], on != ACTIVE_LOW ? HIGH : LOW);
}
String encode(JsonDocument& doc) {
  String body;
  serializeJson(doc, body);
  return body;
}
String handleRpc(const String& body, const String& key) {
  JsonDocument request;
  JsonDocument reply;
  if (body.length() > 512 || deserializeJson(request, body)) {
    reply["error"] = "Invalid JSON";
    return encode(reply);
  }
  reply["request_id"] = request["request_id"].as<String>();
  if (key != API_KEY) {
    reply["error"] = "Unauthorized";
    return encode(reply);
  }
  if (request["device_id"].as<String>() != DEVICE_ID ||
      !request["request_id"].is<String>() || request["request_id"].as<String>().length() > 32) {
    reply["error"] = "Identity or request ID invalid";
    return encode(reply);
  }
  String op = request["op"].as<String>();
  int channel = request["relay"].as<int>() - 1;
  if (op != "status" && op != "set") {
    reply["error"] = "Unknown operation";
    return encode(reply);
  }
  if (op == "set" && (!request["relay"].is<int>() || channel < 0 || channel >= CHANNELS || !request["state"].is<bool>())) {
    reply["error"] = "Invalid relay command";
    return encode(reply);
  }
  xSemaphoreTake(relayMutex, portMAX_DELAY);
  if (op == "set") setOutput(channel, request["state"].as<bool>());
  lastContact = millis();
  reply["device_id"] = DEVICE_ID;
  reply["mac"] = wifiMac;
  reply["ip"] = WiFi.localIP().toString();
  if (WiFi.status() == WL_CONNECTED) reply["rssi"] = WiFi.RSSI();
  else reply["rssi"] = nullptr;
  reply["uptime_ms"] = millis();
  JsonArray relays = reply["relays"].to<JsonArray>();
  for (bool on : states) relays.add(on);
  if (isfinite(currentA)) {
    reply["current_a"] = currentA;
    reply["power_w"] = currentA * FIXED_VOLTAGE;
  }
  xSemaphoreGive(relayMutex);
  return encode(reply);
}
class RpcCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic, NimBLEConnInfo& connection) override {
    std::string value = characteristic->getValue();
    JsonDocument request;
    String key;
    if (value.size() <= 512 && !deserializeJson(request, value)) key = request["key"].as<String>();
    String response = handleRpc(String(value.c_str()), key);
    characteristic->setValue(response.c_str());
  }
};
RpcCallbacks rpcCallbacks;

void outputWatchdog(void*) {
  for (;;) {
    xSemaphoreTake(relayMutex, portMAX_DELAY);
    if (millis() - lastContact >= FAILSAFE_MS) {
      for (size_t i = 0; i < CHANNELS; ++i) setOutput(i, false);
    }
    xSemaphoreGive(relayMutex);
    vTaskDelay(pdMS_TO_TICKS(50));
  }
}

void setup() {
  Serial.begin(115200);
  relayMutex = xSemaphoreCreateMutex();
  if (!relayMutex) {
    Serial.println("Failed to allocate relay mutex");
    abort();
  }
  for (size_t i = 0; i < CHANNELS; ++i) {
    if (!GPIO_IS_VALID_OUTPUT_GPIO(PINS[i])) abort();
    digitalWrite(PINS[i], ACTIVE_LOW ? HIGH : LOW);
    pinMode(PINS[i], OUTPUT);
    setOutput(i, false);
  }
  WiFi.mode(WIFI_STA);
  wifiMac = WiFi.macAddress();
  WiFi.setAutoReconnect(true);
  WiFi.begin(SSID, PASSWORD);
  const char* headers[] = {"Authorization"};
  server.collectHeaders(headers, 1);
  server.on("/rpc", HTTP_POST, []() {
    String auth = server.header("Authorization");
    if (!auth.startsWith("Bearer ")) {
      server.send(401, "application/json", "{\"error\":\"Unauthorized\"}");
      return;
    }
    server.sendHeader("Cache-Control", "no-store");
    server.send(200, "application/json", handleRpc(server.arg("plain"), auth.substring(7)));
  });
  server.begin();
  udp.begin(4210);
  NimBLEDevice::init(String("Relay:" + String(DEVICE_ID)).c_str());
  NimBLEDevice::setMTU(512);
  NimBLEServer* bleServer = NimBLEDevice::createServer();
  bleServer->advertiseOnDisconnect(true);
  NimBLEService* service = bleServer->createService(SERVICE);
  NimBLECharacteristic* rpc = service->createCharacteristic(RPC, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::WRITE, 512);
  rpc->setCallbacks(&rpcCallbacks);
  rpc->setValue("{\"error\":\"Send an authenticated request first\"}");
  service->start();
  NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
  adv->addServiceUUID(SERVICE);
  NimBLEAdvertisementData scanData;
  scanData.setName(std::string("Relay:") + DEVICE_ID);
  adv->setScanResponseData(scanData);
  adv->enableScanResponse(true);
  adv->start();
  lastContact = millis();
  if (xTaskCreate(outputWatchdog, "relay-watchdog", 2048, nullptr, 2, nullptr) != pdPASS) abort();
}

void loop() {
  unsigned long now = millis();
  static unsigned long lastSample = 0;
  if (CURRENT_ADC_PIN >= 0 && now - lastSample >= 1000) {
    lastSample = now;
    float sample = (analogReadMilliVolts(CURRENT_ADC_PIN) - CURRENT_ZERO_MV) / CURRENT_MV_PER_AMP;
    xSemaphoreTake(relayMutex, portMAX_DELAY);
    currentA = sample;
    xSemaphoreGive(relayMutex);
  }
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastReconnect >= 10000) {
      lastReconnect = now;
      WiFi.reconnect();
    }
  } else {
    server.handleClient();
    int size = udp.parsePacket();
    if (size) {
      char packet[64];
      int count = udp.read(packet, sizeof(packet) - 1);
      if (count > 0) {
        packet[count] = 0;
        if (strcmp(packet, "ESP_RELAY_DISCOVER_V2") == 0) {
          JsonDocument info;
          info["device_id"] = DEVICE_ID;
          udp.beginPacket(udp.remoteIP(), udp.remotePort());
          udp.print(encode(info));
          udp.endPacket();
        }
      }
    }
  }
  delay(2);
}
