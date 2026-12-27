// CSAFE frames: bytes on the wire, in both directions. No allocation.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace pm5 {

const uint8_t EXTENDED_START = 0xF0;
const uint8_t STANDARD_START = 0xF1;
const uint8_t STOP = 0xF2;
const uint8_t STUFF = 0xF3;
const size_t MAX_FRAME = 120;  // flags and stuffing included

enum class FrameError : uint8_t { None, Start, Stop, Stuffing, Checksum, Empty, Length };

struct Frame {
  uint8_t contents[MAX_FRAME];
  size_t length = 0;
  bool extended = false;
  uint8_t destination = 0;
  uint8_t source = 0;
};

uint8_t checksum(const uint8_t* contents, size_t length);

// Writes the frame in `out`, returns its size, or 0 if it does not fit.
size_t encode(const uint8_t* contents, size_t length, uint8_t* out, size_t capacity);
size_t encodeTo(uint8_t destination, uint8_t source, const uint8_t* contents,
                size_t length, uint8_t* out, size_t capacity);

// Reads one frame. Bytes after the stop flag are ignored.
FrameError decode(const uint8_t* raw, size_t length, Frame& out);

// Rebuilds a frame from the pieces a link delivers.
class FrameAssembler {
 public:
  // True when this byte completes a frame: read data() and size() before the next one.
  bool feed(uint8_t byte);
  void clear() { size_ = 0; complete_ = false; }
  const uint8_t* data() const { return buffer_; }
  size_t size() const { return size_; }
  unsigned truncated() const { return truncated_; }

 private:
  uint8_t buffer_[2 * MAX_FRAME];
  size_t size_ = 0;
  bool complete_ = false;
  unsigned truncated_ = 0;
};

}  // namespace pm5
