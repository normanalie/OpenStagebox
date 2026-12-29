# Validation status

OpenStagebox 1.1.2 (2026-12-29): SD8 firmware 1.1.2 (build ba6783a) with driver 1.1.2.0, S16 firmware 1.1.1 (build a5c5526)
with driver 1.0.1.0, Manager 0.9.1. Lines that name no version were obtained on or before 2026-12-18 with SD8 firmware 1.1.1
(build 73cb996 unless noted), LV1 driver 1.1.1.0 or 1.0.1.1 and Manager 0.9.0: they do not validate the new files.

**In short: each firmware runs on one stagebox and works with its driver in LV1. Manager 0.9.1 has not programmed a real stagebox
yet. This is not a validated release, and the S16 is experimental.**

| Mark | Meaning |
|---|---|
| **Hardware** | observed on the real SD8 |
| **Software** | automated or manual test of the real code, without the stagebox |
| **Simulated** | test against a simulated stagebox, network or host |
| **Pending** | not done |

Test system: one SD8 revision A and one S16 (Xilinx FPGA), with the Behringer 3.1 controller firmware, LV1 16.5.267.371 on Windows 11, and one
commercial SoundGrid stagebox.

## SD8 firmware

| Item | Status | Detail |
|---|---|---|
| **Firmware 1.1.2, build ba6783a** | **Hardware**, one SD8, 2026-12-29 | written over USB from macOS with the development tool: 291 blocks acknowledged, no retry. It starts and LV1 controls it with driver 1.1.2.0. Accepted as it is by the owner. **Software**: ISE 14.7, constraints met, 290 pages. **Simulated**: `make test` |
| ADC sampled in the middle of each bit, 1.1.2 | **Hardware** | pink noise through IN 1, LV1 and OUT 1 at 48 kHz: coherence at least 0.999 from 40 Hz to 20 kHz. With the setting of 1.1.1 and earlier: 0.70 on the same unit, 2026-12-20 |
| Audio measurements of 1.1.2, IN 1 and OUT 1 | **Hardware** | 48 kHz, through LV1: within 0.9 dB from 20 Hz to 20 kHz; gains within 0.2 dB from -2.5 to 45 dB; harmonic distortion at 1 kHz 0.0015 % at 0 dB, the limit of the measurement; latency 1.55 ms |
| Ethernet clock and sampling instant of 1.1.2 | **Software** | margins computed for this image, positive. The count of damaged frames was **not read** on the SD8. Same logic on one S16: see below |
| Other channels, 44.1 kHz and clock slave with 1.1.2 | **Pending** | **Hardware** with 1.1.1: lines below |
| Start-up, 1.1.1 | **Hardware** | converter clock correct, controller chip satisfied |
| SD8 identity and MAC address from the Device DNA | **Hardware** | address equal to the calculated one |
| IOX identity | **Hardware** | 1.1.1 is seen by LV1; audio, gain and 48 V were checked with earlier builds of this identity and with build 73cb996 (2026-12-18) |
| Selector on A9-16 | **Hardware** | |
| Ethernet, port A | **Hardware** | 100 Mb/s full duplex, no error over 300,000 test frames with a test gateware |
| Audio to and from LV1 | **Hardware** | |
| Inputs | **Hardware** | all 8 |
| Outputs | **Hardware** | all 8 |
| Gain scale | **Hardware**, IN 1 | seven steps from -2.5 to 45 dB: see the measurements of 1.1.2 |
| 48 V | **Hardware** | |
| Clock master, 44.1 and 48 kHz | **Hardware** | |
| Clock slave of another device, 44.1 and 48 kHz | **Hardware** | one silent start at 44.1 kHz, not reproduced |
| Clock master moved from the SD8 to another device and back | **Hardware**, 44.1 and 48 kHz | test build 73cb996, LV1 16.5, 2026-12-18: three moves to the SD8, two back, audio both ways; the commercial slave stays locked. Before, it failed with no master left (issue 9), then the slave lost lock because the SD8 beacon time was up to 13 samples late; the gateware now stamps it. Long runs pending |
| Identify LEDs | **Hardware** | |
| Other LED patterns | **Hardware** | |
| 88.2 and 96 kHz | **Hardware** | no audio, by design; LV1 gives no warning |
| Refusal of an update sent by LV1 | **Software** | reaction of LV1 unknown |
| Jitter, crosstalk | **Pending** | |
| Continuous operation for hours | **Pending** | |
| Second SD8, several on one network | **Pending** | |
| Change of the LV1 server buffer while audio plays, 1.1.1 | **Hardware** | build 73cb996, 2026-12-18: see the next line (issue 5) |
| Audio kept until the configuration switch, new configuration from the switch date (issue 5) | **Simulated** as clock master with 16 samples per packet, **Software** with 8 and 32 and as slave, **Hardware** at 44.1 and 48 kHz, as clock master and slave (2026-12-18) | branch `issue-5-config-switch`, test build 73cb996, LV1 16.5: many server buffer changes in various orders, no audio gap and no error counted. With 8 samples per packet and two streams, the first new packet is lost. As slave, the date comes from words 8 and 9 of the master's beacon; an unlocked slave sends nothing. See [audio streams](../protocols/soundgrid/index.md#configuration-switch) |
| Two LV1 systems sharing one SD8, same or different server buffers | **Hardware** | build 73cb996, programmed by the Manager, LV1 16.5, 2026-12-18: sharing in any order, management transfer and change of clock master without dropout or loss of audio |
| Stream limits announced in `get_caps` | **Hardware** | test image limited to 1 × 1, LV1 16.5, 2026-12-15: LV1 never asked for a second stream; the extra link was not created and no message was shown |
| Packet size per stream (8, 16 or 32 samples) | **Hardware**, partly | test image with 2 × 2 streams, LV1 16.5 at server buffer 80 with Reaper, 2026-12-15: 16 samples to the server and 32 to the computer driver at the same time, 16 received, audio on both. Two LV1 systems at different buffers: **Hardware** with build 73cb996 (see above). 8 samples and four streams each way: **Simulated** only |
| Requests accepted from a controller that did not claim the SD8 | **Hardware** | firmware build 9850050 (branch `issue-6-owner`), two LV1 16.5 systems at the same server buffer, 2026-12-15: hardware checklist E1 to E6 pass (ID from both, management transfer with audio in both, clock master and slave to a commercial SoundGrid device, no claim while owned). Different server buffers: see the sharing line above |

