// Sensor board of one segment (XIAO ESP32-C3). The same program runs on all 13 boards; the board number,
// saved over USB, decides the extras: 0 is the head (two distance sensors), 12 is the tail (radio to the laptop).
// It only reads sensors. It has no connection to the servo bus and cannot move or stop a motor.
//
// USB commands, one per line:  ID,<0 to 12>   ID?
// A board on USB also prints its own readings, so one segment can be tested alone on a desk.
#include "../common/sensor_protocol.h"
#include <LSM6DSV16XSensor.h>
#include <Preferences.h>
#include <WiFi.h>
#include <Wire.h>
#include <driver/twai.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <vl53l4cd_class.h>
#include <vl53l5cx_class.h>

using namespace sensors;

// Wiring: docs/hardware/new_body_power_plan.svg
constexpr int HEAT_PIN = D0, PAD_LEFT = D1, PAD_RIGHT = D2;
constexpr gpio_num_t CAN_TX = GPIO_NUM_5, CAN_RX = GPIO_NUM_10;  // D3, D10
constexpr int DOWN_RESET = D6;
constexpr uint8_t FORWARD_ADDRESS = 0x54;  // both distance sensors start on 0x52, so one has to move

static Preferences settings;
static uint8_t boardId = 255;  // 255: not set yet
static Collector collected;
static Sample own = {};
static bool canStarted = false;

static bool isHead() { return boardId == HEAD; }
static bool isTail() { return boardId == TAIL; }

// ---- IMU: the chip works out its own orientation (SFLP)
static LSM6DSV16XSensor imuHigh(&Wire, LSM6DSV16X_I2C_ADD_H), imuLow(&Wire, LSM6DSV16X_I2C_ADD_L);
static LSM6DSV16XSensor *imu = nullptr;
static uint32_t lastTurn = 0;

static bool startImu() {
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
    return true;
  }
  return false;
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
    own.quaternion[0] = scaled(q[3], 16384);
    for (int axis = 0; axis < 3; ++axis) own.quaternion[axis + 1] = scaled(q[axis], 16384);
    lastTurn = millis();
  }
  int32_t milli[3];
  if (imu->Get_G_Axes(milli) == LSM6DSV16X_OK)
    for (int axis = 0; axis < 3; ++axis) own.gyro[axis] = scaled(milli[axis] / 1000.0f, 16);
}

// ---- Head: distance ahead (4 x 4) and down
static VL53L5CX ahead(&Wire, -1);
static VL53L4CD below(&Wire, DOWN_RESET);
static Distances seen = {};
static bool aheadReady = false, belowReady = false;
static uint32_t lastAhead = 0, lastBelow = 0;

static void forgetAhead() { for (int i = 0; i < ZONES; ++i) seen.forward[i] = NO_DISTANCE; }

