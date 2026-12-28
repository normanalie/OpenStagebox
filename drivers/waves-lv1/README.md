# SD8 Control: I/O module for Waves eMotion LV1

Windows x64 module that lets LV1 use a Behringer SD8 running the OpenStagebox firmware: 8 inputs, 8 outputs, gain,
48 V, clock and a control panel. It replaces no Waves file, does not touch licensing, and needs a legitimately
installed LV1. Independent project, not affiliated with Waves Audio or Music Tribe.

| Folder | Content |
|---|---|
| `devices/sd8/` | module (`driver.c`) and panel (`panel.c`) |
| `assets/` | Behringer SD8 front panel picture and inventory icon, `png_to_bmp.py` |
| `bundle/` | bundle generator and stand-alone installer |
| `tests/` | `host_harness.c` (imitates LV1 and an SD8), `render_panel.c` (draws the panel) |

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

**Status.** Version 1.1.1.1 only follows firmware 1.1.2 (module version and `SD8.wfi`); LV1 has not loaded it yet. Version 1.1.1.0 differs from 1.0.1.1 only by its module version; LV1 16.5.267.371 loaded it on 2026-12-18. Version 1.0.1.1 was loaded by LV1 16.5.267.371: attachment, gain, 48 V and clock
work at 44.1 and 48 kHz. Before the version change, `make bundle` gave back the exact files that LV1 loaded, with the Behringer
front panel picture: the panel masks AES50 lamp B and tags "SoundGrid" over "AES50". At 88.2 and 96 kHz there is no audio and LV1 gives no warning.

More: [integration](../../docs/integrations/waves-lv1/index.md) ·
[development](../../docs/integrations/waves-lv1/driver-development.md) ·
[bundle format](../../docs/integrations/waves-lv1/bundle-format.md) ·
[tunnel protocol](../../docs/protocols/soundgrid/sd8-tunnel.md)
