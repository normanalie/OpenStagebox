# SoundGrid protocol: what OpenStagebox implements

This page describes the part of the SoundGrid network protocol that the SD8 firmware speaks, so that a SoundGrid
controller (tested with Waves eMotion LV1) can use the stagebox. It covers interoperability behaviour only. It is not
an official specification, and the project is not affiliated with Waves Audio.

| Page | Content |
|---|---|
| This page | frames, services, audio streams, clock, capabilities |
| [Device identity](device-identity.md) | how the stagebox presents itself, MAC address |
| [SD8 tunnel](sd8-tunnel.md) | private gain, 48 V and meter commands between the LV1 driver and the firmware |

Claims are marked **Verified** (tried on hardware), **External** (documented by another project), **Inferred**
(deduced, not proven) or **Unknown**.

## Sources

| Source | Used for |
|---|---|
| [`third_party/WavesProtocol`](../../../third_party/WavesProtocol/FPGA_control_spec.md) (MIT licence) | base of the control plane: header, services, clock exchange, routing. **External** |
| Traffic between LV1 and our own SD8 on an isolated network | packet size, stream format, gain and 48 V commands of the IOX identity. **Verified** |
| [`firmware/targets/sd8/fw/sg.c`](../../../firmware/targets/sd8/fw/sg.c) | the implementation. It is the reference if this page is out of date |

The control plane in `sg.c` is a C port of the `fake_d.py` reference of WavesProtocol. The host tests run both on the
same random scenarios and compare the replies. The per-field confidence levels are in
[`SoundGrid_byte_map.md`](../../../third_party/WavesProtocol/SoundGrid_byte_map.md).

## Frames

SoundGrid runs directly on Ethernet, EtherType `0x8908`, without IP. All fields are little-endian. Every frame starts
with a 22-byte header after the EtherType:

| Offset | Size | Field |
|---:|---:|---|
| 0 | 2 | protocol version, `01 05` |
| 2 | 2 | context, echoed in the reply |
| 4 | 2 | service version |
| 6 | 2 | source port |
| 8 | 2 | destination port |
| 10 | 1 | operation code |
| 11 | 1 | message class; bit 7 = reply |
| 12 | 2 | zero |
| 14 | 8 | cookie, echoed in the reply |

The controller uses port *n* for service *n*, the device uses `0x64 + n`. The firmware accepts frames with and without
an 802.1Q tag, and tags only its beacons and synchronisation requests (priority 7, VLAN 0).

## Services and operations

| Service | Operations handled | Role |
|---|---|---|
| 0 device | `02` `05` `06` `08` `0a` | list services, claim, presence, state (identify), release |
| 1 stream | `00` (audio, in hardware) `10` `14` `17` `18` `1c` `1e` | capabilities, routing tables, status, activation, configuration |
| 2 clock | `10` `11` `12` `16` `20` | announce master, status, device property, set master |
| 4 firmware | `01` | version and identity words. Everything else is refused |
| 6 | `10` `11` `12` | acknowledged; meaning **Unknown** |
| 9 sync | `01` `02` `03` `04` | beacon, time request, time reply |
| 10 discovery | `01` `02` `03` | ping |
| 16 | `30` | fixed reply; meaning **Unknown** |

Behaviour worth knowing:

- **Claim.** The first controller that claims the stagebox owns it. A claim from another controller gets `0x17`,
  and presence frames get "assigned" only when they come from the owner. Every other request is accepted from any
  controller. With two LV1 systems sharing a stagebox, the one that manages it sends routing, state and clock
  requests without having claimed it, and the other one sends identify requests; a commercial stagebox shared the
  same way identifies itself for the guest (**Verified**, LV1 16.5). That the firmware now satisfies both systems is
  **Verified** with two LV1 16.5 systems at the same server buffer.
- **Identify.** LV1 sends state 1 to start and state 2 to stop. The firmware stops by itself after 10 seconds.
  **Verified.**
- **Firmware update over the network.** Not supported. Any operation of service 4 other than `01` gets error `0x27`,
  and nothing is written. The numbers of the real update operations, and how LV1 reacts to the refusal, are
  **Unknown**.
- **Unknown operations** get no reply and are written to the firmware log.

