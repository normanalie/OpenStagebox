# OpenStagebox firmware for the Behringer SD8

FPGA image that makes an SD8 **revision A** appear as an 8 x 8 SoundGrid I/O device on Ethernet port A. The original
controller firmware (3.1) stays in place. Revision B uses another FPGA and is **not** supported.

## Layout

| Directory | Content |
|---|---|
| `rtl/` | Verilog: top level, processor, Ethernet, audio, controller bus |
| `rtl/pont_flash/` | separate design: read-only JTAG bridge to the configuration flash |
| `fw/` | C program of the RV32I soft processor |
| `constraints/` | pinout and timing |
| `sim/`, `tests/` | test benches, host tests, simulation checks |
| `ise/` | ISE 14.7 project files and Windows build script |

## Commands

From the repository root:

```sh
make -C firmware/targets/sd8 test                              # no hardware, no ISE
make -C firmware/targets/sd8 fw                                # processor program only
ISE_HOST=user@build-host make firmware DEVICE=sd8              # FPGA image, needs ISE 14.7
```

## Status

| Function | Status |
|---|---|
| Audio, gain and 48 V from the host | verified on one unit; not every channel and gain step was measured |
| Clock master and slave at 44.1 and 48 kHz | verified on one unit |
| SD8 identity (selector A1-8) and IOX-compatible identity (A17-24) | verified with Waves LV1 |
| 88.2 and 96 kHz | no audio |
| Port B | link only |
| Long runs, clock jitter | not measured |

## Safety

An input can output 48 V. Programming replaces the image in the stagebox, and the Manager cannot read the old one
back. Read the [safety notes](../../../docs/hardware/behringer/sd8/index.md#safety) first.

## Documentation

[Hardware](../../../docs/hardware/behringer/sd8/index.md) ·
[Pinout](../../../docs/hardware/behringer/sd8/fpga-pinout.md) ·
[Architecture](../../../docs/developer/firmware-architecture.md) ·
[Build and test](../../../docs/developer/firmware-build-and-test.md) ·
[Adding a stagebox](../../../docs/developer/adding-a-stagebox.md)
