#include <cassert>
#define SURGE_OTA_WIFI_PASSWORD "test-wifi-password"
#define SURGE_OTA_PASSWORD "test-upload-password"
#include "../firmware/transmitter_gen2_1/transmitter_gen2_1.cpp"

int main() {
  setup();
  Serial.feed("HELLO\nT\n");
  loop();
  assert(sendPending && lastRadioReply == "HELLO");
  loop();
  assert(lastRadioReply == "HELLO"); // No second send before the callback.
  OnDataSent(receiverAddress, ESP_NOW_SEND_SUCCESS);
  loop();
  assert(sendPending && lastRadioReply == "T");
  OnDataSent(receiverAddress, 1);
  assert(!sendPending && deliveryFailed);
  loop();
  assert(!deliveryFailed);

  Serial.feed("P,1:2048:400\nT\n");
  loop();
  assert(sendPending && lastRadioReply == "P,1:2048:400");
  Serial.feed("STOP\nRUN\n");
  loop();
  assert(lastRadioReply == "P,1:2048:400");
  OnDataSent(receiverAddress, ESP_NOW_SEND_SUCCESS);
  loop();
  assert(lastRadioReply == "STOP");
  OnDataSent(receiverAddress, ESP_NOW_SEND_SUCCESS);
  loop();
  assert(!sendPending && lastRadioReply == "STOP");

  Serial.feed("T\n"); loop();
  assert(sendPending && lastRadioReply == "T");
  fakeTime += 100;
  loop();
  assert(lastRadioReply == "STOP");
  OnDataSent(receiverAddress, ESP_NOW_SEND_SUCCESS);
  uint8_t other[6] = {1,2,3,4,5,6};
  const uint8_t control[] = "SURGE,2.1", sensor[] = "T:25";
  OnDataRecv(other, control, sizeof(control)-1);
  assert(replies->items.empty());
  OnDataRecv(other, sensor, sizeof(sensor)-1);
  assert(replies->items.size() == 1);
  char frame[150];
  const int length = formatSensorFrame(frame, sizeof(frame), 25, 1013.2, 15, -.1, 0, 1, true, true);
  assert(std::string(frame) == "T:25.0 P:1013.2 D:15.0 X:-0.1 Y:0.0 Z:1.0 BMP:1 MPU:1");
  OnDataRecv(other, reinterpret_cast<const uint8_t *>(frame), length);
  assert(replies->items.size() == 2);
  OnDataRecv(receiverAddress, control, sizeof(control)-1);
  assert(replies->items.size() == 3);
  // CR-04 adversarial tests: reject embedded newlines and non-numeric spoofing
  const uint8_t injected_nl[] = "T:25\nOK,STOP";
  OnDataRecv(other, injected_nl, sizeof(injected_nl)-1);
  assert(replies->items.size() == 3);
  const uint8_t fake_ctrl[] = "T:OK,STOP";
  OnDataRecv(other, fake_ctrl, sizeof(fake_ctrl)-1);
  assert(replies->items.size() == 3);
  Serial.feed("OTA\n"); loop();
  assert(surgeOtaActive && ArduinoOTA.begun && !sendPending);
  auto replyCount = replies->items.size();
  OnDataRecv(receiverAddress, control, sizeof(control)-1);
  Serial.feed("RUN\n"); loop();
  assert(!sendPending && replies->items.size() == replyCount && ArduinoOTA.handled == 1);
  std::puts("Transmitter relay, filtering and OTA maintenance checks passed");
}
