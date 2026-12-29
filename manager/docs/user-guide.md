# OpenStagebox Manager: user guide

OpenStagebox turns a Behringer SD8 or S16 into a SoundGrid stagebox for Waves eMotion LV1. OpenStagebox Manager installs
it, updates it and takes it out again.

> This is a pre-release (0.9.1). The firmware files it contains run on one real SD8 and one real S16. This version of the
> Manager has not programmed a real stagebox yet: they were written with the development tools, over the same USB
> protocol. **The S16 support is experimental.** Do not rely on any of it for a show until you have tested your own system.

OpenStagebox is an independent project. It is not affiliated with Behringer, Music Tribe or Waves Audio.

## What you need

- A Behringer SD8, hardware revision A, or a Behringer S16 with a Xilinx FPGA. The Manager checks this and refuses
  anything else.
- For the S16: the official Behringer firmware 3.1 already installed. The S16 does not say its version over USB, so the
  Manager asks you.
- A USB cable between the stagebox and the computer.
- For LV1: Windows 10 or 11, with your own licensed LV1 16.5. The LV1 driver does not exist for macOS.
- An isolated network for SoundGrid, with a switch that accepts 100 Mb/s devices.
- To go back to the original stagebox: the official Behringer update of your model, version 3.1. Download it from
  Behringer **before** you start. The Manager does not contain it.

No installation: copy `OpenStagebox-Manager.exe` where you like and open it. No internet connection is used.

Windows may show a SmartScreen warning, because this release is not signed. Compare the file with `SHA256SUMS` first:

```powershell
Get-FileHash .\OpenStagebox-Manager.exe
```

The macOS application is for macOS 14 or newer, on Apple silicon or Intel Macs. It is not notarized, so macOS may ask you to allow it in
**System Settings > Privacy & Security**.

## Before any firmware change

1. Mute and switch off amplifiers and powered speakers.
2. Switch off 48 V and unplug all microphones and sources.
3. Use a reliable power source, and a laptop with its charger connected.

## Choose and connect the stagebox

Choose your model in the **Stagebox** list at the top of the window. Only its operations, files and instructions are then
shown. The Manager remembers the choice and never changes it by itself. If the other model is connected, it says so and
writes nothing: the firmware of one model is never sent to the other.

| | SD8 | S16 |
|---|---|---|
| 1 | Switch it off | Switch it off |
| 2 | Connect its USB port to the computer | Connect its USB port to the computer |
| 3 | Switch it on **with the cable connected** | **Hold CONFIG** on the front panel while you switch it on |

This is the update mode: it carries no audio and no network. In normal use, switch the stagebox on **without** the USB
cable, and without holding CONFIG on the S16.

## Install, update, remove

Select an operation. The Manager runs its preflight checks at once: each one reads Pending, Checking, Passed,
Warning or Failed. The button at the bottom right stays grey until everything is ready, and the line beside it says why. You then see a summary, and nothing is changed before you confirm.

- **Install OpenStagebox firmware**: installs or updates the stagebox. Tick **Also install the driver for LV1** on the
  next page to do both at once. If either check fails, nothing is started.
- **Restore original firmware**: writes the official Behringer file you select.
- **Install LV1 driver**: installs or updates the LV1 module of the chosen stagebox only. Close LV1 first.
- **Uninstall LV1 driver**: removes that module. LV1 sessions and other modules are kept.

The driver operations are shown on Windows only. The SD8 and S16 drivers can be installed side by side.

While the firmware is being written, do not unplug the cable or switch the stagebox off.

## After writing the firmware

The stagebox confirms every block it receives, but its memory cannot be read back over USB. The real check is that it
starts.

### SD8

1. Switch the SD8 off and unplug the USB cable.
2. Connect the SoundGrid network to AES50 port **A**.
3. Set the rear output selector to **A1-8**, then switch the SD8 on.
4. Start LV1. The stagebox appears as **Music Tribe > SD8**.
5. In the Manager, answer whether the stagebox started.

Selector positions:

- **A1-8**: SD8, with the OpenStagebox LV1 driver.
- **A17-24**: seen by LV1 as a DiGiGrid IOX, without the driver.
- **A9-16**: reserved. Red flashes, no operation.

