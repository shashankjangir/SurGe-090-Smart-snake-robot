// The only sensor board of the robot: a XIAO ESP32-S3 Sense in the head, on its own small battery.
// Reads one IMU and two distance sensors 20 times a second and sends them over Wi-Fi and USB. Also shows the camera
// at http://<its address>/ for one viewer at a time. It has no wires to the body and cannot move or stop a motor.
#include "../common/head_protocol.h"
#include <ESPmDNS.h>
#include <LSM6DSV16XSensor.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <esp_camera.h>
#include <vl53l4cd_class.h>
#include <vl53l5cx_class.h>
#if __has_include("../common/head_config.h")
#include "../common/head_config.h"
#endif
#ifndef SURGE_HEAD_WIFI
#define SURGE_HEAD_WIFI ""
#define SURGE_HEAD_PASSWORD ""
#define SURGE_HEAD_SEND_TO ""
#endif

using namespace head;

// Wiring: docs/hardware/new_body_power_plan.svg. All three sensors share SDA (D4) and SCL (D5).
constexpr int DOWN_RESET = D6;
constexpr uint8_t FORWARD_ADDRESS = 0x54;  // both distance sensors start on 0x52, so one has to move

static volatile bool cameraReady = false;
static Motion motion = {};
static Distances seen = {};

// ---- IMU: the chip works out its own orientation (SFLP)
static LSM6DSV16XSensor imuHigh(&Wire, LSM6DSV16X_I2C_ADD_H), imuLow(&Wire, LSM6DSV16X_I2C_ADD_L);
static LSM6DSV16XSensor *imu = nullptr;
static uint32_t lastTurn = 0;

static void startImu() {
  for (LSM6DSV16XSensor *candidate : {&imuHigh, &imuLow}) {
    uint8_t id = 0;
    if (candidate->begin() != LSM6DSV16X_OK || candidate->ReadID(&id) != LSM6DSV16X_OK || id != LSM6DSV16X_ID) continue;
    int bad = candidate->Enable_X();
    bad |= candidate->Enable_G();
    bad |= candidate->Set_X_FS(4);
    bad |= candidate->Set_G_FS(2000);
    bad |= candidate->Set_X_ODR(60.0f);
    bad |= candidate->Set_G_ODR(60.0f);
    bad |= candidate->Set_SFLP_ODR(60.0f);
    bad |= candidate->Enable_Rotation_Vector();
    bad |= candidate->FIFO_Set_Mode(LSM6DSV16X_STREAM_MODE);
    if (bad) continue;
    imu = candidate;
    lastTurn = millis();
    return;
  }
}

static void readImu() {
  if (!imu) return;
  uint16_t waiting = 0;
  if (imu->FIFO_Get_Num_Samples(&waiting) != LSM6DSV16X_OK) waiting = 0;
  for (uint16_t i = 0; i < waiting && i < 32; ++i) {
    uint8_t tag = 0;
    float q[4];  // x y z w
    if (imu->FIFO_Get_Tag(&tag) != LSM6DSV16X_OK) break;
    if (tag != 0x13u) { int32_t skipped[3]; imu->FIFO_Get_G_Axes(skipped); continue; }  // reading removes it
    if (imu->FIFO_Get_Rotation_Vector(q) != LSM6DSV16X_OK) break;
    motion.quaternion[0] = scaled(q[3], 16384);
    for (int axis = 0; axis < 3; ++axis) motion.quaternion[axis + 1] = scaled(q[axis], 16384);
    lastTurn = millis();
  }
  int32_t milli[3];
  if (imu->Get_G_Axes(milli) == LSM6DSV16X_OK)
    for (int axis = 0; axis < 3; ++axis) motion.gyro[axis] = scaled(milli[axis] / 1000.0f, 16);
}

// ---- Distance ahead (4 x 4) and down
static VL53L5CX ahead(&Wire, -1);
static VL53L4CD below(&Wire, DOWN_RESET);
static bool aheadReady = false, belowReady = false;
static uint32_t lastAhead = 0, lastBelow = 0;

static void forgetAhead() { for (uint16_t &zone : seen.forward) zone = NO_DISTANCE; }

static void startDistances() {
  pinMode(DOWN_RESET, OUTPUT);
  digitalWrite(DOWN_RESET, LOW);  // keep the lower one off the wires while the forward one changes address
  delay(5);
  ahead.begin();
  // After a restart without a power cut the sensor already has its new address; the second try uses that.
  aheadReady = (ahead.init_sensor(FORWARD_ADDRESS) == 0 || ahead.init_sensor(FORWARD_ADDRESS) == 0) &&
               ahead.vl53l5cx_set_resolution(VL53L5CX_RESOLUTION_4X4) == 0 &&
               ahead.vl53l5cx_set_ranging_frequency_hz(10) == 0 && ahead.vl53l5cx_start_ranging() == 0;
  below.begin();
  belowReady = below.InitSensor() == VL53L4CD_ERROR_NONE && below.VL53L4CD_SetRangeTiming(40, 0) == VL53L4CD_ERROR_NONE &&
               below.VL53L4CD_StartRanging() == VL53L4CD_ERROR_NONE;
  seen.down = NO_DISTANCE;
  forgetAhead();
}

