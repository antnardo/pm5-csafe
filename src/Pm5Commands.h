// Command codes, and a builder that lays them out in frame contents.
#pragma once
#include "Pm5Frame.h"

namespace pm5 {

// Public commands, valid directly in a frame. 0x80 and up: short, one byte.
namespace cmd {
enum : uint8_t {
  GET_STATUS = 0x80, RESET = 0x81, GO_IDLE = 0x82, GO_HAVE_ID = 0x83,
  GO_IN_USE = 0x85, GO_FINISHED = 0x86, GO_READY = 0x87, BAD_ID = 0x88,
  GET_VERSION = 0x91, GET_ID = 0x92, GET_UNITS = 0x93, GET_SERIAL = 0x94,
  GET_ODOMETER = 0x9B, GET_ERROR_CODE = 0x9C, GET_TIME = 0xA0, GET_DISTANCE = 0xA1,
  GET_CALORIES = 0xA3, GET_PROGRAM = 0xA4, GET_PACE = 0xA6, GET_CADENCE = 0xA7,
  GET_HEART_RATE = 0xB0, GET_POWER = 0xB4,
  SET_CLOCK = 0x11, SET_DATE = 0x12, SET_TIMEOUT = 0x13, SET_TIME_GOAL = 0x20,
  SET_DISTANCE_GOAL = 0x21, SET_CALORIE_GOAL = 0x23, SET_PROGRAM = 0x24,
  SET_POWER_GOAL = 0x34, GET_CAPABILITIES = 0x70
};
}

// Long commands that carry PM-specific commands.
namespace wrapper {
enum : uint8_t {
  NONE = 0x00,
  PUBLIC = 0x1A,      // open on every interface, little-endian
  SET_CONFIG = 0x76,  // the proprietary set, like the next three: big-endian
  SET_DATA = 0x77, GET_CONFIG = 0x7E, GET_DATA = 0x7F
};
}

// PM-specific commands, valid only inside a wrapper.
namespace pm {
enum : uint8_t {
  SET_WORKOUT_TYPE = 0x01, SET_WORKOUT_DURATION = 0x03, SET_REST_DURATION = 0x04,
  SET_SPLIT_DURATION = 0x05, SET_TARGET_PACE = 0x06, SET_SCREEN_STATE = 0x13,
  CONFIGURE_WORKOUT = 0x14, SET_INTERVAL_TYPE = 0x17, SET_INTERVAL_COUNT = 0x18,
  GET_FORCE_PLOT = 0x6B, GET_SCREEN_STATUS = 0x86, GET_WORKOUT_TYPE = 0x89,
  GET_WORKOUT_STATE = 0x8D, GET_INTERVAL_TYPE = 0x8E, GET_INTERVAL_COUNT = 0x9F,
  GET_WORK_TIME = 0xA0, GET_WORK_DISTANCE = 0xA3, GET_STROKE_STATE = 0xBF,
  GET_DRAG_FACTOR = 0xC1, GET_ERROR_VALUE = 0xC9, GET_REST_TIME = 0xCF
};
}

namespace units {
enum : uint8_t { KILOMETRES = 0x21, METRES = 0x24, SECONDS_PER_KM = 0x39, WATTS = 0x58 };
}

inline bool isWrapper(uint8_t code) {
  return code == wrapper::PUBLIC || code == wrapper::SET_CONFIG || code == wrapper::SET_DATA ||
         code == wrapper::GET_CONFIG || code == wrapper::GET_DATA;
}

// Does this command answer with its code alone, without a byte count?
inline bool isBare(uint8_t code, uint8_t inWrapper) {
  bool wrapped = inWrapper != wrapper::NONE;
  // Three proprietary writes return data: a result, or a number of bytes written.
  if (wrapped && inWrapper != wrapper::PUBLIC && (code == 0x1A || code == 0x34 || code == 0x36)) {
    return false;
  }
  if (wrapped) return code < 0x50 || (code >= 0xD0 && code <= 0xD9) || code == 0xE0 || code == 0xE1;
  return code < 0x80 && !isWrapper(code) && code != cmd::GET_CAPABILITIES;
}

// Contents of one frame, in a fixed buffer. Once something did not fit, ok() is false.
class Contents {
 public:
  Contents& command(uint8_t code) { return byte(code); }
  Contents& command(uint8_t code, const uint8_t* data, uint8_t length);
  // Between open() and close(), commands go inside the wrapper.
  Contents& open(uint8_t wrapperCode);
  Contents& close();
  Contents& append(const Contents& other);

  const uint8_t* data() const { return buffer_; }
  size_t size() const { return size_; }
  bool ok() const { return ok_ && size_ > 0; }
  void clear() { size_ = 0; ok_ = true; }
  // Would the frame still respect the limit of 120 bytes, stuffing counted?
  bool fitsInFrame() const;

 private:
  Contents& byte(uint8_t value);
  uint8_t buffer_[MAX_FRAME];
  size_t size_ = 0;
  size_t opened_ = 0;
  bool ok_ = true;
};

}  // namespace pm5