| Status | Meaning in the firmware |
|---:|---|
| `0x00` | accepted |
| `0x14` | busy, or nothing to change; for set master, the switch is done ([moving the master](#moving-the-master)) |
| `0x17` | already claimed |
| `0x25` | this configuration is already in place |
| `0x27` | refused |

The names come from WavesProtocol and from observed behaviour (**External**/**Inferred**). A commercial SoundGrid
device was seen returning the same `0x14`, `0x25` and `0x27` codes in the same situations.

## Audio streams

Audio never reaches the processor: [`audio.v`](../../../firmware/targets/sd8/rtl/audio/audio.v) sends and receives it.
The firmware only programs the tables, from the configuration sent by the controller.

Frame layout seen with LV1 16.5, without 802.1Q tag. Offsets count from the first byte of the Ethernet frame.
**Verified.**

| Offset | Size | Content |
|---:|---:|---|
| 0 | 14 | destination, source, EtherType `0x8908` |
| 14 | 14 | header: service 1 to service 1, operation 0 |
| 28 | 4 | token of the running configuration |
| 32 | 8 | zero |
| 40 | 4 | sample counter of the first sample, in the time base of the clock master |
| 44 | 2 | samples per packet: 16 |
| 46 | 2 | stream number |
| 48 | 64 per channel | 32-bit float samples, one channel after the other |

At 48 kHz this makes 3,000 packets per second and per stream.

| Hardware limit | Value |
|---|---|
| Streams sent | 2, up to 8 channels each |
| Streams received | 4 |
| Samples per packet | 16 only; a stream with another size is ignored |
| Receive delay | about 50 samples, roughly 1 ms at 48 kHz |
| Converter format | 24 bits |
| Network | 100 Mb/s full duplex, port A |

Received packets are stored before their checksum is verified, so a corrupted packet can be heard. An output that
receives nothing for 255 samples is muted.

## Clock

The stagebox can be the clock master of the network or follow the elected master. LV1 decides.

- **Master.** The 16 MHz oscillator of the stagebox is the reference. The firmware sends a beacon 10 times per second
  and answers the time requests of the other devices.
- **Slave.** Each beacon carries the sample counter of the master. The firmware keeps the largest of the last eight
  measured offsets, because network delay only ever lowers them, and corrects its own rate with a
  proportional-integral loop. Ten precise exchanges lock the time base, then one per second keeps it.
- **Converter clock.** The FPGA sends a word clock to the audio PLL of the SD8, which multiplies it by 512. See
  [clocking](../../hardware/behringer/sd8/clocking.md).

### Moving the master

`clock.set_master` and `clock.announce_master` share one body: clock ID (`MAC[6]`, `u8 class`, `u8 priority`),
`u32 rate`, `u32 enable`.

To move the master from device X to device Y, LV1 16.5 does this (**Verified** once, at 48 kHz, captured 2026-12-15
with a commercial SoundGrid device as X and the SD8 as Y):

1. It sends X, the old master, `set_master(Y, class 1, priority 4, rate 0, enable 0)` about 5 times a second until X
   answers `0x14`.
2. X schedules a clock switch, as it does for a `set_master` naming itself: its beacons show `transition_state` 2 with
   a 512-aligned sample date about 170 ms after the first request, then 1. X answers 0 while the switch is pending
   (three times in the capture) and `0x14` once it is done. X keeps sending beacons.
3. LV1 then sends X `announce_master(Y, class 1, priority 3, rate, enable 0)`; X stops its beacons and follows Y. Then
   it sends Y `set_master(Y, class 1, priority 4, rate, enable 1)`, refused with `0x27` while Y is not master, and
   `announce_master(Y, …)`, after which Y starts its beacons.

What the firmware does:

- **Rate 0 means "rate unchanged"** in both requests. **Inferred**: 0 was only seen in the request to the old master.
- **As master**, a `set_master` naming another device is handled like one naming the SD8: switch scheduled (same lead,
  11264 samples at 48 kHz, about 235 ms), 0 while it is pending, `0x14` after, beacons until `announce_master` names
  another device. With LV1's pace that is two or three 0 answers, then `0x14`. **Simulated** (host tests); hardware
  test pending.
- **As slave**, `set_master(Y)` makes the SD8 follow Y; once it follows Y at the same rate, or with rate 0, the answer
  is `0x14`. The rate and the lock are kept; a new master restarts the ten exchanges once, not at each request.
  **Simulated.**
- **`enable`** was 0 towards the old master and 1 towards the new one. The firmware ignores it. Any other meaning is
  **Unknown**.

Before this, the firmware stood down at the first `set_master(Y)` and compared the rate with 0, so it answered 0
forever: LV1 never sent `announce_master`, and the network was left with no master (issue 9). The WavesProtocol
reference and its byte map describe the earlier rule (`rate` always a rate, `enable` always 1). They are kept
unmodified; the host tests carry the new rule as a deliberate difference from the reference.

Results:

| Case | Status |
|---|---|
| Master at 44.1 and 48 kHz | **Verified** with LV1 |
| Slave of one commercial SoundGrid device at 44.1 and 48 kHz | **Verified**: locked, audio both ways. One first attempt at 44.1 kHz was green but silent and could not be reproduced |
| Master moved from the SD8 to a commercial SoundGrid device and back | **Pending**: failed before issue 9 (no master left); the fix is tested on the host only |
| Slave of a computer acting as master | Simulation only. With about 1 ms of network jitter the recovered clock is not usable |
| Jitter of the recovered clock, lock over several hours | **Unknown**, not measured |

## Capabilities and sample rates

The firmware announces 44.1 and 48 kHz only. Clock and control still follow the network to 88.2 and 96 kHz, but
**audio is cut above 50 kHz**. LV1 does not take the announced list into account: it shows the stagebox as connected at
88.2 and 96 kHz although it carries no audio (**Verified** by observation). See
[known limitations](../../user/known-limitations.md).

According to WavesProtocol, controllers also ignore the announced channel count and use the layout of their own device
module (**External**).
