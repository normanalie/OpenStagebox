# Restoring the original firmware

You can always try to return an SD8 to the Behringer firmware. The USB update mode is stored in the original
controller, and OpenStagebox never writes to it.

## What you need

- An SD8, hardware revision A.
- The **official Behringer SD8/SD16 update, version 3.1**, downloaded by you from Behringer. Select the `.zip` or the
  `.exe` it contains.
- OpenStagebox Manager and a USB cable.

OpenStagebox does not contain or distribute any Behringer firmware. The Manager knows only the SHA-256 of the official
content, and refuses a modified file or another version, including 3.0. It reads the update; it does not run it.

Before you start, switch off amplifiers and 48 V, and unplug all sources.

## USB update mode

1. Switch the SD8 off.
2. Connect USB to the computer.
3. Switch it on with the cable connected.

The SD8 stays in this mode until the next power cycle, with no audio and no network. If the cable is still connected at
the next start, it enters the update mode again. This is the most common reason for an SD8 that "does not start".

## Restore

1. Put the SD8 in update mode and open the Manager.
2. Select **Restore original firmware**, then the official file.
3. Read the summary and confirm. Keep power and USB connected until the end.
4. Switch the SD8 off, **unplug USB**, then switch it on.
5. Connect an AES50 console to port A. The LED of port A turns green. Without a connection, both LEDs flash red.

From the command line:

```powershell
.\OpenStagebox-Manager.exe restore-factory C:\Downloads\SD8_update.zip
```

The Manager writes the audio/network part every time, and the controller part only if the SD8 has an older controller
version. OpenStagebox does not replace the controller firmware.

Restoring the stagebox does not remove the LV1 driver. Use **Uninstall LV1 I/O driver** for that.

## Interrupted programming

If USB or power fails during programming, the memory is only partly written and the SD8 does not start normally.

1. Switch it off.
2. Connect USB, then switch it on.
3. Run the same operation again, or restore the original firmware.

| Situation | Status |
|---|---|
| An image that did not start was replaced over USB | **Verified** several times with the development tools |
| Programming cut half-way, then repeated | Simulated only |
| Power lost while the **controller** part is being written | Not tried. The update mode is in a separate area that is not rewritten, so recovery is expected (**Inferred**) |

## If the SD8 is not detected

- Switch it off for a few seconds and repeat the update-mode steps in order.
- Try another cable and a direct USB port, without a hub.
- Close other update tools.
- Try the official Behringer updater on Windows. If it does not see the SD8 either, the problem is not caused by the
  installed firmware: suspect the cable, the port or the hardware.

## Status of this method

Writing the official 3.1 audio/network part has worked several times, and the controller part once, on one revision A
SD8, with the development tools from macOS (**Verified**). The same operation with OpenStagebox Manager has been tested
only with a simulated stagebox. Revision B is refused.

Developers can find the memory layout in [flash memory](../hardware/behringer/sd8/flash-memory.md).
