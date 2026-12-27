// What a PM answers: a status byte, then the answer of each command.
#pragma once
#include "Pm5Commands.h"

namespace pm5 {

enum class State : uint8_t {
  Error = 0, Ready = 1, Idle = 2, HaveId = 3, InUse = 5, Paused = 6,
  Finished = 7, Manual = 8, Offline = 9
};

enum class Previous : uint8_t { Ok = 0x00, Rejected = 0x10, Bad = 0x20, NotReady = 0x30 };

struct Status {
  uint8_t byte = 0;
  bool toggle() const { return byte & 0x80; }  // alternates from one frame to the next
  Previous previous() const { return (Previous)(byte & 0x30); }
  bool accepted() const { return previous() == Previous::Ok; }
  State state() const { return (State)(byte & 0x0F); }
};

const char* name(State state);
const char* name(Previous previous);

// The answer of one command. `data` points into the reply.
struct Item {
  uint8_t wrapper = wrapper::NONE;
  uint8_t code = 0;
  const uint8_t* data = nullptr;
  uint8_t length = 0;
};

class Reply {
 public:
  Status status;

  FrameError parse(const uint8_t* raw, size_t length);  // a whole frame
  FrameError parseContents(const uint8_t* contents, size_t length);

  // Walks through the answers. Start with position = 0; false at the end.
  bool next(size_t& position, Item& item) const;
  // The answer of one command; false if the reply does not mention it.
  bool get(uint8_t code, Item& item, uint8_t inWrapper = wrapper::NONE) const;

  const uint8_t* contents() const { return frame_.contents; }
  size_t size() const { return frame_.length; }

 private:
  FrameError check();
  Frame frame_;
};

// Is this the reply to `sent`, rather than an older one? `previousToggle` is bit 7 of
// the last reply accepted, or -1 to skip that check. A refusal names no command: only
// bit 7 can tell which frame it is about.
bool answers(const Reply& reply, const uint8_t* sent, size_t length, int previousToggle = -1);

}  // namespace pm5
