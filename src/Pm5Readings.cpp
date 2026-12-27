#include "Pm5Readings.h"

#include <string.h>

namespace pm5 {

namespace {

uint16_t two(const uint8_t* d) { return (uint16_t)(d[0] | d[1] << 8); }
uint32_t three(const uint8_t* d) { return d[0] | (uint32_t)d[1] << 8 | (uint32_t)d[2] << 16; }

int32_t number(const Reply& reply, uint8_t code, uint8_t size = 2) {
  Item item;
  if (!reply.get(code, item) || item.length < size) return UNKNOWN;
  return size == 1 ? item.data[0] : two(item.data);
}

// Four bytes that move with whole units, then one that holds the rest.
int32_t withFraction(const Reply& reply, uint8_t code) {
  Item item;
  if (!reply.get(code, item, wrapper::PUBLIC) || item.length < 5) return UNKNOWN;
  return (int32_t)((uint32_t)two(item.data) + ((uint32_t)two(item.data + 2) << 16) + item.data[4]);
}

}  // namespace

void askIdentity(Contents& out) {
  out.clear();
  out.command(cmd::GET_VERSION).command(cmd::GET_SERIAL);
}

bool readIdentity(const Reply& reply, Identity& out) {
  Item version, serial;
  if (!reply.get(cmd::GET_VERSION, version) || version.length < 7) return false;
  if (!reply.get(cmd::GET_SERIAL, serial)) return false;
  out.manufacturer = version.data[0];
  out.model = version.data[2];
  out.hardware = two(version.data + 3);
  out.firmware = two(version.data + 5);
  size_t n = serial.length < sizeof(out.serial) - 1 ? serial.length : sizeof(out.serial) - 1;
  memcpy(out.serial, serial.data, n);
  out.serial[n] = '\0';
  return true;
}

void askMeasurements(Contents& out) {
  out.clear();
  out.command(cmd::GET_TIME).command(cmd::GET_DISTANCE).command(cmd::GET_CALORIES);
  out.command(cmd::GET_PACE).command(cmd::GET_CADENCE).command(cmd::GET_POWER);
  out.command(cmd::GET_HEART_RATE);
}

void readMeasurements(const Reply& reply, Measurements& out) {
  out = Measurements();
  Item item;
  if (reply.get(cmd::GET_TIME, item) && item.length >= 3) {
    out.seconds = item.data[0] * 3600L + item.data[1] * 60L + item.data[2];
  }
  out.metres = number(reply, cmd::GET_DISTANCE);
  out.calories = number(reply, cmd::GET_CALORIES);
  out.pacePerKm = number(reply, cmd::GET_PACE);
  out.strokesPerMinute = number(reply, cmd::GET_CADENCE);
  out.watts = number(reply, cmd::GET_POWER);
  out.heartRate = number(reply, cmd::GET_HEART_RATE, 1);
}

void askFine(Contents& out) {
  out.clear();
  out.open(wrapper::PUBLIC).command(pm::GET_WORK_TIME).command(pm::GET_WORK_DISTANCE).close();
}

void readFine(const Reply& reply, Fine& out) {
  out.centiseconds = withFraction(reply, pm::GET_WORK_TIME);
  out.decimetres = withFraction(reply, pm::GET_WORK_DISTANCE);
}

void askErrorValue(Contents& out) {
  out.clear();
  out.open(wrapper::PUBLIC).command(pm::GET_ERROR_VALUE).close();
}

int32_t readErrorValue(const Reply& reply) {
  Item item;
  if (!reply.get(pm::GET_ERROR_VALUE, item, wrapper::PUBLIC) || item.length < 2) return UNKNOWN;
  return two(item.data);
}

bool read(const uint8_t* d, size_t length, GeneralStatus& out) {
  if (length < 19) return false;
  out = {three(d), three(d + 3), d[6], d[7], d[8], d[9] != 0, d[10], d[18]};
  return true;
}

bool read(const uint8_t* d, size_t length, AdditionalStatus1& out) {
  if (length < 17) return false;
  out = {three(d), two(d + 3), d[5], d[6], two(d + 7), two(d + 9), two(d + 11), three(d + 13)};
  return true;
}

bool read(const uint8_t* d, size_t length, AdditionalStatus2& out) {
  if (length < 20) return false;
  out = {three(d), d[3], two(d + 4), two(d + 6)};
  return true;
}

bool read(const uint8_t* d, size_t length, AdditionalStroke& out) {
  if (length < 15) return false;
  out = {three(d), two(d + 3), two(d + 5), two(d + 7)};
  return true;
}

}  // namespace pm5
