// The C++ core behind the same text interface as python/tests/vectors.py: each line
// "kind<TAB>input" gives one line of output. No Arduino here.
#include <Pm5Csafe.h>

#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace pm5;
typedef std::vector<uint8_t> Bytes;

static Bytes bytes(const std::string& text) {
  Bytes out;
  std::istringstream in(text);
  std::string word;
  while (in >> word) out.push_back((uint8_t)std::stoi(word, nullptr, 16));
  return out;
}

static std::string hex(const uint8_t* data, size_t n, const char* gap = " ") {
  std::string out;
  char pair[3];
  for (size_t i = 0; i < n; i++) {
    snprintf(pair, sizeof(pair), "%02X", data[i]);
    if (i) out += gap;
    out += pair;
  }
  return out;
}
static std::string hex(const Contents& c) { return hex(c.data(), c.size()); }

static std::vector<std::string> parts(const std::string& text, char separator) {
  std::vector<std::string> out;
  std::istringstream in(text);
  std::string part;
  while (std::getline(in, part, separator)) out.push_back(part);
  return out;
}

static std::string error(FrameError e) {
  static const char* const names[] = {"none", "start", "stop", "stuffing", "checksum", "empty", "length"};
  return std::string("error ") + names[(int)e];
}

static std::string encoded(size_t n, const uint8_t* frame, bool empty) {
  if (n) return hex(frame, n);
  return empty ? "error empty" : "error length";
}

static Goal goal(const std::string& word) {
  return word == "time" ? Goal::Time : word == "calories" ? Goal::Calories : Goal::Distance;
}

static std::string workout(const std::string& route, const std::string& input) {
  Contents out;
  std::istringstream in(input);
  std::string word;
  uint32_t amount = 0, extra = 0;
  in >> word >> amount >> extra;
  if (route == "public") return publicWorkout(out, goal(word), amount, extra) ? hex(out) : "error";
  if (route == "fixed") return fixedWorkout(out, goal(word), amount, extra) ? hex(out) : "error";
  if (route == "interval") {
    if (extra > 0xFFFF) return "error";
    return intervalWorkout(out, {goal(word), amount, (uint16_t)extra}) ? hex(out) : "error";
  }
  std::vector<Interval> list;
  for (const std::string& part : parts(input, ',')) {
    std::istringstream one(part);
    one >> word >> amount >> extra;
    list.push_back({goal(word), amount, (uint16_t)extra});
  }
  VariableIntervals frames(list.data(), (uint8_t)list.size());
  if (!frames.valid()) return "error";
  std::string text;
  while (frames.next(out)) text += (text.empty() ? "" : " / ") + hex(out);
  return text;
}

static std::string notification(const std::string& input) {
  Bytes d = bytes(input);
  uint8_t which = d[0];
  const uint8_t* p = d.data() + 1;
  size_t n = d.size() - 1;
  std::ostringstream out;
  if (which == 0x31) {
    GeneralStatus s;
    if (!read(p, n, s)) return "error";
    out << s.centiseconds << ' ' << s.decimetres << ' ' << +s.workoutType << ' ' << +s.intervalType << ' '
        << +s.workoutState << ' ' << s.rowing << ' ' << +s.strokeState << ' ' << +s.dragFactor;
  } else if (which == 0x32) {
    AdditionalStatus1 s;
    if (!read(p, n, s)) return "error";
    out << s.centiseconds << ' ' << s.millimetresPerSecond << ' ' << +s.strokesPerMinute << ' ';
    if (s.heartRate == 255) out << '-'; else out << +s.heartRate;
    out << ' ' << s.pace << ' ' << s.averagePace << ' ' << s.restMetres << ' ' << s.restCentiseconds;
  } else if (which == 0x33) {
    AdditionalStatus2 s;
    if (!read(p, n, s)) return "error";
    out << s.centiseconds << ' ' << +s.intervalCount << ' ' << s.averageWatts << ' ' << s.calories;
  } else {
    AdditionalStroke s;
    if (!read(p, n, s)) return "error";
    out << s.centiseconds << ' ' << s.watts << ' ' << s.caloriesPerHour << ' ' << s.strokeCount;
  }
  return out.str();
}

