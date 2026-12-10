#pragma once

#include <stddef.h>
#include <stdio.h>
#include <string.h>

inline int formatSensorFrame(char *out, size_t capacity, float temperature, float pressure,
                             float distance, float x, float y, float z, bool bmp, bool mpu) {
  return snprintf(out, capacity, "T:%.1f P:%.1f D:%.1f X:%.1f Y:%.1f Z:%.1f BMP:%d MPU:%d",
                  temperature, pressure, distance, x, y, z, bmp, mpu);
}

inline bool isSensorFrame(const char *cursor) {
  constexpr const char *fields[] = {"T:", " P:", " D:", " X:", " Y:", " Z:"};
  for (const char *field : fields) {
    const size_t length = strlen(field);
    if (strncmp(cursor, field, length) != 0) return false;
    cursor += length;
    if (*cursor == '-' || *cursor == '+') ++cursor;
    if (*cursor < '0' || *cursor > '9') return false;
    while (*cursor >= '0' && *cursor <= '9') ++cursor;
    if (*cursor == '.') {
      ++cursor;
      if (*cursor < '0' || *cursor > '9') return false;
      while (*cursor >= '0' && *cursor <= '9') ++cursor;
    }
    if (length == 2 && *cursor == '\0') return true; // Legacy temperature-only sender.
  }
  return strlen(cursor) == 12 && strncmp(cursor, " BMP:", 5) == 0 &&
         (cursor[5] == '0' || cursor[5] == '1') && strncmp(cursor + 6, " MPU:", 5) == 0 &&
         (cursor[11] == '0' || cursor[11] == '1');
}
