# S16 tunnel: property `0x53` (proposal)

> [!IMPORTANT]
> **Proposal, not implemented in any firmware.** The S16 target announces itself as a SoundStudio STG-1608 or as an IOX
> ([device identity](device-identity.md#s16-target-stg-1608-identity)). LV1 therefore never gives an S16 to the
> "S16 Control" module. This page is what the module and its simulated S16 use today, so that the firmware can be
> written against it.

The S16 module uses the [SD8 tunnel](sd8-tunnel.md): same property, same transport, same sub-commands, same attachment
sequence, except that without a preset the driver sends nothing before it has read `0x11`. This page lists only what differs. Driver side:
[`devices/s16/driver.c`](../../../drivers/waves-lv1/devices/s16/driver.c). Reference device:
[`tests/s16/host_harness.c`](../../../drivers/waves-lv1/tests/s16/host_harness.c).

## Why an identity of its own

LV1 picks the module from the (vendor, device) pair alone: neither the MAC address nor the name counts. With the pair of
the STG-1608 (14, 2), LV1 uses the STG module. If two modules claim the same pair, LV1 keeps the one with the higher
version, for **every** device with that pair: claiming (14, 2) would also take over real STG-1608 units.

| Field | Proposed value |
|---|---|
| Vendor / device | 11 / **217** (SD8: 11 / 216). Not allocated by Waves or Music Tribe |
| Inputs, outputs | 16, 8 |
| Version announced | 1.1.1, the form LV1 already accepted for the SD8. Must equal the one in the driver package |
| Presence name | `S16 ` (with the trailing space) |
| Third byte of the MAC address | `0x36` |
| Tunnel version | 1 |

## Differences with the SD8 tunnel

| Sub | Difference |
|---|---|
| `0x04` | inputs 1 to 16 at indexes 0 to 15, outputs 1 to 8 at indexes 16 to 23 |
| `0x10` | bytes 0 to 3 `S16`, zero; bytes 20, 21: 16 and 8; bytes 24, 25: inputs with 48 V, u16 = `0xffff`. No Hi-Z field |
| `0x11` | replies with the 24-byte state block below |
| `0x12` | channels 0 to 15; the driver always sends the 16 pairs (32 bytes) |
| `0x13` | **2 bytes**, u16 mask, bit *i* = input *i* + 1 |

State block, 24 bytes: bytes 0 to 15 gain step of inputs 1 to 16, bytes 16 and 17 the 48 V mask (u16), the rest zero.
Gain in dB = -2.5 + 2.5 x step, steps 0 to 19, as on the SD8.

> `0x13` really switches phantom power on the connectors. Unplug equipment that does not tolerate 48 V before any test.

## What the firmware would need

The processor program of the S16 target uses 20,302 of 20,480 bytes. Trial builds of this identity and tunnel, compiled
only, never run (2026-12-22):

| Identities in the image | Size | Fits |
|---|---|---|
| S16 alone | 20,102 bytes | yes |
| S16 and IOX | 20,610 bytes | no, 130 bytes too many |
| S16 and STG-1608 | 20,678 bytes | no, 198 bytes too many |
| all three | 20,910 bytes | no, 430 bytes too many |

## Status

| Item | Status |
|---|---|
| Module against its simulated S16 | **Software**, on Windows |
| Firmware side | does not exist |
| Module loaded by LV1 | **never** |
| Pair (11, 217) accepted by LV1 | **Inferred** from (11, 216), which LV1 accepted |