static void readDistances() {
  uint8_t ready = 0;
  static VL53L5CX_ResultsData result;  // too large for the stack
  if (aheadReady && ahead.vl53l5cx_check_data_ready(&ready) == 0 && ready && ahead.vl53l5cx_get_ranging_data(&result) == 0) {
    for (uint8_t i = 0; i < ZONES; ++i) {
      const uint8_t status = result.target_status[VL53L5CX_NB_TARGET_PER_ZONE * i];
      const int16_t mm = result.distance_mm[VL53L5CX_NB_TARGET_PER_ZONE * i];
      // 5, 6 and 9 are the usable results in ST's manual.
      seen.forward[i] = (status == 5 || status == 6 || status == 9) && mm >= 0 ? (uint16_t)mm : NO_DISTANCE;
    }
    lastAhead = millis();
  }
  ready = 0;
  if (belowReady && below.VL53L4CD_CheckForDataReady(&ready) == VL53L4CD_ERROR_NONE && ready) {
    VL53L4CD_Result_t r;
    if (below.VL53L4CD_GetResult(&r) == VL53L4CD_ERROR_NONE) {
      seen.down = r.range_status == 0 ? r.distance_mm : NO_DISTANCE;
      lastBelow = millis();
    }
    below.VL53L4CD_ClearInterrupt();
  }
  if (millis() - lastAhead > 500) forgetAhead();
  if (millis() - lastBelow > 500) seen.down = NO_DISTANCE;
}

// ---- Sending. The sensors have their own task, so a slow camera viewer never holds them up.
static WiFiUDP udp;

static void send(const char *text, int length) {
  if (Serial.availableForWrite() > length) Serial.write((const uint8_t *)text, length);  // never wait for a laptop
  if (WiFi.status() != WL_CONNECTED) return;
  IPAddress to;
  if (!to.fromString(SURGE_HEAD_SEND_TO)) to = WiFi.gatewayIP();  // the Pi, when it makes the hotspot
  if (udp.beginPacket(to, UDP_PORT)) { udp.write((const uint8_t *)text, length); udp.endPacket(); }
}

static void sensorTask(void *) {
  Wire.begin();
  Wire.setClock(400000);
  Wire.setTimeOut(20);  // a loose sensor wire must not hang the board
  startDistances();     // first: until this is done both sensors share one address
  startImu();
  TickType_t wake = xTaskGetTickCount();
  uint32_t retry = 0;
  for (;;) {
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(PERIOD_MS));
    const uint32_t now = millis();
    if (!imu && now - retry >= 2000) { retry = now; startImu(); }
    readImu();
    if (imu && now - lastTurn > 1000) imu = nullptr;  // stopped answering: start it again
    readDistances();
    ++motion.seq;
    motion.status = (imu && now - lastTurn < 200 ? IMU_OK : 0) | (belowReady && now - lastBelow < 500 ? DOWN_OK : 0) |
                    (aheadReady && now - lastAhead < 500 ? FORWARD_OK : 0) | (cameraReady ? CAMERA_OK : 0);
    char text[2 * LINE];
    int length = toLine(text, motion);
    if (motion.seq % 2 == 0) {  // the forward sensor gives 10 pictures a second
      ++seen.seq;
      length += toLine(text + length, seen);
    }
    send(text, length);
  }
}

// ---- Camera
static WiFiServer server(80);

static bool startCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  // Pins of the Sense camera board, from Seeed's example. Its control wires are not the sensors' I2C wires.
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
    delay(60);  // about 12 pictures a second at most, to save the small battery
  }
}

void setup() {
  Serial.setTxBufferSize(1024);
  Serial.begin(115200);
  cameraReady = startCamera();
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  if (strlen(SURGE_HEAD_WIFI)) WiFi.begin(SURGE_HEAD_WIFI, SURGE_HEAD_PASSWORD);
  WiFi.setSleep(false);
  server.begin();
  xTaskCreatePinnedToCore(sensorTask, "sensors", 8192, nullptr, 3, nullptr, 1);
}

void loop() {
  static bool named = false;
  if (WiFi.status() == WL_CONNECTED && !named) named = MDNS.begin("surge-head");
  WiFiClient client = server.available();
  if (!client) { delay(10); return; }
  client.setTimeout(2);
  const String request = client.readStringUntil('\n');
  for (int i = 0; i < 40 && client.connected(); ++i) if (client.readStringUntil('\n').length() <= 1) break;
  if (!request.startsWith("GET / ") && !request.startsWith("GET /?"))
    client.print("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
  else if (!cameraReady) client.print("HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
  else stream(client);
  client.stop();
}
