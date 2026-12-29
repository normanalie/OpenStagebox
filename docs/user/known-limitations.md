# Known limitations

OpenStagebox 1.1.2: SD8 firmware 1.1.2 and driver 1.1.2.0, S16 firmware 1.1.1 and driver 1.0.1.0, Manager 0.9.1. All are
pre-releases, tried on one SD8 and one S16. **SD8 firmware 1.1.1 and earlier distort every input**: see the
[changelog](../../CHANGELOG.md).

## S16: experimental

- **One S16 was tried**, for a few days. Its firmware was written over USB once and it starts from its memory.
- IN 1, IN 9, OUT 1 and OUT 8 were measured, at 48 kHz. All 16 inputs were heard in the right order with an earlier image.
  The other outputs were not checked one by one.
- **The S16 gets back at start-up the 48 V it had kept**, before LV1 is connected.
- While OpenStagebox runs, gains and 48 V cannot be changed from the front panel. Headphones, ADAT, ULTRANET and MIDI are not
  used.
- The harmonic distortion of the S16 rises with frequency: 0.008 % at 1 kHz and 0.03 % at 5 kHz, against 0.0015 % and
  0.001 % measured the same way on the SD8. The cause is not known.
- The official Behringer firmware was written back once over USB and acknowledged, but the S16 was not started with it. The
  Behringer update program remains available.
- It announces version 1.1.1 to LV1, like its driver. This number has nothing to do with the SD8 firmware 1.1.1.

## SD8 1.1.2: not checked again

IN 1 and OUT 1 were measured with this image at 48 kHz with driver 1.1.2.0. The other channels, 44.1 kHz, the
clock slave mode and the count of damaged network frames were checked only with earlier images, or not at all.

> [!IMPORTANT]
> **A damaged network packet can be heard**, because audio is played before the packet is checked. In my opinion,
> this is the most dangerous limitation today: a bad cable, connector or switch can send a loud click or noise to the
> outputs.

## Audio and clock

- **44.1 and 48 kHz only.** At 88.2 and 96 kHz no audio passes, but **LV1 still shows the SD8 as connected, without a
  warning**.
- Two destinations at most can receive audio from the SD8, and it can receive from two sources, each stream with up to
  8 channels (S16: up to 18 sent and 16 received per stream). The SD8 announces these limits to LV1. When a patch needs one stream more, **LV1 does not create that
  link and shows no message**: the link is missing from the routing view and the audio does not arrive (observed with a
  test image limited to one stream each way).
- Each stream can have 8, 16 or 32 samples per packet. LV1 derives the size of the streams to and from its server from
  the Server Network Buffer: 40 or 56 give 8 samples, 80 or 112 give 16, 160 or 224 give 32 (measured with one server).
- Latency measured from input to output through LV1, at 48 kHz: 1.55 ms on both stageboxes, with one LV1 setup.
- The quality of the recovered clock has not been measured, and no test of several hours has been done.
- The SD8 as clock slave was tested with one commercial SoundGrid device. A computer as clock master is not expected to
  work well.

## Preamps and 48 V

- Gain from −2.5 to 45 dB in 2.5 dB steps. In IOX mode, LV1 shows up to 59.5 dB, but the SD8 stops at 45 dB.
- SD8: no control on the stagebox for gain or 48 V, no pad, no low-cut filter.
- An LV1 session restores its saved 48 V when it opens. Check it before you connect sources.

## Network

- AES50 no longer works while OpenStagebox is installed.
- SoundGrid uses port A only, at 100 Mb/s. Port B carries no traffic: no redundancy, no daisy chain.
- Use a dedicated network. The protocol has no protection against other devices on it.
- Several stageboxes on one network are designed for, but not tried.

## LV1

- Only LV1 16.5.267.371 was tried. A later LV1 version may refuse the driver.
- There is no driver for macOS.
- The number under which the SD8 presents itself to LV1 is not an official allocation. A future product could use it.

## Installation

- **Manager 0.9.1 has not programmed a real stagebox yet.** Manager 0.9.0 programmed one SD8 from Windows 11, both ways. The
  firmware files of this release were written to one SD8 and one S16 with the development tools, over the same USB protocol.
  A cable unplugged during programming has not been tried on hardware.
- The firmware in the stagebox cannot be read, backed up or verified over USB. Keep the official Behringer file.
- The releases are not signed. Windows and macOS may show a warning.

For the detail of what was tested, see [validation status](../developer/validation-status.md).
