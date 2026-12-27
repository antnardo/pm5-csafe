#include "Pm5Frame.h"

namespace pm5 {

uint8_t checksum(const uint8_t* contents, size_t length) {
  uint8_t value = 0;
  for (size_t i = 0; i < length; i++) value ^= contents[i];
  return value;
}

namespace {

// Appends to a buffer and remembers whether everything fitted.
class Writer {
 public:
  Writer(uint8_t* out, size_t capacity)
      : out_(out), capacity_(capacity < MAX_FRAME ? capacity : MAX_FRAME) {}
  void raw(uint8_t byte) {
    if (size_ < capacity_) out_[size_] = byte;
    size_++;
  }
  void stuffed(uint8_t byte) {
    if (byte >= EXTENDED_START && byte <= STUFF) {
      raw(STUFF);
      raw(byte & 0x03);
    } else {
      raw(byte);
    }
  }
  size_t size() const { return size_ <= capacity_ ? size_ : 0; }

 private:
  uint8_t* out_;
  size_t capacity_;
  size_t size_ = 0;
};

void body(Writer& w, const uint8_t* contents, size_t length) {
  for (size_t i = 0; i < length; i++) w.stuffed(contents[i]);
  w.stuffed(checksum(contents, length));
  w.raw(STOP);
}

}  // namespace

size_t encode(const uint8_t* contents, size_t length, uint8_t* out, size_t capacity) {
  if (length == 0) return 0;
  Writer w(out, capacity);
  w.raw(STANDARD_START);
  body(w, contents, length);
  return w.size();
}

size_t encodeTo(uint8_t destination, uint8_t source, const uint8_t* contents,
                size_t length, uint8_t* out, size_t capacity) {
  if (length == 0) return 0;
  Writer w(out, capacity);
  w.raw(EXTENDED_START);
  w.stuffed(destination);
  w.stuffed(source);
  body(w, contents, length);
  return w.size();
}

FrameError decode(const uint8_t* raw, size_t length, Frame& out) {
  out.length = 0;
  if (length == 0 || (raw[0] != EXTENDED_START && raw[0] != STANDARD_START)) {
    return FrameError::Start;
  }
  out.extended = raw[0] == EXTENDED_START;
  size_t stop = 1;
  while (stop < length && raw[stop] != STOP) stop++;
  if (stop == length) return FrameError::Stop;

  // The checksum stays out of `contents`: each byte is stored one step late.
  uint8_t sum = 0, held = 0;
  size_t count = 0;  // bytes after unstuffing, addresses included
  const size_t head = out.extended ? 2 : 0;
  bool tooLong = false;
  for (size_t i = 1; i < stop; i++) {
    uint8_t byte = raw[i];
    if (byte == STUFF) {
      if (++i == stop || raw[i] > 3) return FrameError::Stuffing;
      byte = EXTENDED_START | raw[i];
    }
    if (count < head) {
      (count == 0 ? out.destination : out.source) = byte;
    } else {
      if (count > head) {
        if (out.length < MAX_FRAME) out.contents[out.length++] = held;
        else tooLong = true;
      }
      held = byte;
      sum ^= byte;
    }
    count++;
  }
  if (count < head + 2) return FrameError::Empty;
  if (sum != 0) return FrameError::Checksum;
  return tooLong ? FrameError::Length : FrameError::None;
}

bool FrameAssembler::feed(uint8_t byte) {
  if (complete_) clear();
  if (byte == EXTENDED_START || byte == STANDARD_START) {
    if (size_ > 0) truncated_++;
    buffer_[0] = byte;
    size_ = 1;
    return false;
  }
  if (size_ == 0) return false;  // noise between two frames
  buffer_[size_++] = byte;
  if (byte == STOP) {
    complete_ = true;
    return true;
  }
  if (size_ == sizeof(buffer_)) {
    truncated_++;
    size_ = 0;
  }
  return false;
}

}  // namespace pm5
