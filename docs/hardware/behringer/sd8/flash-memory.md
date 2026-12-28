# SD8 revision A: configuration flash

Labels are defined in the [hardware overview](index.md). This page describes observable behaviour: what is sent over
USB, and what the flash then contains.

> **Warning.** Programming replaces the image that the FPGA loads at power-up. An incorrect image or page order leaves
> the stagebox without a working FPGA until it is programmed again. Keep a known good image at hand, and use the
> Manager rather than your own sender.

## Memory

| Property | Value | Status |
|---|---|---|
| Part | AT45DB081E, 8 Mbit (1 MB) | **Verified** by JEDEC identifier |
| Page size | 256 bytes (binary mode) | **Verified** |
| Address 0 | image length, 4 bytes, big-endian | **Verified** by readback |
| Address 4 onwards | raw FPGA configuration stream, without the `.bit` file header | **Verified** by readback |
| Programming page | page n of 2048 bytes is stored at address n x 2048 | **Verified** by readback |

The FPGA ignores the length and searches for its synchronisation word. The stream contains its own CRC, so an FPGA
that configures has read every frame correctly.

## Image size

| Image | Bytes written | Pages of 2 KB | Result on hardware |
|---|---|---|---|
| Largest image sent in plain ascending order | 511,844 | 250 | **Verified** |
| First image with the program in block RAM | 578,864 | 283 | **Verified** with the ordering rule |
| Dual-identity image, version 1.1.1 | 592,792 | 290 | **Verified** with the ordering rule |
| Same design, version 1.1.2 | 592,792 | 290 | not tried |
| Uncompressed XC3S1400A stream | 594,412 | 291 | upper bound, never programmed |

The number of pages is `ceil((bytes + 4) / 2048)`. Size depends on the number of non-repeated configuration frames,
596 bytes each, not on the amount of logic. Initial content in a block RAM makes most frames of its column non-empty.
A program stored there therefore brings the image close to the uncompressed size.

## Behaviour of the USB update mode

Two effects matter for images larger than 250 pages. Both give an image that is acknowledged in full but does not
start.

### 1. The length field

A 263-page image sent with its true length left the **entire** flash at zero. Sent with a smaller length, the same
image did not trigger this (**Verified**). The exact threshold is **Unknown**; it lies between 250 and 263 pages.

Rule: up to 250 pages, send the true length. Above, send 510,716, a value known to be safe. This has no effect on the
FPGA.

### 2. The second write

Writing page n erases and programs page n, and **also programs the same data, without erasing, into another page**.
Programming without erasing can only clear bits, so the other page becomes the logical AND of both contents.

```text
g(n) = ((n >> 4) & 0xF) << 5 | (n & 0x1F)
```

| Page written | Page also affected |
|---|---|
| 0 to 15 | itself, no effect |
| 16 to 26 | 48 to 58 |
| 128 to 143 | 256 to 271 |
| 256 to 271 | 0 to 15 |
| 272 to 282 | 48 to 58 |

This rule reproduces exactly the damaged pages found by reading the flash back after four programming runs
(**Verified** up to page 282; the 290-page images confirm it by starting). For pages above 289 it is **Inferred**.

Below page 256, g(n) is never lower than n. In ascending order the damaged page is always rewritten later, so small
images are safe. From page 256, g(n) is lower than n and ascending order damages pages already written.

### Safe order

Send every page **before** the page it affects: the later erase of that page removes the damage. The relation has no
cycle up to 512 pages, so such an order always exists:

1. For each page, count the steps of g needed to reach a page that maps to itself or lies outside the image.
2. Send page 0 once at the start, as in all successful runs.
3. Send all pages, page 0 included, in decreasing order of that count.

For 283 pages this makes 284 transfers. The reference implementation is `fpga_pages()` and `send_order()` in
[`sdx_protocol.py`](../../../../manager/src/openstagebox/flashing/backends/sdx_protocol.py).

Simply sending some low pages again at the end is **not** a substitute: both variants tried on a 283-page image failed
(**Verified**).

## No readback over USB

The update mode acknowledges each page but offers no known read command. The Manager cannot back up the installed
image or compare it after programming. The evidence of success is that the FPGA starts.

## Read-only JTAG bridge

For development, [`sd8_flash_bridge.py`](../../../../tools/diagnostics/sd8_flash_bridge.py) reads the flash through a
small gateware loaded into FPGA RAM over [JTAG](index.md#jtag-header-x4). Two complete passes gave identical data
(**Verified**).

- The bridge accepts only read opcodes. Writes, erases and the irreversible page-size command are refused in logic.
- The flash shares its bus with the controller. The bridge drives the bus only after one second without activity.
- The controller releases the bus when FPGA configuration fails at start-up. The tool causes this by restarting
  configuration repeatedly while the stagebox powers up. Nothing is written, and a power cycle restores normal use.
- **Disconnect the converter board first.** Neither the unconfigured FPGA nor the bridge holds ball L2 high.
- Never program the bridge image into the flash.

Flash contents may include the manufacturer's image. Do not publish or share dumps.
