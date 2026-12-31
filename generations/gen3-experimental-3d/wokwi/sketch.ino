#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_SSD1306.h>
#include <esp_arduino_version.h>
#include "gait_model.h"

constexpr int kTrigger = 5;
constexpr int kEcho = 18;
constexpr int kPwmBits = 14;
constexpr Gait kDefault = {40, 25, 0, .5, 90, 90, 20, 2};
constexpr Gait kSidewind = {40, 20, 0, .5, 96, 90, 20, 2};
constexpr Gait kCrawl = {0, 25, 0, .4, 72, 0, 20, 2};

Adafruit_MPU6050 imu;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
Gait gait = kDefault;
bool imuReady, oledReady, pwmReady = true;
bool running, guarded, returning;
bool echoValid, obstacle = true, upright;
double distanceCm;
double position[kJointCount];
unsigned long started, lastMotion, lastSensor, lastDisplay;
const char *fault = nullptr;

void writeJoint(size_t index) {
  const int pulse = pulseFor(kJoints[index], lround(position[index]));
  const uint32_t duty = ((1UL << kPwmBits) * pulse + 10000) / 20000;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(kJoints[index].pin, duty);
#else
  ledcWrite(index, duty);
#endif
}

const char *stateName() {
  if (fault) return fault;
  if (running) return guarded ? "GUARDED" : "RUNNING";
  return returning ? "CENTERING" : "IDLE";
}

void stopRun(const char *reason) {
  returning |= running;
  running = false;
  fault = reason;
  Serial.printf("STATE %s\n", reason ? reason : "STOP");
}

void sampleSensors() {
  digitalWrite(kTrigger, HIGH);
  delayMicroseconds(10);
  digitalWrite(kTrigger, LOW);
  const unsigned long echo = pulseIn(kEcho, HIGH, 25000);
  echoValid = echo != 0;
  if (echoValid) {
    distanceCm = echo / 58.0;
    if (distanceCm <= 20) obstacle = true;
    if (distanceCm >= 25) obstacle = false;
  }

  if (imuReady) {
    sensors_event_t accel, gyro, temperature;
    imu.getEvent(&accel, &gyro, &temperature);
    upright = accel.acceleration.z >= -4;
  }
  if (running && imuReady && !upright) stopRun("TILT");
  if (running && guarded && (!echoValid || obstacle)) {
    stopRun(echoValid ? "OBSTACLE" : "NO ECHO");
  }
}

void updateMotion(unsigned long now) {
  const unsigned long delta = now - lastMotion;
  if (delta < 20) return;
  lastMotion = now;
  const double elapsed = (now - started) / 1000.0;
  if (running && elapsed >= gait.seconds) stopRun(nullptr);
  int targets[kJointCount];
  if (running) targetsAt(gait, elapsed, targets);
  returning = false;
  const double limit = kSpeed * min(delta, 50UL) / 1000.0;
  for (size_t index = 0; index < kJointCount; ++index) {
    const int target = running ? targets[index] : kJoints[index].zero;
    const double step = target - position[index];
    position[index] += std::max(-limit, std::min(limit, step));
    returning |= !running && position[index] != target;
    if (pwmReady) writeJoint(index);
  }
}

void printStatus() {
  Serial.printf("STATE %s | Y/P %.1f/%.1f | bias %.1f | Hz %.2f | lag %.1f | offset %.1f | %.1fs / %.1fs ramp\n",
                stateName(), gait.yaw, gait.pitch, gait.bias, gait.hz,
                gait.lag, gait.offset, gait.seconds, gait.ramp);
  Serial.printf("Sonar %s %.1f cm | IMU %s\n",
                echoValid ? "valid" : "missing", distanceCm,
                !imuReady ? "missing" : upright ? "upright" : "tilted");
  Serial.print("Commanded counts");
  for (size_t index = 0; index < kJointCount; ++index) {
    Serial.printf(" %d:%ld", kJoints[index].id, lround(position[index]));
  }
  Serial.println();
}

