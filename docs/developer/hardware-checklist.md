# Hardware checklist

To complete on a real SD8 (revision A) with `OpenStagebox-Manager.exe` before calling a release validated. **No line
has been run with the Manager yet.** Speakers off and microphones unplugged until section C. Each programming erases
what the stagebox contains.

Never connect an SD8 output to an input that has 48 V. Keep completed checklists private or remove the serial.

Release: ______  SHA-256: ______  Windows: ______  LV1: ______  SD8 serial: ______  Date / tester: ______

## A. Programming from Windows

| # | Action | Expected | Result |
|---|---|---|---|
| A1 | SD8 on, **without** USB, then plug USB | not shown | |
| A2 | SD8 switched on with USB | "SD8, revision A", controller 03.00 | |
| A3 | Install firmware, check page, then Cancel | "Nothing was modified", SD8 still starts | |
| A4 | Restore original firmware with the official 3.1 file | all blocks acknowledged; starts as a normal SD8 | pass, Manager build `e346396d`, Windows 11, 2026-12-18 |
| A5 | Install OpenStagebox 1.1.1 | all blocks acknowledged; starts without USB | pass, Manager build `e346396d`, Windows 11, 2026-12-18; pass with build 73cb996, Manager build `9a66e588`, Windows 11, 2026-12-18 |
| A5b | Install OpenStagebox 1.1.2 over 1.1.1 | all blocks acknowledged; starts without USB | |
| A6 | Unplug USB half-way through an installation | error, then recovery instructions | |
| A7 | Power on again with USB and repeat A5 | starts normally | |
| A8 | Two stageboxes in update mode | refused until one is selected | |

Do A4 first: it proves the way back before anything else is changed. A6 is deliberate damage: run it only once A4
and A5 have passed.

## B. LV1 driver

| # | Action | Expected | Result |
|---|---|---|---|
| B1 | Install the driver while LV1 is open | refused, nothing modified | |
| B2 | Close LV1, install | 9 files verified | pass, Manager build `e346396d`, Windows 11, 2026-12-18 |
| B3 | Start LV1, selector A1-8 | "Music Tribe > SD8", no "Incompatible devices" | |
| B4 | Driver from the Manager: SHA-256 of the DLL noted (expected `a8f75a13…`), loaded by LV1, panel opened | device online; picture, tag, gain rings, 48 V buttons and meters aligned and working | loaded and panel opened, Manager build `7f0ddc34`, Windows 11, 2026-12-18 |
| B4b | SD8 driver 1.1.2.0 with firmware 1.1.2: DLL `29bdb4f2…`, loaded by LV1 | device online, no firmware update proposed | |
| B4c | S16 driver 1.0.1.0 (DLL `7b510f31…`) installed, updated and removed by the Manager | the SD8 module is untouched each time | |
| B5 | Uninstall, start LV1 | SD8 module gone; other modules and sessions intact | pass, Manager build `e346396d`, Windows 11, 2026-12-18 |
| B6 | Complete installation from a factory SD8 | both components installed | |

## C. Audio system (through LV1)

| # | Test | Expected | Result |
|---|---|---|---|
| C0 | Firmware 1.1.2: pink noise through each input, transfer function against the source, 100 Hz to 10 kHz | mean coherence at least 0.98; 1.1.1 gives about 0.70 | |
| C0b | Port A receive, firmware 1.1.2: `bad CRC` of `sd8_read.py`, 10 min with traffic | 0 more | |
| C1 | Inputs 1 to 8, one at a time | right channel only, no noise on others | |
| C2 | Outputs 1 to 8, one at a time | right connector only | |
| C3 | Gain on each input | 0 to 45 dB in 2.5 dB steps, level follows | |
| C4 | 48 V on each input, measured with a meter, nothing else connected | about 48 V only where enabled; 0 V when disabled and after power-off | |
| C5 | Clock: SD8 master, 44.1 and 48 kHz | locked, clean audio for 10 min | |
| C6 | Clock: SD8 slave of another device, 44.1 and 48 kHz | locked, clean audio for 10 min | |
| C7 | 88.2 and 96 kHz | no audio (known limit), returns at 48 kHz | |
| C8 | Unplug and replug the network | audio returns, 48 V and gain as set in LV1 | |
| C9 | Identify | port LEDs alternate | |
| C10 | 4 hours of continuous audio | no dropout | |
| C11 | Clock: with a commercial SoundGrid device on the network and the SD8 master, move the master in LV1 to the other device, then back to the SD8; at 48 kHz, then 44.1 kHz. Restart LV1 after programming | each time within a few seconds: the new master green, the old one follows (SOE), audio returns on both; never INT at 0 Hz or SOE in blue left on screen | |

## D. Computer

| # | Test | Expected | Result |
|---|---|---|---|
| D1 | Windows 10 x64 and a fresh Windows 11, standard user, network unplugged | opens, finds the SD8 | |
| D2 | Display scaling at 100, 150 and 200 % | readable, nothing cut off | |
| D3 | macOS: open the `.app`, A2 and A5 | same result as Windows | |

## E. Two LV1 systems sharing the SD8

LV1 A takes the SD8 and shares it with LV1 B, as in the LV1 documentation. Audio as in section C.

| # | Test | Expected | Result |
|---|---|---|---|
| E1 | ID in B (guest) | port LEDs alternate, as in C9; stop after 10 s or when ID is released | pass, 9850050 |
| E2 | ID in A while shared | same | pass, 9850050 |
| E3 | Transfer management to B, change the routing in B | audio follows the new routing; the old one stops | pass, 9850050: audio in both, same server buffer on both |
| E4 | In the managing LV1, make the SD8 clock master, 44.1 and 48 kHz | SD8 master, the others lock to it | pass, 9850050: master, and slave to a commercial SoundGrid device, at the rate in use (the other rate not tried) |
| E5 | Unshare, then try to take the SD8 from B | B cannot take it while A has it | pass, 9850050 (management transferred to B: nobody else can take it unless shared) |
| E6 | Gear, Share and firmware buttons of the SD8 in B, compared with a commercial SoundGrid device shared the same way | same state for both; note any difference | pass, 9850050: same state |

## F. Change of the LV1 server buffer while audio plays

Full patch: the 8 inputs of the SD8 to the server, server outputs to the SD8, and the 8 inputs device-to-device to the LV1
PC driver as well. A commercial SoundGrid device is on the network with the same kind of links. Audio as in section C,
**amplifiers and headphones off**: a stuck master has been seen at about +74 dBFS. Capture on the LV1 PC during the whole
test, and read the SD8 console after each change.

| # | Test | Expected | Result |
|---|---|---|---|
| F1 | SD8 clock slave: server buffer 224, 80, 224, three times, while a signal plays | no SD8 channel clipping in LV1; master meter normal; SD8 error counter in LV1 close to the commercial device's at each change | |
| F2 | Same as F1 with the SD8 clock master | same | |
| F3 | `python3 tools/diagnostics/sg_switch.py --ref <commercial device MAC> --sd8 <SD8 MAC> <capture files>` | SD8: gap 0 at every change; first new date within one packet of the commercial device's (as slave of a master that does not announce its date, note the difference instead) | |
| F4 | SD8 console after each change | `bascule <token> +0005` (or a small value), never `+ffff` | |

Copy the results to [validation status](validation-status.md), with the exact build.
