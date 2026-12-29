# Known limitations

Firmware 1.1.2, LV1 driver 1.1.2.0 for the SD8, OpenStagebox Manager 0.9.2. All are pre-releases. **None of these three versions
has been tried on a stagebox or with LV1 yet.** Firmware 1.1.1 and earlier distort every input: see the
[changelog](../../CHANGELOG.md).

> [!IMPORTANT]
> **A damaged network packet can be heard**, because audio is played before the packet is checked. In my opinion,
> this is the most dangerous limitation today: a bad cable, connector or switch can send a loud click or noise to the
> outputs.

## Audio and clock

- **44.1 and 48 kHz only.** At 88.2 and 96 kHz no audio passes, but **LV1 still shows the SD8 as connected, without a
  warning**.
- Two destinations at most can receive audio from the SD8, and it can receive from two sources, each stream with up to
  8 channels. The SD8 announces these limits to LV1. When a patch needs one stream more, **LV1 does not create that
  link and shows no message**: the link is missing from the routing view and the audio does not arrive (observed with a
  test image limited to one stream each way).
- Each stream can have 8, 16 or 32 samples per packet. LV1 derives the size of the streams to and from its server from
  the Server Network Buffer: 40 or 56 give 8 samples, 80 or 112 give 16, 160 or 224 give 32 (measured with one server).
- The quality of the recovered clock has not been measured, and no test of several hours has been done.
- The SD8 as clock slave was tested with one commercial SoundGrid device. A computer as clock master is not expected to
  work well.

## Preamps and 48 V

- Gain from −2.5 to 45 dB in 2.5 dB steps. In IOX mode, LV1 shows up to 59.5 dB, but the SD8 stops at 45 dB.
- No control on the stagebox for gain or 48 V, no pad, no low-cut filter.
- An LV1 session restores its saved 48 V when it opens. Check it before you connect sources.

## Network

- AES50 no longer works while OpenStagebox is installed.
- SoundGrid uses port A only, at 100 Mb/s. Port B carries no traffic: no redundancy, no daisy chain.
- Use a dedicated network. The protocol has no protection against other devices on it.
- Several SD8 on one network are designed for, but not tried.

## LV1

- Only LV1 16.5.267.371 was tried. A later LV1 version may refuse the driver.
- There is no driver for macOS.
- The number under which the SD8 presents itself to LV1 is not an official allocation. A future product could use it.

## Installation

- **The Manager has programmed one real SD8 only**, from Windows 11, both ways (OpenStagebox and the official firmware).
  A cable unplugged during programming has not been tried on hardware.
- The firmware in the stagebox cannot be read, backed up or verified over USB. Keep the official Behringer file.
- The releases are not signed. Windows and macOS may show a warning.

For the detail of what was tested, see [validation status](../developer/validation-status.md).
