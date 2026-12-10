// DockSense Hub: reads one TMAG5273 at each of the Snapmaker U1's four docks
// and streams seating and park/pick timing to SnapSure over a WebSocket.

#include <Arduino.h>
#include <ArduinoJson.h>
#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <WebSocketsServer.h>
#include <WiFi.h>
#include <WiFiManager.h>
#include <Wire.h>

#include "dock.h"
#include "tmag5273.h"

#ifndef DOCKSENSE_VERSION
#define DOCKSENSE_VERSION "dev"
#endif

namespace {

constexpr int PIN_SDA = 8;
constexpr int PIN_SCL = 9;
constexpr uint32_t I2C_HZ = 400000;
constexpr uint16_t WS_PORT = 80;
constexpr uint32_t SAMPLE_EVERY_MS = 100;
constexpr uint32_t RETRY_SENSOR_MS = 2000;
constexpr const char *HOSTNAME = "docksense";

// Dock N uses the TMAG5273 version fitted on Sensor TN.
Tmag5273 sensors[] = {Tmag5273(0x35), Tmag5273(0x22), Tmag5273(0x78), Tmag5273(0x44)};
constexpr size_t DOCKS = sizeof(sensors) / sizeof(sensors[0]);
Dock docks[DOCKS];
bool online[DOCKS];
float axes[DOCKS][3];

WebSocketsServer ws(WS_PORT);
uint32_t lastSample = 0, lastRetry = 0, loops = 0, rateHz = 0, rateSince = 0;

void send(JsonDocument &doc, int client = -1) {
  String text;
  serializeJson(doc, text);
  if (client < 0) ws.broadcastTXT(text);
  else ws.sendTXT(client, text);
}

void sendHello(int client) {
  JsonDocument doc;
  doc["type"] = "hello";
  doc["device"] = "docksense-hub";
  doc["firmware"] = DOCKSENSE_VERSION;
  doc["docks"] = DOCKS;
  doc["rate_hz"] = rateHz;
  send(doc, client);
}

void sendSample(int client = -1) {
  JsonDocument doc;
  doc["type"] = "sample";
  doc["t"] = millis();
  JsonArray list = doc["docks"].to<JsonArray>();
  for (size_t i = 0; i < DOCKS; i++) {
    JsonObject d = list.add<JsonObject>();
    d["dock"] = i + 1;
    d["ok"] = online[i];
    d["b"] = roundf(docks[i].field() * 100) / 100;
    d["x"] = roundf(axes[i][0] * 100) / 100;
    d["y"] = roundf(axes[i][1] * 100) / 100;
    d["z"] = roundf(axes[i][2] * 100) / 100;
    d["state"] = online[i] ? docks[i].stateName() : "unknown";
  }
  send(doc, client);
}

void sendEvent(size_t i, const DockEvent &ev) {
  JsonDocument doc;
  doc["type"] = "event";
  doc["t"] = millis();
  doc["dock"] = i + 1;
  doc["kind"] = ev.kind == DockEvent::PARK ? "park" : "pick";
  doc["ms"] = roundf(ev.ms * 10) / 10;
  if (ev.kind == DockEvent::PARK) doc["b"] = roundf(ev.field * 100) / 100;
  send(doc);
  Serial.printf("T%u %s %.1f ms %.2f mT\n", unsigned(i + 1), ev.kind == DockEvent::PARK ? "park" : "pick", ev.ms, ev.field);
}

void startSensors() {
  static bool reported[DOCKS];
  for (size_t i = 0; i < DOCKS; i++) {
    if (online[i]) continue;
    online[i] = sensors[i].begin(Wire);
    if (online[i] || !reported[i]) {
      Serial.printf("T%u sensor at 0x%02X: %s\n", unsigned(i + 1), sensors[i].address(), online[i] ? "ready" : "not found");
      reported[i] = !online[i];
    }
  }
}

void onSocket(uint8_t client, WStype_t type, uint8_t *, size_t) {
  if (type == WStype_CONNECTED) {
    sendHello(client);
    sendSample(client);
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL, I2C_HZ);
  startSensors();

  WiFi.setHostname(HOSTNAME);
  WiFiManager manager;
  manager.setConfigPortalTimeout(300);
  if (!manager.autoConnect("DockSense-Setup")) ESP.restart();
  Serial.printf("Wi-Fi connected, %s\n", WiFi.localIP().toString().c_str());

  MDNS.begin(HOSTNAME);
  MDNS.addService("docksense", "tcp", WS_PORT);
  ArduinoOTA.setHostname(HOSTNAME);
  ArduinoOTA.begin();
  ws.begin();
  ws.onEvent(onSocket);
  rateSince = millis();
}

void loop() {
  const uint32_t now = micros();
  for (size_t i = 0; i < DOCKS; i++) {
    if (!online[i]) continue;
    float x, y, z;
    if (!sensors[i].readField(x, y, z)) {
      online[i] = false;
      continue;
    }
    axes[i][0] = x;
    axes[i][1] = y;
    axes[i][2] = z;
    DockEvent ev = docks[i].update(sqrtf(x * x + y * y + z * z), now);
    if (ev.kind != DockEvent::NONE) sendEvent(i, ev);
  }
  loops++;

  const uint32_t ms = millis();
  if (ms - rateSince >= 1000) {
    rateHz = loops * 1000 / (ms - rateSince);
    loops = 0;
    rateSince = ms;
  }
  if (ms - lastSample >= SAMPLE_EVERY_MS) {
    lastSample = ms;
    sendSample();
  }
  if (ms - lastRetry >= RETRY_SENSOR_MS) {
    lastRetry = ms;
    startSensors();
  }
  ws.loop();
  ArduinoOTA.handle();
}
