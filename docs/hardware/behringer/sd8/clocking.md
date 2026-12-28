# SD8 revision A: clocking

Labels are defined in the [hardware overview](index.md). Simulation results are marked as such.

## Clock tree

```mermaid
flowchart LR
  OSC[16 MHz oscillator] --> CPU[16 MHz domain<br/>processor, controller bus]
  OSC --> DCM[DCM x25/4] --> ETH[100 MHz domain<br/>Ethernet MAC]
  ETH -- "/2" --> RMII[50 MHz RMII clocks]
  CPU --> NCO[Numeric oscillator<br/>rate + trim]
  NCO --> CNT[Sample counter]
  NCO -- word clock, P8 --> PLL[Audio PLL x512]
  OSC -- reference --> PLL
  PLL -- R9 --> TDM[Converter domain<br/>MCLK and BCLK = 256 x Fs]
```

The 16 MHz domain does not depend on the DCM. The converter domain runs at 22.5792 or 24.576 MHz (512 x Fs).

## RMII timing on port A

The FPGA makes the 50 MHz clock of the Ethernet PHY (LAN8720A) and samples what the PHY sends back. The FPGA tools do not
see this loop: "all constraints were met" says nothing about it.

Images up to firmware 1.1.1 have two weaknesses. The flip-flop of the clock was placed anywhere, because `KEEP` made ISE
ignore `IOB = TRUE`; and the inputs were sampled 15 ns after the internal clock edge, not 5 ns as the comments said. No
fault from this was seen on the SD8, and an early test gateware received 300,000 frames without error at each of the
four instants (**Verified** on one unit, for that build only). On a Behringer S16, whose target had the same
logic, one image with another placement received up to 7 damaged frames per second; the corrected one received none in 10
minutes (**Verified** on one S16).

| Point | Now |
|---|---|
| Clocks to both PHYs, `txen`, `txd` | `IOB = FORCE`: in the I/O block, or the build stops |
| Sampling instant, inside the FPGA | 5 ns (`RXPHASE = 1`, [`rmii_rx.v`](../../../../firmware/targets/sd8/rtl/eth/rmii_rx.v)) |
| Input delay of `rxd`, `crs_dv` | 1 instead of automatic |
| Check of each build | [`check_rmii.py`](../../../../toolchains/xilinx-ise/check_rmii.py): margins for the slowest and fastest FPGA |

The margins come from the ISE delays of the SD8 image itself and the LAN8720A data sheet, table 5.10: outputs valid 14 ns at
the latest after the clock edge and held for 3 ns; inputs needed 4 ns before the edge and 1.5 ns after. The board traces, 0
to 0.5 ns for both together, are **estimated**, not measured. No SD8 has run this logic yet (**Pending**).

JTAG register 0, normally `0x3`, changes the instant for a test; the change is lost at power-off. Keep bits 1:0 at 3.

| Register 0 | `0x000003` | `0x100003` | `0x200003` | `0x300003` |
|---|---|---|---|---|
| Instant | 5 ns, normal | 10 ns | 15 ns, the former one | 0 ns |

## Word clock and PLL

[`sample_clock.v`](../../../../firmware/targets/sd8/rtl/audio/sample_clock.v) is a phase accumulator clocked at 16
MHz. Its frequency is `rate + trim / 16384` Hz, a resolution of 0.0013 ppm at 48 kHz. It drives both the network
sample counter and the PLL input, so the two cannot drift apart.

| Property | Value | Status |
|---|---|---|
| PLL ratio | 512, configured by the original controller | **Verified** |
| Word clock jitter at the FPGA output | one 16 MHz period, 62.5 ns | by design |
| Jitter after the PLL | | **Unknown**, never measured |
| Settling after power-up | about 1 s before the measured rate is stable | **Verified** |

The FPGA forwards the controller's peripheral bus to the PLL while register `0x0B` is 0. At other times the PLL
control clock and data stay low.

[`pll_mon.v`](../../../../firmware/targets/sd8/rtl/audio/pll_mon.v) divides the PLL output by 512 and compares it with
the word clock. `sd8_read.py` shows the recovered rate and an edge difference. A constant difference between two reads
means that the PLL is locked.

## Master mode

`trim` is 0 and the 16 MHz oscillator is the network reference.

**Verified**: 48,000 Hz measured at each one-second reading over 18 s with a constant edge difference; audio of the
SD8 and of another SoundGrid device received together by the host; 44.1 and 48 kHz.

## Slave mode

The firmware follows the beacons of the elected master, 10 per second
([`servo.c`](../../../../firmware/targets/sd8/fw/servo.c)):

1. It compares the sample count in each beacon with the local counter.
2. Network delay can only reduce the measured difference, so it keeps the largest of the last 8 measurements.
3. A proportional-integral loop (0.2 rad/s, damping 1) adjusts `trim`, limited to +/-12 Hz (250 ppm at 48 kHz).
4. A jump of more than 64 samples is treated as a new master: the reference restarts and the frequency is kept.

The time base used to date audio packets is corrected separately, by a two-way exchange with the master once per
second after lock.

**Verified** with a hardware SoundGrid master: lock, trim stable near +2.4 ppm with isolated +/-9 ppm excursions, PLL
at 48,000 Hz, audio in the host without a rising error count, repeated changes between master and slave, and 44.1 kHz.
One earlier 44.1 kHz slave run had no audio and reported errors. It did not happen again and its cause is **Unknown**.

**Simulated**, RMS frequency residual after the first minute: 1.0 ppm without network jitter, 1.4 to 1.7 ppm with 20 us,
2.9 ppm with 50 us, 8.9 ppm with 200 us and 41 ppm with 1 ms. A software master with millisecond jitter is therefore
not expected to work as a clock source.

## Sample rates

| Rate | Clock and control | Audio |
|---|---|---|
| 44.1 and 48 kHz | yes | yes |
| 88.2 and 96 kHz | follows the network, word clock divided by 2 | **muted in both directions** |

Only 44.1 and 48 kHz are announced by default. The tested host still shows the stagebox as healthy, without audio, at
88.2 and 96 kHz (**Verified**).

## Unknown

- Audio performance of the recovered clock, and lock over several hours or with other master devices.
- How commercial SoundGrid devices recover their clock; the method above is our own.
