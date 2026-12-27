#include "Pm5Commands.h"

namespace pm5 {

Contents& Contents::byte(uint8_t value) {
  if (size_ < sizeof(buffer_)) buffer_[size_++] = value;
  else ok_ = false;
  return *this;
}

Contents& Contents::command(uint8_t code, const uint8_t* data, uint8_t length) {
  byte(code).byte(length);
  for (uint8_t i = 0; i < length; i++) byte(data[i]);
  return *this;
}

Contents& Contents::open(uint8_t wrapperCode) {
  byte(wrapperCode);
  opened_ = size_;
  return byte(0);
}

Contents& Contents::close() {
  if (ok_) buffer_[opened_] = (uint8_t)(size_ - opened_ - 1);
  return *this;
}

Contents& Contents::append(const Contents& other) {
  if (!other.ok_) ok_ = false;
  for (size_t i = 0; i < other.size_; i++) byte(other.buffer_[i]);
  return *this;
}

bool Contents::fitsInFrame() const {
  uint8_t frame[MAX_FRAME];
  return ok() && encode(buffer_, size_, frame, sizeof(frame)) > 0;
}

}  // namespace pm5
