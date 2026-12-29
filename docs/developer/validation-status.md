# Validation status

Firmware 1.1.2 (build ba6783a), SD8 driver 1.1.2.0 and OpenStagebox Manager 0.9.2 wait for their first test. The
**Hardware** lines below were obtained on or before 2026-12-18 with firmware 1.1.1 (build 73cb996 unless noted), LV1
driver 1.1.1.0 or 1.0.1.1 and Manager 0.9.0. They do not validate the new files.

**In short: the firmware and the driver have worked together on one SD8 with one LV1 version. The Manager has
programmed one real SD8 from Windows, both ways, and installed and removed the driver. This is not a validated
release.**

| Mark | Meaning |
|---|---|
| **Hardware** | observed on the real SD8 |
| **Software** | automated or manual test of the real code, without the stagebox |
| **Simulated** | test against a simulated stagebox, network or host |
| **Pending** | not done |

Test system: one SD8 revision A with the Behringer 3.1 controller firmware, LV1 16.5.267.371 on Windows 11, and one
commercial SoundGrid stagebox.

## Firmware

| Item | Status | Detail |
|---|---|---|
| **Firmware 1.1.2, build ba6783a** | **Pending** | never written to a stagebox. **Software**: ISE 14.7, constraints met, 290 pages. **Simulated**: `make test` |
| ADC sampled in the middle of each bit | **Hardware** with another image, **Pending** with 1.1.2 | one unit, 2026-12-20: pink noise coherence 0.99, against 0.70 at the end of the bit, the setting of 1.1.1 and earlier |
| Ethernet clock and sampling instant of 1.1.2 | **Pending** | margins computed for this image, positive; same logic on one S16: no damaged frame in 10 minutes (**Hardware**, S16 only) |
| Start-up, 1.1.1 | **Hardware** | converter clock correct, controller chip satisfied |
| SD8 identity and MAC address from the Device DNA | **Hardware** | address equal to the calculated one |
| IOX identity | **Hardware** | 1.1.1 is seen by LV1; audio, gain and 48 V were checked with earlier builds of this identity and with build 73cb996 (2026-12-18) |
| Selector on A9-16 | **Hardware** | |
| Ethernet, port A | **Hardware** | 100 Mb/s full duplex, no error over 300,000 test frames with a test gateware |
| Audio to and from LV1 | **Hardware** | |
| Inputs | **Hardware** | all 8 |
| Outputs | **Hardware** | all 8 |
| Gain scale | **Hardware**, partial | +10.1 dB measured for +10 dB on one input; higher steps not measured |
| 48 V | **Hardware** | |
| Clock master, 44.1 and 48 kHz | **Hardware** | |
| Clock slave of another device, 44.1 and 48 kHz | **Hardware** | one silent start at 44.1 kHz, not reproduced |
| Clock master moved from the SD8 to another device and back | **Hardware**, 44.1 and 48 kHz | test build 73cb996, LV1 16.5, 2026-12-18: three moves to the SD8, two back, audio both ways; the commercial slave stays locked. Before, it failed with no master left (issue 9), then the slave lost lock because the SD8 beacon time was up to 13 samples late; the gateware now stamps it. Long runs pending |
| Identify LEDs | **Hardware** | |
| Other LED patterns | **Hardware** | |
| 88.2 and 96 kHz | **Hardware** | no audio, by design; LV1 gives no warning |
| Refusal of an update sent by LV1 | **Software** | reaction of LV1 unknown |
| Jitter, latency, noise, crosstalk | **Pending** | |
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

## LV1 driver

The S16 module is not in this table: it was never loaded by LV1
([status](../../drivers/waves-lv1/README.md#s16-control)).

| Item | Status | Detail |
|---|---|---|
| **SD8 driver 1.1.2.0** loaded by LV1, no update proposed with firmware 1.1.2 | **Pending** | **Simulated**: `host_harness.exe` on Windows 11 |
| S16 driver 1.0.1.0 loaded by LV1 | **Hardware**, once | one S16, LV1 16.5.267.371, 2026-12-28: gains read correctly; the rest **Simulated** |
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
| **Manager 0.9.2** on a real SD8, two drivers in a real LV1 | **Pending** | USB data for firmware 1.1.2 identical to that of the development tool: **Software** |
| Complete operations, errors, rollback | **Simulated** | 103 tests on macOS with the release files; 102 and one skipped on Windows |
| USB data identical to that of the development tool used on the real SD8 | **Software** | byte for byte |
| Recognition of the official 3.1 file, refusal of 3.0 | **Software** | |
| Packaged Windows program | **Software** | self-test of the public build, alone in a path with spaces and accents, on the development computer. The absence of network connections was checked on an earlier build |
| Packaged macOS application | **Software** | self-test, macOS 15.5, Apple silicon |
| Detection of a real LV1, refusal while it runs | **Software** | read-only |
| Driver installation, repair and removal | **Software** | in a substitute folder, not in the live LV1 folder |
| Install OpenStagebox firmware on a real SD8, from Windows 11 | **Hardware** | one SD8, Manager build `e346396d`, 2026-12-18 with the earlier 1.1.1 build; Manager build `9a66e588` with build 73cb996, 2026-12-18 |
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
2. Test on a second SD8.
3. Sign the Windows program, or document its checksum.

Record results with the exact build. A result obtained with one file does not validate a rebuilt one.