Automated firmware tests (`make test`) run the control plane against the WavesProtocol reference, the tunnel against the
driver's simulated SD8, the clock loop, the mode selection, and simulations of the FPGA blocks and of the complete
system. See [firmware build and test](firmware-build-and-test.md).

## S16 firmware (experimental)

One S16 with a Xilinx FPGA and the Behringer firmware 3.1. The image written to the flash memory and the one loaded over JTAG are the same
placed and routed design: 8 bytes differ, start-up options and checksums.

| Item | Status | Detail |
|---|---|---|
| Firmware written over USB | **Hardware**, once | 2026-12-29, from macOS with a development script that uses the code of the Manager: official image first (250 blocks), then OpenStagebox (291 blocks), no retry |
| Start-up from the flash memory | **Hardware** | found by LV1 as Music Tribe > S16; no damaged frame in the first 678 |
| Gains and 48 V kept by the S16, read at start-up | **Hardware** | at a cold start and after JTAG loads; same values in LV1 and on the front panel |
| Ethernet reception | **Hardware**, JTAG image | no damaged frame in 10 minutes, then none more in the following 30, then none during the measurements. An earlier image, without the forced I/O registers, damaged up to 7 frames per second |
| Audio measurements, IN 1 to OUT 1 and IN 9 to OUT 8 | **Hardware**, JTAG image | 48 kHz, through LV1: within 1 dB from 20 Hz to 20 kHz; gains within 0.4 dB from -2.5 to 45 dB; harmonic distortion 0.008 % at 1 kHz and 0.03 % at 5 kHz; latency 1.55 ms |
| All 16 inputs in order | **Hardware**, earlier image | 2026-12-21 |
| OUT 2 to OUT 7 | **Pending** | OUT 2 with an earlier image |
| STG-1608 mode (OUT +16), sound in LV1 | **Hardware**, earlier image | 2026-12-22 |
| OUT +8 and SPLITTER refused | **Simulated** | |
| 44.1 kHz, hours of operation, second S16 | **Pending** | |
| Start-up after the official firmware is restored | **Pending** | |

## LV1 driver

