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
| `0x14` | busy, or nothing to change (set master) |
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

### Configuration switch

A new `stream.set_config` does not stop the configuration in use. The stagebox keeps sending and receiving it until the
switch date, then sends the new one from that date: the last packet with the old token is dated one packet before the
switch, the first packet with the new token carries the switch date. The switch date is:

- as clock master, the date that the stagebox returns to `stream.activate_config`;
- as slave, the date that the master announces in its beacon (transition state 5), if it does; otherwise the first
  512-sample boundary 10,240 samples (at 48 kHz) after `set_config` arrived on the master's counter, as the WavesProtocol
  reference does.

Status, firmware build of branch `issue-5-config-switch`: **Simulated** as clock master (complete gateware and firmware,
2 streams of 16 samples: no gap, first new packet dated exactly at the switch); **Software** as slave (host test of the
register writes); **Pending** on hardware.

Known limit, from captures of LV1 16.5 with a commercial SoundGrid device as master, 2026-12-15: that master never
announced its switch date in its beacons, and its date was not a fixed lead after its `activate_config`. The slave's
date was off by -2,048 to +2,560 samples in 5 of 7 switches. A slave can only follow that master to the sample if the
gateware tells the firmware the date of the first received packet that carries the new token. That is not done.

## Clock

The stagebox can be the clock master of the network or follow the elected master. LV1 decides.

- **Master.** The 16 MHz oscillator of the stagebox is the reference. The firmware sends a beacon 10 times per second
  and answers the time requests of the other devices.
- **Slave.** Each beacon carries the sample counter of the master. The firmware keeps the largest of the last eight
  measured offsets, because network delay only ever lowers them, and corrects its own rate with a
  proportional-integral loop. Ten precise exchanges lock the time base, then one per second keeps it.
- **Converter clock.** The FPGA sends a word clock to the audio PLL of the SD8, which multiplies it by 512. See
  [clocking](../../hardware/behringer/sd8/clocking.md).

Results:

| Case | Status |
|---|---|
| Master at 44.1 and 48 kHz | **Verified** with LV1 |
| Slave of one commercial SoundGrid device at 44.1 and 48 kHz | **Verified**: locked, audio both ways. One first attempt at 44.1 kHz was green but silent and could not be reproduced |
| Slave of a computer acting as master | Simulation only. With about 1 ms of network jitter the recovered clock is not usable |
| Jitter of the recovered clock, lock over several hours | **Unknown**, not measured |

## Capabilities and sample rates

The firmware announces 44.1 and 48 kHz only. Clock and control still follow the network to 88.2 and 96 kHz, but
**audio is cut above 50 kHz**. LV1 does not take the announced list into account: it shows the stagebox as connected at
88.2 and 96 kHz although it carries no audio (**Verified** by observation). See
[known limitations](../../user/known-limitations.md).

According to WavesProtocol, controllers also ignore the announced channel count and use the layout of their own device
module (**External**).
