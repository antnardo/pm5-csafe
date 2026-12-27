// Resets the monitor, and checks that it did.
//
//   > F1 86 86 F2    GO_FINISHED: ends a workout in progress
//   < F1 B1 B1 F2    B1 = bit 7, 30 = not ready, state 1: there was none. No matter
//   > F1 81 81 F2    RESET
//   < F1 01 01 F2    01 = bit 7 has changed, frame accepted, state READY
//
// The first reply must not be taken for the second one: bit 7 tells them apart.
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
  pm5::Outcome outcome = monitor.reset();
  Serial.printf("reset: %s, state %s\n", pm5::name(outcome), pm5::name(monitor.lastStatus().state()));
}

void loop() { BLE.poll(); }
