# Building and testing the firmware

The tests need no hardware and no Xilinx software. Only the FPGA image needs ISE 14.7.

## Tools

| Tool | Needed for | Where to get it |
|---|---|---|
| `make`, a C compiler | everything | system packages |
| Python 3.11 or later | tests and tools | python.org or system packages |
| Icarus Verilog | simulation | `brew install icarus-verilog`, `apt install iverilog` |
| `riscv32-unknown-elf-gcc` | processor program | RISC-V GNU toolchain with `rv32i` / `ilp32` support |
| ISE 14.7 | FPGA image | AMD/Xilinx, with **your own** account and licence |
| OpenOCD 0.12 | JTAG diagnostics | `brew install open-ocd`, `apt install openocd` |

OpenStagebox distributes neither ISE nor a licence file. If your RISC-V compiler has another prefix, pass it in
`CROSS`, trailing hyphen included, for example `CROSS=riscv-none-elf-`. The S16 program leaves
about 50 bytes free: build it with GCC 16.1, the version of the released image. Another version may make it too large.

## Tests

From the repository root:

```sh
make -C firmware/targets/sd8 test      # all host and simulation tests
make -C firmware/targets/sd8 help      # list of targets
```

| Target | What it checks |
|---|---|
| `test-sg` | control plane in C against the reference model, random scenarios, every identity |
| `test-tunnel` | SD8 driver tunnel against the model used by the LV1 driver tests |
| `test-mode` | selector, MAC address, LED patterns |
| `test-preamp`, `test-audioprog`, `test-servo` | gain mapping and messages, audio configuration, clock tracking |
| `test-audioswitch` | configuration switch: every audio register write with its sample time, nothing cut before the switch |
| `test-mac`, `test-audio`, `test-adda`, `test-mcu`, `test-dna` | one test bench per gateware block |
| `test-rmii` | Ethernet sampling instant against a PHY whose outputs are unknown while they may change |
| `test-cpu` | same program on the host and on the simulated processor |
| `test-top` | complete gateware and firmware against a simulated network and controller; `bascule`: packets on the wire across two configuration switches |
| `test-pont-flash` | read-only flash bridge against a flash model |

A passing simulation is not a hardware result. Label it **Simulated** in documents and change descriptions.

## Processor program only

```sh
make -C firmware/targets/sd8 fw
make -C firmware/targets/sd8 fw RATES=4
```

This produces `fw.hex` and `fw1.hex`, which the FPGA build embeds. It also checks that the program fits in 20 KB of
ROM and leaves 2 KB of stack.

## FPGA image through a remote ISE host

ISE 14.7 usually runs on a separate Windows machine. The script
[`build_remote.sh`](../../toolchains/xilinx-ise/build_remote.sh) builds the program, copies the sources over SSH, runs
ISE there and brings back the image and the reports.

```sh
ISE_HOST=user@build-host ISE_KEY=/path/to/private_key make firmware DEVICE=sd8
```

| Variable | Meaning |
|---|---|
| `ISE_HOST` | SSH account and host of the ISE machine, **required** |
| `ISE_KEY` | private key, if not your SSH default; password authentication is not used |
| `ISE_DIR` | working directory on the ISE machine. **It is deleted and recreated at each build** |
| `ISE_LICENSE`, `ISE_SETTINGS` | optional: licence file and ISE settings script on the ISE machine |
| `OUT` | local result directory. **It is deleted and recreated at each build** |
| `RATES` | announced sample rates: 2 (default: 44.1 and 48 kHz) or 4 (adds 88.2 and 96 kHz, without audio) |
| `VARIANT` | empty for the normal image; `no-preamps` keeps gain relays and 48 V disabled in logic |
| `CROSS` | prefix of the RISC-V compiler |

The `ISE_*` values can also be kept in `toolchains/xilinx-ise/local.env`, copied from
[`local.env.example`](../../toolchains/xilinx-ise/local.env.example). The environment wins over the file. Never commit
`local.env`. Use a different `ISE_DIR` and `OUT` for each simultaneous build. A build takes a few minutes. The SSH server must
accept Windows commands, and the account needs a writable working directory.

## FPGA image on a local Windows machine

[`ise/build.bat`](../../firmware/targets/sd8/ise/build.bat) runs the whole flow on one flat directory.

1. Build the program to get `fw.hex` and `fw1.hex`.
2. Copy into one empty directory: every `.v` file of `rtl/`, `rtl/cpu/`, `rtl/eth/`, `rtl/mcu/` and `rtl/audio/`,
   `ise/top.prj`, `ise/top.xst`, `constraints/sd8.ucf` **renamed to** `top.ucf`, `fw.hex` and `fw1.hex`. Do not
   include `rtl/pont_flash/`: it is a separate design.
3. Point the script to your installation and licence, then run it:

```bat
set ISE_SETTINGS=C:\Xilinx\14.7\ISE_DS\settings64.bat
set XILINXD_LICENSE_FILE=C:\path\to\your\Xilinx.lic
build.bat C:\path\to\flat-directory
```

The script prints `BUILD_OK` and leaves `top.bit` in that directory. On `BUILD_FAILED`, read the last log written:
`xst.log`, `ngd.log`, `map.log`, `par.log` or `bitgen.log`.

## Checks before using an image

1. Timing: `top.par` must state that all constraints are met. If not,
   [`par_seed.bat`](../../toolchains/xilinx-ise/par_seed.bat) repeats place and route with another cost table.
2. Ethernet port: `check_rmii.py`, run by the remote script, must print `RMII: ok`.
3. Size: [`image_size.py`](../../tools/firmware/image_size.py) prints bytes and pages. The remote script runs it.
   Status 3 means larger than any image proven on hardware (290 pages): do not program it without reading
   [Flash memory](../hardware/behringer/sd8/flash-memory.md).
4. Run the tests again for the commit that was built.

## First run on hardware

- Read the [safety notes](../hardware/behringer/sd8/index.md#safety) and keep a known good image ready.
- For an unproven preamplifier change, start with the disabled-preamplifier variant and nothing on the inputs.
- Program over USB, remove the USB cable, power-cycle, then connect port A to an isolated network.
- Read the status over JTAG:

```sh
python3 tools/diagnostics/sd8_read.py
```

Expect the signature to be recognised, the DCM locked, the processor running, 48,000 or 44,100 Hz from the PLL, and no
error from the controller. If the signature is missing, first check that the USB cable was unplugged at power-up.

The script assumes an FT232R adapter wired as shown in [JTAG
header](../hardware/behringer/sd8/index.md#jtag-header-x4).
