# Firmware architecture (SD8)

The SD8 target is one FPGA image that contains the gateware and the program of a small soft processor. Sources are in
[`firmware/targets/sd8`](../../firmware/targets/sd8/README.md). Claims are labelled **Verified** (run on a real SD8
revision A), **Simulated**, **Inferred** or **Unknown**.

## Principles

- The original controller firmware (3.1) is kept. The gateware answers it as it expects, and it keeps driving the
  LEDs, the PLL set-up, the converters and the preamplifiers.
- Audio is handled entirely in logic. The processor only configures it.
- The control plane is portable C, without hardware access, and is compared on the host with a reference model.
- SoundGrid runs on **port A** only, 100 Mb/s. Port B gets a clock and a link; nothing is sent or received on it.

## Gateware

```mermaid
flowchart TB
  PHY[PHY port A] --> RXQ[eth_rxq<br/>control frames] --> SOC
  PHY --> AUD[audio<br/>streams, jitter buffer, meters]
  SOC[soc<br/>RV32I, ROM, RAM, registers] --> TXQ[eth_txq] --> PHY
  SOC -- configuration --> AUD
  AUD --> PHY
  AUD <--> ADDA[adda<br/>TDM link] <--> CONV[Converters]
  SOC -- rate, trim --> SC[sample_clock] --> PLL[Audio PLL] --> ADDA
  PLL --> MON[pll_mon] --> SOC
  MCU[Original controller] <--> BUS[mcu_bus] <--> SOC
  BUS -- routed control, preamp chain --> CONV
  MDIO[mdio_poll] --> SOC
  DNA[dna] --> SOC
  JTAG[JTAG USER1 / USER2] <--> SOC
```

| Block | File | Role |
|---|---|---|
| Top level | [`rtl/top.v`](../../firmware/targets/sd8/rtl/top.v) | clocks, resets, I/O, bus routing, JTAG chains |
| Receive queue | [`rtl/eth/eth_rxq.v`](../../firmware/targets/sd8/rtl/eth/eth_rxq.v) | CRC check, filtering of SoundGrid control frames, 16 slots of 1 KB, arrival time |
| Transmit queue | [`rtl/eth/eth_txq.v`](../../firmware/targets/sd8/rtl/eth/eth_txq.v) | one frame from the processor, padding and FCS |
| PHY polling | [`rtl/eth/mdio_poll.v`](../../firmware/targets/sd8/rtl/eth/mdio_poll.v) | link state of both ports |
| Processor | [`rtl/cpu/rv32i.v`](../../firmware/targets/sd8/rtl/cpu/rv32i.v) | multi-cycle RV32I, 16 MHz, no interrupts |
| System | [`rtl/soc.v`](../../firmware/targets/sd8/rtl/soc.v) | memories, registers, time, 1024-character console |
| Audio | [`rtl/audio/audio.v`](../../firmware/targets/sd8/rtl/audio/audio.v) | packet reception and transmission, float conversion, peak meters |
| Converters | [`rtl/audio/adda.v`](../../firmware/targets/sd8/rtl/audio/adda.v) | 8 x 8 TDM link |
| Clock | [`sample_clock.v`](../../firmware/targets/sd8/rtl/audio/sample_clock.v), [`pll_mon.v`](../../firmware/targets/sd8/rtl/audio/pll_mon.v) | word clock and PLL measurement |
| Controller bus | [`rtl/mcu/mcu_bus.v`](../../firmware/targets/sd8/rtl/mcu/mcu_bus.v) | register slave, mailbox, preamplifier latch |
| Serial log | [`rtl/mcu/uart_log.v`](../../firmware/targets/sd8/rtl/mcu/uart_log.v) | records the controller console |
| Device DNA | [`rtl/dna.v`](../../firmware/targets/sd8/rtl/dna.v) | reads the FPGA's 57-bit identifier at start-up |

### Audio block

Limits: the audio block can transmit 4 streams and receive 4, each of up to 8 channels. The firmware announces and
accepts 2 each way (`SG_MAX_TX`, `SG_MAX_RX` in `fw/sg.h`), the configuration tried on hardware; a test image can set
other values with `FWDEFS="-DSG_MAX_TX=4 -DSG_MAX_RX=4"`. Each stream has 8, 16 or 32 samples per packet,
set per stream in register 18 of the audio block. One rule in `fw/sg.c` decides which streams of a configuration are
programmed, and the same rule gives the per-stream results of `stream.set_config`. The transmit buffer keeps the last
64 samples of each input. Every 8 samples, each active stream whose packet is complete is sent; a round that comes
while the previous one is still sending waits for it. 4 packets of 8 channels and 32 samples take about 350 us at
100 Mb/s. Received samples are placed in the jitter buffer by their timestamp: 48 samples of playback delay, 80 when a
received stream has 32 samples per packet. An output that receives nothing for 255 samples is muted. The CRC of an
audio packet is not checked before its samples are stored.

### Controller bus

A register frame has 33 bits while `sel0_n` is low: one type bit (1 address, 0 data), then 32 bits, MSB first, taken
on the rising clock edge. Bit 31 of an address requests a read. The slave oversamples at 16 MHz.

