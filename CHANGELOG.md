# Changelog

Versions of the three components are independent. Dates are build dates.

## Unreleased

- SD8 firmware: the ADC is now sampled in the middle of each bit. Sampling at the end of the bit misread some bits on
  the tested SD8 and distorted every input (coherence 0.70 instead of 0.99 with pink noise). No released image has
  this change yet: firmware 1.1.1 and earlier keep the fault.
- SD8 firmware: the Ethernet clock of port A and the sampling instant no longer depend on the placement, and each build is
  checked (`check_rmii.py`). An S16 image with the same logic received damaged frames. Not tried on an SD8 yet.
- SD8 firmware announces 1.1.2, so that LV1 and the Manager tell it from 1.1.1. Not tried on hardware yet.
- Manager 0.9.2: embeds SD8 driver 1.1.2.0 and S16 driver 1.0.1.0, installed, updated and removed separately. It does not
  program the S16. Still embeds SD8 firmware 1.1.2 (build ba6783a).
- S16 firmware: the gains and 48 V of the S16 are read at start-up instead of being replaced by 0 dB without 48 V, and
  the S16 joins the network only once they are in place. Seen on one S16 on 2026-12-28 (commit 7f34c34).
- S16 firmware: the Ethernet clock and the sampling instant of port A no longer depend on the placement; the image of commit
  7f34c34 received damaged frames. Each build is now checked. No damaged frame in 10 minutes on one S16 on
  2026-12-28; warm run and sound not checked yet.
- LV1 driver for the Behringer S16, "S16 Control", with the Behringer S16 front panel picture. Version 1.0.0.0 was
  loaded by LV1 with one S16 on 2026-12-22; 1.0.1.0 was loaded once with one S16 on
  2026-12-28 and read its gains.
- Both LV1 drivers: a preset without gains no longer sets every channel to 0 dB with 48 V off, no gain is given to LV1 before
  the stagebox was read, and the log lists the gains read, received and sent.
- LV1 driver 1.1.2.0 for the SD8: a gain or 48 V setting made while another one is being sent is no longer lost, and one
  made before or while the SD8 connects no longer resets the other channels (0 dB, 48 V off). Simulated SD8 only, never
  loaded by LV1. Its package names firmware 1.1.2: with another firmware, LV1 may propose an update.

## 2026-12-18: first public structure

- Licence: PolyForm Noncommercial 1.0.0 for the whole project. WavesProtocol keeps its MIT licence.
- README rewritten: what the SD8 does with OpenStagebox, pre-release warnings, thanks to WavesProtocol and fake_d-C-.
- Installation guide: step by step with the Manager and its screenshots for Windows and macOS, Linux with
  `sd8_flash.py`, how to send logs in an issue.
- Known limitations and validation status brought up to date with the hardware tests of build 73cb996.
- Releases carry the firmware `.bit` alone too, for `sd8_flash.py`. Security problems are reported in public issues.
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
- Manager 0.9.0: has programmed a real SD8 from Windows 11, both ways, and installed and removed the driver in LV1.
- One repository with common `make` commands, a release script and publication checks.

## 2026-12-14

- **Firmware 1.1.1**: own SD8 identity and tunnel, IOX identity on the output selector, unique MAC address, 44.1 and
  48 kHz only, identify on both port LEDs, refusal of firmware updates sent by LV1.
- **LV1 driver 1.0.1.1**: stand-alone SD8 module, clock hand-over to LV1, tunnel version read before the device is
  declared up.
- **Manager 0.9.0**: firmware and driver installation, removal, factory restoration. Tested on simulated stageboxes.

## Known open points

- At 88.2 and 96 kHz LV1 gives no warning. A driver change exists and has not been tried in LV1, so it is not included.
- When a patch needs more streams than the SD8 accepts (two each way), LV1 does not create the extra link and gives no
  warning: the audio of that link does not arrive.
