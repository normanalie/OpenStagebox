# SD8 tunnel: property `0x53`

The OpenStagebox LV1 driver and the firmware exchange SD8-specific data through a private property of the SoundGrid
clock service. The controller transports it without interpreting it. This protocol belongs to OpenStagebox; protocol
version **1**.

Firmware side: `tunnel_sd8()` in [`sg.c`](../../../firmware/targets/sd8/fw/sg.c). Driver side:
[`driver.c`](../../../drivers/waves-lv1/devices/sd8/driver.c). It exists in SD8 mode only.

## Transport

Service 2, operation `16`. All integers are little-endian.

| | Body |
|---|---|
| Request | u32 property = `0x53`, u16 length, u16 sub-command, data |
| Reply | u32 status = 0, u32 property, u16 length, u16 sub-command, data |

The second u16 is the field that other devices use for access flags. The driver sends one request at a time per
stagebox and waits up to 200 ms, or 1 s for the meters.

## Sub-commands

| Sub | Role | Request data | Reply data |
|---|---|---|---|
| `0x01` | tunnel version | none | u32 = 1 |
| `0x04` | meters | ignored (the driver sends 16 bytes) | 512 bytes |
| `0x06` | clock fallback table | n bytes | the same n bytes. Not used by the current driver |
| `0x10` | information | none | 32 bytes |
| `0x11` | preamp state | none | 16-byte state block |
| `0x12` | set gain | pairs (channel 0 to 7, step 0 to 19) | state block after the change |
| `0x13` | set 48 V | 1 byte, bit *i* = input *i* + 1 | state block after the change |
| other | | | empty, logged by the firmware |

### State block

| Byte | Content |
|---|---|
| 0 to 7 | gain step of inputs 1 to 8 |
| 8 | 48 V mask |
| 9 to 15 | zero |

Gain in dB = −2.5 + 2.5 × step. Steps above 19 are limited to 19 (45 dB) and channels above 7 are ignored. At power-on
every input is at step 1 (0 dB) with 48 V off. `0x13` always replaces the mask of all eight inputs.

> `0x13` really switches phantom power on the connectors. Unplug equipment that does not tolerate 48 V before any test.

### Meters

Bytes 0 to 15 are zero. Then one u32 per channel: inputs 1 to 8 at indexes 0 to 7, outputs 1 to 8 at indexes 8 to 15
(byte 16 + 4 × index). The value is the absolute peak on 24 bits since the previous reading, full scale 2^23. The rest
is zero.

**Reading resets the peaks.** Two readers at the same time would share them.

### Information

| Byte | Content |
|---|---|
| 0 to 3 | `SD8`, zero |
| 4, 5 | tunnel version, 1 |
| 6, 7 | board revision, 0 = revision A |
| 8 to 11 | announced firmware version |
| 12 to 19 | Device DNA of the FPGA, 57 bits |
| 20, 21 | number of inputs and outputs, 8 and 8 |
| 22, 23 | lowest and highest gain step, 0 and 19 |
| 24 | inputs with 48 V, `0xff` |
| 25 | inputs that accept Hi-Z, `0xc0` (7 and 8) |
| 26 | 1 when the converter clock is running |
| 27 to 31 | zero |

The Device DNA identifies one unit. Remove it from logs before publishing them.

## Attachment sequence

1. LV1 asks the driver for the tunnel version. The driver reads `0x01` at once, **before** LV1 reports the device as
   online. If the result differs from the version in the driver package, LV1 shows "Incompatible devices".
2. Once online, the driver reads `0x10`.
3. If LV1 supplied a preset (session), the driver sends all gains (`0x12`) and the 48 V mask (`0x13`). Otherwise it
   reads `0x11` and adopts the state of the stagebox. From driver 1.1.2.0, it repeats `0x11` until the stagebox replies
   and sends nothing before; a channel already set by LV1 or the panel keeps its new value, which is sent next.
4. It reports each gain and 48 V state to LV1.
5. While the panel is open, it reads `0x04` ten times per second.

Consequence for users: **opening a session applies the gains and the 48 V saved in it.**

## Status

| Item | Status |
|---|---|
| Version, information, gain and 48 V through LV1 | **Verified** on one SD8 |
| Firmware against the simulated SD8 of the driver test harness | same replies, apart from two deliberate differences: `0x06` is an echo, and unknown sub-commands return no data |
| Meters through this path on hardware | not recorded. The same peaks read through the IOX path are **Verified** |

Any change of layout needs a new tunnel version in the firmware (`SD8_TUNNEL_VERSION`), in the driver
(`TUNNEL_VERSION`) and in the bundle (`TUNNEL` in `make_bundle.py`).
