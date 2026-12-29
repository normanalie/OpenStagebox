# Developing the LV1 driver

The module is plain C for Windows x64, cross-compiled with mingw-w64. Nothing from Waves is needed to build it. A
Windows computer is needed to run the tests, and a licensed LV1 to try the result for real.

## Source

| File in `drivers/waves-lv1/` | Role |
|---|---|
| `devices/sd8/driver.c` | module: device, display and gain interfaces, tunnel, worker thread |
| `devices/sd8/panel.c` | control panel: Win32 and GDI, touch and mouse |
| `devices/sd8/sd8.h` | interface between the two |
| `assets/sd8_face.png`, `assets/sd8_icon.png` | Behringer SD8 front panel picture and inventory icon |
| `assets/s16_face.png`, `assets/s16_icon.png` | the same for the [S16](#s16) |
| `assets/png_to_bmp.py` | turns the picture into the BMP the DLL includes |
| `bundle/make_bundle.py` | creates the bundle and the installer payload |
| `bundle/setup.c` | stand-alone console installer |
| `tests/host_harness.c` | imitates LV1 and an SD8 |
| `tests/render_panel.c` | draws the panel to a file |

## Build

Install mingw-w64 (`brew install mingw-w64`, or the package of your Linux distribution) and Python 3. From the
repository root:

```bash
make driver TARGET=waves-lv1
```

or directly:

```bash
make -C drivers/waves-lv1
```

Output in `drivers/waves-lv1/build/`, which is not committed:

| Target | Result |
|---|---|
| `bundle` | `bundle/SD8 Control.bundle`, the folder that the Manager embeds |
| `setup` | `SD8ControlSetup.exe` |
| `tests` | `host_harness.exe` and `render_panel.exe` |

### Reproducible build

The linker writes a date into the DLL, and the Manager pins the SHA-256 of every file. The `Makefile` therefore fixes
`SOURCE_DATE_EPOCH` and the load address, and the artwork script gives the same picture on every computer. The same
sources and the same mingw-w64 version give the same bytes. Another compiler version gives another DLL.

Change `SOURCE_DATE_EPOCH` in the `Makefile` only together with the module version. For a trial, override it:

```bash
SOURCE_DATE_EPOCH=$(date +%s) make -C drivers/waves-lv1
```

## Artwork

The panel background is the Behringer SD8 front panel picture, `assets/sd8_face.png`, already at display size (1152
pixels wide, 0.75 of the 1536 x 514 coordinate system of `panel.c`). `assets/png_to_bmp.py` turns it into the BMP the DLL
includes, with the standard library only, so that the build gives the same bytes everywhere. When it draws the picture,
the panel masks AES50 lamp B and strikes out "AES50" with "SoundGrid" tagged above it. `assets/sd8_icon.png` is the
same picture 256 pixels wide, for the LV1 device list. With these files, `make bundle` gives back the exact DLL and icon
that LV1 16.5.267.371 loaded.

`render_panel.exe --image out.bmp [width]` renders the tagged picture alone, without controls: this is
`manager/resources/assets/sd8_soundgrid.png`, shown by the README and the Manager. Render it again on Windows when the
picture or the tag changes (the tag uses the Ink Free font).

`panel.c` places the gain rings, 48 V buttons and meters at fixed positions on that picture (`jack_x`, `JACK_Y`,
`FANTOME_Y`, `OUT_Y`). If you change the picture, update these constants and check the rendering with
`render_panel.exe`.

## Tests, without LV1

Copy the two test programs and the bundle to a Windows computer. The DLL is in `Contents\Win64` of the bundle.

```powershell
.\host_harness.exe "C:\path\SD8 Control.bundle\Contents\Win64\SD8 Control.dll" "C:\path\SD8 Control.bundle"
.\render_panel.exe panel.bmp
.\render_panel.exe panel.bmp 2 4
.\render_panel.exe --tactile
```

| Program | What it checks | Success |
|---|---|---|
| `host_harness.exe` | loads the DLL as LV1 does, with a simulated SD8 behind it: names, 8 × 8, versions, clock, gain, 48 V, presets | exit code 0 |
| `render_panel.exe FILE [scale] [channel]` | draws the panel with sample values; the channel is shown as if touched | look at the picture |
| `render_panel.exe --tactile` | touch logic: several fingers, drag, double tap, buttons | exit code 0 |

The simulated SD8 of `host_harness.c` is also the reference for the
[tunnel](../../protocols/soundgrid/sd8-tunnel.md) tests of the firmware. Change both together.

Keep the call order of `host_harness.c`. LV1 reads the tunnel version **before** it reports the device online. An
earlier version of the module waited for "online", passed its tests because the harness used another order, and was
rejected by LV1 as incompatible.

### S16

`make -C drivers/waves-lv1 s16` builds the S16 module and its own `host_harness.exe` and `render_panel.exe` in
`build/s16/`; run them the same way, with `S16 Control`. The two devices share the bundle generator, the installer source
and the picture converter. The module and the panel are copies, as
[adding a stagebox](../../developer/adding-a-stagebox.md#sharing-code) asks while only one of them works on hardware.

Two deliberate differences in `driver.c`, both checked by `tests/s16/host_harness.c`. A reply of the stagebox never
replaces a channel that was set since the last request, so no setting is lost. And without a preset, nothing is sent
until the state of the stagebox was read, again and again if it does not answer: setting one channel while the
stagebox connects leaves the gain and the 48 V of the others alone.

## Try it in LV1

Use a test system, never a show computer.

1. Close LV1. It loads modules only at start-up, and locks them while it runs.
2. Run `SD8ControlSetup.exe`. It asks before replacing an existing installation. Options: `--update`, `--check`,
   `--uninstall`, `--force` (does not check that LV1 is closed).
3. Start LV1 with an SD8 on the network, selector on A1-8.
4. Check the points of the [hardware checklist](../../developer/hardware-checklist.md), section B.
5. The module writes one log per LV1 run in `%ProgramData%\SD8 Control`. It contains network addresses: remove them
   before publishing.

`SD8ControlSetup.exe` is a development tool. It keeps no backup. Users should install with OpenStagebox Manager, which
saves the previous files and puts them back if something fails.

## Release a new build

1. Increase the module version in `driver.c` and `make_bundle.py`.
2. Run the tests above, then try the **exact** build in LV1.
3. Import it in the Manager: `python3 manager/scripts/prepare_resources.py --driver "drivers/waves-lv1/build/bundle/SD8 Control.bundle" --accept-driver`.
   This copies it to `build/staging/manager/resources` and pins the hashes.
4. In the driver manifest of `manager/resources/manifests/`, update `version`, `build` and `validation`. Write only what
   was tried with that build.

See [validation status](../../developer/validation-status.md) for what is still open.
