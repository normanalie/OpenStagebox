# Device identity

A SoundGrid controller picks the I/O module that handles a device from two numbers in the firmware reply: **vendor**
and **device**. OpenStagebox contains two identities in one firmware image and selects one at power-on.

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