void handleCommand(const char *line) {
  if (strcmp(line, "?") == 0) {
    Serial.println("run | auto | stop | reset | status | default | sidewind | crawl");
    Serial.println("gait YAW PITCH BIAS HZ LAG OFFSET SECONDS RAMP");
    return;
  }
  if (strcmp(line, "status") == 0) {
    printStatus();
    return;
  }
  if (strcmp(line, "stop") == 0) {
    stopRun(fault);
    return;
  }
  if (running || returning) {
    Serial.println("ERR wait for idle");
    return;
  }
  if (strcmp(line, "reset") == 0) {
    if (pwmReady && (!imuReady || upright) &&
        (!guarded || (echoValid && !obstacle))) {
      fault = nullptr;
      Serial.println("OK reset");
    } else {
      Serial.println("ERR clear the trip condition first");
    }
    return;
  }
  if (strcmp(line, "run") == 0 || strcmp(line, "auto") == 0) {
    const bool useGuard = strcmp(line, "auto") == 0;
    if (fault || !pwmReady || !validGait(gait) || (imuReady && !upright) ||
        (useGuard && (!imuReady || !echoValid || obstacle))) {
      Serial.println("ERR start blocked by PWM, sensor or latched trip");
      return;
    }
    guarded = useGuard;
    started = millis();
    running = true;
    printStatus();
    return;
  }
  Gait candidate;
  if (strcmp(line, "default") == 0) candidate = kDefault;
  else if (strcmp(line, "sidewind") == 0) candidate = kSidewind;
  else if (strcmp(line, "crawl") == 0) candidate = kCrawl;
  else {
    int consumed = 0;
    if (sscanf(line, "gait %lf %lf %lf %lf %lf %lf %lf %lf %n",
               &candidate.yaw, &candidate.pitch, &candidate.bias, &candidate.hz,
               &candidate.lag, &candidate.offset, &candidate.seconds, &candidate.ramp,
               &consumed) != 8 || !consumed || line[consumed]) {
      Serial.println("ERR command or arguments. Type ?");
      return;
    }
  }
  if (!validGait(candidate)) {
    Serial.println("ERR gait exceeds parameter, joint travel or speed limits");
    return;
  }
  gait = candidate;
  printStatus();
}

void pollSerial() {
  static char line[104];
  static size_t count = 0;
  static bool overflow = false;
  for (int budget = 64; budget > 0 && Serial.available(); --budget) {
    const char ch = Serial.read();
    if (ch == '\n' || ch == '\r') {
      line[count] = '\0';
      if (overflow) Serial.println("ERR invalid line");
      else if (count) handleCommand(line);
      count = 0;
      overflow = false;
    } else if (!overflow) {
      if (ch == '\0' || count == sizeof(line) - 1) overflow = true;
      else line[count++] = ch;
    }
  }
}

void updateDisplay() {
  oled.clearDisplay();
  oled.setCursor(0, 0);
  oled.println("SURGE-090 | GEN 3");
  oled.println(stateName());
  oled.printf("%u joints   %.2f Hz\n", unsigned(kJointCount), gait.hz);
  if (echoValid) oled.printf("Range %.1f cm\n", distanceCm);
  else oled.println("Range unavailable");
  oled.printf("IMU %s\n", !imuReady ? "offline" : upright ? "upright" : "tilted");
  oled.display();
}

void setup() {
  Serial.begin(115200);
  pinMode(kTrigger, OUTPUT);
  digitalWrite(kTrigger, LOW);
  pinMode(kEcho, INPUT);
  Wire.begin(21, 22);
  Wire.setClock(400000);
  imuReady = imu.begin();
  oledReady = oled.begin(SSD1306_SWITCHCAPVCC, 0x3c, true, false);
  if (oledReady) oled.setTextColor(SSD1306_WHITE);
  for (size_t index = 0; index < kJointCount; ++index) {
    const Joint &joint = kJoints[index];
    position[index] = joint.zero;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    const bool attached = ledcAttach(joint.pin, 50, kPwmBits);
#else
    const bool attached = ledcSetup(index, 50, kPwmBits) > 0;
    if (attached) ledcAttachPin(joint.pin, index);
#endif
    if (attached) writeJoint(index);
    pwmReady &= attached;
  }
  if (!pwmReady || !validGait(gait)) fault = "SETUP ERROR";
  sampleSensors();
  Serial.println("SURGE-090 Gen 3 Wokwi. Type ? for commands.");
  printStatus();
}

void loop() {
  pollSerial();
  updateMotion(millis());
  if (millis() - lastSensor >= 100) {
    lastSensor = millis();
    sampleSensors();
  }
  if (oledReady && millis() - lastDisplay >= 250) {
    lastDisplay = millis();
    updateDisplay();
  }
}
