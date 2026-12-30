// Pm5Monitor.cpp against a link that replays statuses and records what was sent.
#include <Pm5Csafe.h>

#include <iostream>
#include <vector>

using namespace pm5;
static int failures = 0;
#define CHECK(condition) \
  do { if (!(condition)) { failures++; std::cout << __func__ << ": " #condition "\n"; } } while (0)

typedef std::vector<uint8_t> Bytes;

struct Script : Link {
  std::vector<Bytes> replies;  // an empty one: silence
  std::vector<Bytes> sent;
  explicit Script(std::vector<Bytes> r) : replies(r) {}
  bool exchange(const Contents& contents, Reply& reply) override {
    sent.push_back(Bytes(contents.data(), contents.data() + contents.size()));
    if (sent.size() > replies.size() || replies[sent.size() - 1].empty()) return false;
    const Bytes& r = replies[sent.size() - 1];
    return reply.parseContents(r.data(), r.size()) == FrameError::None;
  }
};

static const Bytes WORKOUT = {0x21, 0x03, 0xD0, 0x07, 0x24, 0x1A, 0x07, 0x05, 0x05, 0x80,
                              0xF4, 0x01, 0x00, 0x00, 0x24, 0x02, 0x00, 0x00};

static void resetIgnoresTheVerdictOfGoFinished() {
  Script link({{0xB1}, {0x01}});
  CHECK(Monitor(link).reset() == Outcome::Ok);
  CHECK((link.sent == std::vector<Bytes>{{0x86}, {0x81}}));
}

static void resetReportsARefusal() {
  Script link({{0x87}, {0x35}});
  CHECK(Monitor(link).reset() == Outcome::Refused);
}

static void resetReportsSilence() {
  Script link({{0x87}, {}});
  CHECK(Monitor(link).reset() == Outcome::NoReply);
}

static void startsAPublicWorkout() {
  Script link({{0xB1}, {0x01}, {0x81}, {0x05}});
  CHECK(Monitor(link).startPublic(Goal::Distance, 2000) == Outcome::Ok);
  CHECK((link.sent == std::vector<Bytes>{{0x86}, {0x81}, WORKOUT, {0x85}}));
}

static void insistsWhenTheStateDoesNotFollow() {
  Script link({{0xB1}, {0x01}, {0x81}, {0x01}, {0x85}});
  CHECK(Monitor(link).startPublic(Goal::Distance, 2000) == Outcome::Ok);
  CHECK((link.sent.back() == Bytes{0x82, 0x85}));
  Script stubborn({{0xB1}, {0x01}, {0x81}, {0x01}, {0x81}});
  CHECK(Monitor(stubborn).startPublic(Goal::Distance, 2000) == Outcome::NotInUse);
}

static void caloriesAcceptedButIgnoredAreNotASuccess() {
  std::vector<Bytes> replies = {{0xB1}, {0x01}, {0x81}, {0x05}};
  std::vector<Bytes> late = replies;
  for (int i = 0; i < 10; i++) replies.push_back({0x85, 0x1A, 0x03, 0x89, 0x01, 0x03});
  Script link(replies);
  CHECK(Monitor(link).startPublic(Goal::Calories, 50) == Outcome::NotTaken);
  late.push_back({0x85, 0x1A, 0x03, 0x89, 0x01, 0x03});
  late.push_back({0x05, 0x1A, 0x03, 0x89, 0x01, 0x0A});
  Script taken(late);
  CHECK(Monitor(taken).startPublic(Goal::Calories, 50) == Outcome::Ok);
}

static void namesTheCauseOfARefusal() {
  Script link({{0xB1}, {0x01}, {0x91}, {0x01, 0x1A, 0x04, 0xC9, 0x02, 0x41, 0x00}});
  Monitor monitor(link);
  CHECK(monitor.startPublic(Goal::Distance, 2000) == Outcome::Refused);
  CHECK(monitor.lastError() == 65);
  CHECK(monitor.lastStatus().previous() == Previous::Rejected);  // not lost by lastError()
}

static void sendsNothingForAWrongValue() {
  Script link({});
  CHECK(Monitor(link).startPublic(Goal::Distance, 50) == Outcome::WrongValue);
  CHECK(link.sent.empty());
}

static void readsFine() {
  Script link({{0x81, 0x1A, 0x0E, 0xA0, 0x05, 0x80, 0x0C, 0, 0, 0x61, 0xA3, 0x05, 0xAE, 0x01, 0, 0, 0x03}});
  Fine fine;
  CHECK(Monitor(link).fine(fine) == Outcome::Ok);
  CHECK(fine.centiseconds == 3297 && fine.decimetres == 433);
  CHECK((link.sent[0] == Bytes{0x1A, 0x02, 0xA0, 0xA3}));
}

static void readsIdentity() {
  Script link({{0x01, 0x91, 0x07, 22, 2, 5, 1, 0, 0x2C, 0x01, 0x94, 0x09,
                '4', '3', '0', '0', '0', '0', '0', '0', '0'}});
  Identity identity;
  CHECK(Monitor(link).identity(identity) == Outcome::Ok);
  CHECK(identity.model == 5 && identity.firmware == 300);
  CHECK(std::string(identity.serial) == "430000000");
}

int main() {
  resetIgnoresTheVerdictOfGoFinished();
  resetReportsARefusal();
  resetReportsSilence();
  startsAPublicWorkout();
  insistsWhenTheStateDoesNotFollow();
  caloriesAcceptedButIgnoredAreNotASuccess();
  namesTheCauseOfARefusal();
  sendsNothingForAWrongValue();
  readsFine();
  readsIdentity();
  std::cout << (failures ? "FAILED\n" : "ok\n");
  return failures != 0;
}
