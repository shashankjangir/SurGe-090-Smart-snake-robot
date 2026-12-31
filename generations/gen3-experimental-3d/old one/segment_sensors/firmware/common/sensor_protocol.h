#pragma once
// Sensor messages of the Ø64 mm body: CAN between the segments, radio from the tail, text lines on USB.
// Plain C++ so the same file is tested on the laptop. backend/surge_control/sensors.py reads the text lines.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

namespace sensors {

constexpr uint8_t HEAD = 0, TAIL = 12, NODES = 13;
constexpr uint32_t PERIOD_MS = 50;      // 20 readings a second, the same rate as the motor loop
constexpr uint8_t RADIO_CHANNEL = 11;   // the motor radio uses channel 1
constexpr uint8_t ZONES = 16;           // forward distance, 4 x 4
constexpr uint16_t NO_DISTANCE = 0xFFFF;
constexpr int16_t NO_TEMPERATURE = INT16_MIN;

// Status bits
constexpr uint8_t IMU_OK = 1, HEAT_OK = 2, CAN_OK = 4, DOWN_OK = 8, FORWARD_OK = 16;

struct Sample {
  uint8_t node, seq;
  int16_t quaternion[4];  // w x y z, 16384 = 1
  int16_t gyro[3];        // 1/16 degree per second
  uint16_t pad[2];        // left, right, millivolts; higher = pressed harder
  int16_t heat;           // battery, 0.1 degree C
  uint8_t status;
} __attribute__((packed));

struct Distances {
  uint8_t seq;
  uint16_t down;               // mm
  uint16_t forward[ZONES];     // mm, row by row
} __attribute__((packed));

static_assert(sizeof(Sample) == 23 && sizeof(Distances) == 35, "The radio layout changed");

inline int16_t scaled(float value, float scale) {
  const float v = value * scale;
  if (!isfinite(v)) return 0;
  return (int16_t)lroundf(v < -32767 ? -32767 : v > 32767 ? 32767 : v);
}

// ---- CAN, 500 kbit/s, 11-bit identifiers. Three frames per segment, five more from the head.
struct Frame { uint16_t id; uint8_t length; uint8_t data[8]; };
constexpr uint16_t TURN = 0x100, MOTION = 0x120, TOUCH = 0x140, DOWN = 0x160, FORWARD = 0x180;

inline void toFrames(const Sample &s, Frame out[3]) {
  out[0] = {(uint16_t)(TURN + s.node), 8, {}};
  memcpy(out[0].data, s.quaternion, 8);
  out[1] = {(uint16_t)(MOTION + s.node), 7, {}};
  memcpy(out[1].data, s.gyro, 6);
  out[1].data[6] = s.seq;
  out[2] = {(uint16_t)(TOUCH + s.node), 8, {}};
  memcpy(out[2].data, s.pad, 4);
  memcpy(out[2].data + 4, &s.heat, 2);
  out[2].data[6] = s.status;
  out[2].data[7] = s.seq;
}

inline void toFrames(const Distances &d, Frame out[5]) {
  for (uint8_t row = 0; row < 4; ++row) {
    out[row] = {(uint16_t)(FORWARD + row), 8, {}};
    memcpy(out[row].data, d.forward + 4 * row, 8);
  }
  out[4] = {DOWN, 3, {}};  // sent last: it completes the set
  memcpy(out[4].data, &d.down, 2);
  out[4].data[2] = d.seq;
}

// Puts the frames of all segments back together in the tail.
class Collector {
 public:
  void accept(const Frame &f) {
    const uint8_t node = f.id & 0x1F;
    if (f.id >= FORWARD && f.id < FORWARD + 4 && f.length == 8) {
      memcpy(building.forward + 4 * (f.id - FORWARD), f.data, 8);
      rows |= 1 << (f.id - FORWARD);
    } else if (f.id == DOWN && f.length == 3) {
      memcpy(&building.down, f.data, 2);
      building.seq = f.data[2];
      if (rows == 0x0F) { distances = building; newDistances = true; }
      rows = 0;
    } else if (node < NODES && (f.id & 0x7E0) == TURN && f.length == 8) {
      memcpy(partial[node].quaternion, f.data, 8);
      turned[node] = true;
    } else if (node < NODES && (f.id & 0x7E0) == MOTION && f.length == 7) {
      memcpy(partial[node].gyro, f.data, 6);
      partial[node].seq = f.data[6];
      moved[node] = true;
    } else if (node < NODES && (f.id & 0x7E0) == TOUCH && f.length == 8) {
      Sample &s = partial[node];
      // A lost frame must not mix two readings.
      if (turned[node] && moved[node] && s.seq == f.data[7]) {
        memcpy(s.pad, f.data, 4);
        memcpy(&s.heat, f.data + 4, 2);
        s.status = f.data[6];
        s.node = node;
        put(s);
      }
      turned[node] = moved[node] = false;
    }
  }
  void put(const Sample &s) {
    if (s.node >= NODES) return;
    ready[s.node] = s;
    fresh[s.node] = true;
  }
  bool take(uint8_t node, Sample &out) {
    if (node >= NODES || !fresh[node]) return false;
    out = ready[node];
    fresh[node] = false;
    return true;
  }
  bool take(Distances &out) {
    if (!newDistances) return false;
    out = distances;
    newDistances = false;
    return true;
  }

