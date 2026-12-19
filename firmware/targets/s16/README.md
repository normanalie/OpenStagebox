# OpenStagebox firmware for the Behringer S16 (bring-up, not validated)

> [!WARNING]
> **Never loaded on a real S16.** Everything below is **Simulated** or compiled only. This is the first bring-up
> step ("network only"), not a usable firmware. Do not write it to the S16's flash.

FPGA image for the S16 revision with a Xilinx XC3S1400A-4FT256 (the same FPGA as the SD8 revision A). The S16's
original controller (firmware 3.1) stays in place, as on the SD8: the gateware answers its register bus, and the
controller keeps driving the front panel, the audio PLL, the converter boards and the preamplifiers. This target was
copied from [`../sd8`](../sd8/README.md). No module is shared between the two targets yet
([adding a stagebox](../../../docs/developer/adding-a-stagebox.md)).

## Hardware facts used here

Labels as in the [SD8 hardware overview](../../../docs/hardware/behringer/sd8/index.md): **Verified** (seen on a
real S16), **Inferred**, **Unknown**.

| Fact | Status |
|---|---|
| Same balls as the SD8 for both Ethernet PHYs, the 16 MHz clock, the audio PLL and its configuration port, the controller register bus and console | Inferred (board wiring and original image) |
| The controller expects `0x80030002` in register `0x10` (`0x80020000` on the SD8) | Inferred |
| The controller writes `0x0B = 2` before talking to the PLL on its peripheral bus (0 on the SD8); nothing else is on that bus | Inferred |
| With the PLL programmed by the controller for internal 48 kHz, its output (R9) is 49.152 MHz, 1024 x Fs; the converters then need BCLK = MCLK = R9 / 4 | Verified |
| In its slave modes the controller sends the same PLL bytes as the SD8 (x512 of the word clock, so R9 = 512 x Fs) | Inferred, R9 never measured in that mode |
| The controller talks to the input and output boards over a 38,400 baud serial line (P11); copying it unchanged to C6 (input boards) and L2 (output board) is enough for the boards | Verified |
| Input boards acknowledge on A7; L1 is driven by a gate on the output board and must **never** be an FPGA output | Verified (A7), from wiring (L1) |
| ADC line B6 carries IN 1-8, A6 carries IN 9-16; IN 1 is in TDM slot 7, IN 8 in slot 0 | Verified |
| C7 and N3 are reset lines of the boards' microcontrollers, held high by the original image while running | Verified (level), Inferred (function) |
| E4, N4, R2: role unknown | Unknown, left as inputs |

## What this image does

| Function | Balls | Behaviour |
|---|---|---|
| Ethernet, SoundGrid on port A | as on the SD8 | unchanged from the SD8 target |
| Controller register bus | R14, P10, R5, T4; T14 | as on the SD8, version `0x80030002`; no preamplifier shift chain |
| PLL configuration port | P9, T10, T7 | connected to the controller only while SEL1 is active **and** `0x0B = 2`; otherwise CS high, clock and data low |
| Word clock to the PLL | P8 | as on the SD8 |
| Converter clocks | C4, A5, C5 (ADC); K3, K1, L3 (DAC) | MCLK = BCLK = 256 x Fs, one BCLK-wide FS per 256 BCLK; each set from its own IOB flip-flops |
| PLL ratio | | measured continuously against the word clock: BCLK = R9 / 4 at 1024 x Fs, R9 / 2 at 512 x Fs (JTAG register 0 bits 6:5 can force it) |
| ADC data | B6 (input, pull-down) | 8 inputs, IN 1-8, slots put back in input order. A6 is not read yet |
| DAC data | M3 | 8 outputs, slot k = output k + 1 (**order not verified** on an S16) |
| Serial line to the boards | P11 in; C6, L2 out | combinational copy, logged (256 bytes) and readable over JTAG |
| Board returns | A7, L1 in, pull-up; T12 out | `A7 AND L1` sent back to the controller, which does not listen to it |
| Board resets | C7 (16 mA), N3 (12 mA) | follow bit 28 of register `0x0E`, set by the controller 250 ms before its board initialisation frames; low before that |
| Everything else | | input with pull-down (BitGen `UnusedPin:Pulldown`) |

The processor program is the SD8 target's, unchanged: same network identities (SD8 or DiGiGrid IOX, chosen from bits
15:14 of register `0x0E`), 8 x 8 channels, same gain messages to the controller. The S16 has 16 preamplifiers; only
the first 8 can be set from the host.

