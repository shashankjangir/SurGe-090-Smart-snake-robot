#pragma once
// Text lines from the head board to the Raspberry Pi or laptop, over Wi-Fi (UDP) and USB.
// Plain C++ so it is tested on the laptop. backend/surge_control/sensors.py reads these lines.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

namespace head {

constexpr uint16_t UDP_PORT = 5090;
constexpr uint32_t PERIOD_MS = 50;   // 20 readings a second, the same rate as the motor loop
constexpr uint8_t ZONES = 16;        // forward distance, 4 x 4
constexpr uint16_t NO_DISTANCE = 0xFFFF;
constexpr uint8_t IMU_OK = 1, DOWN_OK = 2, FORWARD_OK = 4, CAMERA_OK = 8;

struct Motion {
  uint8_t seq;
  int16_t quaternion[4];  // w x y z, 16384 = 1
  int16_t gyro[3];        // 1/16 degree per second
  uint8_t status;
};

struct Distances {
  uint8_t seq;
  uint16_t down;            // mm
  uint16_t forward[ZONES];  // mm, row by row
};

inline int16_t scaled(float value, float scale) {
  const float v = value * scale;
  if (!isfinite(v)) return 0;
  return (int16_t)lroundf(v < -32767 ? -32767 : v > 32767 ? 32767 : v);
}

inline uint8_t crc8(const char *text, size_t length) {
  uint8_t crc = 0;
  while (length--) {
    crc ^= (uint8_t)*text++;
    for (uint8_t bit = 0; bit < 8; ++bit) crc = crc & 0x80 ? (uint8_t)(crc << 1) ^ 0x07 : (uint8_t)(crc << 1);
  }
  return crc;
}

constexpr size_t LINE = 140;

inline int finishLine(char *out, int n) { return n + snprintf(out + n, LINE - n, "*%02X\n", crc8(out, n)); }

// H,seq,w,x,y,z,gx,gy,gz,status*CRC
inline int toLine(char *out, const Motion &m) {
  return finishLine(out, snprintf(out, LINE, "H,%u,%d,%d,%d,%d,%d,%d,%d,%u", m.seq, m.quaternion[0], m.quaternion[1],
                                  m.quaternion[2], m.quaternion[3], m.gyro[0], m.gyro[1], m.gyro[2], m.status));
}

// D,seq,down,16 zones*CRC
inline int toLine(char *out, const Distances &d) {
  int n = snprintf(out, LINE, "D,%u,%u", d.seq, d.down);
  for (uint8_t i = 0; i < ZONES; ++i) n += snprintf(out + n, LINE - n, ",%u", d.forward[i]);
  return finishLine(out, n);
}

}  // namespace head