The selector is read at start-up: switch the SD8 off and on after changing it.

### S16

1. Switch the S16 off and unplug the USB cable.
2. Switch it on, without holding CONFIG.
3. **Look at the front panel before you plug anything in.** The S16 starts with the gains and the 48 V it had kept: 48 V may
   be on.
4. Hold **CONFIG** and turn **SELECT/ADJUST** until OUT +8 and OUT +16 are both off. If you changed something, switch the
   S16 off and on.
5. Connect the SoundGrid network to AES50 port **A** and start LV1. The stagebox appears as **Music Tribe > S16**.
6. In the Manager, answer whether the stagebox started.

Front panel modes, read at start-up:

- **OUT +8 and OUT +16 off**: S16, with the OpenStagebox LV1 driver.
- **OUT +16 alone**: seen by LV1 as a SoundStudio STG-1608, without the driver.
- **OUT +8 alone, or any SPLITTER mode**: refused, no operation.

While LV1 controls the S16, gains and 48 V are set from LV1 only.

## 48 V and first sound

> **48 V can damage equipment that is not made for it**, such as some ribbon microphones, unbalanced sources and line
> outputs. It also makes a loud noise when it is switched on or off.

- Gain and 48 V are set from LV1, or from the panel of the stagebox in LV1. The SD8 has no controls of its own for them.
- **The S16 gets back at start-up the 48 V it had kept.**
- **An LV1 session contains gains and 48 V. When you open it, LV1 sends them to the stagebox.** Check the 48 V buttons
  before you connect sources.
- Mute the channel, set 48 V, wait a few seconds, then open the channel.
- Never connect a stagebox output to an input that has 48 V.
- Closing LV1 or unplugging the network is not a safe way to remove 48 V. Switch it off in LV1 first.
- Start with low levels, and check every input and output you plan to use.

Limits: audio at 44.1 and 48 kHz only. At 88.2 or 96 kHz, LV1 can show the stagebox as connected although no audio passes.

## If something goes wrong

- **The stagebox is not found.** Check the model in the **Stagebox** list and the way to [connect it](#choose-and-connect-the-stagebox).
  Try another cable and a direct USB port.
- **Another model is connected.** Choose the connected model in the **Stagebox** list, or connect the selected one.
- **Programming was interrupted.** The stagebox does not start, but its update mode is intact. Connect it again in update
  mode and run the operation again.
- **It does not start after the update.** Check that the USB cable is unplugged. SD8: the selector must not be on A9-16.
  S16: CONFIG must not be held at start-up.
  Then write the firmware again, or restore the original firmware.
- **The stagebox needs the Behringer 3.x update first** (SD8). Use Restore original firmware with the official 3.1 file. It
  updates the controller. Then install OpenStagebox.
- **Waves LV1 is running.** Save the session and close LV1. The Manager never closes it for you.
- **LV1 does not show the stagebox.** Use port A, selector A1-8 on the SD8, OUT +8 and OUT +16 off on the S16, and install the
  driver. Then restart LV1.
- **LV1 offers a firmware update for the stagebox.** Refuse it. Update with the Manager only.
- **Firmware installed, LV1 driver not installed.** The stagebox is ready. Solve the LV1 problem shown, then run only
  Install LV1 driver.

Every error has a code and says whether anything was modified. To ask for help: **File > Save diagnostic report** (or **Tools > Diagnostics**). Nothing
is sent automatically. The report contains the stagebox serial, versions and paths, without your user name.

## Where your data is

`%LOCALAPPDATA%\OpenStagebox` on Windows, `~/Library/Application Support/OpenStagebox` on macOS: logs, driver backups
and the history of each stagebox. To keep it next to the program, for example on a USB stick, create a folder named
`OpenStagebox-Data` beside the executable.

## Command line

```powershell
.\OpenStagebox-Manager.exe status
.\OpenStagebox-Manager.exe install-driver --check-only
.\OpenStagebox-Manager.exe restore-factory C:\Downloads\SD8_update.zip
.\OpenStagebox-Manager.exe install-firmware --model s16
```

The command line works on the SD8 unless `--model s16` is given. Without `--yes`, the program asks for a confirmation. `--check-only` never changes anything.
