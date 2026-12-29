# SD8 Control: I/O module for Waves eMotion LV1

Windows x64 module that lets LV1 use a Behringer SD8 running the OpenStagebox firmware: 8 inputs, 8 outputs, gain,
48 V, clock and a control panel. It replaces no Waves file, does not touch licensing, and needs a legitimately
installed LV1. Independent project, not affiliated with Waves Audio or Music Tribe.

| Folder | Content |
|---|---|
| `devices/sd8/` | module (`driver.c`) and panel (`panel.c`) |
| `devices/s16/` | the same for the S16, see [below](#s16-control) |
| `assets/` | Behringer SD8 and S16 front panel pictures and inventory icons, `png_to_bmp.py` |
| `bundle/` | bundle generator and stand-alone installer |
| `tests/` | `host_harness.c` (imitates LV1 and an SD8), `render_panel.c` (draws the panel); `tests/s16/`, the same for the S16 |

Build with mingw-w64:

```bash
make -C drivers/waves-lv1            # from the repository root
make driver TARGET=waves-lv1         # same, through the main Makefile
```

Test on Windows:

```powershell
.\host_harness.exe "C:\path\SD8 Control.bundle\Contents\Win64\SD8 Control.dll" "C:\path\SD8 Control.bundle"
.\render_panel.exe panel.bmp
```

**Status.** Version 1.1.2.0, the one these sources build, keeps gain and 48 V settings that arrive while another one is
being sent or while the SD8 connects, and leaves the other channels as they are. A preset without gains no longer resets them. LV1 loaded it
with one SD8 running firmware 1.1.2 on 2026-12-29: gains from -2.5 to 45 dB set in LV1 and found again by measurement (**Hardware**). The
two corrections themselves were replayed with a simulated SD8 only (**Software**).
Its package names firmware 1.1.2.

Version 1.1.1.0 differs from 1.0.1.1 only by its module version; LV1 16.5.267.371 loaded it on 2026-12-18. Version 1.0.1.1 was loaded by LV1 16.5.267.371: attachment, gain, 48 V and clock
work at 44.1 and 48 kHz. Before the version change, `make bundle` gave back the exact files that LV1 loaded, with the Behringer
front panel picture: the panel masks AES50 lamp B and tags "SoundGrid" over "AES50". At 88.2 and 96 kHz there is no audio and LV1 gives no warning.

## S16 Control

Module for the Behringer S16: 16 inputs (gain -2.5 to 45 dB in 2.5 dB steps, 48 V, meters), 8 outputs (meters), Identify,
with the interface rules of the SD8 panel. Its sources are separate from those of the SD8 module.

```bash
make -C drivers/waves-lv1 s16
```

The panel is the Behringer S16 front panel picture, `assets/s16_face.png`, 1600 x 426 pixels (0.8 of 2000 x 533, the
coordinates of `devices/s16/panel.c`); `assets/s16_icon.png` is the same picture 256 pixels wide. The panel tags
"SoundGrid" over "AES50" and draws off the lamps that are lit on the picture. Output:
`build/s16/bundle/S16 Control.bundle`, `S16ControlSetup.exe` and the two test programs.

| Item | Status |
|---|---|
| Module against a simulated S16, touch logic, drawing of the panel | **Software**, Windows, 2026-12-22 |
| Module 1.0.0.0 loaded by LV1 16.5.267.371, with an S16 running the firmware of commit 63847fb | **Hardware**, 2026-12-22: S16 attached, settings sent and acknowledged, meters received, clock passed to LV1; reported working by the owner |
| Module 1.0.1.0, the one these sources build: a preset without gains no longer resets the S16; gains written in the log | **Hardware**, 2026-12-28 and 2026-12-29: gains and 48 V of one S16 read correctly by LV1 16.5.267.371. The correction itself: **Software** |
| Tunnel between the module and that firmware | [tunnel](../../docs/protocols/soundgrid/s16-tunnel.md) |

**Gains at the first connection.** The module reads the state of the firmware. The firmware of commit 63847fb starts with
0 dB and 48 V off and sends that to the S16 at once: the earlier gains are lost. The released firmware reads the settings of
the S16 first ([how](../../firmware/targets/s16/README.md#gains-and-48-v-at-start-up), **Hardware**); the module needs no change.

The module has no effect on an S16 whose firmware announces another identity, such as STG-1608. The Manager installs both.

More: [integration](../../docs/integrations/waves-lv1/index.md) ·
[development](../../docs/integrations/waves-lv1/driver-development.md) ·
[bundle format](../../docs/integrations/waves-lv1/bundle-format.md) ·
[tunnel protocol](../../docs/protocols/soundgrid/sd8-tunnel.md)