| Register | Gateware behaviour |
|---|---|
| `0x0B` | stored; selects the destination of the peripheral bus |
| `0x0E` | stored; output selector in bits 15:14, converter reset and preamplifier enable |
| `0x0F` | bit 31 normal operation, bits 3:0 LED state |
| `0x10` | constant `0x80020000`, the version the original controller requires |
| `0x42000`+, `0x43002` | preamplifier mailbox, see [Converters](../hardware/behringer/sd8/audio-converters-and-preamps.md) |
| others | read as 0, writes ignored |

## Memory map of the processor

| Address | Content |
|---|---|
| `0x00000000` | ROM, 20 KB, program and constants, block RAM initialised by the FPGA image |
| `0x00010000` | RAM, 8 KB, zero at start-up; at least 2 KB of stack enforced by the linker script |
| `0x80000000` | registers |
| `0x80000080` | audio block registers |
| `0x80010000` | received frame, read only |
| `0x80020000` | frame to send, write only |
| `0x80030000` | controller mailbox, 16 words, write only |
| `0x80030040` | 8 test registers written over JTAG, read only |

Offsets are in [`fw/hal.h`](../../firmware/targets/sd8/fw/hal.h), which must stay consistent with `soc.v`. RAM is not
loaded at start-up, so the linker rejects variables with a non-zero initial value. Changing the program requires a new
FPGA image.

## Firmware modules

- `main.c`: single loop (receive, control plane, periodic work, LEDs, preamplifier messages).
- `sg.c`, `identity.h`: SoundGrid control plane, audio configuration, driver tunnel, identities; no direct I/O.
- `audio.c`: when and how the audio block is reprogrammed, including the configuration switch; no direct I/O.
- `servo.c`: clock tracking, see [Clocking](../hardware/behringer/sd8/clocking.md).
- `mode.c`, `led.c`: operating mode and MAC address, LED patterns.
- `hal.h`, `util.c`: register definitions, small library.

Firmware update requests arriving from the network are refused. Images are programmed over USB only.

## Operating modes

The 3-position output selector on the rear panel has no function for SoundGrid audio. The firmware uses it to choose
the mode, after the controller has reported a position that stays stable for one second.

| Selector | Mode | Status |
|---|---|---|
| A1-8 | **SD8**: own identity, 8 x 8 channels, needs the OpenStagebox LV1 driver | **Verified** |
| A9-16 | reserved: error, no network activity | **Simulated** |
| A17-24 | **IOX**: compatible with the DiGiGrid IOX driver already present in the host | **Verified** |

- The mode is fixed until the next power-up. Later changes only add a console line.
- Nothing is sent on the network before the choice.
- No report from the controller within 15 s, or an unreadable Device DNA, also gives the error mode.

In IOX mode the host sees the channel layout of that device. SD8 outputs 7 and 8 follow its headphone 1 left and
right, and gains above 45 dB are limited to 45 dB.

SD8 mode uses the vendor and device numbers 11 and 216. This pair was chosen by the project and is **not** assigned by
Waves or by the manufacturer.

### MAC address

The address is locally administered, for example `02:53:38:xx:xx:xx` in SD8 mode and `02:53:49:xx:xx:xx` in IOX mode.
The last three bytes are the low 24 bits of a CRC-32 over the Device DNA. They are stable for one unit, but a
collision between two units is possible, if unlikely. The firmware reports frames that carry its own address.

## LED patterns

The controller lights the port LEDs from register `0x0F`, which it reads about every 100 ms. Each port can be green,
blinking red or off; a steady red is not available.

| Priority | State | Port A | Port B |
|---|---|---|---|
| 1 | device error | three red bursts, pause | same |
| 2 | identify | green, alternating with B | green, alternating with A |
| 3 | no Ethernet link | blinking red | off |
| 4 | linked, with a fault (clock not locked, lost frames, address conflict) | green and red alternating | not used |
| 5 | linked, not attached to a host | green, short red flash every 2 s | same, always while linked |
| 6 | attached, clock valid | steady green | not used |

Green with a link, blinking red without one, and identify were seen on hardware (**Verified**). The other patterns are
**Simulated**. If the converter clock is missing, the controller turns every LED off. A real loss of link on port A
always overrides the firmware, because the preamplifier mailbox depends on it.

## Resources and timing

ISE 14.7, XC3S1400A-4, dual-identity image, version 1.1.2 (build ba6783a, not tried on hardware):

| Resource | Use |
|---|---|
| Slices | 6,139 of 11,264 (54 %) |
| LUTs | 8,972 (39 %) |
| Block RAMs | 30 of 32 |
| Program | 20,094 of 20,480 bytes |
| Slack, 100 MHz | 0.061 ns, constraints met |
| Slack, converter domain (50 MHz constraint) | 5.1 ns |
| Ethernet port A, computed | receive: setup 0.77 and 7.80 ns, hold 6.80 and 0.47 ns (slowest and fastest FPGA); transmit: 6 ns or more; see [clocking](../hardware/behringer/sd8/clocking.md#rmii-timing-on-port-a) |
| Image | 592,312 bytes, 290 pages; see [Flash memory](../hardware/behringer/sd8/flash-memory.md) |

The critical resource is timing in the 100 MHz domain. Any change there needs a new timing check; another
place-and-route cost table sometimes recovers margin.

## Known limits

- Audio at 44.1 and 48 kHz only.
- After a host disappears without releasing the device, the stagebox must be power-cycled (**Inferred** from the code).
- A few control frames were lost once with two devices on the network. Long unattended runs remain to be done.
