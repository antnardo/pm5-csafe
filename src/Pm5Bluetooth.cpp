// Compiled only in a sketch that includes <ArduinoBLE.h>: the core needs no radio.
#if defined(ARDUINO) && defined(__has_include)
#if __has_include(<ArduinoBLE.h>)

#include "Pm5Bluetooth.h"

// BLECharacteristic has a copy constructor and no assignment: a warning, not a fault.
#pragma GCC diagnostic ignored "-Wdeprecated-copy"

#include <stdio.h>
#include <string.h>

namespace pm5 {

namespace {

const uint16_t CONTROL_SERVICE = 0x0020;
const uint16_t WRITE = 0x0021;
const uint16_t REPLY = 0x0022;
const uint16_t ROWING_SERVICE = 0x0030;
const uint16_t SAMPLE_RATE = 0x0034;

const size_t PIECE = 20;            // bytes per write, not per frame
const uint32_t FRAME_GAP_MS = 50;
const uint32_t FIRST_READ_MS = 100;  // time left to notifications before reading
const uint32_t READ_STEP_MS = 20;

const uint8_t PROBES[] = {cmd::GET_VERSION, cmd::GET_SERIAL, cmd::GET_CADENCE};
const uint8_t PROBE_COUNT = sizeof(PROBES);

struct Uuid {
  char text[37];
  explicit Uuid(uint16_t shortId) {
    snprintf(text, sizeof(text), "ce06%04x-43e5-11e4-916c-0800200c9a66", shortId);
  }
};

uint16_t shortId(const char* uuid) {
  unsigned value = 0;
  return strlen(uuid) >= 8 && sscanf(uuid + 4, "%4x", &value) == 1 ? (uint16_t)value : 0;
}

// "430000000" or "PM5 430000000" match "PM5 430000000", with or without " Row", " Ski".
bool nameMatches(const char* advertised, const char* wanted) {
  if (strncmp(wanted, "PM5 ", 4) == 0) wanted += 4;
  size_t n = strlen(wanted);
  if (n == 0 || strncmp(advertised, "PM5 ", 4) != 0) return false;
  advertised += 4;
  return strncmp(advertised, wanted, n) == 0 && (advertised[n] == '\0' || advertised[n] == ' ');
}

}  // namespace

BluetoothLink* BluetoothLink::active_ = nullptr;

BluetoothLink::BluetoothLink() { active_ = this; }

BluetoothLink::~BluetoothLink() {
  if (active_ == this) active_ = nullptr;
}

bool BluetoothLink::connect(const char* name, uint32_t timeoutMs) {
  uint32_t started = millis();
  bool found = false;
  BLE.scan();
  while (!found && millis() - started < timeoutMs) {
    device_ = BLE.available();
    if (device_) {
      String advertised = device_.localName();
      found = nameMatches(advertised.c_str(), name);
    }
    if (!found) delay(5);
  }
  BLE.stopScan();
  if (!found || !device_.connect()) return false;

  Uuid control(CONTROL_SERVICE), write(WRITE), reply(REPLY);
  if (device_.discoverService(control.text)) {
    write_ = device_.service(control.text).characteristic(write.text);
    reply_ = device_.service(control.text).characteristic(reply.text);
  }
  if (!write_ || !reply_) {
    device_.disconnect();
    return false;
  }
  assembler_.clear();
  toggle_ = -1;
  inStep_ = true;
  pending_ = 0;
  subscribed_ = 0;
  // Before the first write, or the first reply could be missed.
  reply_.setEventHandler(BLEUpdated, onUpdate);
  if (!reply_.canSubscribe() || !reply_.subscribe()) {
    // Reading is enough, but the value in place answers a frame sent before us.
    uint8_t value[MAX_FRAME];
    Reply old;
    int length = reply_.readValue(value, sizeof(value));
    if (length > 0 && old.parse(value, length) == FrameError::None) toggle_ = old.status.toggle();
  }
  return true;
}

void BluetoothLink::disconnect() { device_.disconnect(); }

bool BluetoothLink::connected() { return device_ && device_.connected(); }

bool BluetoothLink::subscribe(uint16_t characteristic, Notified callback) {
  if (!connected() || subscribed_ == MAX_SUBSCRIPTIONS) return false;
  Uuid service(ROWING_SERVICE), id(characteristic);
  if (!device_.service(service.text) && !device_.discoverService(service.text)) return false;
  BLECharacteristic source = device_.service(service.text).characteristic(id.text);
  if (!source) return false;
  subscriptions_[subscribed_++] = {characteristic, callback};
  source.setEventHandler(BLEUpdated, onUpdate);
  if (source.subscribe()) return true;
  subscribed_--;
  return false;
}

bool BluetoothLink::setSampleRate(uint8_t rate) {
  if (!connected() || rate > 3) return false;
  Uuid service(ROWING_SERVICE), id(SAMPLE_RATE);
  if (!device_.service(service.text) && !device_.discoverService(service.text)) return false;
  BLECharacteristic target = device_.service(service.text).characteristic(id.text);
  return target && target.writeValue(&rate, 1);
}

void BluetoothLink::note(char direction, const uint8_t* data, size_t length) {
  if (trace_) trace_(direction, data, length);
}

void BluetoothLink::onUpdate(BLEDevice, BLECharacteristic characteristic) {
  if (!active_) return;
  uint8_t data[MAX_FRAME];
  // In this callback, readValue() returns the notification without asking the PM5, and
  // marks it as read: the next readValue() will be a real one.
  int length = characteristic.readValue(data, sizeof(data));
  if (length <= 0) return;
  uint16_t id = shortId(characteristic.uuid());
  if (id == REPLY) {
    active_->onPiece(data, length);
    return;
  }
  for (uint8_t i = 0; i < active_->subscribed_; i++) {
    if (active_->subscriptions_[i].characteristic == id) active_->subscriptions_[i].callback(data, length);
  }
}

void BluetoothLink::onPiece(const uint8_t* data, size_t length) {
  note('<', data, length);
  for (size_t i = 0; i < length; i++) {
    if (assembler_.feed(data[i])) onFrame(assembler_.data(), assembler_.size());
  }
}

void BluetoothLink::onFrame(const uint8_t* frame, size_t length) {
  Reply reply;
  if (reply.parse(frame, length) != FrameError::None) {
    invalid++;
    return;
  }
  // A refusal names no command: during a probe it may be about an older frame.
  bool ours = asked_ && !answered_ &&
              (probing_ ? reply.status.accepted() && answers(reply, asked_->data(), asked_->size())
                        : answers(reply, asked_->data(), asked_->size(), toggle_));
  if (!ours) {
    discarded++;
    return;
  }
  toggle_ = reply.status.toggle();
  answered_ = true;
  // Parsed again: the items of a Reply point into its own buffer.
  answer_->parse(frame, length);
}

bool BluetoothLink::exchange(const Contents& contents, Reply& reply) {
  if (!connected() || !contents.fitsInFrame()) return false;
  if (!inStep_) {
    // Nobody knows which bit 7 to expect. Ask something harmless, not asked since.
    probes++;
    if (pending_ == (1 << PROBE_COUNT) - 1) pending_ = 0;
    uint8_t i = 0;
    while (pending_ & (1 << i)) i++;
    pending_ |= 1 << i;
    Contents probe;
    probe.command(PROBES[i]);
    if (!ask(probe, reply, true)) return false;
  }
  return ask(contents, reply, false);
}

bool BluetoothLink::ask(const Contents& contents, Reply& reply, bool probe) {
  BLE.poll();  // what is already here answers something else: asked_ is still null
  asked_ = &contents;
  answer_ = &reply;
  probing_ = probe;
  answered_ = false;
  inStep_ = false;  // until proof of the contrary
  for (uint8_t i = 0; i < PROBE_COUNT; i++) {
    if (memchr(contents.data(), PROBES[i], contents.size())) pending_ |= 1 << i;
  }
  if (write(contents)) {
    uint32_t started = millis();
    uint32_t nextRead = FIRST_READ_MS;
    while (!answered_ && millis() - started < timeoutMs_ && connected()) {
      BLE.poll();
      if (!answered_ && millis() - started >= nextRead) {
        readAgain();
        nextRead = millis() - started + READ_STEP_MS;
      }
      if (!answered_) delay(1);
    }
  }
  asked_ = nullptr;
  answer_ = nullptr;
  if (answered_) {
    inStep_ = true;
    pending_ = 0;
  }
  return answered_;
}

bool BluetoothLink::write(const Contents& contents) {
  uint8_t frame[MAX_FRAME];
  size_t size = encode(contents.data(), contents.size(), frame, sizeof(frame));
  while (millis() - lastWrite_ < FRAME_GAP_MS) delay(1);
  for (size_t i = 0; i < size; i += PIECE) {
    size_t length = size - i < PIECE ? size - i : PIECE;
    note('>', frame + i, length);
    if (!write_.writeValue(frame + i, (int)length, true)) return false;
  }
  lastWrite_ = millis();
  return true;
}

// The value of 0x0022, read as a whole. A stale one is recognised by its bit 7. During
// a probe that bit means nothing, but the code of the probe does the same work.
void BluetoothLink::readAgain() {
  if (!reply_.canRead()) return;
  uint8_t value[MAX_FRAME];
  int length = reply_.readValue(value, sizeof(value));
  if (length < 4 || answered_ || value[0] != STANDARD_START || value[length - 1] != STOP) return;
  Reply reply;
  if (reply.parse(value, length) != FrameError::None) return;
  if (!probing_ && toggle_ >= 0 && reply.status.toggle() == (toggle_ != 0)) return;
  note('<', value, length);
  onFrame(value, length);
}

}  // namespace pm5

#endif
#endif
