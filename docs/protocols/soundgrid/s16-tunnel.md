# S16 tunnel: property `0x53`

> [!IMPORTANT]
> **First run on one S16 on 2026-12-22**, firmware of commit 63847fb and "S16 Control" 1.0.0.0 in LV1: attachment, gains
> and 48 V acknowledged, meters received (**Hardware**, from the log of the module). With the released firmware and "S16 Control" 1.0.1.0, on
> 2026-12-28 and 2026-12-29: gains and 48 V read at the attachment (**Hardware**). The rest of this page is **Simulated**.

The S16 module uses the [SD8 tunnel](sd8-tunnel.md): same property, same transport, same sub-commands, same attachment
sequence. This page lists only what differs. Driver side:
[`devices/s16/driver.c`](../../../drivers/waves-lv1/devices/s16/driver.c). Reference device:
[`tests/s16/host_harness.c`](../../../drivers/waves-lv1/tests/s16/host_harness.c).

## Why an identity of its own

LV1 picks the module from the (vendor, device) pair alone: neither the MAC address nor the name counts. With the pair of
the STG-1608 (14, 2), LV1 uses the STG module. If two modules claim the same pair, LV1 keeps the one with the higher
version, for **every** device with that pair: claiming (14, 2) would also take over real STG-1608 units.

| Field | Value |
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

## Status

| Item | Status |
|---|---|
| Module against its simulated S16 | **Software**, on Windows |
| Firmware side, host tests of the S16 target (commit 63847fb) | **Simulated** |
| Module and firmware compared by reading their sources | they agree on every field of this page |
| Module with the firmware, on an S16, in LV1 | **Hardware**, 2026-12-22 (log of the module 1.0.0.0) |
| Pair (11, 217) accepted by LV1 | **Hardware**, same run |
| State after the firmware starts | the settings the S16 had ([how](../../../firmware/targets/s16/README.md#gains-and-48-v-at-start-up)), seen by the module 1.0.1.0 on one S16 (**Hardware**, 2026-12-28, commit 7f34c34). With the firmware of commit 63847fb: 0 dB and 48 V off on every input (**Hardware**) |
