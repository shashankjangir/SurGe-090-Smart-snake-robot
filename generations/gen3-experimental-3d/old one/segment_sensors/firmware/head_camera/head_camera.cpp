// Head camera (XIAO ESP32-S3 Sense): live picture at http://surge-head.local/ on the laptop's Wi-Fi.
// One viewer at a time. It has no connection to the motors or to the other sensors.
#include <ESPmDNS.h>
#include <WiFi.h>
#include <esp_camera.h>
#if __has_include("../common/camera_config.h")
#include "../common/camera_config.h"
#endif
#ifndef SURGE_CAMERA_WIFI
#define SURGE_CAMERA_WIFI ""
#define SURGE_CAMERA_PASSWORD ""
#endif

static WiFiServer server(80);
static bool cameraReady = false;

static bool startCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  // Pins of the Sense camera board, from Seeed's example.
  c.pin_d0 = 15; c.pin_d1 = 17; c.pin_d2 = 18; c.pin_d3 = 16; c.pin_d4 = 14; c.pin_d5 = 12; c.pin_d6 = 11; c.pin_d7 = 48;
  c.pin_xclk = 10; c.pin_pclk = 13; c.pin_vsync = 38; c.pin_href = 47;
  c.pin_sccb_sda = 40; c.pin_sccb_scl = 39;
  c.pin_pwdn = -1; c.pin_reset = -1;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = FRAMESIZE_VGA;
  c.jpeg_quality = 14;
  c.fb_count = 2;
  c.fb_location = CAMERA_FB_IN_PSRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;
  return psramFound() && esp_camera_init(&c) == ESP_OK;
}

static void stream(WiFiClient &client) {
  client.print("HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=frame\r\nCache-Control: no-store\r\n\r\n");
  while (client.connected()) {
    camera_fb_t *picture = esp_camera_fb_get();
    if (!picture) break;
    client.printf("--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", (unsigned)picture->len);
    const bool sent = client.write(picture->buf, picture->len) == picture->len;
    client.print("\r\n");
    esp_camera_fb_return(picture);
    if (!sent) break;
    delay(60);  // about 12 pictures a second at most, to save the small head battery
  }
}

void setup() {
  Serial.begin(115200);
  cameraReady = startCamera();
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  if (strlen(SURGE_CAMERA_WIFI)) WiFi.begin(SURGE_CAMERA_WIFI, SURGE_CAMERA_PASSWORD);
  server.begin();
}

void loop() {
  static uint32_t hello = 0;
  static bool named = false;
  if (WiFi.status() == WL_CONNECTED && !named) named = MDNS.begin("surge-head") && MDNS.addService("http", "tcp", 80);
  if (millis() - hello >= 2000) {
    hello = millis();
    if (Serial.availableForWrite() > 80)
      Serial.printf("SURGE-CAMERA,1,%s,%s\n", cameraReady ? "CAMERA-OK" : "CAMERA-FAILED",
                    !strlen(SURGE_CAMERA_WIFI) ? "NO-WIFI-SET" : WiFi.localIP().toString().c_str());
  }
  WiFiClient client = server.available();
  if (!client) { delay(10); return; }
  client.setTimeout(2);
  const String request = client.readStringUntil('\n');
  // Read the rest of the request, up to its empty line.
  for (int i = 0; i < 40 && client.connected(); ++i) if (client.readStringUntil('\n').length() <= 1) break;
  if (!request.startsWith("GET / ")) client.print("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
  else if (!cameraReady) client.print("HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
  else stream(client);
  client.stop();
}
