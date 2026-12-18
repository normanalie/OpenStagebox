# OpenStagebox

Alternative firmware and software that turn existing digital stageboxes into devices for other audio networks. First
target: the **Behringer SD8**, used as a SoundGrid I/O device with Waves eMotion LV1.

![Behringer SD8 front panel, AES50 struck out and tagged SoundGrid](manager/resources/assets/sd8_soundgrid.png)

> **Pre-release.** It works on one SD8, with one LV1 version. The installation application has programmed one real SD8,
> from Windows. Read [known limitations](docs/user/known-limitations.md) and
> [validation status](docs/developer/validation-status.md) before you try it. Do not use it at a show.

OpenStagebox is independent. It is not affiliated with or supported by Behringer, Music Tribe, Waves Audio or
DiGiGrid. See the [disclaimer](DISCLAIMER.md).

## What it does on the SD8

- 8 preamp inputs and 8 outputs on the network, at 44.1 and 48 kHz
- gain and 48 V controlled from LV1, through a dedicated LV1 driver with meters
- clock master or slave
- reversible: the official Behringer firmware can be written back over USB

Only hardware **revision A** (Xilinx FPGA) is supported: [supported devices](docs/user/supported-devices.md).

## Where to go

| You want to | Read |
|---|---|
| install it | [Installation](docs/user/installation.md) |
| go back to the original firmware | [Factory restoration](docs/recovery/factory-restoration.md) |
| understand the hardware | [SD8 hardware](docs/hardware/behringer/sd8/index.md) |
| build and test | [Firmware](docs/developer/firmware-build-and-test.md), [LV1 driver](docs/integrations/waves-lv1/driver-development.md), [Manager](manager/README.md) |
| add a stagebox | [Adding a stagebox](docs/developer/adding-a-stagebox.md) |
| contribute | [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md) |

## Repository

| Folder | Content |
|---|---|
| `firmware/targets/sd8/` | FPGA design (Verilog), processor program (C), simulations, constraints |
| `drivers/waves-lv1/` | I/O module for Waves LV1 (Windows x64) |
| `manager/` | OpenStagebox Manager, the installation application |
| `tools/` | command-line programming and JTAG diagnostics for developers |
| `toolchains/` | ISE 14.7 build scripts, embedded compiler notes |
| `docs/` | user, developer, hardware and protocol documentation |
| `third_party/` | unmodified third-party reference code |

```sh
make help                        # all commands
make test                        # no hardware and no Xilinx software needed
make driver TARGET=waves-lv1
make firmware DEVICE=sd8         # needs a computer with ISE 14.7
make manager
```

Compiled files are not stored in the repository. Releases carry them, with their SHA-256.

## Licence

**No licence has been chosen yet.** Until then, no permission to use, copy or modify is granted beyond what the law
allows. See [LICENSES](LICENSES/README.md) and [third-party notices](THIRD_PARTY_NOTICES.md).
