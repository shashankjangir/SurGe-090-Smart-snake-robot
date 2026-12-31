// Laptop test of the head board's text lines: g++ -std=c++17 test_head_protocol.cpp
#include "../common/head_protocol.h"
#include <cassert>
using namespace head;

int main() {
  char line[LINE];
  const Motion longest = {255, {-32767, -32767, -32767, -32767}, {-32767, -32767, -32767}, 255};
  assert(toLine(line, longest) < (int)LINE - 1);
  Distances far = {255, NO_DISTANCE, {}};
  for (uint16_t &zone : far.forward) zone = NO_DISTANCE;
  assert(toLine(line, far) < (int)LINE - 1);
  assert(scaled(NAN, 10) == 0 && scaled(1e9f, 1) == 32767 && scaled(-1e9f, 1) == -32767);
  // The same two lines are the golden lines in tests/test_sensors.py.
  toLine(line, Motion{17, {16384, -5, 6, -7}, {-32000, 1, 2}, IMU_OK | DOWN_OK});
  fputs(line, stdout);
  Distances d = {9, 40, {}};
  for (int i = 0; i < ZONES; ++i) d.forward[i] = 100 * i;
  d.forward[3] = NO_DISTANCE;
  toLine(line, d);
  fputs(line, stdout);
  puts("PASS head protocol");
}
