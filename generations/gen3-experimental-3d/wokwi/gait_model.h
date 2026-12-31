#pragma once
#include <algorithm>
#include <cmath>

struct Joint {
  int id, pin;
  bool pitch;
  int sign, zero, low, high;
};
#include "joint_map.h"

constexpr size_t kJointCount = sizeof(kJoints) / sizeof(kJoints[0]);
constexpr double kPi = 3.14159265358979323846;
constexpr double kCountsPerDegree = 4096.0 / 360;

struct Gait {
  double yaw, pitch, bias, hz, lag, offset, seconds, ramp;
};

inline bool between(double value, double low, double high) {
  return value >= low && value <= high;
}

// Match validate_gait and targets_at in the maintained Gen 3 gait.py.
inline bool validGait(const Gait &gait) {
  if (!between(gait.yaw, 0, kAngleCap) || !between(gait.pitch, 0, kAngleCap) ||
      !between(gait.bias, -kAngleCap, kAngleCap) || !between(gait.hz, -.6, .6) ||
      !between(gait.lag, -360, 360) || !between(gait.offset, -360, 360) ||
      !between(gait.ramp, 1, 30) || !between(gait.seconds, 2 * gait.ramp, 300)) {
    return false;
  }
  for (const Joint &joint : kJoints) {
    const double center = joint.pitch ? 0 : gait.bias;
    const double amplitude = joint.pitch ? gait.pitch : gait.yaw;
    const double middle = joint.zero + joint.sign * center * kCountsPerDegree;
    const double span = amplitude * kCountsPerDegree;
    const double peak = kCountsPerDegree *
        (2 * kPi * std::abs(gait.hz) * amplitude +
         kPi / (2 * gait.ramp) * (amplitude + std::abs(center)));
    if (std::round(middle - span) < joint.low || std::round(middle + span) > joint.high || peak > kSpeed) {
      return false;
    }
  }
  return true;
}

inline void targetsAt(const Gait &gait, double elapsed, int (&targets)[kJointCount]) {
  const double ramp = std::max(0.0, std::min(1.0,
      std::min(elapsed, gait.seconds - elapsed) / gait.ramp));
  const double scale = (1 - std::cos(kPi * ramp)) / 2;
  const double phase = 2 * kPi * gait.hz * elapsed;
  int axisIndex[2] = {};
  for (size_t index = 0; index < kJointCount; ++index) {
    const Joint &joint = kJoints[index];
    const double shift = (joint.pitch ? gait.offset : 0) - axisIndex[joint.pitch]++ * gait.lag;
    const double wave = std::sin(phase + shift * kPi / 180);
    const double angle = scale * (joint.pitch ? gait.pitch * wave : gait.bias + gait.yaw * wave);
    targets[index] = static_cast<int>(
        std::nearbyint(joint.zero + joint.sign * angle * kCountsPerDegree));
  }
}

inline int pulseFor(const Joint &joint, int target) {
  // Scale each side of the calibrated travel into the animation's 180° range.
  const int span = target >= joint.zero ? joint.high - joint.zero : joint.zero - joint.low;
  return 1450 + 950 * (target - joint.zero) / span;
}