| Item | Status | Detail |
|---|---|---|
| **SD8 driver 1.1.2.0** loaded by LV1 with firmware 1.1.2 | **Hardware** | one SD8, 2026-12-29: gains from -2.5 to 45 dB set in LV1 and found again by measurement. The lost setting and the 48 V fault it corrects: **Simulated**, `host_harness.exe` on Windows 11. Whether LV1 proposes an update: not recorded |
| **S16 driver 1.0.1.0** loaded by LV1 | **Hardware** | one S16, LV1 16.5.267.371, 2026-12-28 and 2026-12-29: gains and 48 V read correctly; the rest **Simulated** |
| Loaded by LV1, device shown as Music Tribe > SD8 | **Hardware** | build 1.0.1.1, the exact DLL and icon that `make bundle` gave before 1.1.1.0. Version 1.1.1.0 changes only the module version (2 bytes of the DLL): loaded by LV1, installed by Manager build `7f0ddc34`, 2026-12-18 |
| Gain, 48 V and clock from LV1 | **Hardware** | with firmware build 73cb996 too, 2026-12-18 |
| Interface, presets, clock hand-over | **Hardware** | |
| Panel drawing and touch logic | **Hardware** | |
| Panel meters with a real SD8 | **Hardware** | |
| Public build, identical to the file loaded by LV1 | **Hardware** | same SHA-256 for all nine files, loaded by LV1, 2026-12-18 |
| Other LV1 versions | **Pending** | |

## OpenStagebox Manager

| Item | Status | Detail |
|---|---|---|
| **Manager 0.9.1** on a real SD8 or S16, and its driver operations in a real LV1 | **Pending** | same USB code as the tools that wrote both firmware files |
| An SD8 image never goes to an S16, nor the opposite | **Simulated** | refused by the USB code from the USB identifier, whatever the interface or the command line asked |
| Complete operations, errors, rollback, both models | **Simulated** | automated tests on macOS and Windows with the release files |
| USB data identical to that of the development tool used on the real SD8 | **Software** | byte for byte |
| Recognition of the official 3.1 file, refusal of 3.0 | **Software** | |
| Packaged Windows program | **Software** | self-test of the public build, alone in a path with spaces and accents, on the development computer. The absence of network connections was checked on an earlier build |
| Packaged macOS application | **Software** | self-test, macOS 15.5, Apple silicon |
| Detection of a real LV1, refusal while it runs | **Software** | read-only |
| Driver installation, repair and removal | **Software** | in a substitute folder, not in the live LV1 folder |
| Manager 0.9.0: install OpenStagebox firmware on a real SD8, from Windows 11 | **Hardware** | one SD8, Manager build `e346396d`, 2026-12-18 with the earlier 1.1.1 build; Manager build `9a66e588` with build 73cb996, 2026-12-18 |
| Restore the official 3.1 firmware on a real SD8, from Windows 11 | **Hardware** | same unit and build |
| Install and uninstall the driver in the live LV1 folder | **Hardware** | LV1 16.5.267.371, same build |
| Unplugged USB, two stageboxes, cancel (checklist A3, A6, A8) | **Pending** | |
| Clean Windows 10 and 11, display scaling | **Hardware** | |
| Windows signature, macOS notarization | **Pending** | no certificate |

## Build from the public sources

| Item | Status | Detail |
|---|---|---|
| FPGA image rebuilt with ISE 14.7 | **Software** | build 73cb996, the one embedded in the Manager; the build of 2026-12-14 was rebuilt with identical configuration data before; timing met |
| Complete test suite from an independent clone | **Software** | macOS |
| LV1 module rebuilt twice | **Software** | identical files |

## Programming method

| Item | Status | Detail |
|---|---|---|
| OpenStagebox firmware written over USB with the development tool | **Hardware** | from macOS, up to 290 pages, the limit accepted by the Manager |
| Official audio/network part written back | **Hardware** | several times |
| Official controller part written | **Hardware** | once |
| Replacement of an image that did not start | **Hardware** | several times |
| USB programming from Windows | **Hardware** | Windows 11, with the Manager: see the Manager lines above |
| Programming interrupted on purpose | **Simulated** | |

## Before calling a release validated

1. Complete the [hardware checklist](hardware-checklist.md), sections A and B first.
2. Test on a second SD8 and a second S16.
3. Sign the Windows program, or document its checksum.

Record results with the exact build. A result obtained with one file does not validate a rebuilt one.
