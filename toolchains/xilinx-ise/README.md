# Xilinx ISE 14.7

Runs ISE on a Windows computer reached by SSH. ISE is not distributed here: install it with your own account and
licence. Copy `local.env.example` to `local.env` (ignored by Git) and fill it in.

| File | Role |
|---|---|
| `build_remote.sh` | SD8 bitstream |
| `build_s16_remote.sh` | S16 bring-up bitstream and SVF, for volatile JTAG loading only |
| `build_flash_bridge_remote.sh` | read-only JTAG bridge to the configuration memory |
| `par_seed.bat` | place and route again with another cost table |
| `remote.sh` | shared functions |

The work folder on that computer is **deleted** at every build. Details:
[firmware build and test](../../docs/developer/firmware-build-and-test.md).
