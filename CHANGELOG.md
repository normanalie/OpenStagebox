# Changelog

Versions of the three components are independent. Dates are build dates.

## 2026-12-29: OpenStagebox 1.1.2

SD8 firmware 1.1.2, SD8 driver 1.1.2.0, Manager 0.9.1, and the first files for the Behringer S16: firmware 1.1.1, driver
1.0.1.0.

**SD8**

- **Firmware 1.1.1 and earlier distort every input. Update.** The ADC is now sampled in the middle of each bit; sampling at its
  end misread some bits (#21). Measured on one SD8 with this image: coherence at least 0.999 with pink noise, against 0.70
  before.
- Firmware: as clock master, the SD8 sends the clock stream that the LV1 server asks for (#17).
- Firmware: the Ethernet clock of port A and the sampling instant no longer depend on the placement, and each build is checked
  (`check_rmii.py`). An S16 image without this received damaged frames.
- Driver 1.1.2.0: a gain or 48 V setting made while another one is being sent is no longer lost, and one made before or while
  the SD8 connects no longer sets the other channels to 0 dB with 48 V off. A preset without gains leaves the stagebox as it is.

**S16, experimental**

- Firmware: 16 inputs, 8 outputs, gain and 48 V, front-panel meter, clock master or slave. The gains and 48 V kept by the S16
  are read at start-up. The front panel chooses between the S16 mode, with the driver, and an STG-1608 mode without any driver.
- LV1 driver "S16 Control", with its control panel.

**Manager 0.9.1**

- A list chooses the stagebox, SD8 or S16. Only its operations, files and instructions are shown.
- Programs the S16 and restores its official firmware. The controller of the S16 is never written.
- The firmware of one model is refused by the USB code itself when the other model is connected.
- One macOS application for Apple silicon and Intel Macs (#14).
- `tools/flashing/sd8_flash.py --device s16`.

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
