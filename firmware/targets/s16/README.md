# OpenStagebox firmware for the Behringer S16 (experimental)

> [!WARNING]
> **Tried on one S16 only.** The released image (`openstagebox-s16-1.1.1.bit`, sources of commit a5c5526) was written to its
> flash memory over USB on 2026-12-29: it starts from there, LV1 finds it with its "S16 Control" driver, and it reads the 16 gains and
> the 48 V that the S16 had kept. The same placed and routed design, loaded over JTAG, was measured through LV1 at 48 kHz on IN 1,
> IN 9, OUT 1 and OUT 8 with gains from -2.5 to 45 dB (**Hardware**). All 16 inputs were heard in order, and the STG-1608 mode was
> used, with earlier images only. The other outputs were not checked one by one.

FPGA image for the S16 revision with a Xilinx XC3S1400A-4FT256 (the same FPGA as the SD8 revision A). The S16's
original controller (firmware 3.1) stays in place, as on the SD8: the gateware answers its register bus, and the
controller keeps driving the front panel, the audio PLL, the converter boards and the preamplifiers. This target was
copied from [`../sd8`](../sd8/README.md). No module is shared between the two targets yet
([adding a stagebox](../../../docs/developer/adding-a-stagebox.md)).

## Choosing the mode

The S16 has no output selector. On its front panel, hold **CONFIG** and turn **SELECT/ADJUST**: the OUT +8 and OUT +16
LEDs show the output range, which the original controller writes in register `0x0E` like the SD8's selector.

| Front panel | Bits 15:14 of `0x0E` | Mode |
|---|---|---|
| OUT +8 and OUT +16 off (standard, or SN MASTER) | 0 | **S16** identity, needs the LV1 driver |
| **OUT +16** alone | 2 | **STG-1608** identity, no driver to install |
| **OUT +8** alone | 1 | refused: no network activity, both port LEDs flash red |
| any SPLITTER mode (including those that also light OUT +8 or OUT +16) | 0, with bits 10:8 not 0 | refused, in the same way |

