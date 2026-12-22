# SoundGrid protocol: what OpenStagebox implements

This page describes the part of the SoundGrid network protocol that the SD8 firmware speaks, so that a SoundGrid
controller (tested with Waves eMotion LV1) can use the stagebox. It covers interoperability behaviour only. It is not
an official specification, and the project is not affiliated with Waves Audio.

| Page | Content |
|---|---|
| This page | frames, services, audio streams, clock, capabilities |
| [Device identity](device-identity.md) | how the stagebox presents itself, MAC address |
| [SD8 tunnel](sd8-tunnel.md) | private gain, 48 V and meter commands between the LV1 driver and the firmware |
| [S16 tunnel](s16-tunnel.md) | the same for the S16 module: proposal, no firmware implements it |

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
| 44 | 2 | samples per packet: 8, 16 or 32 |
| 46 | 2 | stream number |
| 48 | 64 per channel | 32-bit float samples, one channel after the other |

At 48 kHz and 16 samples per packet this makes 3,000 packets per second and per stream.

| Hardware limit | Value |
|---|---|
| Streams sent | 2 announced (the audio block can send 4), up to 8 channels each |
| Streams received | 2 announced (the audio block can receive 4) |
| Samples per packet | 8, 16 or 32, chosen per stream; a stream with another size is ignored |

A stream that the hardware will not take gets the result `0x27` in the reply to `stream.set_config`, instead of 0: a
fifth stream in either direction, a block size other than 8, 16 or 32, a sent stream with no channel or more than 8. The
streams are counted in the order of the configuration. `0x27` is our choice; how LV1 reacts to a non-zero per-stream
result is **Unknown**. A received stream with stream flags `0x0380` that is accepted still gets `0x0b`, as on the
commercial device described by WavesProtocol.
| Receive delay | about 50 samples, roughly 1 ms at 48 kHz |
| Converter format | 24 bits |
| Network | 100 Mb/s full duplex, port A |

