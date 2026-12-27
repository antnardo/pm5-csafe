// Shows a frame of 29 bytes leaving in two writes, and its reply.
//
//   > F1 76 18 01 01 03 03 05 80 00 00 07 D0 05 05 80 00 00 01 90    20 bytes
//   > 14 01 01 13 02 01 01 28 F2                                      9 bytes
//
// 20 bytes is the limit of one write, 120 that of a frame. The monitor joins the pieces
// until F2, and the program must do the same with replies.
//
// The frame: 2000 m with 400 m splits.
//        76 18                   proprietary wrapper, 24 bytes inside
//        01 01 03                workout type 3: distance with splits
//        03 05 80 00 00 07 D0    2000 m, high byte first
//        05 05 80 00 00 01 90    400 m
//        14 01 01                configure the workout
//        13 02 01 01             workout screen, prepare to row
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
  pm5::Contents contents;
  pm5::fixedWorkout(contents, pm5::Goal::Distance, 2000, 400);
  Serial.println(pm5::name(monitor.send(contents)));

  // Too long for one frame: Contents::fitsInFrame() says so before anything leaves.
  pm5::Contents tooLong;
  while (tooLong.ok()) tooLong.command(pm5::cmd::GET_STATUS);
  Serial.println(tooLong.fitsInFrame() ? "fits" : "too long: split it between two commands");
}

void loop() { BLE.poll(); }
