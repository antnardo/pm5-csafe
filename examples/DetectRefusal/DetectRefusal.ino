// Asks for something impossible, sees the refusal, finds the reason.
//
//   > F1 21 03 D0 07 24 1A 07 05 05 80 B8 0B 00 00 24 02 00 00 D9 F2
//        2000 m with 3000 m splits (0BB8)
//   < F1 11 11 F2
//        11 = bit 7 at 0, 10 = REJECTED, state 1 = READY. Nothing says why
//   > F1 1A 01 C9 D2 F2
//        1A 01 C9         public wrapper, GET_ERROR_VALUE
//   < F1 81 1A 04 C9 02 41 00 15 F2
//        C9 02 41 00      0041 = 65: the split does not suit the workout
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
  // publicWorkout() would refuse this split: the frame is laid out by hand.
  const uint8_t goal[] = {0xD0, 0x07, pm5::units::METRES};
  const uint8_t split[] = {0x80, 0xB8, 0x0B, 0x00, 0x00};
  const uint8_t program[] = {0, 0};
  pm5::Contents contents;
  contents.command(pm5::cmd::SET_DISTANCE_GOAL, goal, sizeof(goal));
  contents.open(pm5::wrapper::PUBLIC).command(pm5::pm::SET_SPLIT_DURATION, split, sizeof(split)).close();
  contents.command(pm5::cmd::SET_PROGRAM, program, sizeof(program));

  switch (monitor.send(contents)) {
    case pm5::Outcome::Refused:
      Serial.printf("refused: %s, error %ld\n", pm5::name(monitor.lastStatus().previous()),
                    (long)monitor.lastError());
      break;
    case pm5::Outcome::NoReply:
      Serial.println("no reply: not the same thing as a refusal");
      break;
    default:
      Serial.println("accepted");
  }
}

void loop() { BLE.poll(); }
