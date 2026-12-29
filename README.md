# OpenStagebox

Alternative firmware that lets a Behringer SD8 or S16 stagebox join a Waves SoundGrid network while keeping control of its
preamps.

![Behringer SD8 front panel, AES50 struck out and tagged SoundGrid](manager/resources/assets/sd8_soundgrid.png)

> [!WARNING]
> This is a **pre-release**, not ready at all for live use. I developed it in my spare time and tested it on a single
> SD8 and a single S16, with my own LV1 setups, on my own network. Read the [known limitations](docs/user/known-limitations.md) and the
> [validation status](docs/developer/validation-status.md) to know exactly what you are dealing with.

> [!CAUTION]
> I would not use it at a show myself in its current state. The S16 support is **experimental**.

> [!IMPORTANT]
> **SD8 firmware 1.1.1 and earlier distort every input.** Update to 1.1.2, firmware and LV1 driver together.

OpenStagebox is an independent project. Its sources are public and outside contributions are welcome. It is in no way
affiliated with Behringer, Music Tribe or Waves. All the work presented here comes from reverse engineering of the
hardware and of public resources. See the [disclaimer](DISCLAIMER.md).

Thanks to shaneyake for their reverse engineering work on the SoundGrid network,
[WavesProtocol](https://github.com/shaneyake/WavesProtocol), which this repository is built on, and to djludovice for
[fake_d-C-](https://github.com/djludovice/fake_d-C-), a C++ implementation of the same protocol.

## What it does

![Behringer S16 front panel, AES50 struck out and tagged SoundGrid](manager/resources/assets/s16_soundgrid.png)

| | SD8 | S16 (experimental) |
|---|---|---|
| Inputs, outputs | 8, 8 | 16, 8 |
| Shown by LV1 with the OpenStagebox driver | Music Tribe > SD8 | Music Tribe > S16 |
| Without any driver | DiGiGrid IOX, OUT switch on A17-24 | SoundStudio STG-1608, OUT +16 on the front panel |

Both of them:


- 44.1 or 48 kHz
- gain and 48 V control
- clock master or slave
- up to 2×2 streams, to use it with two SoundGrid environments at the same time (two LV1, or one LV1 and one DAW, for
  example)
- reversible: the official firmware can be written back from Behringer's update file

Only the revisions with a **Xilinx FPGA** are supported (SD8 revision A): [supported devices](docs/user/supported-devices.md).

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
| `firmware/targets/sd8/`, `s16/` | FPGA design (Verilog), processor program (C), simulations, constraints |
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
make firmware DEVICE=sd8         # or s16; needs a computer with ISE 14.7
make manager
```

Compiled files are not stored in the repository. [Releases](https://github.com/normanalie/OpenStagebox/releases)
carry them, with their SHA-256: the Manager for Windows and macOS, and the firmware files alone.

## Licence

OpenStagebox is released under the [PolyForm Noncommercial License 1.0.0](LICENSE): you may use, share and modify it
free of charge, as long as you keep the notice that credits this repository
(<https://github.com/normanalie/OpenStagebox>). Any commercial use or distribution is not allowed. Third-party parts
keep their own licence: see [LICENSES](LICENSES/README.md) and [third-party notices](THIRD_PARTY_NOTICES.md).
