// Programs 2000 m with 500 m splits by the public route, the one that also works on USB.
//
//   > F1 21 03 D0 07 24 1A 07 05 05 80 F4 01 00 00 24 02 00 00 9F F2
//        21 03 D0 07 24          distance goal: 07D0 = 2000, in metres (24)
//        1A 07                   public wrapper, 7 bytes inside
//        05 05 80 F4 01 00 00    split: distance (80), 01F4 = 500, low byte first
//        24 02 00 00             SET_PROGRAM: take what was just configured
//   > F1 85 85 F2                GO_IN_USE: show the workout, ready to row
//
// This frame is 21 bytes long: the link sends it in two writes, 20 bytes then 1.
//
// The public route has run on real monitors (firmware 39); the library's own Bluetooth
// link has only met the simulator. See "What is proven" in the guide.
#include <ArduinoBLE.h>
#include <Pm5Csafe.h>
#include <Pm5Bluetooth.h>

const char PM5_NAME[] = "430000000";  // the number on the Connect screen

pm5::BluetoothLink bluetooth;
pm5::Monitor monitor(bluetooth);

void trace(char direction, const uint8_t* data, size_t length) {
  Serial.print(direction);
  for (size_t i = 0; i < length; i++) Serial.printf(" %02X", data[i]);
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  bluetooth.setTrace(trace);
  if (!BLE.begin()) {
    Serial.println("no Bluetooth");
    while (true) delay(1000);
  }
  while (!bluetooth.connect(PM5_NAME)) Serial.println("looking for the PM5...");
  pm5::Outcome outcome = monitor.startPublic(pm5::Goal::Distance, 2000, 500);
  // Also: startPublic(pm5::Goal::Time, 20 * 60). A calorie goal (Goal::Calories, 100) is
  // accepted but not honoured by the public route on firmware 39: see the guide.
  Serial.printf("workout: %s\n", pm5::name(outcome));
}

void loop() { BLE.poll(); }
