# OpenStagebox: rules for agents and contributors

Public repository. It must build and make sense alone, for someone who has nothing else.

## Map

| Path | Owner of |
|---|---|
| `firmware/targets/sd8/` | the only SD8 gateware and firmware. `fw/identity.h`: network identities. `constraints/sd8.ucf`: pins |
| `drivers/waves-lv1/` | the only LV1 driver. `devices/sd8/`: device code; `bundle/`: packaging |
| `manager/src/openstagebox/flashing/` | the only implementation of the SD8 USB protocol. `tools/flashing/` calls it |
| `manager/resources/manifests/` | versions, SHA-256 and validation statements of every released file |
| `docs/developer/validation-status.md` | what is proven, and how |

Never add a second implementation of something listed here.

## Commands

`make help`, `make test`, `make check`. Component details: the README of each folder.

## Hard rules

1. **No manufacturer content.** No Behringer, Midas or Waves file, extract, decompiled code, manual, picture, licence
   or key. Facts needed for interoperability are written in our own words. In doubt, leave it out and say so.
   One exception, decided by the owner: the Behringer SD8 and S16 front panel pictures, listed in `scripts/check_publication.py`.
2. **No compiled, captured or private file**: no `.bit`, `.dll`, `.exe`, capture, address, account, workstation path.
   `make check` enforces part of this. Do not widen its allowlist to make it pass.
3. **No reference to private material**, not even by name or link.
4. **Hardware is written only when its owner asks for it, each time.** Programming erases the stagebox memory. Never
   program, reset or power-cycle a unit from a test. Protect people and gear: 48 V and full-scale audio are real.
5. **Do not touch** clocks, synthesis options, placement seeds, pin constraints or the page order of the USB protocol
   without a hardware test plan. The sources must keep giving the released binaries until a new release is validated.
6. **Never change a pinned hash or version to make a build pass.** A new hash means a new build: validate it first.
7. **Say what was really tested.** Use the words of the validation status: Hardware, Software, Simulated, Pending.
   A result holds for the exact file that was tested.
8. **Do not weaken** authentication, signature or licence checks of any product.
9. Do not publish, push, tag or release without the owner's explicit approval.

## Conventions

- English for documents and new comments. Older source comments and console messages are in French: leave the strings,
  they are part of released binaries; translate comments only in a separate change that builds identical files.
- Small commits, one subject each. `make test` passes before a merge.
- Device-specific code stays in the folder of its device. Extract common code when a second device needs it.
