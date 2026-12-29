# Installation

Alternative firmware that lets a Behringer SD8 or S16 stagebox join a Waves SoundGrid network while keeping control of its
preamps.

> [!WARNING]
> This is a **pre-release**, not ready at all for live use. I developed it in my spare time and tested it on a single
> SD8 and a single S16, with my own LV1 setups, on my own network. Read the [known limitations](known-limitations.md) and the
> [validation status](../developer/validation-status.md) to know exactly what you are dealing with.

> [!CAUTION]
> I would not use it at a show myself in its current state. The S16 support is **experimental**: it is only a few days old.

OpenStagebox is an independent project. Its sources are public and outside contributions are welcome. It is in no way
affiliated with Behringer, Music Tribe or Waves. All the work presented here comes from reverse engineering of the
hardware and of public resources. See the [disclaimer](../../DISCLAIMER.md).

## What you need

- A Behringer SD8, hardware revision A, or a Behringer S16 with a Xilinx FPGA. The revisions cannot be told apart from the
  outside, but the installer stops you if your stagebox is not the right one.
- For the S16: the official Behringer firmware 3.1 already installed. Update it with the Behringer program first if needed.
- A USB type B cable (printer cable).
- For the LV1 driver, if you want to use it: Windows 10 or 11, with a valid installation of LV1 16 or 16.5. Without
  the driver, LV1 can use the SD8 as a DiGiGrid IOX, and the S16 as a SoundStudio STG-1608.
- To go back to the original firmware: the firmware published by Behringer on its website.

## Before you start

1. Unplug every XLR and network cable connected to the stagebox.
2. Make sure the power cable and the USB cable you use are reliable.

## Windows and macOS

