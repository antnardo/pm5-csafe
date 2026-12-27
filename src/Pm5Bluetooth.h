// Bluetooth link for the ESP32, over ArduinoBLE. Include <ArduinoBLE.h> before it.
//
// Frames are written to characteristic 0x0021, 20 bytes at a time, and replies come from
// 0x0022. ArduinoBLE keeps only the last notification: a reply cut in several of them is
// whole only if each one is taken as it arrives, in a callback. This link does so, and
// reads the value of 0x0022 when nothing comes.
#pragma once
#include <Arduino.h>
#include <ArduinoBLE.h>

#include "Pm5Monitor.h"

namespace pm5 {

typedef void (*Trace)(char direction, const uint8_t* data, size_t length);
typedef void (*Notified)(const uint8_t* data, size_t length);

// Only one can exist at a time: ArduinoBLE callbacks carry no context.
class BluetoothLink : public Link {
 public:
  BluetoothLink();
  ~BluetoothLink();

  // `name` is what the Connect screen shows: "430000000" or "PM5 430000000". Blocks until
  // the PM5 is connected or `timeoutMs` has passed. Call BLE.begin() first.
  bool connect(const char* name, uint32_t timeoutMs = 10000);
  void disconnect();
  bool connected();

  bool exchange(const Contents& contents, Reply& reply) override;

  // Receive a rowing characteristic, 0x0031 for instance. Call BLE.poll() in loop().
  bool subscribe(uint16_t characteristic, Notified callback);
  // 0: every second, 1: 500 ms, 2: 250 ms, 3: 100 ms.
  bool setSampleRate(uint8_t rate);

  void setTrace(Trace trace) { trace_ = trace; }
  void setTimeout(uint32_t milliseconds) { timeoutMs_ = milliseconds; }

  // Valid replies to another question, and frames that did not decode.
  unsigned discarded = 0;
  unsigned invalid = 0;
  // Times the link had to find its bearings after a silence.
  unsigned probes = 0;

 private:
  static void onUpdate(BLEDevice device, BLECharacteristic characteristic);
  void onPiece(const uint8_t* data, size_t length);
  void onFrame(const uint8_t* frame, size_t length);
  bool ask(const Contents& contents, Reply& reply, bool probe);
  bool write(const Contents& contents);
  void readAgain();
  void note(char direction, const uint8_t* data, size_t length);

  static BluetoothLink* active_;
  static const uint8_t MAX_SUBSCRIPTIONS = 6;
  struct Subscription {
    uint16_t characteristic;
    Notified callback;
  };

  BLEDevice device_;
  BLECharacteristic write_;
  BLECharacteristic reply_;
  Subscription subscriptions_[MAX_SUBSCRIPTIONS];
  uint8_t subscribed_ = 0;
  FrameAssembler assembler_;
  Trace trace_ = nullptr;
  uint32_t timeoutMs_ = 2000;
  uint32_t lastWrite_ = 0;

  // The question in progress.
  const Contents* asked_ = nullptr;
  Reply* answer_ = nullptr;
  bool probing_ = false;
  bool answered_ = false;

  int toggle_ = -1;       // bit 7 of the last reply accepted
  bool inStep_ = true;    // false after a silence
  uint8_t pending_ = 0;   // probes asked since the last reply accepted, one bit each
};

}  // namespace pm5