The JTAG status chain (USER1) is 15,360 bits long. Its first 13,312 bits have the layout of the SD8 target, so
`tools/diagnostics/sd8_read.py` reads them, except bit 45, which is the PLL ratio in use (1 = R9 / 4) instead of the
preamplifier output enable. The last 2,048 bits are the P11 log.

### The PLL ratio question

The controller programs the PLL itself. In its internal clock modes the PLL synthesises 1024 x Fs from the 16 MHz
reference and ignores the word clock, so the converters cannot follow a network clock master. In its slave modes it
should multiply the FPGA's word clock by 512, as on the SD8, which is what OpenStagebox needs for clock slave
operation. Which front panel clock setting gives which mode, and what R9 is in the slave modes, are **Unknown**:
this is why the divider is chosen by measurement rather than fixed.

## Not done in this step

- 16 inputs: second ADC line A6, a 16-channel audio block and an S16 identity (16 x 8). The `IDENTITY=IONIC16`
  build option is reserved and stops the build until that identity is defined.
- Preamplifier messages for inputs 9 to 16.
- Headphone, ADAT, meter display outputs; reading the boards' acknowledgements in the firmware.
- Manager and USB programming: no update file is produced for the S16, and the Manager does not accept it.
- A local front-panel gain change is overwritten by the next message from the host.

## Commands

From the repository root:

```sh
make -C firmware/targets/s16 test                  # no hardware, no ISE
make -C firmware/targets/s16 fw                    # processor program only
ISE_HOST=user@build-host make firmware DEVICE=s16  # FPGA image and SVF, needs ISE 14.7
```

`make firmware DEVICE=s16` uses [`build_s16_remote.sh`](../../../toolchains/xilinx-ise/build_s16_remote.sh). Its
work folder defaults to `C:\openstagebox\s16`; set `ISE_DIR` if `local.env` names the SD8 folder. The bitstream
starts on the JTAG clock and is meant for **volatile JTAG loading only**.

| Test | What it checks (**Simulated**) |
|---|---|
| `test-adda` | PLL at 1024 x Fs then 512 x Fs: ratio detected, 48 frames per ms, MCLK = BCLK, ADC and DAC clocks identical, ADC and DAC data, mid-slot reading, forced ratio |
| `test-mcu` | version `0x80030002`, mailbox, `0x0E` and `0x0F`, PLL bytes only with `0x0B = 2` |
| `test-top` | whole image with the real program; in every scenario: version read by a simulated controller, PLL routing on the real pins, P11 copied to C6 and L2 and logged over JTAG, A7 and L1 to T12, board resets released by bit 28, 48 kHz TDM frames with a PLL at 1024 x Fs (and 512 x Fs in `sd8-512`) |
| others | identical to the SD8 target: control plane, processor, Ethernet, audio block |

## Proposed first test on the S16

Only with the owner's explicit agreement, given for this load. Nothing is written to the flash: switching the S16
off brings the original image back.

1. Preparation: S16 off, **both board ribbon cables disconnected** (input boards and output board), nothing
   connected to the outputs, no phantom power. Network port A connected to a switch with a SoundGrid host.
   JTAG adapter on the FPGA JTAG header, at 100 kHz.
2. Power the S16 on normally (not in update mode); wait until the front panel is running.
3. Load `top.svf` into the FPGA over JTAG (volatile configuration). The FPGA is unconfigured during the transfer:
   PHY reset, PLL port and converter clocks float for that time.
4. Read the status with `tools/diagnostics/sd8_read.py`. Expected: signature, DCM locked, processor running, link
   on port A, controller frames counted with 0 malformed, last read of `0x10` returning `0x80030002`, `0x0B = 2`, a
   mode chosen from `0x0E`, PLL frequency (bit 45: 1 if R9 is at 1024 x Fs, the reported "PLL" value is then twice
   the sample rate), TDM frames counted, the P11 log holding the controller's board frames.
5. With the S16 on its internal clock: the host sees the device (SD8 or IOX identity, depending on the front panel
   mode); clock master only.
6. Change the S16's clock setting to each of its other values, one at a time, and read the status again (PLL
   frequency, bit 45, `0x0E`). This answers the open question above before any clock slave test.
7. Switch the S16 off. Write a report with the exact `.svf` SHA-256, the status reads and what was seen.

Connecting the boards, audio, gain and 48 V are later steps, each with its own test plan.

## Safety

- L1 and A7 are inputs in this image. Never load the SD8 image on an S16: it drives L1 against the output board.
- The original controller keeps running during the JTAG load. Its register bus shares lines with the configuration
  flash; a conflict on these lines during the load cannot be ruled out.
- Phantom power can be switched by the controller from the front panel. Keep inputs disconnected.
