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
- `python -m pm5_csafe --error 65-1000` explains an error number, and a page of the guide
  lists the usual ones.
- Simulated monitor: a rower and a workout that goes on in time (`start_rowing`, `wait`),
  the delays between states, calories, `Quirks`, several monitors and addresses
  (`FakeChain`), and methods to redefine for the commands it does not know.
- `Monitor.program`: any workout (`Fixed`, `JustRow`, `Intervals`, `Variable`, `Stored`), over
  USB or Bluetooth. It picks the route, reads back what the monitor took, and raises
  `Locked` when the monitor wants an authorisation. `Monitor.clear` leaves OFFLINE too.
- Workouts: free rest (`Interval(..., rest=None)`), watt-minutes, and targets (`Pace`, `Watts`,
  `CaloriesPerHour`). Never tried on a real monitor.
- `Monitor.progress`, `force_curve`, `heartbeats` and `machine`, and the module
  `notifications`: strokes, splits, summary, force curve. Never tried on a real monitor.
- `on_open`, on every link: a function called each time the link opens.
- Simulated monitor: the stored workouts, `SET_PROGRAM` 1 to 10.
- `UsbLink` and `BluetoothLink`: `gap` between two frames, `exchange(..., destination=)` for
  extended frames, `send_raw` to send a wrong frame on purpose, and `UsbLink.listen`.
- The trace names the frames thrown away: `"x"` answers another question, `"?"` is damaged.
- `Quirks.ignores_public_calories`.

### Changed

- `FakePm5`: `seconds`, `metres`, `calories`, `pace_per_500m`, `strokes_per_minute`, `watts`
  and `goal` follow from the rowing. They can still be read, now as decimal numbers, but
  setting one raises `AttributeError`: call `row` or `start_rowing` instead. Menu clears
  them.
- `FakePm5(...)` no longer takes these names, nor `state`, `toggle`, `split`, `screen` and
  `workout_type`. The last five can be set afterwards. All arguments but `serial` go by name.
- `FakePm5.row` refuses a time of 0.

### Fixed

- `Monitor.start_public` reads back what the monitor took, and raises `NotTaken` when it
  accepted a workout and shows another one. A calorie goal used to look like a success.
  In Arduino, `startPublic` returns `Outcome::NotTaken` for calories.
- A proprietary write that returns a result (`7E 03 1A 01 01`) was read as three bare
  acknowledgements, in both languages.
- `answers` raised `ValueError` on a question cut short.
- A command the monitor does not know, answered by a lone status, ended in a timeout.
- Bluetooth switched off or not allowed raises `ConnectionError`, not an error of `bleak`.
- Simulated monitor: replies to public writes, replies to refused frames, the error register
  and the fine time as two real monitors give them.
- Bluetooth: a refusal keeps bit 7 as it was on a real PM5. It was dropped as an old reply,
  and the question timed out.
- Simulated monitor: a proprietary workout without GO_IN_USE turns OFFLINE at the first stroke,
  and keeps its type.
- Simulated monitor: GO_IDLE is refused during a workout, terminate leaves OFFLINE.
- `Refused` in state OFFLINE also names `terminate()`, and `last_error` no longer says that
  reading clears the error.
- USB: the first question waited for ever on a real cable.
