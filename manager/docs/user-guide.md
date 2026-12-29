# OpenStagebox Manager: user guide

OpenStagebox turns a Behringer SD8 into a SoundGrid stagebox for Waves eMotion LV1. OpenStagebox Manager installs it,
updates it and takes it out again.

> This is a pre-release (0.9.2). Version 0.9.0 has programmed one real SD8 from Windows 11, both ways; 0.9.2 and the
> firmware 1.1.2 it contains have not been tried yet. Do not rely on
> it for a show until you have tested your own system.

OpenStagebox is an independent project. It is not affiliated with Behringer, Music Tribe or Waves Audio.

## What you need

- A Behringer SD8, hardware revision A. The Manager checks this and refuses anything else.
- A USB cable between the SD8 and the computer.
- For LV1: Windows 10 or 11, with your own licensed LV1 16.5. The LV1 driver does not exist for macOS.
- An isolated network for SoundGrid, with a switch that accepts 100 Mb/s devices.
- To go back to the original SD8: the official Behringer SD8 update, version 3.1. Download it from Behringer
  **before** you start. The Manager does not contain it.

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

## Connect the SD8

1. Switch the SD8 off.
2. Connect its USB port to the computer.
3. Switch it on **with the cable connected**. This is its update mode: it carries no audio and no network.

The Manager then shows the SD8. In normal use, always switch the SD8 on **without** the USB cable.

## Install, update, remove

Select an operation. The Manager runs its preflight checks at once: each one reads Pending, Checking, Passed,
Warning or Failed. The button at the bottom right stays grey until everything is ready, and the line beside it says why. You then see a summary, and nothing is changed before you confirm.

- **Install OpenStagebox firmware**: installs or updates the SD8. Tick **Also install the SD8 driver for LV1** on the
  next page to do both at once. If either check fails, nothing is started.
- **Install SD8 driver for LV1**: installs or updates the LV1 module only. Close LV1 first.
- **Restore original firmware**: writes the official Behringer file you select.
- **Uninstall SD8 driver**: removes the module. LV1 sessions and other modules are kept.

- **Install S16 driver for LV1**, **Uninstall S16 driver**: the same for the S16 module. It serves only an S16 that already runs
  OpenStagebox: this Manager does not program the S16.

The driver operations are shown on Windows only.

While the firmware is being written, do not unplug the cable or switch the SD8 off.

## After writing the firmware

The SD8 confirms every block it receives, but its memory cannot be read back over USB. The real check is that it
starts:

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

## 48 V and first sound

> **48 V can damage equipment that is not made for it**, such as some ribbon microphones, unbalanced sources and line
> outputs. It also makes a loud noise when it is switched on or off.

- Gain and 48 V are set from LV1 or from the SD8 panel. The stagebox has no controls of its own for them.
- **An LV1 session contains gains and 48 V. When you open it, LV1 sends them to the SD8.** Check the 48 V buttons
  before you connect sources.
- Mute the channel, set 48 V, wait a few seconds, then open the channel.
- Never connect an SD8 output to an input that has 48 V.
- Closing LV1 or unplugging the network is not a safe way to remove 48 V. Switch it off in LV1 first.
- Start with low levels, and check every input and output you plan to use.

Limits: audio at 44.1 and 48 kHz only. At 88.2 or 96 kHz, LV1 can show the SD8 as connected although no audio passes.

## If something goes wrong

- **The SD8 is not found.** Switch it off, connect USB, then switch it on. Try another cable and a direct USB port.
- **Programming was interrupted.** The SD8 does not start, but its update mode is intact. Switch it off, then on with
  USB connected, and run the operation again.
- **It does not start after the update.** Check that the USB cable is unplugged and that the selector is not on A9-16.
  Then write the firmware again, or restore the original firmware.
- **The stagebox needs the Behringer 3.x update first.** Use Restore original firmware with the official 3.1 file. It
  updates the controller. Then install OpenStagebox.
- **Waves LV1 is running.** Save the session and close LV1. The Manager never closes it for you.
- **LV1 does not show the SD8.** Use port A and selector A1-8, and install the driver. Then restart LV1.
- **Firmware installed, LV1 driver not installed.** The SD8 is ready. Solve the LV1 problem shown, then run only
  Install SD8 driver for LV1.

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
```

Without `--yes`, the program asks for a confirmation. `--check-only` never changes anything.
