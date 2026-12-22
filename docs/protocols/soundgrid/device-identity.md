# Device identity

A SoundGrid controller picks the I/O module that handles a device from two numbers in the firmware reply: **vendor**
and **device**. OpenStagebox contains two identities in one firmware image and selects one at power-on. The S16 target uses other identities: see [S16 target](#s16-target).

| | SD8 identity | IOX identity |
|---|---|---|
| Output selector | **A1-8** | **A17-24** |
| Vendor / device | 11 / 216 | 2 / 8 |
| Shown by LV1 as | Music Tribe > SD8 | DiGiGrid IOX |
| Needs the OpenStagebox driver | yes | no, LV1 uses its own IOX module |
| Channels announced | 8 in, 8 out | 12 in, 10 out |
| Gain | −2.5 to 45 dB in 2.5 dB steps | 0 to 59.5 dB in LV1; rounded to 2.5 dB, limited to 45 dB |
| Control path | [property `0x53`](sd8-tunnel.md) | properties `0x09` and `0x0a` |
| Version announced | 1.1.1 | 1.17.26 |
| Third byte of the MAC address | `0x38` | `0x49` |

Definitions: [`identity.h`](../../../firmware/targets/sd8/fw/identity.h) and the tables at the top of
[`sg.c`](../../../firmware/targets/sd8/fw/sg.c). A third identity, the DiGiGrid D of WavesProtocol, exists for tests
only (`make fw IDENTITY=D`).

## Output selector

The rear AES50 output selector has no use on SoundGrid, so it selects the mode.

| Position | Mode |
|---|---|
| A1-8 | SD8 identity |
| A9-16 | reserved: the stagebox stays off the network and both port LEDs flash red three times, then pause |
| A17-24 | IOX identity |

The original controller chip reads the selector. The firmware waits until that value has been stable for one second,
then freezes the mode until the next power cycle. Nothing is sent on the network before. If the controller chip reports
nothing for 15 seconds, the stagebox stops in the error mode. A1-8 and A17-24 are **Verified** on hardware; A9-16 is
tested in simulation.

## MAC address

| Byte | Value |
|---|---|
| 0 | `0x02`: locally administered, individual address |
| 1 | `0x53` |
| 2 | `0x38` in SD8 mode, `0x49` in IOX mode |
| 3 to 5 | low 24 bits of the CRC-32 (Ethernet polynomial) of the 57-bit Device DNA of the FPGA, stored as 8 little-endian bytes |

Example form: `02:53:38:xx:xx:xx`.

- **One address per unit.** Several stageboxes can share a network. The Device DNA is a factory identifier of the FPGA;
  hashing it avoids relying on its internal structure.
- **One address per mode.** A controller remembers what it learned about an address. With two addresses, a stagebox
  that changes mode is a new device.
- **No fallback.** If the Device DNA cannot be read, the stagebox stops in the error mode instead of using a shared
  address.
- **Collisions.** 24 bits leave a small risk, below 1 in 300,000 for ten units. The firmware reports a frame that
  arrives with its own address, and the LED of port A alternates between green and red.

**Verified** on one unit: the address in use matches the calculation from its Device DNA.

## What is known and what is inferred

| Item | Status |
|---|---|
| The vendor/device pair selects the module | **External**, then **Verified** with both identities |
| Vendor 11 is the one under which LV1 lists Music Tribe products | **Verified** by observation |
| Device number 216 | chosen by this project because no known module uses it. **It is not allocated by Waves or Music Tribe**, and could collide with a future product |
| Announced version equal to the one in the driver package, so no update is proposed | **Verified** |
| Third byte of the second version field must not be 0 | **External** |
| Identity words 0, 1, 4, 5 and 8 | meaning **Unknown**; values follow the IOC of the same DiGiGrid family |
| IOX service list, presence name and property `0x0a` = 2 | **Inferred**, no IOX was available; accepted by LV1 |
| IOX hardware and controller versions returned to LV1 | **Inferred**; accepted by LV1 |

## IOX control path

With the IOX identity, the IOX module of LV1 sends its usual commands. The firmware understands the few it can apply
and returns the others unchanged.

Property `0x09` carries a 20-byte frame: `03`, command, eight pairs (`02`, data), `02`, checksum (8-bit sum of the
odd-position bytes).

| Command | Content | Firmware |
|---|---|---|
| `0x01` | board information | answers hardware 1, controller 1.1.8, protocol 1 |
| `0x40` | 48 V bit mask, bit 0 = input 1 | applied to inputs 1 to 8 |
| `0x45` | first data byte: channel from 0; second: 40 + 2 × gain in dB | applied, rounded to the nearest preamp step |
| others | settings without equivalent on the SD8 | returned unchanged, no effect |

Property `0x0a`: sub-command 1 returns the gateway version (2), and sub-command 4 returns the meters. The gateway
version must never change: LV1 reports an incompatible device otherwise. **Verified.**

Outputs: SD8 XLR 1 to 6 are IOX line outputs 1 to 6. XLR 7 and 8 are the left and right channels of IOX headphone 1.
IOX inputs 9 to 12 are silent.

## S16 target

The S16 target ([`firmware/targets/s16`](../../../firmware/targets/s16/README.md)) has two identities, chosen at
start-up from the [front panel](../../../firmware/targets/s16/README.md#choosing-the-mode): OUT +8 and OUT +16 off for
the S16 identity, OUT +16 for the STG-1608. OUT +8 and the SPLITTER modes are refused.

### S16 identity

| | S16 identity |
|---|---|
| Vendor / device | 11 / 217 |
| Needs the OpenStagebox driver | yes ("S16 Control") |
| Channels announced | 16 in, 8 out |
| Gain | -2.5 to 45 dB in 2.5 dB steps |
| Control path | property `0x53`, as on the [SD8](sd8-tunnel.md), with 16 channels: `s16-tunnel.md` in this folder |
| Version announced | 1.1.1 |
| Presence name | `S16 ` (with the trailing space) |
| Third byte of the MAC address | `0x36` |

**Simulated** only: no S16 has announced it, and LV1 has not met it. Device number 217 is chosen by this project, like
216 for the SD8, and is **not allocated by Waves or Music Tribe**. Any other property gets an empty reply.

### STG-1608 identity

The module of this identity ships with LV1. LV1 accepted it on one S16, with sound on the 16 inputs, gain and 48 V
(**Hardware**, with an earlier image that used it for the A1-8 range). What was not observed there is **Inferred** from
what the module expects.

| | STG-1608 identity |
|---|---|
| Front panel of the S16 | OUT +16 (output range A17-24 in `0x0E`) |
| Vendor / device | 14 / 2 |
| Shown by LV1 as | SoundStudio STG 1608 |
| Channels announced | 18 in (16 microphone inputs, AES left and right), 12 out (8 line outputs, headphone left and right, AES left and right) |
| Gain | 0 to 60 dB in 1 dB steps in LV1; rounded to the S16 steps (2.5 dB), limited to 45 dB |
| Control path | properties `0x33` (controller chip) and `0x34` (FPGA) |
| Version announced | 1.17.31, the version of the firmware file LV1 ships for this model |
| Presence name | `STG 1608 ` (with the trailing space) |
| Third byte of the MAC address | `0x47` |

Identity words 0, 1, 4, 5 and 8, the first version field and the presence name follow the IOX (**Inferred**). The
service list is the IOX one, with service 6.

Property `0x34`, sub-command in the flags field:

| Sub-command | Request | Firmware |
|---|---|---|
| 1 | no data | gateway version, u32 = 1. Any other value makes LV1 ask again or reject the device |
| 4 | 16 bytes | meters, 512 bytes: 16-byte header, then one u32 peak per channel, inputs 0-17, outputs from 18 (layout **Inferred**) |
| 6 | 16 bytes, clock fallback table | returned unchanged |
| 7 | 4 bytes, MIDI thru | returned unchanged |

Property `0x33` carries a 52-byte frame: `03`, command, 24 pairs (`02`, data), `02`, checksum (8-bit sum of the
odd-position bytes 1 to 49). LV1 checks the checksum; for every command except the reads (4, 5 and 6) it expects the
reply to be the request itself.

| Command | Content | Firmware |
|---|---|---|
| 5 | board information | hardware version 1 (data 0-3), controller version 48 (data 4-5, the version LV1 ships, so no update is proposed), protocol versions 1 and 1 (data 6 and 7; data 7 must be 1 or LV1 marks the device bad), rest 0 |
| 7 | gain: data 0 = hardware channel (inputs 1-16 are 8 to 23), data 1 = gain in dB | applied, then returned |
| 8 | 48 V: data 0 = hardware channel, data 1 = 1 for on | applied, then returned |
| others | headroom, temperature and so on | returned unchanged, no effect |

Outputs: S16 XLR 1 to 8 are STG line outputs 1 to 8. STG inputs 17 and 18 (AES) are silent; the headphone and AES
outputs are not played.
