# SD8 Control: I/O module for Waves eMotion LV1

Windows x64 module that lets LV1 use a Behringer SD8 running the OpenStagebox firmware: 8 inputs, 8 outputs, gain,
48 V, clock and a control panel. It replaces no Waves file, does not touch licensing, and needs a legitimately
installed LV1. Independent project, not affiliated with Waves Audio or Music Tribe.

| Folder | Content |
|---|---|
| `devices/sd8/` | module (`driver.c`) and panel (`panel.c`) |
| `devices/s16/` | the same for the S16, see [below](#s16-control) |
| `assets/` | Behringer SD8 front panel picture and inventory icon, `png_to_bmp.py`; `neutral_face.py`, drawing used when no S16 picture is given |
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

**Status.** Version 1.1.1.0 differs from 1.0.1.1 only by its module version; LV1 16.5.267.371 loaded it on 2026-12-18. Version 1.0.1.1 was loaded by LV1 16.5.267.371: attachment, gain, 48 V and clock
work at 44.1 and 48 kHz. Before the version change, `make bundle` gave back the exact files that LV1 loaded, with the Behringer
front panel picture: the panel masks AES50 lamp B and tags "SoundGrid" over "AES50". At 88.2 and 96 kHz there is no audio and LV1 gives no warning.

## S16 Control

Module for the Behringer S16: 16 inputs (gain -2.5 to 45 dB in 2.5 dB steps, 48 V, meters), 8 outputs (meters), Identify,
with the interface rules of the SD8 panel. The SD8 module and its files are unchanged.

```bash
make -C drivers/waves-lv1 s16                                          # neutral drawing, for tests
make -C drivers/waves-lv1 s16 FACE_S16=/path/face.png ICON_S16=/path/icon.png
```

`FACE_S16` is a picture of the front panel, 1600 x 426 pixels (0.8 of 2000 x 533, the coordinates of
`devices/s16/panel.c`), and `ICON_S16` a picture 256 pixels wide. This repository contains neither. Output:
`build/s16/bundle/S16 Control.bundle`, `S16ControlSetup.exe` and the two test programs.

| Item | Status |
|---|---|
| Module against a simulated S16, touch logic, drawing of the panel | **Software**, Windows, 2026-12-22 |
| Module loaded by LV1 | **never** |
| Firmware with the identity (11, 217) and the tunnel this module needs | **does not exist**: [proposal](../../docs/protocols/soundgrid/s16-tunnel.md) |

Until such a firmware exists, installing this module has no effect on an S16. The Manager does not know it.

More: [integration](../../docs/integrations/waves-lv1/index.md) ·
[development](../../docs/integrations/waves-lv1/driver-development.md) ·
[bundle format](../../docs/integrations/waves-lv1/bundle-format.md) ·
[tunnel protocol](../../docs/protocols/soundgrid/sd8-tunnel.md)
