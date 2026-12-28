# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

First version, 0.1.0.

### Added

- Python library: frames, commands, replies, workouts, measurements, USB and Bluetooth
  links, simulated monitor, frame explainer.
- Arduino library: the same core without allocation, and a Bluetooth link for the ESP32.
- Test vectors shared by both.
- Examples in both languages.
- Fine time and distance.
- Splits out of the limits of the document are refused before being sent.
- Guide to CSAFE on the PM5.

### Fixed

- Bluetooth: a refusal keeps bit 7 as it was on a real PM5. It was dropped as an old reply,
  and the question timed out.
- Simulated monitor: GO_IDLE is refused during a workout, terminate leaves OFFLINE.
- USB: the first question waited for ever on a real cable.