static void startDistances() {
  pinMode(DOWN_RESET, OUTPUT);
  digitalWrite(DOWN_RESET, LOW);  // keep the lower one off the wires while the forward one changes address
  delay(5);
  ahead.begin();
  // After a restart without a power cut the sensor already has its new address; the second try uses that.
  aheadReady = (ahead.init_sensor(FORWARD_ADDRESS) == 0 || ahead.init_sensor(FORWARD_ADDRESS) == 0) && ahead.vl53l5cx_set_resolution(VL53L5CX_RESOLUTION_4X4) == 0 &&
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

// ---- CAN
static void startCan() {
  twai_general_config_t general = TWAI_GENERAL_CONFIG_DEFAULT(CAN_TX, CAN_RX, TWAI_MODE_NORMAL);
  general.tx_queue_len = 16;
  general.rx_queue_len = 64;  // one full round of the snake is 44 frames
  const twai_timing_config_t timing = TWAI_TIMING_CONFIG_500KBITS();
  const twai_filter_config_t filter = TWAI_FILTER_CONFIG_ACCEPT_ALL();
  canStarted = twai_driver_install(&general, &timing, &filter) == ESP_OK && twai_start() == ESP_OK;
}

static bool canHealthy() {
  twai_status_info_t info;
  if (!canStarted || twai_get_status_info(&info) != ESP_OK) return false;
  // After a wiring fault the controller switches itself off; bring it back when the fault is gone.
  if (info.state == TWAI_STATE_BUS_OFF) twai_initiate_recovery();
  if (info.state == TWAI_STATE_STOPPED) twai_start();
  return info.state == TWAI_STATE_RUNNING && info.tx_error_counter < 128;
}

static void sendCan(const Frame *frames, int count) {
  if (!canStarted) return;
  for (int i = 0; i < count; ++i) {
    twai_message_t message = {};
    message.identifier = frames[i].id;
    message.data_length_code = frames[i].length;
    memcpy(message.data, frames[i].data, frames[i].length);
    if (twai_transmit(&message, 0) != ESP_OK) break;  // queue full: skip this reading, never wait
  }
}

static void receiveCan() {
  twai_message_t message;
  while (canStarted && twai_receive(&message, 0) == ESP_OK) {
    if (!isTail() || message.extd || message.rtr || message.data_length_code > 8) continue;
    Frame f = {(uint16_t)message.identifier, message.data_length_code, {}};
    memcpy(f.data, message.data, f.length);
    collected.accept(f);
  }
}

// ---- Tail radio
static const uint8_t EVERYONE[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static bool radioReady = false;

static void startRadio() {
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.disconnect();
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, EVERYONE, 6);
  peer.channel = RADIO_CHANNEL;
  peer.ifidx = WIFI_IF_STA;
  radioReady = esp_wifi_set_channel(RADIO_CHANNEL, WIFI_SECOND_CHAN_NONE) == ESP_OK && esp_now_init() == ESP_OK &&
               esp_now_add_peer(&peer) == ESP_OK;
}

static void print(const char *line) {
  if (Serial.availableForWrite() > (int)strlen(line) + 2) Serial.println(line);  // never wait for a laptop
}

static void sendAll() {
  Sample batch[PER_PACKET];
  uint8_t packet[PACKET_MAX], count = 0;
  char line[LINE_MAX_CHARS];
  for (uint8_t node = 0; node < NODES; ++node) {
    if (collected.take(node, batch[count])) {
      toLine(line, batch[count]);
      print(line);
      ++count;
    }
    if (count && (count == PER_PACKET || node == NODES - 1)) {
      if (radioReady) esp_now_send(EVERYONE, packet, pack(packet, batch, count));
      count = 0;
    }
  }
  Distances d;
  if (collected.take(d)) {
    toLine(line, d);
    print(line);
    if (radioReady) esp_now_send(EVERYONE, packet, pack(packet, d));
  }
}

// ---- USB commands
static void readCommands() {
  static char text[16];
  static uint8_t length = 0;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') { if (length < sizeof text) text[length++] = c; continue; }
    const bool fits = length < sizeof text;
    if (fits) text[length] = 0;
    length = 0;
    if (!fits) continue;
    unsigned wanted;
    char extra;
    if (sscanf(text, "ID,%u%c", &wanted, &extra) == 1 && wanted < NODES) {
      settings.putUChar("id", wanted);
      Serial.printf("OK,ID,%u,RESTARTING\n", wanted);
      Serial.flush();
      delay(200);
      ESP.restart();
    } else if (strcmp(text, "ID?") == 0) {
      Serial.printf("ID,%d\n", boardId < NODES ? boardId : -1);
    } else {
      Serial.println("ERR,COMMAND");
    }
  }
}

void setup() {
  Serial.setTxBufferSize(2048);  // before begin(): room for one round of lines
  Serial.begin(115200);
  settings.begin("segment", false);
  boardId = settings.getUChar("id", 255);
  if (boardId >= NODES) boardId = 255;
  Wire.begin();
  Wire.setClock(400000);
  Wire.setTimeOut(20);  // a loose sensor wire must not hang the board
  if (isHead()) startDistances();  // first: until this is done both sensors share one address
  startImu();
  if (boardId < NODES) startCan();
  if (isTail()) startRadio();
}

void loop() {
  static uint32_t next = millis(), hello = 0, retry = 0;
  readCommands();
  receiveCan();
  const uint32_t now = millis();
  if (now - hello >= 1000) {
    hello = now;
    print(boardId < NODES ? "SURGE-SENSORS,1,SEGMENT" : "SURGE-SENSORS,1,SET-ID");
  }
  if (!imu && now - retry >= 2000) { retry = now; startImu(); }
  if (boardId >= NODES) { delay(5); return; }
  if (isHead()) readDistances();
  if ((int32_t)(now - next) < 0) { delay(1); return; }
  next += PERIOD_MS;
  if ((int32_t)(now - next) > 0) next = now + PERIOD_MS;  // fell behind: do not send a burst

  readImu();
  if (imu && now - lastTurn > 1000) imu = nullptr;  // stopped answering: start it again
  own.node = boardId;
  ++own.seq;
  own.pad[0] = analogReadMilliVolts(PAD_LEFT);
  own.pad[1] = analogReadMilliVolts(PAD_RIGHT);
  own.heat = isHead() ? NO_TEMPERATURE : heatFromMillivolts(analogReadMilliVolts(HEAT_PIN));
  own.status = (imu && now - lastTurn < 200 ? IMU_OK : 0) | (own.heat != NO_TEMPERATURE ? HEAT_OK : 0) |
               (canHealthy() ? CAN_OK : 0);
  if (isHead()) own.status |= (belowReady && now - lastBelow < 500 ? DOWN_OK : 0) | (aheadReady && now - lastAhead < 500 ? FORWARD_OK : 0);

  if (isTail()) {
    collected.put(own);
    sendAll();
    return;
  }
  Frame frames[5];
  char line[LINE_MAX_CHARS];
  toFrames(own, frames);
  sendCan(frames, 3);
  toLine(line, own);
  print(line);
  if (isHead() && own.seq % 2 == 0) {  // the forward sensor gives 10 pictures a second
    ++seen.seq;
    toFrames(seen, frames);
    sendCan(frames, 5);
    toLine(line, seen);
    print(line);
  }
}
