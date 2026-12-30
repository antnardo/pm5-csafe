// The usual tasks, over any link.
#pragma once
#include "Pm5Readings.h"
#include "Pm5Workouts.h"

namespace pm5 {

// A way to reach a PM. exchange() sends one frame and returns ITS reply; false when none
// came. A refusal is a reply: look at reply.status.
class Link {
 public:
  virtual bool exchange(const Contents& contents, Reply& reply) = 0;
  virtual ~Link() {}
};

enum class Outcome : uint8_t { Ok, NoReply, Refused, WrongValue, NotInUse, NotTaken };
const char* name(Outcome outcome);

class Monitor {
 public:
  explicit Monitor(Link& link) : link_(link) {}

  Outcome status(Status& out);
  Outcome identity(Identity& out);
  Outcome measurements(Measurements& out);

  // Time to the hundredth, distance to the decimetre.
  Outcome fine(Fine& out);

  // Ends any workout, then RESET. A PM5 refuses RESET during a workout, and GO_FINISHED
  // outside one: the verdict of the latter does not matter.
  // Refused in the state Offline: someone is rowing, only Menu or terminate helps.
  Outcome reset();

  // Reset, goal and split, then GO_IN_USE. After Refused, lastError() names the cause.
  // NotTaken: calories were accepted and another workout stays, as firmware 39 does.
  // For a distance or a time, compare fine() with the goal.
  Outcome startPublic(Goal goal, uint32_t amount, uint32_t split = 0);

  // One frame of a proprietary workout, display units, or anything else.
  Outcome send(const Contents& contents);

  Outcome show(DisplayUnits units);
  Outcome terminate();

  // The error behind the last refusal, UNKNOWN if the PM does not say.
  int32_t lastError();
  Status lastStatus() const { return reply_.status; }

 private:
  Outcome checkCalories();
  Outcome sendShort(uint8_t first, uint8_t second = 0);
  Link& link_;
  Contents contents_;
  Reply reply_;
};

}  // namespace pm5