1. Download OpenStagebox Manager from the [latest release](https://github.com/normanalie/OpenStagebox/releases/latest):
   `OpenStagebox-Manager.exe` for Windows, `OpenStagebox-Manager-macos.zip` for macOS 14 or newer (Apple silicon or Intel).
2. Close LV1.
3. Open the Manager. Nothing needs to be installed.
   - Windows may show a SmartScreen warning, because this release is not signed: choose **More info**, then
     **Run anyway**.
   - On macOS, open the zip first. The application is not notarized, so macOS refuses it the first time: open
     **System Settings > Privacy & Security**, find the message about OpenStagebox Manager at the bottom, and choose
     **Open Anyway**.

Then follow the steps below.

## Step by step with the Manager

The screens are the same on Windows and macOS, except for the LV1 driver, which exists on Windows only: on macOS,
its two operations and the **Also install the driver for LV1** option are not shown. The pictures show an SD8; the S16 has the
same screens.

### 1. Choose and connect the stagebox

Choose your model in the **Stagebox** list at the top. Only its operations and instructions are then shown. Without a
stagebox, the Manager waits and reminds you how to connect it:

![Manager home page, no stagebox detected](images/manager/home-empty.png)

1. Switch the stagebox off.
2. Connect its USB port to the computer.
3. SD8: switch it on **with the cable connected**. S16: **hold CONFIG** on the front panel while you switch it on.

This is the update mode: it carries no audio and no network. In normal use, always switch the stagebox on **without** the
USB cable, and without holding CONFIG on the S16.

The firmware of one model is never written to the other. If the other model is connected, the Manager says so and waits.

### 2. Choose the operation

The Manager now shows the stagebox and its hardware revision:

![Manager home page with an SD8 connected in USB update mode](images/manager/home.png)

![The same page with the S16 chosen and connected](images/manager/home-s16.png)

Select an operation:

- **Install OpenStagebox firmware**: installs or updates the stagebox. On Windows, the next page can also install the LV1
  driver.
- **Restore original firmware**: writes the official Behringer file you select.
- **Install LV1 driver** (Windows only): installs or updates the LV1 module of the chosen stagebox only.
- **Uninstall LV1 driver** (Windows only): removes the module. LV1 sessions and other modules are kept.

The preflight checks run at once: each one reads Pending, Checking, Passed, Warning or Failed. The warning **Backup and
recovery** is normal: the stagebox cannot be read back, so going back needs the Behringer file. The button at the bottom
right stays grey until everything is ready, and the line beside it says why. Click it.

### 3. Check the summary and confirm

Nothing is changed before you confirm:

![Summary of the installation, with the two statements to confirm](images/manager/confirm.png)

1. On Windows, keep **Also install the driver for LV1** ticked to install both at once. If either check fails,
   nothing is started.
2. Read the summary: stagebox, hardware, firmware to install, LV1 version and driver.
3. Tick the statements under **Before you start**, once they are true. The S16 has one more: that it runs the Behringer
   firmware 3.1.
4. Click **Install**.

### 4. Wait for the end of the writing

![Firmware being written, 120 of 291 blocks](images/manager/progress.png)

It takes about a minute. Do not unplug the cable or switch the stagebox off, and do not close the Manager. **Show technical
details** shows every block that the stagebox acknowledges.

### 5. Check that the stagebox starts

The stagebox confirms every block it receives, but its memory cannot be read back over USB. The real check is that it
starts, so the Manager lists the next steps and waits for your answer:

![Result page: firmware written, start-up to check, LV1 driver verified](images/manager/result.png)

Follow the steps of [after writing the firmware](#after-writing-the-firmware), then answer **The stagebox starts
normally** or **It does not start**. **Check later** goes back to the home page without answering.

![Installation confirmed](images/manager/confirmed.png)

### Install the LV1 driver only

On Windows, with LV1 closed, choose **Install LV1 driver**. No stagebox is needed:

![Summary of the LV1 driver installation](images/manager/driver.png)

Start LV1 again afterwards: it reads the devices only when it starts.

### Go back to the Behringer firmware

Choose **Restore original firmware**, click **Select file…** and pick the official update, the `.zip` or the `.exe`.
The Manager checks it before anything is written:

![Restore page with the Behringer file selected](images/manager/factory-ready.png)

Then confirm and wait, as for an installation. See also [factory restoration](../recovery/factory-restoration.md).

## Linux

There is no Manager build for Linux. The command-line tool `tools/flashing/sd8_flash.py` of this repository writes
the same firmware over USB, with the same code as the Manager. It needs Python 3.11 or newer and git.

1. Download the firmware, `openstagebox-sd8-1.1.2.bit` or `openstagebox-s16-1.1.1.bit`, from the
   [latest release](https://github.com/normanalie/OpenStagebox/releases/latest).

2. Get the tool and its only dependency, `hidapi`:

   ```bash
   git clone https://github.com/normanalie/OpenStagebox.git
   cd OpenStagebox
   python3 -m venv .venv
   .venv/bin/pip install hidapi
   ```

3. Let your user open the stagebox over USB without root. For the S16, write `00d2` instead of `00d5`. Create `/etc/udev/rules.d/70-openstagebox.rules`:

   ```text
   SUBSYSTEM=="usb", ATTR{idVendor}=="1397", ATTR{idProduct}=="00d5", TAG+="uaccess"
   KERNEL=="hidraw*", ATTRS{idVendor}=="1397", ATTRS{idProduct}=="00d5", TAG+="uaccess"
   ```

   Then reload the rules:

   ```bash
   sudo udevadm control --reload-rules
   sudo udevadm trigger
   ```

4. Check the file without opening any device:

   ```bash
   .venv/bin/python tools/flashing/sd8_flash.py ~/Downloads/openstagebox-sd8-1.1.2.bit --dry-run
   ```

5. Do the steps of [before you start](#before-you-start), then connect the SD8 as in
   [step 1](#1-choose-and-connect-the-stagebox).
6. Write the firmware. The tool shows the stagebox it found and asks for a confirmation:

   ```bash
   .venv/bin/python tools/flashing/sd8_flash.py ~/Downloads/openstagebox-sd8-1.1.2.bit
   ```

For the S16, add `--device s16` to both commands. Without it, the tool writes to an SD8 only.

7. Check that the stagebox starts: see [after writing the firmware](#after-writing-the-firmware).

To go back to the Behringer firmware, give the official update instead:

```bash
.venv/bin/python tools/flashing/sd8_flash.py --factory ~/Downloads/SD8_SD16_Firmware_3.1.zip
```

For the S16: `--device s16 --factory` with the official S16 update.

## After writing the firmware

The stagebox confirms every block it receives, but its memory cannot be read back over USB. The real check is that it
starts.

### SD8

1. Switch the SD8 off and unplug the USB cable.
2. Connect the SoundGrid network to AES50 port **A**.
3. Set the rear output selector to **A1-8**, or to **A17-24** without the LV1 driver, then switch the SD8 on.
4. The LED of port A turns green within 15 seconds. It flashes red briefly until LV1 takes the stagebox.
5. Start LV1. The stagebox appears as **Music Tribe > SD8**, or as a DiGiGrid IOX with the selector on A17-24.
6. In the Manager, answer whether the stagebox started.

Selector positions:

- **A1-8**: SD8, with the OpenStagebox LV1 driver.
- **A17-24**: seen by LV1 as a DiGiGrid IOX, without the driver.
- **A9-16**: reserved. Red flashes, no operation.

The selector is read at start-up only. If you move it by accident while the SD8 is on, nothing happens. To change
the mode, switch the SD8 off and on.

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

Every error of the Manager has a code and says whether anything was modified. See
[troubleshooting](troubleshooting.md) for the common cases, [factory restoration](../recovery/factory-restoration.md)
to go back to the Behringer firmware, and [known limitations](known-limitations.md) before a show.

If your problem is not there, [open an issue](https://github.com/normanalie/OpenStagebox/issues/new) and attach the
logs:

- **Manager**: choose **File > Save diagnostic report…** and attach the text file it writes. It contains the
  versions, the stageboxes found, LV1 and the log of the session. The full logs are in **Tools > Diagnostics… > Open
  logs folder**.
- **Linux**: copy everything the command printed in the terminal.

Say what you did, what you expected and what happened, with your model, the position of the SD8 output selector or the front panel mode of the S16, and your LV1 version.

## Command line

```powershell
.\OpenStagebox-Manager.exe status
.\OpenStagebox-Manager.exe install-driver --check-only
.\OpenStagebox-Manager.exe restore-factory C:\Downloads\SD8_update.zip
.\OpenStagebox-Manager.exe install-firmware --model s16
```

The command line works on the SD8 unless `--model s16` is given. Without `--yes`, the program asks for a confirmation. `--check-only` never changes anything.
