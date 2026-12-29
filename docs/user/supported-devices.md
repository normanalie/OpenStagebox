# Supported devices

## Stageboxes

| Model | Status |
|---|---|
| **Behringer SD8, revision A** (Xilinx FPGA) | supported, pre-release |
| Behringer SD8, revision B (Lattice FPGA) | **not supported**: no OpenStagebox firmware exists for it |
| **Behringer S16 with a Xilinx FPGA** | **experimental**, one unit |
| Behringer S16 with a Lattice FPGA | **not supported**: no OpenStagebox firmware exists for it |
| Behringer SD16, S32, Midas DL8, DL16, DL32 | not supported; none has been tried |

You do not need to open the stagebox to find its revision. Connect it in [USB update mode](installation.md#1-choose-and-connect-the-stagebox):
OpenStagebox Manager shows the revision and refuses anything it does not support.

The project has been developed on **one** SD8 and **one** S16. A second unit of either has not been tried.

The stagebox also needs the Behringer controller firmware, 3.x on the SD8 and 3.1 on the S16. The S16 does not report its
version over USB: check it on its display at start-up, and update it with the Behringer program if needed. An SD8 with an older version must first receive the
official Behringer 3.1 update, which the Manager can write from the file you supply: see
[factory restoration](../recovery/factory-restoration.md).

## Hosts

| Host | Status |
|---|---|
| Waves eMotion LV1 16.5.267.371, Windows 11 x64 | tried, with the OpenStagebox driver |
| Other LV1 16.5 builds on Windows 10 or 11 x64 | not tried; the Manager asks for a confirmation |
| Other LV1 releases | refused by the Manager |
| LV1 on macOS | no OpenStagebox driver. The IOX mode of the stagebox needs none, but has not been tried there |
| Other SoundGrid hosts | not tried |

A legitimately installed and licensed LV1 is required. OpenStagebox does not contain, modify or bypass any part of it.

## Computers for OpenStagebox Manager

| System | Firmware | LV1 driver |
|---|---|---|
| Windows 10 or 11, x64 | yes | yes |
| macOS 14 or newer, Apple silicon or Intel | yes | no |

## What the stagebox becomes

| Function | SD8 | S16 |
|---|---|---|
| Network | SoundGrid on AES50 port A, 100 Mb/s Ethernet. AES50 no longer works until you restore the original firmware | the same |
| Inputs | 8 mic/line. Inputs 7 and 8 also accept Hi-Z sources | 16 mic/line |
| Outputs | 8 line | 8 line. Headphones, ADAT and ULTRANET are not used |
| Gain | −2.5 to 45 dB in 2.5 dB steps, set from LV1 | the same; the front panel no longer changes it |
| 48 V | per input, set from LV1 | the same. The S16 gets back at start-up the 48 V it had kept |
| Sample rate | 44.1 and 48 kHz | 44.1 and 48 kHz; only 48 kHz was measured |

Read the [known limitations](known-limitations.md) before you plan a show. To add a model, see
[adding a stagebox](../developer/adding-a-stagebox.md).

OpenStagebox is independent. It is not affiliated with Behringer, Music Tribe, Midas, Waves Audio or DiGiGrid.
