# Adding a stagebox

Only the Behringer SD8 revision A is supported today. This page describes what a second device needs and where its
code would go. No date or model is promised.

## Where things go

| Part | Location | Example |
|---|---|---|
| FPGA image and processor program | `firmware/targets/<device>/` | [`firmware/targets/sd8`](../../firmware/targets/sd8/README.md) |
| Hardware documentation | `docs/hardware/<manufacturer>/<device>/` | [SD8](../hardware/behringer/sd8/index.md) |
| Manager device definition | `manager/resources/devices/<device>.json` | [`sd8.json`](../../manager/resources/devices/sd8.json) |
| Manager programming backend | `manager/src/openstagebox/flashing/backends/` | [`sdx_hid.py`](../../manager/src/openstagebox/flashing/backends/sdx_hid.py) |
| LV1 driver | `drivers/waves-lv1/devices/<device>/` | [`driver.c`](../../drivers/waves-lv1/devices/sd8/driver.c) |

## Order of work

### 1. Establish the hardware facts

Do this before writing any gateware. Record each answer with its label: **Verified**, **External**, **Inferred** or
**Unknown**.

| Question | Why it matters |
|---|---|
| Exact board revision and FPGA part | an image is valid for one FPGA only; revisions may share a product name |
| Recovery path | the original state must be restorable after a bad image, **proven on a real unit before any new image** |
| Programming method, image format and size limits | large images may expose behaviour that small ones hide |
| FPGA pinout, with the direction of every ball | a wrong output can damage the board |
| Lines that are dangerous when floating | 48 V, relays, mute, converter reset |
| Clocks: oscillators, PLL, Ethernet reference clock | decides whether a network clock can be followed |
| Converter format and channel order | confirmed with a signal, channel by channel |
| Path of gain and 48 V | original controller, shift chain or bus |
| What the original controller checks at start-up | it may reject an unknown image |
| Ethernet speed | the channel count must fit; 100 Mb/s was enough for 8 x 8 |

Useful methods: continuity checks with power off, JTAG boundary-scan sampling while the original image runs, recording
bus traffic, and reading component datasheets. Disconnect converter and preamplifier boards before any test that
releases the FPGA outputs.

Do not add manufacturer firmware, service documents, schematics or flash dumps to the repository.

### 2. Bring up the target in small steps

1. A passive image with no active output, then the return to the original image.
2. Clocks, Ethernet link and status over JTAG.
3. The dialogue with the original controller, if it is kept.
4. The network control plane, without audio.
5. The audio clock, as master and then as slave.
6. Converters, with the preamplifiers disabled in logic.
7. Gain, then 48 V on one channel with nothing connected.

Each step needs a simulation test first and a recorded hardware result afterwards.

### 3. Add a Manager definition, disabled

Create the JSON file with `"enabled": false` and `"supported": false` for every revision. A disabled entry lets the
Manager name the device and refuse it, which is safer than not recognising it: the SD16, for example, is expected to
share its USB identifiers with the SD8.

| Field | Content |
|---|---|
| `id`, `manufacturer`, `model` | stable identifier and display names |
| `enabled` | `false` until the device is validated |
| `backend`, `usb_vid`, `product_pattern` | programming interface and exact match; `null` when unknown |
| `revisions[]` | per revision: `supported`, `usb_pid`, `fpga`, `fpga_idcode`, `factory_restore`, optional `note` |
| `controller_versions` | original controller versions known to work |
| `capabilities`, `host_integrations`, `limitations` | what the Manager may offer and must state |

Leave unknown values `null` or the list empty. Never fill them with a guess.

### 4. Add a host driver

Create `drivers/waves-lv1/devices/<device>/` with the device's own identity, channel count, gain range and panel. Keep
the version reported by the firmware and the one declared by the driver consistent: the host compares them.

### 5. Enable it

Set `supported` and `enabled` only when all of the following were done on a real unit of that revision:

- programming, interruption and repetition of the programming, return to the original image;
- audio on every input and output, at every announced rate;
- gain over the whole range and 48 V on every channel;
- clock master and slave, and changes between the two;
- a run of several hours without errors.

State what was tested, with which host version, in the device documentation.

## Sharing code

Start by copying what you need from the SD8 target. Do **not** create shared modules in advance: with one supported
device, nobody knows which parts are really common. Move a file to a shared location when two working targets use it
unchanged, and only with tests for both.
