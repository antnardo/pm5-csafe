// Receives the measurements without asking: the monitor notifies them.
//
// Characteristic 0x0031, 19 bytes, low byte first:
//   D4 30 00   0030D4 = 12500, in 0.01 s: 125 s
//   88 13 00   001388 = 5000, in 0.1 m: 500 m
//   03 01 01   workout type, interval type, workout state
//   01 02      rowing, stroke state (2: driving)
//   D0 07 00   total work distance
//   D0 07 00   workout duration, 80 its unit (metres)
//   78         drag factor, 120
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
  bluetooth.setTrace(nullptr);
  bluetooth.setSampleRate(1);  // every 500 ms
  bluetooth.subscribe(0x0031, onStatus);
  bluetooth.subscribe(0x0036, onStroke);
}

void onStatus(const uint8_t* data, size_t length) {
  pm5::GeneralStatus s;
  if (!pm5::read(data, length, s)) return;
  Serial.printf("%.2f s  %.1f m  drag %u\n", s.centiseconds / 100.0, s.decimetres / 10.0, s.dragFactor);
}

void onStroke(const uint8_t* data, size_t length) {
  pm5::AdditionalStroke s;
  if (!pm5::read(data, length, s)) return;
  Serial.printf("stroke %u: %u W, %u cal/h\n", s.strokeCount, s.watts, s.caloriesPerHour);
}

void loop() { BLE.poll(); }