These limits are those of the SD8 target. LV1 fills a stream up to about 1,500 bytes per frame (11 channels at 32
samples, **Verified** on a S16 with 16 inputs patched), so a device with more than 8 inputs needs wider streams: the S16
target takes up to 18 channels per sent stream and 16 per received stream, within 1,500 bytes
([S16 stream limits](../../../firmware/targets/s16/README.md#stream-limits)).

Received packets are stored before their checksum is verified, so a corrupted packet can be heard. An output that
receives nothing for 255 samples is muted.

### Configuration switch

A new `stream.set_config` does not stop the configuration in use. The stagebox keeps sending and receiving it until the
switch date, then sends the new one from that date: the last packet with the old token is dated one packet before the
switch, the first packet with the new token carries the switch date. The switch date is:

- as clock master, the date that the stagebox returns to `stream.activate_config`;
- as slave, the date that the master publishes in its beacon. LV1 sends `activate_config` to the master only. While
  the activated configuration has not started, the master's beacon carries its token in word 8 and its date, on the
  master's counter, in word 9 (1 when there is no date). The Waves driver and the SGS server switch on these words, and
  so does the stagebox. A date that has already passed when the beacon arrives, or a beacon whose running token
  (word 7) is already the new one, makes the stagebox switch at once. Without such a beacon, the old configuration
  keeps running. Words 10 and 11 hold the mute state of a master handover, not a date.

As clock master, the stagebox publishes words 8 and 9 the same way, and word 5 = 1 in its first two beacons after it
takes the role, as a commercial SoundGrid device does.

Words 10 and 11 carry the mute state of a master handover (bits of word 10: 1 = muted, 2 = mute at the date in
word 11, 4 = sound back at the date in word 11). Seen with LV1 16.5 and a commercial SoundGrid device, 2026-12-17: the
old master publishes (2, date), then (1, 1); its slaves mute at that date and stay muted until a master publishes bit 4.
The new master publishes (1, 1), then (5, date) with the date of the next `activate_config`, then (0, 1). LV1 sends no
`activate_config` to a stagebox that becomes master, so the stagebox publishes (5, date) itself as soon as it takes
the role, with the same lead as an activation (11,264 samples at 48 kHz). An earlier build published (0, 1): the
commercial device stayed muted and the LV1 server fell to 0 %.

A slave that is not yet locked to its master sends nothing: its sample counter is not the master's, so its packets
would be dated wrong. Its streams start when it locks.

The switch date is a multiple of 512, so every stream of the old configuration sends its last packet at the same time,
one sample before the date. The firmware writes the new configuration once those packets have left the wire, and before
the next packet of either configuration leaves: one packet of the smallest size in use, old or new, after the date.
Packet sizes are per stream, so a switch can change them (server buffer 80 to 224, or a computer driver at 32 beside a
server at 16). When that gap is too short for the writes, the firmware cuts the emission first and loses the first
packet of the new configuration rather than send one with a wrong header. With 8 samples per packet (server buffer 40
or 56), that is the case as soon as the old configuration has two streams.

Status, firmware build of branch `issue-5-config-switch`: **Simulated** as clock master (complete gateware and firmware,
2 streams of 16 samples: no gap, first new packet dated exactly at the switch); **Software** as clock master with
packet sizes of 8, 16 and 32 and as slave on words 8 and 9 (host test of the register writes, control plane against
the reference); **Pending** on hardware.

History: an earlier build estimated the slave's date at a fixed lead of 10,240 samples after `set_config`, as the
WavesProtocol reference does. With LV1 16.5 and a commercial SoundGrid device as master (captures of 2026-12-15 and
2026-12-16), that estimate was off by -1,536 to +2,560 samples. Switching early left the LV1 server in error until the
next configuration. That master does publish words 8 and 9.

## Clock

The stagebox can be the clock master of the network or follow the elected master. LV1 decides.

- **Master.** The 16 MHz oscillator of the stagebox is the reference. The firmware sends a beacon 10 times per second
  and answers the time requests of the other devices. The gateware writes the time into these frames as they leave:
  word 0 of the beacon and t3 of the time reply get the master sample counter at the start of the preamble, by the
  same path that dates audio packets. The reply also echoes the cookie of the request.
  Written by the firmware, the beacon time was up to 13 samples late, beyond the 8-sample gap at which a commercial
  slave restarts its synchronisation (**Simulated**: full-system bench, within 1 sample with the gateware).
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
| Master moved from the SD8 to a commercial SoundGrid device and back | **Verified** at 48 kHz with LV1 16.5, 2026-12-18: three moves to the SD8 and two back; the commercial slave stays locked, one synchronisation burst per move, audio both ways. 44.1 kHz not tried |
| Slave of a computer acting as master | Simulation only. With about 1 ms of network jitter the recovered clock is not usable |
| Jitter of the recovered clock, lock over several hours | **Unknown**, not measured |

## Capabilities and sample rates

The firmware announces 44.1 and 48 kHz only. Clock and control still follow the network to 88.2 and 96 kHz, but
**audio is cut above 50 kHz**. LV1 does not take the announced list into account: it shows the stagebox as connected at
88.2 and 96 kHz although it carries no audio (**Verified** by observation). See
[known limitations](../../user/known-limitations.md).

### `stream.get_caps` reply

Offsets count from the start of the reply body (add 22 for the SoundGrid header). The meaning is the one LV1 gives to
the fields (**Inferred** from LV1, not from documentation). WavesProtocol labels offsets 8 and 10 as physical
inputs and outputs: on the commercial device it describes, both are 4, which made that reading look right.

| Offset | Meaning | Firmware sends |
|---:|---|---|
| 8 | maximum streams sent (LV1: TX bundles) | 2 (`SG_MAX_TX`) |
| 10 | maximum streams received (LV1: RX bundles) | 2 (`SG_MAX_RX`) |
| 12, 14 | samples per packet sent, minimum and maximum | 8, 32 |
| 16, 18 | samples per packet received, minimum and maximum | 8, 32 |
| 20, 22 | receive latency, minimum and maximum | 16, 496, copied from the reference device, not checked |
| 28, 30 | maximum streams and maximum bytes per `set_config` | 64, 1200, copied, not checked |
| 34 | number of rate entries | 2 |
| 36 | rate entries, 16 bytes each: kind, rate, first output, **outputs**, first input, **inputs** (see below) | 8 x 8 (SD8), 12 x 10 (IOX) |

Values of offsets 8 and 10 seen on other systems: 4 and 4 on a small commercial interface, 64 and 64 on a large
commercial stagebox, 18 and 64 on the computer driver (**External**). LV1 compares them with the streams a patch needs.
With a test image announcing 1 and 1, LV1 never sent the SD8 a configuration with more streams: the extra link was not
created, did not appear in the routing view, and no message was shown (**Verified**, LV1 16.5, one server). The first
link made keeps the stream. LV1 has a message that names the endpoint and the bundle limit; it did not appear.

In each rate entry LV1 reads the **outputs at +10 and the inputs at +14** (**Verified**, LV1 16.5, on a 16-input device
announcing 18 inputs and 12 outputs). With the opposite order, which the reference model and the SD8 target use,
LV1 routed only 12 inputs, never asked for the others and showed no message. Swapping the two fields made all 16
inputs routable. The SD8 identity announces 8 and 8 and is not affected; the IOX identity (12 inputs, 10 outputs)
is limited to 10 inputs until the SD8 target is fixed.

The block size range is not enforced by LV1 (**Verified**, LV1 16.5, one server). LV1 sets the samples per packet of
the streams to and from the server from its Server Network Buffer: 8 for 40 and 56, 16 for 80 and 112, 32 for 160
and 224. The SoundGrid driver of a computer always uses 32, so one configuration can mix sizes (server at 16, driver at
32). With the SD8 announcing 16 to 16 (an earlier firmware), LV1 still sent 8 or 32; the SD8 answered `0x27` for each
stream and LV1 showed no warning. A large commercial stagebox on the same network accepted 8, 16 and 32.

According to WavesProtocol, controllers ignore the announced channel count and use the layout of their own device
module (**External**). The DiGiGrid D test identity keeps the reference device's values.
