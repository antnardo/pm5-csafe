// ArduinoBLE as Pm5Bluetooth.cpp sees it, with a PM5 at the other end.
//
// Two behaviours of the real library matter and are kept: a notification is handled only
// when the program calls the library, and readValue() returns the notification kept in
// memory, without asking the PM5, as long as nobody has read it.
#pragma once
#include <string.h>

#include <map>
#include <vector>

#include "Arduino.h"

typedef std::vector<uint8_t> Bytes;
enum BLECharacteristicEvent { BLEUpdated };
struct BLEDevice;
struct BLECharacteristic;
typedef void (*Handler)(BLEDevice, BLECharacteristic);

struct Radio {
  // Settings of the scenario.
  bool notifies = true;
  bool present = true;
  uint32_t delayMs = 20;       // from the frame to its reply
  uint32_t tripMs = 15;        // one GATT exchange
  std::map<int, char> faults;  // rank of a frame: 'l' reply lost, 'f' frame lost, 's' slow, 'd' twice
  // State.
  bool connected = false;
  bool toggle = false;
  int received = 0;
  Bytes incoming;
  Bytes value;  // what a read of 0x0022 returns
  std::vector<Bytes> writes, frames;
  struct Event { uint32_t at; Bytes data; };
  std::vector<Event> replies;
  // What the library remembers of 0x0022.
  Bytes cached;
  bool cachedRead = true;
  bool subscribed = false;
  Handler handler = nullptr;

  Bytes (*answer)(const Bytes& frame, bool toggle) = nullptr;
  void write(const uint8_t* data, int length);
  void poll();
};
extern Radio radio;

struct BLECharacteristic {
  std::string id;
  bool exists = false;
  explicit operator bool() const { return exists; }
  const char* uuid() const { return id.c_str(); }
  bool isReply() const { return id.compare(0, 8, "ce060022") == 0; }
  bool canRead() const { return true; }
  bool canSubscribe() const { return radio.notifies; }
  bool subscribe() { radio.subscribed = true; return true; }
  void setEventHandler(BLECharacteristicEvent, Handler h) { if (isReply()) radio.handler = h; }
  int readValue(uint8_t* out, int length) {
    if (!isReply()) return 0;
    if (radio.cachedRead) {
      clockMs += radio.tripMs;
      radio.poll();
      if (radio.cachedRead) radio.cached = radio.value;
    }
    radio.cachedRead = true;
    int n = length < (int)radio.cached.size() ? length : (int)radio.cached.size();
    memcpy(out, radio.cached.data(), n);
    return n;
  }
  int writeValue(const uint8_t* data, int length, bool = true) {
    clockMs += radio.tripMs;
    radio.write(data, length);
    radio.poll();
    return 1;
  }
};
struct BLEService {
  bool exists = false;
  explicit operator bool() const { return exists; }
  BLECharacteristic characteristic(const char* uuid) { return {uuid, true}; }
};
struct BLEDevice {
  bool exists = false;
  explicit operator bool() const { return exists; }
  String localName() const { return "PM5 430000000 Row"; }
  bool connect() { return radio.connected = true; }
  void disconnect() { radio.connected = false; }
  bool connected() const { return radio.connected; }
  bool discoverService(const char*) { return true; }
  BLEService service(const char*) { return {true}; }
};
struct Library {
  void scan() {}
  void stopScan() {}
  void poll() { radio.poll(); }
  BLEDevice available() { return {radio.present}; }
};
extern Library BLE;
