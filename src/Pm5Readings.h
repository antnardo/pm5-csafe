// Numbers: the measurements in a CSAFE reply, and the Bluetooth notifications.
#pragma once
#include "Pm5Reply.h"

namespace pm5 {

struct Identity {
  uint8_t manufacturer = 0;
  uint8_t model = 0;
  uint16_t hardware = 0;
  uint16_t firmware = 0;
  char serial[10] = "";
};

const int32_t UNKNOWN = -1;  // the PM did not answer that question, which is not zero

struct Measurements {
  int32_t seconds = UNKNOWN;
  int32_t metres = UNKNOWN;
  int32_t calories = UNKNOWN;
  int32_t pacePerKm = UNKNOWN;  // seconds per KILOMETRE: halve it for a 500 m pace
  int32_t strokesPerMinute = UNKNOWN;
  int32_t watts = UNKNOWN;
  int32_t heartRate = UNKNOWN;
};

struct Fine {
  int32_t centiseconds = UNKNOWN;
  // What REMAINS when the workout has a distance goal, what was rowed when it has none.
  int32_t decimetres = UNKNOWN;
};

// Contents to send, then the function that reads the reply.
void askIdentity(Contents& out);
bool readIdentity(const Reply& reply, Identity& out);
void askMeasurements(Contents& out);
void readMeasurements(const Reply& reply, Measurements& out);
void askFine(Contents& out);
void readFine(const Reply& reply, Fine& out);
void askErrorValue(Contents& out);
int32_t readErrorValue(const Reply& reply);  // 0: no error

// Bluetooth notifications. The integers are those the PM sends, in the unit named.
struct GeneralStatus {  // 0x0031, 19 bytes
  uint32_t centiseconds;
  uint32_t decimetres;
  uint8_t workoutType, intervalType, workoutState;
  bool rowing;
  uint8_t strokeState, dragFactor;
};
struct AdditionalStatus1 {  // 0x0032, 17 bytes
  uint32_t centiseconds;
  uint16_t millimetresPerSecond;
  uint8_t strokesPerMinute, heartRate;  // heart rate 255: none
  uint16_t pace, averagePace;           // 0.01 s per 500 m
  uint16_t restMetres;
  uint32_t restCentiseconds;
};
struct AdditionalStatus2 {  // 0x0033, 20 bytes
  uint32_t centiseconds;
  uint8_t intervalCount;
  uint16_t averageWatts, calories;
};
struct AdditionalStroke {  // 0x0036, 15 bytes, or 18 on recent firmware
  uint32_t centiseconds;
  uint16_t watts, caloriesPerHour, strokeCount;
};

bool read(const uint8_t* data, size_t length, GeneralStatus& out);
bool read(const uint8_t* data, size_t length, AdditionalStatus1& out);
bool read(const uint8_t* data, size_t length, AdditionalStatus2& out);
bool read(const uint8_t* data, size_t length, AdditionalStroke& out);

}  // namespace pm5
