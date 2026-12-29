# SD8 revision A: converters, preamplifiers and 48 V

Labels are defined in the [hardware overview](index.md). Sources:
[`adda.v`](../../../../firmware/targets/sd8/rtl/audio/adda.v),
[`mcu_bus.v`](../../../../firmware/targets/sd8/rtl/mcu/mcu_bus.v),
[`top.v`](../../../../firmware/targets/sd8/rtl/top.v) and [`sg.c`](../../../../firmware/targets/sd8/fw/sg.c).

## Digital audio interface

| Property | Value | Status |
|---|---|---|
| Converter role | slave; the FPGA supplies MCLK, BCLK and FSYNC | **Verified** |
| Sample rates with audio | 44.1 and 48 kHz | **Verified** |
| MCLK and BCLK | 256 x Fs (12.288 MHz at 48 kHz), PLL output divided by 2 | **Verified** |
| Frame | TDM, 8 slots of 32 bits, 24-bit samples, MSB first, left-justified | **Verified** |
| FSYNC | high for one BCLK at the start of the frame | **Verified** |
| First data bit | one BCLK after the rising edge of FSYNC | **Verified**, **External** |
| DAC data and FSYNC | change on the falling edge of BCLK | **Verified** |
| ADC sampling point | middle of the bit cell | **Verified** by measurement, see below |

The frame format worked at the first attempt. Alternatives (no one-bit delay, sampling at the end of the bit cell,
MCLK at 512 x Fs) remain selectable over JTAG for diagnosis.

Until 2026-12-20 the ADC was sampled at the end of the bit cell, just before the next falling edge. Audio passed, but
some bits were misread depending on the signal: low-level sines came out stepped, with mostly even harmonics. With
pink noise from an analyser through input 5 and output 1, the mean coherence from 100 Hz to 10 kHz was 0.70 when
sampling at the end of the cell and 0.99 in the middle, repeated in both directions on one unit (**Verified**). The
output side was clean with a digital square wave sent straight to the DAC. Images built before this change have the
fault.

### Channel order

| Connector | TDM slot | Status |
|---|---|---|
| Inputs 1, 2, 7, 8 | 1, 2, 7, 8 | **Verified** with a signal |
| Inputs 3 to 6 | 3 to 6 | noise floor **Verified**, order **Inferred** |
| Outputs 1 and 8 | 1 and 8 | **Verified** at the XLR |
| Outputs 2 to 7 | 2 to 7 | digital level **Verified**, XLR order **Inferred** |

All inputs arrive on ball A6. Inputs 7 and 8 also accept high-impedance sources. No control for this exists in the
shift chain, so the selection is thought to be wired (**Inferred**).

## Control path

The original controller configures the converters and the preamplifiers on its peripheral bus. The FPGA routes that
bus according to register `0x0B`, which the controller writes first (**Verified** by recording the bus):

| `0x0B` | Destination | Traffic seen at start-up |
|---|---|---|
| 0 | audio PLL | see [Clocking](clocking.md) |
| 1 | preamplifier chain | 9 bytes in one selection |
| 2 | ADC | register `0x01` = `0x8B`: TDM, slave, undivided MCLK (meaning: **External**) |
| 3 | DAC | register `0x03` = `0xC0`: TDM, single speed (meaning: **External**), plus power-down and release |

Two other short frames sent with `0x0B` = 3 are passed through. Their purpose is **Unknown**.

Register `0x0E`, written by the controller, carries two bits used here:

| Bit | Use in the gateware | Status |
|---|---|---|
| 28 | releases the converter reset (N3) | **Inferred**, works |
| 27 | allows the preamplifier outputs (L2 low) | **Inferred**, works |

The controller unmutes the analogue outputs by itself, roughly one second after the FPGA reports normal operation
(**Inferred**). The firmware withdraws that report for 300 ms at each sample-rate change, and the gateware withdraws
it when the TDM clock stops.

## Preamplifiers

Each channel has 8 gain bits and one 48 V bit, 72 bits in total, in a shift chain shared with the converter control
lines (**Verified**: 72 bits sent, gain and 48 V respond). Two consequences:

1. The shift registers power up in a random state, so L2 must stay high until a valid word has been latched.
2. Converter control traffic leaves meaningless bits in the chain. They must never be latched.

The FPGA therefore stores what the controller sends and checks it. Only when `0x0B` has been written to 1 **and** the
selection contains exactly 72 clock edges does it re-send the 72 bits itself and pulse the latch. The outputs are
enabled after the first valid latch and bit 27 of `0x0E`. A test build (`SANS_PRE` parameter in `top.v`) keeps them
off permanently; see [Build and test](../../../developer/firmware-build-and-test.md).

### Gain

| Property | Value | Status |
|---|---|---|
| Steps | 0 to 19, step n = -2.5 + 2.5 n dB | scale **Inferred**, see below |
| Range | -2.5 to +45 dB | **Inferred** |
| 0 dB to 10 dB (step 1 to 5) | +10.1 dB | **Verified** by loopback |
| 20 dB requested | step 9 sent to the relays | **Verified**; accuracy above 10 dB **Unknown** |
| Absolute gain | an output at -20 dBFS reads -12.1 dBFS on an input at 0 dB | **Verified** on one channel |
| Requests above 45 dB | limited to step 19, no digital make-up gain | by design |

With nothing connected and 0 dB gain, inputs 1 to 4 and 6 read -91 to -92 dBFS peak and input 5 read -73 dBFS
(**Verified**, one run; the cause of the difference is **Unknown**).

### 48 V

| Property | Status |
|---|---|
| About 48 V on input 1 when enabled from the host | **Verified** with a multimeter |
| Off at start-up until a host asks for it | by design in the firmware |
| The controller raises the channels one at a time, about 100 ms apart | **Inferred** |
| Discharge time after switching off | **Unknown** |

> **Warning.** Disconnect any loopback cable before enabling 48 V. The voltage would be applied to the stagebox's own
> output stage. Do not assume an input is discharged immediately after switching off.

## How gain and 48 V reach the controller

The controller expects preamplifier settings in a mailbox that its original FPGA image fills from the AES50 link of
port A. The gateware emulates that mailbox (**Verified**):

| FPGA register | Access | Content |
|---|---|---|
| `0x42000` + i | read | word i of the message, i = 0 to 14 |
| `0x43002` | read | bit 0: a message is waiting |
| `0x43002` | write 1 | message consumed |

| Word | Content |
|---|---|
| 0 | type 1 (bits 7:0), length 15 (bits 15:8), check value (bits 31:16) |
| 1 | four-character sender identifier |
| 2 to 14 | one byte per channel, channel 1 in the low byte of word 2: bits 6:0 gain step, bit 7 48 V |

The check value is computed in `sg_preamp_msg()`. Each message replaces the settings of all channels, so the firmware
always sends all eight. The controller polls the mailbox **only while port A is reported as linked**: the network must
be on port A for gain and 48 V to work.
