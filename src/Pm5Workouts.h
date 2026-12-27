// Workouts, as the contents of the frames that program them.
//
// Two routes, never to be mixed in one session:
// - public: goal, split and SET_PROGRAM, then GO_IN_USE in a frame of its own. Open on
//   USB and Bluetooth. Distance, time and calories, no intervals;
// - proprietary: a workout type, its durations, then a screen command. Every kind of
//   workout. Open on Bluetooth; restricted on USB.
//
// The builders return false when a value is out of the limits of the monitor.
#pragma once
#include "Pm5Commands.h"

namespace pm5 {

enum class Goal : uint8_t { Time = 0x00, Calories = 0x40, Distance = 0x80 };

enum class DisplayUnits : uint8_t {
  TimeMetres = 30, Pace = 31, Watts = 32, CaloriesPerHour = 33, Calories = 46
};

struct Interval {
  Goal goal;
  uint32_t amount;  // seconds, metres or calories
  uint16_t rest;    // seconds
};

const uint8_t MAX_SPLITS = 50;
const uint16_t MAX_REST = 595;

// A split the PM accepts: not longer than the goal, not more than 50 of them, and at
// least 100 m, 20 s or 5 calories.
uint32_t defaultSplit(Goal goal, uint32_t amount);

// `split` = 0 asks for the default one. Calories take no split on the public route.
bool publicWorkout(Contents& out, Goal goal, uint32_t amount, uint32_t split = 0);

void justRow(Contents& out);
bool fixedWorkout(Contents& out, Goal goal, uint32_t amount, uint32_t split = 0);
bool intervalWorkout(Contents& out, const Interval& interval);
void terminateWorkout(Contents& out);
void displayUnits(Contents& out, DisplayUnits units);

// Different intervals take several frames: call next() until it returns false.
class VariableIntervals {
 public:
  VariableIntervals(const Interval* intervals, uint8_t count)
      : intervals_(intervals), count_(count) {}
  bool valid() const;
  bool next(Contents& out);

 private:
  bool command(uint16_t rank, Contents& out) const;
  const Interval* intervals_;
  uint8_t count_;
  uint16_t rank_ = 0;
};

}  // namespace pm5
