# Embedded and cross compilers

| Compiler | For | Version used for the current release |
|---|---|---|
| RISC-V GCC, `rv32i` / `ilp32` | processor program in the FPGA | 16.1.0 |
| mingw-w64 GCC, `x86_64-w64-mingw32` | LV1 driver | 16.2.0 |

Another version can give a different, still correct, binary. The release script then refuses the LV1 driver, because
its hash is pinned. Set `CROSS` for another RISC-V prefix, see
[firmware build and test](../../docs/developer/firmware-build-and-test.md).