 private:
  Sample partial[NODES] = {}, ready[NODES] = {};
  bool turned[NODES] = {}, moved[NODES] = {}, fresh[NODES] = {}, newDistances = false;
  Distances building = {}, distances = {};
  uint8_t rows = 0;
};

inline uint8_t crc8(const void *data, size_t length) {
  const uint8_t *bytes = (const uint8_t *)data;
  uint8_t crc = 0;
  while (length--) {
    crc ^= *bytes++;
    for (uint8_t bit = 0; bit < 8; ++bit) crc = crc & 0x80 ? (uint8_t)(crc << 1) ^ 0x07 : (uint8_t)(crc << 1);
  }
  return crc;
}

// ---- Radio, tail to laptop. The first byte is not printable, so the motor boards ignore these packets.
constexpr uint8_t MAGIC = 0xA5, VERSION = 1, PER_PACKET = 7;
constexpr size_t PACKET_MAX = 4 + PER_PACKET * sizeof(Sample) + 1;
static_assert(PACKET_MAX <= 250, "ESP-NOW carries at most 250 bytes");

inline size_t pack(uint8_t *out, const Sample *samples, uint8_t count) {
  out[0] = MAGIC; out[1] = VERSION; out[2] = 'S'; out[3] = count;
  const size_t n = count * sizeof(Sample);
  memcpy(out + 4, samples, n);
  out[4 + n] = crc8(out, 4 + n);
  return n + 5;
}

inline size_t pack(uint8_t *out, const Distances &d) {
  out[0] = MAGIC; out[1] = VERSION; out[2] = 'D'; out[3] = 1;
  memcpy(out + 4, &d, sizeof d);
  out[4 + sizeof d] = crc8(out, 4 + sizeof d);
  return sizeof d + 5;
}

inline bool validPacket(const uint8_t *in, size_t length) {
  if (length < 5 || in[0] != MAGIC || in[1] != VERSION || crc8(in, length - 1) != in[length - 1]) return false;
  if (in[2] == 'S') return in[3] > 0 && in[3] <= PER_PACKET && length == 5 + in[3] * sizeof(Sample);
  return in[2] == 'D' && in[3] == 1 && length == 5 + sizeof(Distances);
}

// ---- USB text lines: S,node,seq,w,x,y,z,gx,gy,gz,left,right,heat,status*CRC and D,seq,down,16 zones*CRC
constexpr size_t LINE_MAX_CHARS = 160;

inline int finishLine(char *out, int n) {
  return n + snprintf(out + n, LINE_MAX_CHARS - n, "*%02X", crc8(out, n));
}

inline int toLine(char *out, const Sample &s) {
  return finishLine(out, snprintf(out, LINE_MAX_CHARS, "S,%u,%u,%d,%d,%d,%d,%d,%d,%d,%u,%u,%d,%u", s.node, s.seq,
    s.quaternion[0], s.quaternion[1], s.quaternion[2], s.quaternion[3], s.gyro[0], s.gyro[1], s.gyro[2],
    s.pad[0], s.pad[1], s.heat, s.status));
}

inline int toLine(char *out, const Distances &d) {
  int n = snprintf(out, LINE_MAX_CHARS, "D,%u,%u", d.seq, d.down);
  for (uint8_t i = 0; i < ZONES; ++i) n += snprintf(out + n, LINE_MAX_CHARS - n, ",%u", d.forward[i]);
  return finishLine(out, n);
}

// 3.3 V -- 10 kOhm -- pin -- thermistor -- ground. Hot gives a low voltage, inside the range the C3 can measure.
inline int16_t heatFromMillivolts(float mv) {
  if (mv < 60 || mv > 2700) return NO_TEMPERATURE;  // shorted or not connected
  const float ohms = 10000.0f * mv / (3300.0f - mv);
  return scaled(1.0f / (1.0f / 298.15f + logf(ohms / 10000.0f) / 3950.0f) - 273.15f, 10);
}

}  // namespace sensors
