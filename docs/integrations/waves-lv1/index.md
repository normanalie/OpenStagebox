# Waves eMotion LV1 integration

LV1 controls SoundGrid devices through I/O modules: one folder per device family, each with a Windows DLL that LV1
loads at start-up. OpenStagebox adds **one** such module, "SD8 Control", for the SD8. A second one, "S16 Control", is
experimental and was tried with one S16: see
[its status](../../../drivers/waves-lv1/README.md#s16-control). This page describes the SD8 module.

| Page | Content |
|---|---|
| [Driver development](driver-development.md) | build, tests, artwork |
| [Bundle format](bundle-format.md) | files of `SD8 Control.bundle` |
| [SD8 tunnel](../../protocols/soundgrid/sd8-tunnel.md) | protocol between the module and the firmware |
| [S16 tunnel](../../protocols/soundgrid/s16-tunnel.md) | protocol between the S16 module and the firmware |
| [Installation](../../user/installation.md) | user guide |

## What is added, and what is not touched

- Added: the folder `%ProgramData%\Waves Audio\SoundGrid IO Modules\SD8 Control.bundle`, and log files in
  `%ProgramData%\SD8 Control`.
- Not touched: LV1 itself, its other modules, its licences and its configuration. No Waves file is replaced, patched or
  redistributed.
- **Licensing and authentication are outside this project.** The module neither reads nor changes them. You need a
  legitimately installed and licensed LV1.
- The project uses no Waves SDK, header or library. It is not affiliated with or endorsed by Waves Audio, Music Tribe,
  Behringer or DiGiGrid; their names only state compatibility.

## How it works

```
LV1 ── loads ──► SD8 Control.dll ── requests ──► LV1 network layer ── SoundGrid ──► SD8 firmware
                        │                                                    (property 0x53)
                        └── opens ──► SD8 panel (Win32 window)
```

The DLL exports one factory function. LV1 calls it and asks which (vendor, device) pairs it handles. The module claims
only **(11, 216)**. For each SD8, it provides:

| Part | What LV1 gets |
|---|---|
| Device | names, 8 "Analog Mic/Line" inputs, 8 "Analog Line" outputs, versions, preset, clock |
| Display | device name and the control panel |
| Gain | −2.5 to 45 dB in 2.5 dB steps, 48 V on inputs 1 to 8. No pad, filter or headroom |

All network traffic goes through the functions LV1 gives to the module. The module opens no network connection itself.

Behaviour:

- **Settings.** A worker thread sends them, so LV1 never waits for the network. The reply of the SD8 is taken as the
  truth, and gain and 48 V changes made in the panel are reported to LV1.
- **Presets.** Gains and 48 V are saved in the LV1 session and applied again when the SD8 comes online.
- **Clock.** LV1 gives the module the elected master, the rate and the clock source. The module must hand these back to
  LV1, which then sends the clock order to the stagebox. Without this step the SD8 has no master and stays red.
- **Panel.** Behringer front panel picture, AES50 tagged "SoundGrid", with gain rings, 48 V buttons, meters and an Identify button. It is made for touch: up
  to ten fingers, vertical drag for gain, double tap for 0 dB.
- **Capacity.** Up to 16 stageboxes.

## Versions

| Item | Value |
|---|---|
| Module version | 1.1.2.0 |
| Tunnel version | 1 |
| Matching firmware | 1.1.2 |
| LV1 tried | 16.5.267.371, Windows 11 x64. **No other version has been tried** |

OpenStagebox Manager accepts other 16.5 builds after an explicit confirmation, and refuses other releases.

LV1 compares three tunnel versions (module, package, device) and the firmware version of the package with that of the
device. When they all match, it reports no incompatibility and proposes no update. Never force a firmware update of the
SD8 from LV1: the package contains only a blank image, and the firmware refuses the update.

## Status

| Item | Status |
|---|---|
| Module 1.0.1.1 loaded by LV1: attachment, gain, 48 V, clock | **Verified** |
| Module 1.1.1.0 (only the version differs) loaded by LV1 | **Verified**, 2026-12-18 |
| Public build, with the Behringer front panel picture | 1.0.1.1: **same SHA-256** as the module loaded by LV1; 1.1.1.0: 2 bytes differ, the module version |
| Module 1.1.2.0: settings made during an exchange or while the SD8 connects | the settings themselves: **Software**, with a simulated SD8. Module loaded by LV1 with a real SD8, gains from -2.5 to 45 dB: **Verified**, 2026-12-29 |
| Meters in the panel, with a real SD8 | not recorded |
| Touch on a real touch screen | not tried; the contact logic is tested without a screen |
| Two or more SD8 on one network | not tried |
| Two LV1 hosts sharing one SD8 | tried with firmware 1.1.1: the LV1 that did not claim the SD8 is refused (no ID from the guest, routing and clock changes ignored). Build 9850050: works with both LV1 systems at the same server buffer (2026-12-15). Build 73cb996: works at different server buffers, sharing in any order, management transfer and clock master change without dropout (2026-12-18) |
| 88.2 and 96 kHz | no audio, and LV1 gives no warning |

Without the module, LV1 has no description for the pair (11, 216). Set the selector to A17-24 to use the stagebox as a
DiGiGrid IOX instead: see [device identity](../../protocols/soundgrid/device-identity.md).
