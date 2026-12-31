// Laptop test of the sensor messages: g++ -std=c++17 test_sensor_protocol.cpp
#include "../common/sensor_protocol.h"
#include <cassert>
#include <cstdlib>
using namespace sensors;

static Sample sample(uint8_t node, uint8_t seq) {
  Sample s = {node, seq, {16384, -5, 6, -7}, {-32000, 1, 2}, {123, 2400}, -55, (uint8_t)(IMU_OK | HEAT_OK)};
  return s;
}

int main() {
  // Every segment survives CAN, in any interleaving.
  Collector c;
  Frame f[NODES][3];
  for (uint8_t n = 0; n < NODES; ++n) toFrames(sample(n, 200 + n), f[n]);
  for (int part = 0; part < 3; ++part) for (auto &frames : f) c.accept(frames[part]);
  Sample got;
  for (uint8_t n = 0; n < NODES; ++n) {
    const Sample want = sample(n, 200 + n);
    assert(c.take(n, got) && memcmp(&got, &want, sizeof got) == 0);
    assert(!c.take(n, got));
  }
  // A lost frame drops that reading instead of mixing two.
  Frame one[3], two[3];
  toFrames(sample(4, 1), one); toFrames(sample(4, 2), two);
  c.accept(one[0]); c.accept(one[1]); c.accept(two[2]);
  assert(!c.take(4, got));
  c.accept(two[0]); c.accept(two[2]);
  assert(!c.take(4, got));
  for (auto &frame : two) c.accept(frame);
  assert(c.take(4, got) && got.seq == 2);
  // Unknown senders and foreign frames are ignored.
  Frame stray = {TURN + 13, 8, {}}, other = {0x7FF, 8, {}};
  c.accept(stray); c.accept(other); assert(!c.take(13, got));

  Distances d = {9, 40, {}}, back;
  for (int i = 0; i < ZONES; ++i) d.forward[i] = 100 * i;
  d.forward[3] = NO_DISTANCE;
  Frame df[5]; toFrames(d, df);
  c.accept(df[4]); assert(!c.take(back));  // rows missing
  for (auto &frame : df) c.accept(frame);
  assert(c.take(back) && memcmp(&back, &d, sizeof d) == 0);

  // Radio packets: full, damaged, wrong size.
  uint8_t packet[PACKET_MAX];
  Sample seven[7]; for (uint8_t i = 0; i < 7; ++i) seven[i] = sample(i, i);
  size_t n = pack(packet, seven, 7);
  assert(n == PACKET_MAX && validPacket(packet, n) && !validPacket(packet, n - 1));
  assert(packet[0] < 32 || packet[0] > 126);  // the motor boards drop it
  for (size_t i = 0; i < n; ++i) { packet[i] ^= 1; assert(!validPacket(packet, n)); packet[i] ^= 1; }
  n = pack(packet, d); assert(validPacket(packet, n));

  // Longest lines fit. These two lines are also the golden lines in tests/test_sensors.py.
  char line[LINE_MAX_CHARS];
  Sample longest = {12, 255, {-32767, -32767, -32767, -32767}, {-32767, -32767, -32767}, {65535, 65535}, INT16_MIN, 255};
  assert(toLine(line, longest) < (int)LINE_MAX_CHARS - 1);
  toLine(line, sample(5, 17)); puts(line);
  toLine(line, d); puts(line);

  assert(abs(heatFromMillivolts(1650) - 250) <= 1);
  assert(heatFromMillivolts(640) > 550 && heatFromMillivolts(640) < 750);
  assert(heatFromMillivolts(0) == NO_TEMPERATURE && heatFromMillivolts(3300) == NO_TEMPERATURE);
  assert(scaled(NAN, 10) == 0 && scaled(1e9f, 1) == 32767);
  puts("PASS sensor protocol");
}
