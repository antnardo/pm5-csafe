// Programs intervals. Only the proprietary route can: Bluetooth, or USB with a licence.
//
// 500 m, 30 s of rest, again and again:
//   > F1 76 15 01 01 07 03 05 80 00 00 01 F4 04 02 00 1E 14 01 01 13 02 01 01 0A F2
//        76 15                      proprietary wrapper, 21 bytes inside
//        01 01 07                   workout type 7: distance intervals
//        03 05 80 00 00 01 F4       duration: distance (80), 01F4 = 500. HIGH byte first
//        04 02 00 1E                rest: 001E = 30 s
//        14 01 01                   configure the workout
//        13 02 01 01                workout screen (01), prepare to row (01)
//
// Different intervals take several frames of 120 bytes at most: next() gives them one by
// one, and never cuts a command in two.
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
  const pm5::Interval pyramid[] = {
      {pm5::Goal::Distance, 250, 60}, {pm5::Goal::Distance, 500, 60}, {pm5::Goal::Distance, 750, 90},
      {pm5::Goal::Distance, 1000, 90}, {pm5::Goal::Distance, 750, 60}, {pm5::Goal::Time, 120, 0},
  };
  pm5::VariableIntervals frames(pyramid, sizeof(pyramid) / sizeof(pyramid[0]));
  pm5::Contents contents;
  while (frames.next(contents)) {
    pm5::Outcome outcome = monitor.send(contents);
    Serial.println(pm5::name(outcome));
    if (outcome != pm5::Outcome::Ok) return;
  }
}

void loop() { BLE.poll(); }
