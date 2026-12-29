# Troubleshooting

## Port LEDs

With the OpenStagebox firmware, the LEDs of AES50 ports A and B show:

| LED | Meaning | What to do |
|---|---|---|
| A green, steady | connected to LV1, clock good | nothing |
| A green, short red flash every 2 s | Ethernet link, but no controller uses the stagebox | start LV1 and add the SD8 |
| A flashes red quickly, without pause | no Ethernet link | check the cable, the switch and port A |
| A alternates green and red every half second | connected with a fault: clock not locked, lost network frames, or another device with the same address | check the clock master in LV1 and the network load |
| B off | no link on port B | normal |
| B green, short red flash every 2 s | a cable is connected to B | move the network to port A; B is not used |
| A and B flash red three times, then pause | start-up refused | set the selector to A1-8 or A17-24, then switch the SD8 off and on |
| A and B green in turn | Identify | stops by itself after 10 s at most |
| All off | update mode, or no converter clock | unplug USB and switch the SD8 off and on |

Identify was checked on a real SD8. The other patterns follow the firmware and its tests; not all were recorded on
hardware.

## Stagebox and USB

| Problem | Solution |
|---|---|
| The Manager does not find the stagebox | Check the model in the **Stagebox** list. SD8: switch it off, connect USB, **then** switch it on. S16: hold **CONFIG** while you switch it on. An SD8 switched on before the cable is connected is not visible. Try another cable and a direct USB port |
| The SD8 has no network, no audio and no link | The USB cable was connected at power-on, so it is in update mode. Unplug it, then switch off and on |
| Programming was interrupted | Repeat it: see [interrupted programming](../recovery/factory-restoration.md#interrupted-programming) |
| It does not start after an update | Check USB and the selector. Then write the firmware again, or [restore the original](../recovery/factory-restoration.md) |
| "The stagebox needs the Behringer 3.x update first" | Run **Restore original firmware** with the official 3.1 file, then install OpenStagebox |
| "Another model is connected" | Choose the connected model in the **Stagebox** list, or connect the selected one |
| "This stagebox is not supported" | Revision B or another model: see [supported devices](supported-devices.md) |
| "The stagebox is in use by another program" | Close the Behringer updater or a second Manager window |

## LV1

| Problem | Solution |
|---|---|
| The SD8 does not appear | Use port A, selector on A1-8 and the driver installed. Restart LV1: it loads drivers only at start-up |
| It appears as DiGiGrid IOX | The selector is on A17-24. Set A1-8, then switch the SD8 off and on |
| "Incompatible devices were found" | Firmware and driver do not match. Install both from the same Manager release, then restart LV1 |
| The S16 does not appear | OUT +8 and OUT +16 must be off, without SPLITTER. Then switch it off and on, and restart LV1 |
| The S16 appears as an STG-1608 | OUT +16 is lit. Switch it off with CONFIG and SELECT/ADJUST, then restart the S16 |
| LV1 offers a firmware update for the stagebox | Refuse it. Update with the Manager only |
| Red clock indicator | Check that a clock master is selected in LV1. Try the SD8 as master |
| Connected, but no audio | Check that the session runs at 44.1 or 48 kHz, then the patch. If it happens as a clock slave after a rate change, restart LV1 and save a report |
| Distorted input | Lower the gain. The preamp stops at 45 dB, and LV1 may allow more in IOX mode |
| The driver cannot be installed | Close LV1. If Windows refuses access, use **Restart as administrator** |
| "Firmware installed, LV1 driver not installed" | The SD8 is ready. Solve the LV1 problem shown, then run **Install LV1 driver** only |

## 48 V

- No 48 V on an input: check its button in LV1. The original controller switches inputs on one after the other.
- S16: 48 V kept by the stagebox comes back when you switch it on. Look at its front panel.
- Unexpected 48 V: a session was opened with 48 V saved. Switch it off in LV1, then save the session.
- To be certain that 48 V is off, switch it off in LV1 and measure, or switch off the stagebox and wait before you
  connect sensitive equipment.

## Ask for help

Use **File > Save diagnostic report** (or **Tools > Diagnostics**) in the Manager. Nothing is sent automatically. The report contains the stagebox
serial, versions and paths, without your user name. The LV1 driver also writes logs in `%ProgramData%\SD8 Control` or `%ProgramData%\S16 Control`.
Remove serials and network addresses before you publish either of them.
