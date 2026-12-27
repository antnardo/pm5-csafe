// Just enough of Arduino to run Pm5Bluetooth.cpp on a computer, with a simulated clock.
#pragma once
#include <stdint.h>
#include <string>
typedef std::string String;
extern uint32_t clockMs;
inline uint32_t millis() { return clockMs; }
inline void delay(uint32_t ms) { clockMs += ms; }
