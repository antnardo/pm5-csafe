// Pm5Bluetooth.cpp against a simulated radio. Prints one line per failed check.
#include <Pm5Csafe.h>

#include <ArduinoBLE.h>
#include <Pm5Bluetooth.h>

#include <iostream>

uint32_t clockMs = 0;
Radio radio;
Library BLE;
static int failures = 0;

#define CHECK(condition) \
  do { if (!(condition)) { failures++; std::cout << __func__ << ": " #condition "\n"; } } while (0)

void Radio::write(const uint8_t* data, int length) {
  writes.push_back(Bytes(data, data + length));
  incoming.insert(incoming.end(), data, data + length);
  if (incoming.empty() || incoming.back() != 0xF2) return;
  Bytes frame;
  frame.swap(incoming);
  char fault = faults.count(received) ? faults[received] : ' ';
  received++;
  if (fault == 'f') return;
  // Like a real PM5: a refusal (0x86 here) leaves bit 7 alone, RESET sets it.
  if (frame[1] != 0x86) toggle = frame[1] == 0x81 || !toggle;
  frames.push_back(frame);
  if (fault == 'l') return;
  replies.push_back({clockMs + (fault == 's' ? 2500 : delayMs), answer(frame, toggle)});
  if (fault == 'd') replies.push_back({clockMs + 80, replies.back().data});
}

void Radio::poll() {
  while (!replies.empty() && replies.front().at <= clockMs) {
    value = replies.front().data;
    replies.erase(replies.begin());
    if (!notifies || !subscribed) continue;
    for (size_t i = 0; i < value.size(); i += 20) {  // each one overwrites the previous
      cached.assign(value.begin() + i, value.begin() + (i + 20 < value.size() ? i + 20 : value.size()));
      cachedRead = false;
      BLECharacteristic c{"ce060022-43e5-11e4-916c-0800200c9a66", true};
      if (handler) handler(BLEDevice{true}, c);
    }
  }
}

// A PM in Ready: RESET is accepted, 0x86 is refused, reads return recognisable data.
static Bytes answer(const Bytes& raw, bool toggle) {
  pm5::Frame f;
  pm5::decode(raw.data(), raw.size(), f);
  Bytes out;
  out.push_back((toggle ? 0x80 : 0) | (f.contents[0] == 0x86 ? 0x30 : 0) | 0x01);
  for (size_t i = 0; i < f.length; i++) {
    uint8_t code = f.contents[i];
    if (code < 0x80) { i += 1 + f.contents[i + 1]; continue; }
    if (code <= 0x88) continue;
    out.push_back(code);
    out.push_back(code == 0x94 ? 9 : code == 0x91 ? 7 : 3);
    for (int n = out.back(); n > 0; n--) out.push_back('0' + n);
  }
  uint8_t frame[pm5::MAX_FRAME];
  size_t n = pm5::encode(out.data(), out.size(), frame, sizeof(frame));
  return Bytes(frame, frame + n);
}

static void start(pm5::BluetoothLink& link) {
  radio = Radio();
  radio.answer = answer;
  (void)link;
}

static pm5::Contents contents(std::initializer_list<uint8_t> codes) {
  pm5::Contents c;
  for (uint8_t code : codes) c.command(code);
  return c;
}

static void connectsByName() {
  pm5::BluetoothLink link;
  start(link);
  CHECK(!link.connect("431", 100));
  CHECK(!link.connect("43000000", 100));  // the beginning of a number is not the number
  CHECK(!link.connect("", 100));
  CHECK(link.connect("430000000", 100));
  CHECK(link.connect("PM5 430000000", 100));
  radio.present = false;
  CHECK(!link.connect("430000000", 100));
}

static void joinsAReplyInSeveralNotifications() {
  pm5::BluetoothLink link;
  start(link);
  link.connect("430000000");
  pm5::Reply reply;
  uint32_t before = clockMs;
  CHECK(link.exchange(contents({0x91, 0x94, 0xA0, 0xA1}), reply));
  pm5::Item item;
  CHECK(radio.value.size() > 20);
  CHECK(clockMs - before < 100);  // by notification, without waiting for the first read
  CHECK(reply.get(0x94, item) && item.length == 9);
  CHECK(reply.get(0xA1, item) && item.length == 3);
}

static void cutsALongFrameInWrites() {
  pm5::BluetoothLink link;
  start(link);
  link.connect("430000000");
  pm5::Contents c;
  CHECK(pm5::fixedWorkout(c, pm5::Goal::Distance, 2000, 400));
  pm5::Reply reply;
  CHECK(link.exchange(c, reply));
  CHECK(radio.writes.size() == 2 && radio.writes[0].size() == 20 && radio.writes[1].size() == 9);
  CHECK(radio.frames.size() == 1);
}

static void neverTakesThePreviousReply(bool notifies) {
  pm5::BluetoothLink link;
  start(link);
  radio.notifies = notifies;
  radio.delayMs = 300;  // slower than the first reads
  link.connect("430000000");
  pm5::Reply reply;
  CHECK(link.exchange(contents({0x86}), reply) && !reply.status.accepted());
  CHECK(link.exchange(contents({0x81}), reply) && reply.status.accepted());
  CHECK(link.exchange(contents({0xA1}), reply) && reply.status.accepted());
  CHECK(link.discarded == 0);
}

static void sortsOutALateReply() {
  pm5::BluetoothLink link;
  start(link);
  radio.faults[1] = 's';  // the reply to RESET comes after the timeout
  link.connect("430000000");
  pm5::Reply reply;
  pm5::Item item;
  CHECK(link.exchange(contents({0x80}), reply));
  CHECK(!link.exchange(contents({0x81}), reply));
  CHECK(link.exchange(contents({0xA1}), reply) && reply.get(0xA1, item));
  CHECK(link.probes == 1);
  CHECK(link.exchange(contents({0x86}), reply) && !reply.status.accepted());
}

static void recoversFrom(char fault) {
  pm5::BluetoothLink link;
  start(link);
  radio.faults[1] = fault;
  link.connect("430000000");
  pm5::Reply reply;
  CHECK(link.exchange(contents({0x80}), reply));
  CHECK(link.exchange(contents({0x81}), reply) == (fault == 'd'));
  // Whatever was lost, the next replies are the right ones: refused, then accepted.
  CHECK(link.exchange(contents({0x86}), reply) && !reply.status.accepted());
  CHECK(link.exchange(contents({0x81}), reply) && reply.status.accepted());
}

static void ignoresASecondCopy() {
  pm5::BluetoothLink link;
  start(link);
  radio.faults[0] = 'd';
  link.connect("430000000");
  pm5::Reply reply;
  CHECK(link.exchange(contents({0x80}), reply) && reply.status.accepted());
  radio.delayMs = 90;  // the second copy comes before the answer
  CHECK(link.exchange(contents({0xA1}), reply) && reply.status.accepted());
  CHECK(link.discarded == 1);
}

static void refusesWithoutALink() {
  pm5::BluetoothLink link;
  start(link);
  pm5::Reply reply;
  CHECK(!link.exchange(contents({0x80}), reply));
  link.connect("430000000");
  CHECK(!link.exchange(pm5::Contents(), reply));
  link.disconnect();
  CHECK(!link.exchange(contents({0x80}), reply));
}

int main() {
  connectsByName();
  joinsAReplyInSeveralNotifications();
  cutsALongFrameInWrites();
  neverTakesThePreviousReply(true);
  neverTakesThePreviousReply(false);
  sortsOutALateReply();
  recoversFrom('l');
  recoversFrom('f');
  recoversFrom('d');
  ignoresASecondCopy();
  refusesWithoutALink();
  std::cout << (failures ? "FAILED\n" : "ok\n");
  return failures != 0;
}