The values were read on a S16 while its owner went through every mode (**Hardware**); the choice made from them is
**Hardware** for the S16 and STG-1608 modes, at 48 kHz, and **Simulated** for the refusals. The mode is read once, after the value
has been stable for one second, then kept until the next start: set the front panel, then switch the S16 off and on.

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
| ADC line B6 carries IN 1-8, A6 carries IN 9-16; IN 1 is in TDM slot 7, IN 8 in slot 0 | Verified (B6); A6 Inferred, same layout assumed (IN 9 in slot 7) |
| The controller takes 16 gain bytes in the type 1 message (bits 6:0 step 0-19, bit 7 = 48 V), input 1 first | Inferred; the first 8 Verified |
| C7 and N3 are reset lines of the boards' microcontrollers, held high by the original image while running | Verified (level), Inferred (function) |
| The front-panel level meter is a bar of 8 LEDs behind one 74HC595 driven by the FPGA only: A4 data, B4 shift clock, A3 latch; Q0 = CLIP, Q1 = -3, Q2 = -6, Q3 = -9, Q4 = -12, Q5 = -18, Q6 = -30, Q7 = SIG; its output enable is already active | Inferred (board wiring and original image); LED polarity and order **Measured** on a S16 (forced patterns) |
| The controller writes the input selected on the front panel in bits 24:18 of register `0x0E` (0-15 = IN 1-16, 16 and above = AES50 channels) and sets bit 17 in headphone pair mode | Inferred; `0xFA000000` with IN 1 selected Verified |
| When it starts, the controller sends the gain of all 16 inputs to the boards, then switches on the 48 V it remembers, one input every 100 ms; later it sends only what changes | Inferred (its behaviour); one frame per change Verified |
| R11 is the input of the controller's debug console (its output is T11). It goes only to the controller and to a debug connector; the console can print a part of the controller's memory | Inferred (board wiring, controller behaviour). Driven on one S16, answer read (**Hardware**, 2026-12-28); seen low when free |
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
| ADC data | B6, A6 (inputs, pull-down) | 16 inputs: B6 = IN 1-8, A6 = IN 9-16, slots put back in input order (input k of a line = slot 7 - k) |
| DAC data | M3 | 8 outputs, OUT 1 in slot 7 and OUT 8 in slot 0, like the inputs (seen on an S16) |
| Serial line to the boards | P11 in; C6, L2 out | combinational copy, logged (256 bytes) and readable over JTAG |
| Controller console | T11 in; R11 out (2 mA) | T11 logged; R11 idle high, sends one read-only question when the settings are not known otherwise |
| Board returns | A7, L1 in, pull-up; T12 out | `A7 AND L1` sent back to the controller, which does not listen to it |
| Front-panel meter | A4, B4, A3 out | one byte to the 74HC595 every 1 ms, computed by the processor; see [Front-panel meter](#front-panel-meter) |
| Board resets | C7 (16 mA), N3 (12 mA) | follow bit 28 of register `0x0E`, set by the controller 250 ms before its board initialisation frames; low before that |
| Everything else | | input with pull-down (BitGen `UnusedPin:Pulldown`) |

The processor program started as the SD8 target's. Differences:

- **Identities**: the S16 itself (vendor 11, device 217, 16 inputs and 8 outputs, property `0x53`), which needs the
  "S16 Control" LV1 driver, or a SoundStudio **STG-1608** (vendor 14, device 2, 18 inputs and 12 outputs), whose module
  ships with LV1. The IOX identity of the SD8 is not in this image: the STG-1608 gives 16 inputs instead of 12 and
  there is no room for a third one. See [Choosing the mode](#choosing-the-mode).
- **16 preamplifiers**: gain and 48 V for IN 1-16 in the type 1 message. With the S16 identity LV1 sends the step
  itself. STG gain arrives in dB (0 to 60) and is
  rounded to the nearest step of the S16 (-2.5 to 45 dB in 2.5 dB steps), limited to 45 dB.
- **Audio**: 16 inputs, 8 outputs, and nothing else announced with the S16 identity; 2 streams each way announced, up to 18 channels per transmitted stream and 16
  per received stream (see [Stream limits](#stream-limits)). STG inputs 17-18 (AES) are silent; STG outputs 1-8 are
  XLR 1-8; headphone (outputs 9-10) and AES (11-12) are announced but not played (see below).
- **Front-panel meter**: the bar shows the peak of the input selected on the front panel (see below).
- **Clock stream**: as clock master, the controller asks for a transmitted stream with no channel towards its
  server. It is accepted and sent as header-only packets padded to 60 bytes, at sample rate / packet size.

### Stream limits

LV1 fills each stream up to the Ethernet payload: with IN 1-16 patched to the server at 32 samples per packet it
sent two transmitted streams, 11 channels (inputs 0 to 10, 48 + 11 x 32 x 4 = 1,456 bytes) and 1 channel (input 11)
(**Verified** on a S16, 2026-12-19, with the earlier rule of 8 channels per stream, which refused the first one: IN 9-16
had no sound and the server showed an error). At 16 samples it can put up to 22 channels in a stream, at 8 up to 45.

| Direction | Accepted (`fw/sg.c`, `tx_accepted`, `rx_accepted`) |
|---|---|
| Transmitted | 2 streams (`SG_MAX_TX`); the first two accepted take up to 18 channels each (`SG_MAX_CH`), a third or fourth (test images only) up to 8; 0 channels = clock stream |
| Received | 2 streams (`SG_MAX_RX`), up to 16 channels each (`SG_MAX_RX_CH`, positions of the reception map); only the channels routed to STG outputs 1-8 reach the DAC |
| Both | 8, 16 or 32 samples per packet, and 48 + 4 x channels x samples <= 1,500 bytes (`SG_MTU`): 11 channels at 32, 18 at 16 or 8 |

Any other stream gets `0x27` in the reply to `stream.set_config` and is not programmed. Examples: 11 + 1 or 11 + 7
channels at 32 samples, 16 + 2 or 18 + 18 at 16 are accepted; 12 channels at 32 (1,584 bytes), or 19 channels at any
size, are refused. How LV1 splits 18 inputs at 8 or 16 samples (one stream of 18, or more) is **Unknown**; any split
into two streams of at most 18 channels is accepted.

Channel codes of the transmitted streams in the audio block (5 bits: 0-15 input, 16 silent; `rtl/audio/audio.v`):

| Register | Content |
|---|---|
| 8 to 11 | stream 0 to 3: bit 4 on, channel count in bits 5 and 3:0 (bit 5 = 16) |
| 14 to 17 | channels 0-7 of streams 0 to 3, bits 3:0 of each code |
| 19 | bit 4 of the codes of channels 0-7, 8 bits per stream |
| 20, 21 | channels 8-15 of streams 0 and 1, bits 3:0 |
| 22 | bit 4 of channels 8-15: bits 7:0 stream 0, 15:8 stream 1 |
| 23 | channels 16 and 17, full codes: bits 4:0 and 9:5 stream 0, 14:10 and 19:15 stream 1 |

Streams 2 and 3 have no channels 8 and above (silent). At 48 kHz, the two largest packets of one round (11 + 7
channels at 32 samples, 2,448 bytes with preamble and gap) take about 196 us on the wire, under the 667 us after which
the transmit buffer overwrites their first sample. Received packets up to 16 channels are stored without a size check.

The JTAG status chain (USER1) is 15,360 bits long. Its first 13,312 bits have the layout of the SD8 target, so
`tools/diagnostics/sd8_read.py` reads them, except bit 45, which is the PLL ratio in use (1 = R9 / 4) instead of the
preamplifier output enable. The last 2,048 bits are the P11 log.

### Ethernet timing of port A

An earlier image (commit 7f34c34) received damaged frames because the clock to the PHY depended on the placement. The clocks and
the transmitted signals are now forced into the I/O blocks, the sampling instant is 5 ns, and each build is checked. JTAG
register 0 bits 21:20 change the instant and bit 22 releases ball R11, for tests only. Details and test plan:
[RMII timing](../../../docs/hardware/behringer/s16-rmii-timing.md).

### The PLL ratio question

The controller programs the PLL itself. In its internal clock modes the PLL synthesises 1024 x Fs from the 16 MHz
reference and ignores the word clock, so the converters cannot follow a network clock master. In its slave modes it
should multiply the FPGA's word clock by 512, as on the SD8, which is what OpenStagebox needs for clock slave
operation. Which front panel clock setting gives which mode, and what R9 is in the slave modes, are **Unknown**:
this is why the divider is chosen by measurement rather than fixed.

## Gains and 48 V at start-up

The original controller holds the 16 gains and the 48 V. A type 1 message replaces them all at once, so
nothing is sent to it before they are known ([`rtl/mcu/gain_watch.v`](rtl/mcu/gain_watch.v), [`fw/preamp.c`](fw/preamp.c)):

| Start | How the settings are known | What the input boards see |
|---|---|---|
| S16 switched on with this image in its flash memory (**Hardware**, once, 2026-12-29: 16 inputs seen, settings kept) | the 16 frames the controller sends to the boards on P11, then 0.5 s without a new one | nothing more than with the original image |
| Image loaded over JTAG into a running S16 | these frames are gone: after 3 s the controller's console is asked for its table (64 bytes, read only). The answer is taken only if complete and exactly in the expected form | the load itself resets the boards. A first message moves each gain by one step with 48 V off, a second one gives the settings back: the controller sends only what changes, and does not know the boards were reset |
| Console silent (8 questions, 0.5 s apart) | they are **not known** | 0 dB and no 48 V on every input not seen; console of the firmware: `reglages INCONNUS` |

The S16 joins the network only when this is done and port A has a link: the host never reads, nor overwrites, a
partial state. It appears about 2 s after the controller starts, 4 s after a JTAG load, 8 s if the console is
silent. Settings turned on the front panel before that are kept; afterwards the front panel follows the host, as before.
The console of the firmware shows `reglages lus`, then a word: bit 24 console, bits 23:16 frames seen, bits
15:0 inputs seen.

After a JTAG load, 48 V therefore comes back on the inputs that had it: unplug what does not tolerate it.

## Front-panel meter

The original controller measures nothing: the FPGA must fill the meter's shift register. Every 20 ms the processor
reads the peak of the input selected on the front panel (bits 24:18 of register `0x0E`; IN 1-16 only, the bar is
off when an AES50 channel or a headphone pair is selected) and writes the bar to register `0x6C` (`R_FMETER`,
bit k = Qk, 1 = LED lit). [`rtl/front_meter.v`](rtl/front_meter.v) sends it to the 74HC595 every 1 ms: latch low,
8 bits MSB first (Q7 first) at 1 MHz, data changed on the falling clock edge, latch high.

| Item | Value (provisional, never compared with the original image) |
|---|---|
| Thresholds, absolute 24-bit peak | SIG -50, -30, -18, -12, -9, -6, -3 dBFS, CLIP -0.5 dBFS; lit at or above |
| Fall-back | level held 100 ms, then one LED less every 60 ms; CLIP held 1 s |
| Peaks sent to the host | unchanged: a peak read by the front panel is kept until the host's next meter read |
| LED polarity | **active high** (LED lit by a 1 on its Q output), checked on a S16: the forced CLIP-only pattern lit every LED but CLIP with the first guess; order Q0 = CLIP to Q7 = SIG confirmed |

Once the S16 is on the network, front-panel gain and 48 V requests (type 2 messages that the controller leaves in its transmit mailbox) stay
ignored: the host cannot be told about them and would overwrite them.

### JTAG settings of the meter

JTAG register 3 (USER2), written with [`tools/diagnostics/sd8_poke.py`](../../../tools/diagnostics/sd8_poke.py),
changes the meter without rebuilding. It is 0 after loading, lost at power-off, and does not touch audio or the
controller.

| Bits | Effect |
|---|---|
| 7:0 | forced pattern, same logic as `R_FMETER` (bit k = Qk, 1 = lit) |
| 8 | 1: show the forced pattern instead of the processor's |
| 9 | 1: invert the polarity (LEDs active low) |
| 10 | 1: reverse the bit order (Q0 <-> Q7) |

```sh
python3 tools/diagnostics/sd8_poke.py 3 0x101   # force CLIP only (Q0)
python3 tools/diagnostics/sd8_poke.py 3 0x180   # force SIG only (Q7)
python3 tools/diagnostics/sd8_poke.py 3 0x1FF   # force all 8 LEDs
python3 tools/diagnostics/sd8_poke.py 3 0x100   # force none
python3 tools/diagnostics/sd8_poke.py 3 0x200   # live meter, polarity inverted (active low)
python3 tools/diagnostics/sd8_poke.py 3 0x600   # live meter, polarity inverted and order reversed
python3 tools/diagnostics/sd8_poke.py 3 0       # back to the defaults
```

Reading a forced pattern: if `0x101` lights every LED except CLIP, the polarity is inverted (add `0x200`); if it
lights SIG, the order is reversed (add `0x400`). Walk one bit (`0x101`, `0x102`, ... `0x180`) to identify each LED.
Once known, the right setting becomes the default in `rtl/front_meter.v` (parameter `INVERT`) or in the firmware.

## Not done in this step

- Headphone output: no FPGA line is known to feed the S16 headphone amplifier (the second DAC data ball M1 is a
  candidate, never checked). The STG headphone channels are announced and dropped.
- AES inputs and outputs of the STG identity: the S16 has none; they stay silent.
- ADAT; reading the boards' acknowledgements in the firmware.
- STG commands without an S16 equivalent are answered by echo and ignored: line output headroom (command 3),
  MIDI thru, Mic/Line (a gain of 0 dB is applied in Line position). The temperature read (command 6) returns the
  request.
- STG meters: assumed layout (16-byte header, one u32 per channel, outputs after the 18 inputs), not
  checked against a real STG.
- Front-panel gain and 48 V changes: ignored on purpose (see [Front-panel meter](#front-panel-meter)); the
  front panel shows the host's settings.
- Front-panel meter: thresholds and fall-back are provisional (they looked consistent on a first hardware check); AES50 channels are not metered.

## Commands

From the repository root:

```sh
make -j4 -C firmware/targets/s16 test              # no hardware, no ISE
make -C firmware/targets/s16 fw                    # processor program only
ISE_HOST=user@build-host make firmware DEVICE=s16  # images for the flash and for JTAG, needs ISE 14.7
```

`make firmware DEVICE=s16` uses [`build_s16_remote.sh`](../../../toolchains/xilinx-ise/build_s16_remote.sh). Its
work folder defaults to `C:\openstagebox\s16`; set `ISE_DIR` if `local.env` names the SD8 folder. The same
placed and routed design gives two images:

| File | Start-up | Use |
|---|---|---|
| `flash.bit` | configuration clock, options of the SD8 | flash memory, over USB: Manager, or `tools/flashing/sd8_flash.py --device s16` |
| `top.bit`, `top.svf` | JTAG clock | volatile JTAG loading only, **never** the flash memory |

The USB update mode of the S16 (CONFIG held at power-on) uses the protocol of the SD8, with USB identifier `1397:00d2`. The length
field is limited to 510,008, the length of the official image.

| Test | What it checks (**Simulated**) |
|---|---|
| `test-startup` | start-up logic against a model of the controller and the input boards: 24 sets of settings kept, switched on or loaded into a running S16; no other 48 V, no gain jump when switched on; console late or silent, controller late, network cable plugged late, gain turned meanwhile |
| `test-rmii` | sampling instant against a PHY whose outputs are unknown from 3 to 14 ns after its clock |
| `test-gains` | gain frames and console answer read from the serial lines, malformed or cut ones refused, exact question sent at 38,400 baud |
| `test-adda` | PLL at 1024 x Fs then 512 x Fs: ratio detected, 48 frames per ms, MCLK = BCLK, ADC and DAC clocks identical, ADC data on both lines in input order (input k = slot 7 - k), DAC data in output order (output k = slot 7 - k), mid-slot reading, forced ratio |
| `test-mcu` | version `0x80030002`, mailbox, `0x0E` and `0x0F`, PLL bytes only with `0x0B = 2` |
| `test-fmeter` | front-panel meter: input chosen from `0x0E` (`0xFA000000` = IN 1, `0xFA3C0000` = IN 16, AES50 = off), thresholds at and below each limit, hold and fall-back against an independent model, peak sharing with the host; 74HC595 model: byte received bit for bit, 1 ms period, 1 MHz clock, 8 clock edges per latch, no latch edge while shifting, polarity, bit order, forced pattern |
| `test-top` | whole image with the real program; in every scenario: version read by a simulated controller, PLL routing on the real pins, P11 copied to C6 and L2 and logged over JTAG, A7 and L1 to T12, board resets released by bit 28, 48 kHz TDM frames with a PLL at 1024 x Fs (and 512 x Fs in `s16-512`); S16 tunnel and STG gateway frames answered as by the host build; front-panel meter sent every 1 ms, off with silent inputs; settings of the simulated controller kept in every scenario, asked to its console in `s16-chaud` and `stg`; in `bascule`, a configuration switch from 8 + 2 to 18 + 2 channels, packets without a gap |
| `test-audio` | 16 inputs (both lines), 5-bit channel codes with silence, peaks of 16 inputs and 8 outputs, a stream with no channel (60-byte packets at the stream's rate); wide streams (`test-audio-wide`): at 32 samples the 11 + 7 channels LV1 sends with 18 inputs patched, at 8 and 16 samples 12 + 18 channels in mixed order with silent channels and inputs at ranks 16 and 17; every channel bit for bit, length and FCS of each frame; the 12- or 11-channel stream received back, ranks 0-7 to the DAC |
| `test-sg` | control plane against the reference model with the D, S16 and STG identities, S16 and STG with the code of the image (`SG_WITH_D=0`); S16: firmware reply, 16 x 8 capabilities, presence name, 73 requests to the `0x53` tunnel against a model written from its description, with the bytes sent to the preamplifiers; STG: firmware reply, 18 x 12 capabilities, presence name, `0x34` version and echoes, meters, `0x33` board information, settings echoed and applied to the preamplifiers; per-stream results of `set_config` for the configuration seen on a S16 (11 + 1 channels at 32), 16 + 2 at 16, 18 + 18, and `0x27` beyond 18 or 16 channels or 1,500 bytes |
| `test-preamp`, `test-audioprog` | 16 gain bytes; channel codes and the clock stream (no channel) in the audio registers, streams of 11, 16 and 18 channels (registers 20 to 23), refusals |
| `test-audioswitch` | configuration switch, including to and from the 11 + 7 channel configuration at 32 samples |
| `test-mode` | mode from the `0x0E` values read on a S16 in ten front panel modes; address from the Device DNA; LED patterns |
| others | identical to the SD8 target: processor, Ethernet, register bus |

### Resources (ISE 14.7, sources of the change of the RMII timing)

| Item | Value |
|---|---|
| Block RAM | 31 of 32 (the transmit buffer of 16 x 64 dates takes 2); none added by the meter, the wide streams or the start-up gains |
| Slices, flip-flops | 6,989 of 11,264; 7,557 of 22,528 |
| 100 MHz domain | 9.873 ns for 10 ns (0.127 ns margin); all constraints met (PLL domain 12.248 ns for 20 ns) |
| Processor program | 20,426 of 20,480 bytes |
| Outputs | 30: the 29 of commit 63847fb plus R11 (2 mA, slow); A6 and B6 are inputs; L1 and A7 stay inputs |
| RMII margins (`check_rmii.py`), slowest and fastest FPGA | receive: setup 0.77 and 7.80 ns, hold 6.80 and 0.47 ns; transmit: 6 ns or more |
| `flash.bit` | 592,820 bytes, 290 pages; SHA-256 `40ac68362391ee8ca0003496f0e5795f3388835b55415ece581b85c4afe41bcd` |
| SVF | instructions IDCODE, JPROGRAM, CFG_IN, JSTART and BYPASS only; SHA-256 `ec8b6f7bd2c2c4c2f164c7a937b7a157b85375c1be3f9af8643210d05efb5536` |

## Test of a new image

Only with the owner's explicit agreement, given for this load. With JTAG, nothing is written to the flash: switching the S16
off brings the image of the flash back. Load `top.svf` over JTAG as for the earlier image, S16 running, then:

1. **Identity, no audio connected.** Set the front panel before loading. With OUT +8 and OUT +16 off and the "S16
   Control" driver installed, the host should list a Music Tribe S16 at `02:53:36:xx:xx:xx`. Load again with OUT +16 lit:
   a SoundStudio STG 1608 at `02:53:47:xx:xx:xx`, without any driver. Each is a new device for the host, stable, with no
   update dialogue and no "bad device" or incompatibility message. With OUT +8 or a SPLITTER mode, nothing appears and
   the port LEDs flash red. Restart the host software first: it reads device properties only at start-up.
2. **Clock.** As clock slave (as with the earlier image), then as clock master with a fresh session: the server
   should turn green and receive the master's 60-byte clock packets.
3. **Audio.** Inputs 1-16 each with a known signal (one input at a time first, to check that IN 9-16 are in order),
   outputs 1-8. Headphone and AES are not played. Patch IN 1-16 (and the AES pair) to the server at a Server Network
   Buffer of 224 (32 samples: streams of 11 + 7 channels expected), then 80 (16 samples) and 40 (8 samples): the
   server stays green, no stream is refused on the console (`set_config` line, then `audio : emis 2`), and every
   input is heard in its own channel. Same with outputs 1-12 patched from the server (only 1-8 are heard).
4. **Gains kept, nothing connected to the inputs.** Before the load, set different gains and one 48 V on the front panel.
   After it, the front panel, the host and the level of the inputs must agree with them, and the console show
   `reglages lus` with bit 24 set.
5. **Gain and 48 V, nothing connected to the inputs.** Gain over its range on inputs 1, 9 and 16, then 48 V on one
   input.
6. **Front-panel meter, nothing connected to the inputs.** Force each LED over JTAG
   ([JTAG settings](#jtag-settings-of-the-meter)): `0x101` (CLIP only expected), `0x180` (SIG only), `0x1FF`, `0x100`,
   then one bit at a time; note the polarity and order that light the right LED, and leave the register at the
   setting found. Then, with a line-level generator on IN 1 selected on the front panel (no 48 V, gain at its lowest),
   raise the level and note where each LED lights; select IN 2: the bar must follow the selected input. Check that
   the host's meter for IN 1 still moves.
7. Write a report with the exact `.svf` SHA-256, the status reads, the meter setting found and what was seen.

## Safety

- L1 and A7 are inputs in this image. Never load the SD8 image on an S16: it drives L1 against the output board. Both have the same
  FPGA, so nothing in the image prevents it; the Manager and `sd8_flash.py` refuse it from the USB identifier.
- The original controller keeps running during the JTAG load. Its register bus shares lines with the configuration
  flash; a conflict on these lines during the load cannot be ruled out.
- Phantom power can be switched by the controller from the front panel. Keep inputs disconnected.
