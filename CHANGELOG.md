# Changelog

Versions of the three components are independent. Dates are build dates.

## Unreleased: first public structure

- Firmware 1.1.1, build 73cb996: clock master hand-over, configuration switch without audio gap, requests accepted
  from a controller that did not claim the SD8, beacons stamped by the gateware. Still announces 1.1.1 to LV1.
  Embedded in the Manager in place of the build of 2026-12-14.
- LV1 driver 1.1.1.0: module version aligned with firmware 1.1.1; otherwise the same DLL as 1.0.1.1 (2 bytes differ).
- LV1 driver 1.0.1.1: the Behringer front panel picture, AES50 tagged "SoundGrid". The sources give back the exact files
  that LV1 loaded.
- Manager 0.9.0: shows the same tagged picture of the SD8 on its home page.
- Manager 0.9.0: embeds that driver. A driver installed from an earlier package is reported as a different build and
  is saved before it is replaced.
- `tools/flashing/sd8_flash.py`: new command line over the Manager's USB code. Never used on a real SD8 in this form.
- One repository with common `make` commands, a release script and publication checks.

## 2026-12-14

- **Firmware 1.1.1**: own SD8 identity and tunnel, IOX identity on the output selector, unique MAC address, 44.1 and
  48 kHz only, identify on both port LEDs, refusal of firmware updates sent by LV1.
- **LV1 driver 1.0.1.1**: stand-alone SD8 module, clock hand-over to LV1, tunnel version read before the device is
  declared up.
- **Manager 0.9.0**: firmware and driver installation, removal, factory restoration. Tested on simulated stageboxes.

## Known open points

- At 88.2 and 96 kHz LV1 gives no warning. A driver change exists and has not been tried in LV1, so it is not included.
