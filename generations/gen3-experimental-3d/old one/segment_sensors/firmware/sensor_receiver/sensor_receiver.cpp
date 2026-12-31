// Laptop end of the sensor radio: a spare XIAO ESP32-C3 on USB. Prints what the tail sends as text lines.
// It only listens. It cannot send anything to the robot.
#include "../common/sensor_protocol.h"
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

struct Packet { uint8_t length; uint8_t data[sensors::PACKET_MAX]; };
static QueueHandle_t packets;

static void onPacket(const uint8_t *, const uint8_t *data, int length) {
  if (length <= 0 || !sensors::validPacket(data, length)) return;
  Packet p;
  p.length = length;
  memcpy(p.data, data, length);
  xQueueSend(packets, &p, 0);  // full queue: drop, a newer reading is 50 ms away
}

void setup() {
  Serial.begin(115200);
  packets = xQueueCreate(12, sizeof(Packet));
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.disconnect();
  const bool ok = packets && esp_wifi_set_channel(sensors::RADIO_CHANNEL, WIFI_SECOND_CHAN_NONE) == ESP_OK &&
                  esp_now_init() == ESP_OK && esp_now_register_recv_cb(onPacket) == ESP_OK;
  while (!ok) { Serial.println("SURGE-SENSORS,1,RADIO-FAILED"); delay(1000); }
}

void loop() {
  static uint32_t hello = 0;
  if (millis() - hello >= 1000) { hello = millis(); Serial.println("SURGE-SENSORS,1,RECEIVER"); }
  Packet p;
  if (xQueueReceive(packets, &p, pdMS_TO_TICKS(100)) != pdTRUE) return;
  char line[sensors::LINE_MAX_CHARS];
  if (p.data[2] == 'S') {
    for (uint8_t i = 0; i < p.data[3]; ++i) {
      sensors::Sample s;
      memcpy(&s, p.data + 4 + i * sizeof s, sizeof s);
      sensors::toLine(line, s);
      Serial.println(line);
    }
  } else {
    sensors::Distances d;
    memcpy(&d, p.data + 4, sizeof d);
    sensors::toLine(line, d);
    Serial.println(line);
  }
}
