# Known limitations

Firmware 1.1.1, LV1 driver 1.0.1.1, OpenStagebox Manager 0.9.0. All are pre-releases.

## Audio and clock

- **44.1 and 48 kHz only.** At 88.2 and 96 kHz no audio passes, but **LV1 still shows the SD8 as connected, without a
  warning**.
- Two destinations at most can receive audio from the SD8, and it can receive from two sources, each stream with up to
  8 channels. (The hardware can do four each way; this is not tried on hardware yet.) The SD8 announces these limits to LV1. When a patch needs one stream more, **LV1 does not create that
  link and shows no message**: the link is missing from the routing view and the audio does not arrive (observed with a
  test image limited to one stream each way). (Firmware 1.1.1 as released sends to two destinations, takes four sources, and
  accepts the extra streams silently.)
- Each stream can have 8, 16 or 32 samples per packet. LV1 derives the size of the streams to and from its server from
  the Server Network Buffer: 40 or 56 give 8 samples, 80 or 112 give 16, 160 or 224 give 32 (measured with one server).
  The SoundGrid driver of a computer always uses 32. (Firmware 1.1.1 as released only takes 16: set the buffer to 80 or
  112.)
- **Changing the Server Network Buffer while the SD8 is linked can corrupt the server mix.** At each change the SD8
  stops sending for about 220 ms and restarts at a random time, up to 80 packets late or early. LV1 then shows some SD8
  channels clipping, and the master output of the server sometimes sticks to a constant value until LV1 is restarted.
  Cut the amplifiers before changing this setting. Tracked in
  [issue 5](https://github.com/normanalie/OpenStagebox/issues/5).
- The quality of the recovered clock has not been measured, and no test of several hours has been done.
- The SD8 as clock slave was tested with one commercial SoundGrid device. A computer as clock master is not expected to
  work well.
- A damaged network packet can be heard, because audio is played before the packet is checked.

## Preamps and 48 V

- Gain from −2.5 to 45 dB in 2.5 dB steps. In IOX mode, LV1 shows up to 59.5 dB, but the SD8 stops at 45 dB.
- No control on the stagebox for gain or 48 V, no pad, no low-cut filter.
- 48 V was measured on one input only.
- An LV1 session restores its saved 48 V when it opens. Check it before you connect sources.

## Network

- AES50 no longer works while OpenStagebox is installed.
- SoundGrid uses port A only, at 100 Mb/s. Port B carries no traffic: no redundancy, no daisy chain.
- Use a dedicated network. The protocol has no protection against other devices on it.
- Several SD8 on one network are designed for, but not tried.
- **Two LV1 systems sharing one SD8 do not work with firmware 1.1.1.** ID from the guest LV1 does nothing, a transfer
  of management keeps the old routing, and making the SD8 clock master from the managing LV1 leaves the network
  without a master. The next firmware accepts these requests, and sharing works with it when both LV1 systems use the
  same server buffer (tried 2026-12-15). With different buffers, the SD8 would have to send two packet sizes at once,
  which this firmware does not do.

## LV1

- Only LV1 16.5.267.371 on Windows 11 was tried. A later LV1 version may refuse the driver.
- There is no driver for macOS.
- The number under which the SD8 presents itself to LV1 is not an official allocation. A future product could use it.
- The driver in the public release was rebuilt with an original front-panel drawing. Its code is the one LV1 loaded, but
  this exact file has not been loaded by LV1 yet.
- Touch control of the panel has not been tried on a real touch screen.

## Installation

- **The Manager has never programmed a real SD8.** The same method worked with the development tools, from macOS. USB
  programming from Windows has never been tried.
- The firmware in the stagebox cannot be read, backed up or verified over USB. Keep the official Behringer file.
- The Manager knows the installed version only if it wrote it from this computer.
- The releases are not signed. Windows and macOS may show a warning.

For the detail of what was tested, see [validation status](../developer/validation-status.md).
