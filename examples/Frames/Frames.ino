// Builds a frame and reads a reply. No radio, no monitor: runs on any board.
//
// Question, version and serial number:
//   F1        start
//   91        GET_VERSION
//   94        GET_SERIAL
//   05        checksum, 91 XOR 94
//   F2        stop
//
// Reply to a split sent in a wrapper:
//   F1        start
//   81        status: bit 7 = 1, frame accepted, state 1 = READY
//   76 01     wrapper 76, one byte inside
//   05        SET_SPLIT_DURATION: done. No byte count after a write
//   F3 03     checksum. It is F3, a reserved byte, so it travels as F3 03
//   F2        stop
#include <Pm5Csafe.h>

void printHex(const uint8_t* data, size_t length) {
  for (size_t i = 0; i < length; i++) {
    if (data[i] < 0x10) Serial.print('0');
    Serial.print(data[i], HEX);
    Serial.print(' ');
  }
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  pm5::Contents question;
  question.command(pm5::cmd::GET_VERSION).command(pm5::cmd::GET_SERIAL);
  uint8_t frame[pm5::MAX_FRAME];
  size_t size = pm5::encode(question.data(), question.size(), frame, sizeof(frame));
  printHex(frame, size);

  const uint8_t received[] = {0xF1, 0x81, 0x76, 0x01, 0x05, 0xF3, 0x03, 0xF2};
  pm5::Reply reply;
  if (reply.parse(received, sizeof(received)) != pm5::FrameError::None) {
    Serial.println("damaged frame");
    return;
  }
  Serial.println(pm5::name(reply.status.state()));
  size_t position = 0;
  pm5::Item item;
  while (reply.next(position, item)) {
    Serial.print("answer to ");
    Serial.println(item.code, HEX);
  }
}

void loop() {}
