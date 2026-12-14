# Behringer SD8 hardware

What OpenStagebox knows about the SD8 stagebox, seen from the replacement gateware. OpenStagebox is an independent
project. Product names are used only to state compatibility.

Labels used in all hardware documents:

| Label | Meaning |
|---|---|
| **Verified** | measured, or exercised by running gateware, on a real SD8 revision A |
| **External** | documented by a component datasheet or another public source |
| **Inferred** | consistent with everything observed, but not measured directly |
| **Unknown** | not established |

All hardware results come from **one** revision A unit. Unit-to-unit and temperature variation are **Unknown**.

## Supported revisions

| | Revision A | Revision B |
|---|---|---|
| OpenStagebox support | yes | **no** |
| FPGA | Xilinx XC3S1400A, FT256 package, speed grade 4 (**Verified** by JTAG) | Lattice LFE5U-25F (**Inferred**) |
| USB update mode identifier | VID `0x1397`, PID `0x00D5` (**Verified**) | VID `0x1397`, PID `0x00F5` (**Inferred**) |
| Units tested | 1 | 0 |

The two revisions need different FPGA images and cannot share one. The SD16 is expected to use the same USB
identifiers as the SD8 (**Inferred**): the USB product string, not the PID alone, tells them apart.

## Block diagram

```mermaid
flowchart LR
  subgraph main[Main board]
    OSC[16 MHz oscillator] --> FPGA[FPGA<br/>XC3S1400A]
    FLASH[(Serial flash<br/>1 MB)] -- configuration --> FPGA
    MCU[Controller<br/>original firmware] <-- register bus --> FPGA
    MCU -- peripheral bus --> FPGA
    FPGA -- word clock --> PLL[Audio PLL x512]
    PLL -- 512 x Fs --> FPGA
    FPGA <-- RMII --> PHYA[Ethernet PHY A]
    FPGA <-- RMII --> PHYB[Ethernet PHY B]
    MCU --> LED[Port LEDs]
  end
  subgraph adda[Converter board]
    ADC[8-channel ADC]
    DAC[8-channel DAC]
    PRE[Preamplifier gain relays<br/>and 48 V switches]
  end
  FPGA <-- TDM audio --> ADC
  FPGA -- TDM audio --> DAC
  FPGA -- control and shift chain --> adda
  PHYA --- PA[Port A: SoundGrid network]
  PHYB --- PB[Port B: link only]
  USB[USB] --- MCU
```

OpenStagebox replaces only the FPGA image. The original controller firmware stays in place: it configures the PLL, the
converters and the preamplifiers through the FPGA, and drives the port LEDs.

## Components

| Function | Part | Status |
|---|---|---|
| FPGA | XC3S1400A-4FT256 | **Verified**: JTAG IDCODE `0x22230093` |
| Configuration flash | AT45DB081E, 8 Mbit, 256-byte pages | **Verified**: JEDEC identifier `1F 25 00 01 00` |
| Ethernet PHY, ports A and B | 2 x LAN8720A, 10/100, RMII | **Verified**: markings, MDIO, traffic on both ports |
| Audio PLL | CS2000 family | **Inferred** from marking and wiring; x512 behaviour **Verified** |
| ADC | CS5368, TDM, 8 channels | part **Inferred**; interface **Verified** |
| DAC | CS4385, TDM, 8 channels | part **Inferred**; interface **Verified** |
| Preamplifier control | 72-bit shift chain, 9 bits per channel | **Verified** behaviour |
| Controller | STM32F1 family | **Inferred** from marking; original firmware 3.1 **Verified** with OpenStagebox |
| Master oscillator | 16 MHz, feeds the FPGA and the PLL reference input | **Verified** |

Only controller firmware 3.1 is known to work. Over USB, versions 3.0 and 3.1 report the same number. An older version
refused an early test image, but the reason was not established.

## Development interfaces

### JTAG header (X4)

Five points, 3.3 V signalling. **Verified** with an FT232R adapter in bit-bang mode at 100 kHz, with 470 ohm series
resistors.

| X4 pin | Signal | FPGA ball | FT232R pin used by the tools |
|---|---|---|---|
| 1 | TDI | B1 | TXD |
| 2 | TDO | B16 | RXD |
| 3 | TCK | A15 | RTS |
| 4 | TMS | B2 | CTS |
| 5 | ground | | GND |

The running gateware uses two user instructions:

| Instruction | Use | Tool |
|---|---|---|
| USER1 (`0x02`) | reads status, counters, firmware console and controller console | [`sd8_read.py`](../../../../tools/diagnostics/sd8_read.py) |
| USER2 (`0x03`) | writes volatile test registers: TDM format, test signals, one preamplifier | [`sd8_poke.py`](../../../../tools/diagnostics/sd8_poke.py) |

USER2 writes are lost at power-off and never touch the flash, but they can switch on the 48 V of a real input.

### USB update mode

Switch the stagebox on **with the USB cable already connected**: it stays in update mode and appears as a USB HID
device. In that state the FPGA is not configured, the network ports are dead and JTAG returns no OpenStagebox
signature (**Verified**). Remove the USB cable and power-cycle to return to normal operation.

Programming an FPGA image never rewrites the update mode itself, so a bad or interrupted image can be replaced by
programming again (**Verified** several times). See [Flash memory](flash-memory.md).

### Service console (X2)

The controller sends a text log on the 3-pin header X2, 3.3 V, 38400 baud, 8N1 (**Verified**, output only). The
gateware listens to the same line and exposes it through `sd8_read.py`, so an adapter on X2 is rarely needed. The pin
order of X2 is not documented here: identify ground with a meter first.

## Safety

- **48 V.** Each input can output 48 V. Never enable it on an input wired to an output or to unprotected equipment.
- **Programming.** Anything that writes the flash can leave the stagebox without a working image until it is
  programmed again. Do not remove power while programming.
- **Converter board.** Never connect it when the FPGA does not drive ball L2 high, in particular under JTAG
  high-impedance mode (EXTEST with all outputs released) or with a gateware that leaves L2 undeclared. The
  preamplifier relays and the 48 V switches would take random power-up states.
- The unit contains mains voltage. Opening it is at your own risk.

See also: [FPGA pinout](fpga-pinout.md), [converters and preamplifiers](audio-converters-and-preamps.md),
[clocking](clocking.md), [flash memory](flash-memory.md), [firmware
architecture](../../../developer/firmware-architecture.md).