static std::string compute(const std::string& kind, const std::string& input) {
  if (kind == "encode" || kind == "encode_to") {
    Bytes in = bytes(input);
    uint8_t frame[MAX_FRAME];
    if (kind == "encode") return encoded(encode(in.data(), in.size(), frame, sizeof(frame)), frame, in.empty());
    return encoded(encodeTo(in[0], in[1], in.data() + 2, in.size() - 2, frame, sizeof(frame)), frame, in.size() == 2);
  }
  if (kind == "decode") {
    Bytes in = bytes(input);
    Frame f;
    FrameError e = decode(in.data(), in.size(), f);
    if (e != FrameError::None) return error(e);
    std::string head;
    if (f.extended) head = hex(&f.destination, 1) + " " + hex(&f.source, 1) + " | ";
    return head + hex(f.contents, f.length);
  }
  if (kind == "assemble") {
    FrameAssembler assembler;
    std::string out;
    for (uint8_t b : bytes(input)) {
      if (assembler.feed(b)) out += hex(assembler.data(), assembler.size()) + " / ";
    }
    return out + "truncated " + std::to_string(assembler.truncated());
  }
  if (kind == "reply") {
    Bytes in = bytes(input);
    Reply r;
    FrameError e = r.parseContents(in.data(), in.size());
    if (e != FrameError::None) return error(e);
    std::ostringstream out;
    out << r.status.toggle() << ' ' << name(r.status.previous()) << ' '
        << (int)r.status.state();
    size_t position = 0;
    Item item;
    while (r.next(position, item)) {
      out << " | ";
      if (item.wrapper) out << hex(&item.wrapper, 1) << ':';
      out << hex(&item.code, 1) << '=' << hex(item.data, item.length, "");
    }
    return out.str();
  }
  if (kind == "answers") {
    std::vector<std::string> p = parts(input, '|');  // bit 7 before | sent | reply
    Bytes sent = bytes(p[1]), back = bytes(p[2]);
    Reply r;
    r.parseContents(back.data(), back.size());
    int before = p[0][0] == '-' ? -1 : p[0][0] - '0';
    return answers(r, sent.data(), sent.size(), before) ? "yes" : "no";
  }
  if (kind == "measurements") {
    Bytes in = bytes(input);
    Reply r;
    r.parseContents(in.data(), in.size());
    Measurements m;
    readMeasurements(r, m);
    std::string out;
    for (int32_t v : {m.seconds, m.metres, m.calories, m.pacePerKm, m.strokesPerMinute, m.watts, m.heartRate}) {
      out += (out.empty() ? "" : " ") + (v == UNKNOWN ? std::string("-") : std::to_string(v));
    }
    return out;
  }
  if (kind == "fine") {
    Bytes in = bytes(input);
    Reply r;
    r.parseContents(in.data(), in.size());
    Fine f;
    readFine(r, f);
    std::string out;
    for (int32_t v : {f.centiseconds, f.decimetres}) {
      out += (out.empty() ? "" : " ") + (v == UNKNOWN ? std::string("-") : std::to_string(v));
    }
    return out;
  }
  if (kind == "notification") return notification(input);
  if (kind == "units" || kind == "terminate" || kind == "just_row") {
    Contents out;
    if (kind == "units") displayUnits(out, (DisplayUnits)std::stoi(input));
    else if (kind == "terminate") terminateWorkout(out);
    else justRow(out);
    return hex(out);
  }
  return workout(kind, input);
}

int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    size_t tab = line.find('\t');
    std::cout << compute(line.substr(0, tab), line.substr(tab + 1)) << '\n';
  }
}
