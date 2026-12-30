#include "Pm5Reply.h"

#include <string.h>

namespace pm5 {

const char* name(State state) {
  switch (state) {
    case State::Error: return "ERROR";
    case State::Ready: return "READY";
    case State::Idle: return "IDLE";
    case State::HaveId: return "HAVE_ID";
    case State::InUse: return "IN_USE";
    case State::Paused: return "PAUSED";
    case State::Finished: return "FINISHED";
    case State::Manual: return "MANUAL";
    case State::Offline: return "OFFLINE";
  }
  return "?";
}

const char* name(Previous previous) {
  switch (previous) {
    case Previous::Ok: return "OK";
    case Previous::Rejected: return "REJECTED";
    case Previous::Bad: return "BAD";
    case Previous::NotReady: return "NOT_READY";
  }
  return "?";
}

namespace {

// Reads the answer at `i`, inside a wrapper or not, and moves past it.
bool readItem(const uint8_t* data, size_t end, size_t& i, uint8_t inWrapper, Item& item) {
  if (i >= end) return false;
  item.wrapper = inWrapper;
  item.code = data[i];
  item.data = nullptr;
  item.length = 0;
  if (isBare(item.code, inWrapper)) {
    i++;
    return true;
  }
  if (i + 1 >= end || i + 2 + data[i + 1] > end) return false;
  item.length = data[i + 1];
  item.data = data + i + 2;
  i += 2 + item.length;
  return true;
}

}  // namespace

FrameError Reply::parse(const uint8_t* raw, size_t length) {
  FrameError error = decode(raw, length, frame_);
  return error == FrameError::None ? check() : error;
}

FrameError Reply::parseContents(const uint8_t* contents, size_t length) {
  if (length == 0) return FrameError::Empty;
  if (length > MAX_FRAME) return FrameError::Length;
  memcpy(frame_.contents, contents, length);
  frame_.length = length;
  return check();
}

FrameError Reply::check() {
  status.byte = frame_.contents[0];
  size_t i = 1;
  Item item;
  while (i < frame_.length) {
    if (!readItem(frame_.contents, frame_.length, i, wrapper::NONE, item)) return FrameError::Length;
    if (!isWrapper(item.code)) continue;
    size_t inner = 0;
    Item sub;
    while (inner < item.length) {
      if (!readItem(item.data, item.length, inner, item.code, sub)) return FrameError::Length;
    }
  }
  return FrameError::None;
}

bool Reply::next(size_t& position, Item& item) const {
  // `position` counts answers: the frame is short, walking it again costs little.
  size_t rank = 0;
  size_t i = 1;
  Item outer;
  while (readItem(frame_.contents, frame_.length, i, wrapper::NONE, outer)) {
    if (!isWrapper(outer.code)) {
      if (rank++ == position) {
        item = outer;
        position++;
        return true;
      }
      continue;
    }
    size_t inner = 0;
    Item sub;
    while (readItem(outer.data, outer.length, inner, outer.code, sub)) {
      if (rank++ == position) {
        item = sub;
        position++;
        return true;
      }
    }
  }
  return false;
}

bool Reply::get(uint8_t code, Item& item, uint8_t inWrapper) const {
  size_t position = 0;
  while (next(position, item)) {
    if (item.code == code && item.wrapper == inWrapper) return true;
  }
  return false;
}

namespace {

struct Asked {
  uint8_t wrapper;
  uint8_t code;
  bool read;  // must come back with data
};

// Walks through the commands that were sent, wrappers opened.
bool nextAsked(const uint8_t* sent, size_t length, size_t rank, Asked& out) {
  size_t i = 0;
  size_t seen = 0;
  while (i < length) {
    uint8_t code = sent[i];
    if (code >= 0x80) {
      if (seen++ == rank) {
        out = {wrapper::NONE, code, code > cmd::BAD_ID};
        return true;
      }
      i++;
      continue;
    }
    if (i + 1 >= length) return false;
    size_t end = i + 2 + sent[i + 1];
    if (end > length) return false;
    if (!isWrapper(code)) {
      if (seen++ == rank) {
        out = {wrapper::NONE, code, !isBare(code, wrapper::NONE)};
        return true;
      }
    } else {
      size_t j = i + 2;
      while (j < end) {
        uint8_t sub = sent[j];
        if (sub < 0x80 && (j + 1 >= end || j + 2 + sent[j + 1] > end)) break;  // cut short
        if (seen++ == rank) {
          out = {code, sub, !isBare(sub, code)};
          return true;
        }
        j += sub >= 0x80 ? 1 : 2 + sent[j + 1];
      }
    }
    i = end;
  }
  return false;
}

}  // namespace

bool answers(const Reply& reply, const uint8_t* sent, size_t length, int previousToggle) {
  // On a real PM5 bit 7 changes with each accepted frame, stays as it was on a refusal,
  // and is always 1 after RESET.
  if (previousToggle >= 0) {
    bool expected = previousToggle != 0;
    if (reply.status.accepted()) expected = (length == 1 && sent[0] == 0x81) || !expected;
    if (reply.status.toggle() != expected) return false;
  }
  if (!reply.status.accepted()) return true;
  bool reads = false;
  Asked asked;
  Item item;
  for (size_t rank = 0; nextAsked(sent, length, rank, asked); rank++) {
    if (!asked.read) continue;
    reads = true;
    if (reply.get(asked.code, item, asked.wrapper)) return true;
  }
  if (reads) return false;
  // Nothing had to come back: data about anything else betrays another reply.
  size_t position = 0;
  while (reply.next(position, item)) {
    bool known = false;
    for (size_t rank = 0; !known && nextAsked(sent, length, rank, asked); rank++) {
      known = asked.code == item.code && asked.wrapper == item.wrapper;
    }
    if (!known) return false;
  }
  return true;
}

}  // namespace pm5
