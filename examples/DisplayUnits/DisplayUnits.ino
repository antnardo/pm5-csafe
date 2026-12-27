// Changes the units on the screen, every five seconds, without touching the workout.
//
//   > F1 76 04 13 02 01 20 42 F2
//        76 04      proprietary wrapper, 4 bytes inside
//        13 02      SET_SCREEN_STATE, 2 bytes
//        01 20      workout screen, value 32: watts
//        42         checksum
//   < F1 81 76 01 13 E5 F2
//        13         done. The screen itself follows a moment later
//
// 13 is a command only INSIDE the wrapper. Alone in a frame, it means SET_TIMEOUT.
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
}

void loop() {
  const pm5::DisplayUnits all[] = {pm5::DisplayUnits::TimeMetres, pm5::DisplayUnits::Pace,
                                   pm5::DisplayUnits::Watts, pm5::DisplayUnits::CaloriesPerHour};
  for (pm5::DisplayUnits units : all) {
    Serial.println(pm5::name(monitor.show(units)));
    delay(5000);
  }
}
