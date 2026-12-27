// Reads the state, the identity and the measurements once a second.
//
//   > F1 80 80 F2
//        80  GET_STATUS, a command of one byte: it is also its own checksum
//   < F1 01 01 F2
//        01  status: bit 7 = 0, frame accepted, state 1 = READY
//
//   > F1 A0 A1 A3 A6 A7 B4 B0 A7 F2
//        A0 time, A1 distance, A3 calories, A6 pace, A7 cadence, B4 power,
//        B0 heart rate, then the checksum, which happens to be A7
//
// In the reply each code is followed by a byte count and its data, low byte first:
//   A1 03 F4 01 24    3 bytes: 01F4 = 500, in metres (24)
//   A6 03 F0 00 ..    00F0 = 240 seconds per KILOMETRE, so 2:00 per 500 m, then a unit code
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
  pm5::Identity id;
  if (monitor.identity(id) == pm5::Outcome::Ok) {
    Serial.printf("PM%u, serial %s, firmware %u\n", id.model, id.serial, id.firmware);
  }
}

void loop() {
  pm5::Status status;
  if (monitor.status(status) == pm5::Outcome::Ok) Serial.println(pm5::name(status.state()));

  pm5::Measurements m;
  if (monitor.measurements(m) == pm5::Outcome::Ok) {
    // -1 means that the monitor did not answer that question.
    Serial.printf("%ld s, %ld m, %ld cal, %ld s/km, %ld spm, %ld W\n", (long)m.seconds, (long)m.metres,
                  (long)m.calories, (long)m.pacePerKm, (long)m.strokesPerMinute, (long)m.watts);
  }
  delay(1000);
}
