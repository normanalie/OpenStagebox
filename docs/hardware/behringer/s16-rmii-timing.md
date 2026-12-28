# RMII timing on port A (S16)

The FPGA makes the 50 MHz RMII clock, sends it to the LAN8720A, and samples what the PHY sends back. The FPGA tools do not
see this loop: "all constraints were met" says nothing about it.

## What went wrong

On 2026-12-28 an image received 1 to 3 damaged Ethernet frames per second on one S16, in two loads out of two; the
image before it had none in 6,849 frames, with the same cable, port and traffic (**Hardware**). The receiver had not
changed. Two weaknesses, both older than that image:

1. The flip-flop of the clock was meant to be in the I/O block, but `KEEP` made ISE ignore `IOB = TRUE`, with only a
   warning. Its place, and so the delay of the clock, changed with every build: 12.2 ns in the good image, 14.6 ns in
   the bad one.
2. The sampling instant was 15 ns after the clock edge inside the FPGA, not 5 ns as the comments said: the simulation left out
   the flip-flops of the I/O block. At that instant the PHY is allowed to be changing its outputs for most of the
   possible delays (`make -C firmware/targets/s16 test-rmii`).

That these two points are the cause is **Inferred** until the test below.

## Now

| Point | Before | Now |
|---|---|---|
| Clocks to both PHYs, `txen`, `txd` | flip-flops placed anywhere | `IOB = FORCE`: in the I/O block, or the build stops |
| Sampling instant, inside the FPGA | 15 ns | 5 ns (`RXPHASE = 1`, [`rmii_rx.v`](../../../firmware/targets/s16/rtl/eth/rmii_rx.v)) |
| Input delay of `rxd`, `crs_dv` | automatic (5) | 1: margin at both ends of the FPGA delays |
| Check of each build | none | [`check_rmii.py`](../../../toolchains/xilinx-ise/check_rmii.py): margins for the slowest and fastest FPGA |

LAN8720A data sheet, table 5.10, after the clock edge it receives: outputs valid at 14 ns at the latest, held for 3 ns;
its inputs need 4 ns before the edge and 1.5 ns after.

The SD8 target still has both weaknesses. Its released images show no such fault, but their place and route decides it.

## Test plan (rule 5 of AGENTS.md)

Only with the owner's agreement, over JTAG, nothing written to the flash. Nothing on the inputs that does not tolerate 48 V.
Same cable, port and traffic throughout; the host open, no audio at first.

JTAG register 0 is normally `0x3`. Bits 21:20 change the sampling instant, bit 22 releases ball R11. Always keep bits
1:0 at 3. Ignore the first second after a change, then note "bad CRC" and "received" with `sd8_read.py` at the start and end.

| Register 0 | Instant |
|---|---|
| `0x000003` | 5 ns, the normal one |
| `0x100003` | 10 ns |
| `0x200003` | 15 ns, the former one |
| `0x300003` | 0 ns |

1. **Normal use, 10 minutes.** Expected: no damaged frame, none lost, host replies complete.
2. **The four instants, 60 s each**, back to the normal one between them. At least one other instant should damage frames: this
   shows that the instant matters. If none does, the margin is large and the cause remains Inferred.
3. **Warm**, after 30 minutes, 10 minutes more at the normal instant.
4. **Transmit side**: port statistics of the switch, if it has any: no CRC error from the S16. The S16 cannot see these.
5. **Sound**: inputs and outputs, clock master then slave, no click for 10 minutes; gains and 48 V kept at the load.
6. A second S16 when there is one: one unit says nothing about the spread of the delays.

Refuse the image if step 1, 3 or 4 shows one damaged frame.
