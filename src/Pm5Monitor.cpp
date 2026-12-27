#include "Pm5Monitor.h"

namespace pm5 {

const char* name(Outcome outcome) {
  switch (outcome) {
    case Outcome::Ok: return "OK";
    case Outcome::NoReply: return "NO_REPLY";
    case Outcome::Refused: return "REFUSED";
    case Outcome::WrongValue: return "WRONG_VALUE";
    case Outcome::NotInUse: return "NOT_IN_USE";
  }
  return "?";
}

Outcome Monitor::send(const Contents& contents) {
  if (!contents.fitsInFrame()) return Outcome::WrongValue;
  if (!link_.exchange(contents, reply_)) return Outcome::NoReply;
  return reply_.status.accepted() ? Outcome::Ok : Outcome::Refused;
}

Outcome Monitor::sendShort(uint8_t first, uint8_t second) {
  contents_.clear();
  contents_.command(first);
  if (second != 0) contents_.command(second);
  return send(contents_);
}

Outcome Monitor::status(Status& out) {
  Outcome outcome = sendShort(cmd::GET_STATUS);
  if (outcome != Outcome::NoReply) out = reply_.status;
  // GET_STATUS cannot be refused: a refusal here is about something else worth showing.
  return outcome;
}

Outcome Monitor::identity(Identity& out) {
  askIdentity(contents_);
  Outcome outcome = send(contents_);
  if (outcome != Outcome::Ok) return outcome;
  return readIdentity(reply_, out) ? Outcome::Ok : Outcome::NoReply;
}

Outcome Monitor::measurements(Measurements& out) {
  askMeasurements(contents_);
  Outcome outcome = send(contents_);
  if (outcome == Outcome::Ok) readMeasurements(reply_, out);
  return outcome;
}

Outcome Monitor::fine(Fine& out) {
  askFine(contents_);
  Outcome outcome = send(contents_);
  if (outcome == Outcome::Ok) readFine(reply_, out);
  return outcome;
}

Outcome Monitor::reset() {
  if (sendShort(cmd::GO_FINISHED) == Outcome::NoReply) return Outcome::NoReply;
  return sendShort(cmd::RESET);
}

Outcome Monitor::startPublic(Goal goal, uint32_t amount, uint32_t split) {
  Contents workout;
  if (!publicWorkout(workout, goal, amount, split)) return Outcome::WrongValue;
  Outcome outcome = reset();
  if (outcome == Outcome::Ok) outcome = send(workout);
  if (outcome == Outcome::Ok) outcome = sendShort(cmd::GO_IN_USE);
  if (outcome != Outcome::Ok || reply_.status.state() == State::InUse) return outcome;
  // Seen in another project: GO_IDLE and GO_IN_USE together succeed then.
  outcome = sendShort(cmd::GO_IDLE, cmd::GO_IN_USE);
  if (outcome != Outcome::Ok || reply_.status.state() == State::InUse) return outcome;
  return Outcome::NotInUse;
}

Outcome Monitor::show(DisplayUnits units) {
  displayUnits(contents_, units);
  return send(contents_);
}

Outcome Monitor::terminate() {
  terminateWorkout(contents_);
  return send(contents_);
}

int32_t Monitor::lastError() {
  askErrorValue(contents_);
  Reply reply;
  return link_.exchange(contents_, reply) ? readErrorValue(reply) : UNKNOWN;
}

}  // namespace pm5
