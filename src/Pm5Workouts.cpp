#include "Pm5Workouts.h"

namespace pm5 {

namespace {

const uint8_t SCREEN_WORKOUT = 1;
const uint8_t PREPARE_TO_ROW = 1;
const uint8_t TERMINATE = 2;
const uint8_t TYPE_JUST_ROW = 1;
const uint8_t TYPE_VARIABLE = 8;

struct Kind {
  uint8_t fixedType, intervalWorkoutType, intervalType;
  uint32_t low, highPublic, highFixed, highInterval, usualSplit, highSplit;
};

Kind kind(Goal goal) {
  switch (goal) {
    case Goal::Time: return {5, 6, 0, 20, 35999, 35999, 3599, 300, 5400};
    case Goal::Calories: return {10, 12, 6, 5, 65535, 65535, 999, 20, 65535};
    default: return {3, 7, 1, 100, 50000, 999999, 999999, 500, 60000};
  }
}

bool within(uint32_t value, uint32_t low, uint32_t high) { return value >= low && value <= high; }

bool resolveSplit(Goal goal, uint32_t amount, uint32_t& split) {
  if (split == 0) split = defaultSplit(goal, amount);
  Kind k = kind(goal);  // a split has the same shortest value as a workout
  return within(split, k.low, k.highSplit) && split <= amount && amount <= split * MAX_SPLITS;
}

uint32_t raw(Goal goal, uint32_t amount) {
  return goal == Goal::Time ? amount * 100 : amount;  // time travels in 0.01 s
}

void duration(Contents& out, uint8_t code, Goal goal, uint32_t amount) {
  uint32_t v = raw(goal, amount);
  const uint8_t data[] = {(uint8_t)goal, (uint8_t)(v >> 24), (uint8_t)(v >> 16), (uint8_t)(v >> 8), (uint8_t)v};
  out.command(code, data, sizeof(data));
}

void one(Contents& out, uint8_t code, uint8_t value) { out.command(code, &value, 1); }

void rest(Contents& out, uint16_t seconds) {
  const uint8_t data[] = {(uint8_t)(seconds >> 8), (uint8_t)seconds};
  out.command(pm::SET_REST_DURATION, data, 2);
}

void screen(Contents& out, uint8_t value) {
  const uint8_t data[] = {SCREEN_WORKOUT, value};
  out.command(pm::SET_SCREEN_STATE, data, 2);
}

void start(Contents& out) {
  one(out, pm::CONFIGURE_WORKOUT, 1);
  screen(out, PREPARE_TO_ROW);
}

bool validInterval(const Interval& interval) {
  Kind k = kind(interval.goal);
  return within(interval.amount, k.low, k.highInterval) && interval.rest <= MAX_REST;
}

}  // namespace

uint32_t defaultSplit(Goal goal, uint32_t amount) {
  uint32_t usual = kind(goal).usualSplit;
  uint32_t shortest = (amount + MAX_SPLITS - 1) / MAX_SPLITS;
  uint32_t split = amount < usual ? amount : usual;
  return split > shortest ? split : shortest;
}

bool publicWorkout(Contents& out, Goal goal, uint32_t amount, uint32_t split) {
  out.clear();
  Kind k = kind(goal);
  if (!within(amount, k.low, k.highPublic)) return false;
  const uint8_t program[] = {0, 0};
  if (goal == Goal::Calories) {
    // The public split has no calorie form. What a PM5 does with the one it remembers
    // from the workout before is unknown.
    if (split != 0) return false;
    const uint8_t data[] = {(uint8_t)amount, (uint8_t)(amount >> 8)};
    out.command(cmd::SET_CALORIE_GOAL, data, 2).command(cmd::SET_PROGRAM, program, 2);
    return true;
  }
  if (!resolveSplit(goal, amount, split)) return false;
  if (goal == Goal::Time) {
    const uint8_t data[] = {(uint8_t)(amount / 3600), (uint8_t)(amount / 60 % 60), (uint8_t)(amount % 60)};
    out.command(cmd::SET_TIME_GOAL, data, 3);
  } else {
    const uint8_t data[] = {(uint8_t)amount, (uint8_t)(amount >> 8), units::METRES};
    out.command(cmd::SET_DISTANCE_GOAL, data, 3);
  }
  uint32_t v = raw(goal, split);
  const uint8_t data[] = {(uint8_t)goal, (uint8_t)v, (uint8_t)(v >> 8), (uint8_t)(v >> 16), (uint8_t)(v >> 24)};
  out.open(wrapper::PUBLIC).command(pm::SET_SPLIT_DURATION, data, 5).close();
  out.command(cmd::SET_PROGRAM, program, 2);
  return true;
}

void justRow(Contents& out) {
  out.clear();
  out.open(wrapper::SET_CONFIG);
  one(out, pm::SET_WORKOUT_TYPE, TYPE_JUST_ROW);
  screen(out, PREPARE_TO_ROW);
  out.close();
}

bool fixedWorkout(Contents& out, Goal goal, uint32_t amount, uint32_t split) {
  out.clear();
  Kind k = kind(goal);
  if (!within(amount, k.low, k.highFixed) || !resolveSplit(goal, amount, split)) return false;
  out.open(wrapper::SET_CONFIG);
  one(out, pm::SET_WORKOUT_TYPE, k.fixedType);
  duration(out, pm::SET_WORKOUT_DURATION, goal, amount);
  duration(out, pm::SET_SPLIT_DURATION, goal, split);
  start(out);
  out.close();
  return true;
}

bool intervalWorkout(Contents& out, const Interval& interval) {
  out.clear();
  if (!validInterval(interval)) return false;
  out.open(wrapper::SET_CONFIG);
  one(out, pm::SET_WORKOUT_TYPE, kind(interval.goal).intervalWorkoutType);
  duration(out, pm::SET_WORKOUT_DURATION, interval.goal, interval.amount);
  rest(out, interval.rest);
  start(out);
  out.close();
  return true;
}

void terminateWorkout(Contents& out) {
  out.clear();
  out.open(wrapper::SET_CONFIG);
  screen(out, TERMINATE);
  out.close();
}

void displayUnits(Contents& out, DisplayUnits units) {
  out.clear();
  out.open(wrapper::SET_CONFIG);
  screen(out, (uint8_t)units);
  out.close();
}

bool VariableIntervals::valid() const {
  if (count_ == 0 || count_ > MAX_SPLITS) return false;
  for (uint8_t i = 0; i < count_; i++) {
    if (!validInterval(intervals_[i])) return false;
  }
  return true;
}

// The whole workout is a list of 6 commands per interval, then the screen. The second
// one, the workout type, exists only for the first interval: it is empty elsewhere.
bool VariableIntervals::command(uint16_t rank, Contents& out) const {
  out.clear();
  uint8_t number = (uint8_t)(rank / 6);
  if (number == count_) {
    if (rank % 6 != 0) return false;
    screen(out, PREPARE_TO_ROW);
    return true;
  }
  const Interval& interval = intervals_[number];
  switch (rank % 6) {
    case 0: one(out, pm::SET_INTERVAL_COUNT, number); break;
    case 1: if (number == 0) one(out, pm::SET_WORKOUT_TYPE, TYPE_VARIABLE); break;
    case 2: one(out, pm::SET_INTERVAL_TYPE, kind(interval.goal).intervalType); break;
    case 3: duration(out, pm::SET_WORKOUT_DURATION, interval.goal, interval.amount); break;
    case 4: rest(out, interval.rest); break;
    default: one(out, pm::CONFIGURE_WORKOUT, 1);
  }
  return true;
}

bool VariableIntervals::next(Contents& out) {
  out.clear();
  if (!valid()) return false;
  Contents commands, one, group, wrapped;
  while (command(rank_, one)) {
    group = commands;
    group.append(one);
    wrapped.clear();
    wrapped.open(wrapper::SET_CONFIG).append(group).close();
    if (!wrapped.fitsInFrame()) break;
    commands = group;
    out = wrapped;
    rank_++;
  }
  return commands.size() > 0;
}

}  // namespace pm5
