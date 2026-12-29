#!/bin/sh
# Build the S16 bitstream with ISE 14.7 on a Windows computer reached by SSH.
#
#   toolchains/xilinx-ise/build_s16_remote.sh
#
# Configuration: local.env next to this script, or the environment (see local.env.example).
# The work folder defaults to C:\openstagebox\s16 unless ISE_DIR is set (environment or local.env);
# give S16 its own ISE_DIR when local.env names the SD8 folder, to build both in parallel.
#   OUT       results (default build/firmware/s16/ise)
#   RATES     2 (default) or 4: sample rates announced to the network
#   IDENTITY  empty: S16 and STG-1608, chosen by the output range in register 0x0E; D: test image
#   FWDEFS    extra firmware definitions, for a test image
# Produces flash.bit, for the USB update mode, and top.bit (start-up on the JTAG clock) with top.svf for volatile
# JTAG loading: top.bit must not be written to the flash memory. Same placed and routed design in both.
set -e
. "$(dirname "$0")/remote.sh"
ise_config 'C:\openstagebox\s16'
cd "$(dirname "$0")/../.."
T=firmware/targets/s16
OUT="${OUT:-build/firmware/s16/ise}"
S=$OUT/src
rm -rf "$OUT"
mkdir -p "$S"
make -s -C $T/fw B="$(cd "$OUT" && pwd)/fw" IDENTITY="${IDENTITY:-}" RATES="${RATES:-2}" FWDEFS="${FWDEFS:-}"
cp $T/rtl/top.v $T/rtl/soc.v $T/rtl/dna.v $T/rtl/front_meter.v $T/rtl/cpu/rv32i.v $T/rtl/eth/*.v $T/rtl/mcu/*.v $T/rtl/audio/*.v \
   $T/ise/top.prj $T/ise/top.xst $T/ise/build.bat $T/ise/impact_svf.txt "$S"/
cp $T/constraints/s16.ucf "$S"/top.ucf
cp "$OUT"/fw/fw.hex "$OUT"/fw/fw1.hex "$S"/     # ISE reads them next to the sources
ise_build flash.bit bitgen_flash.log top.bit top.svf top.par top.twr top_min.twr top_pad.txt top.syr xst.log ngd.log map.log par.log trce.log bitgen.log impact.log top_map.mrp
# The loop through the PHY is not covered by the constraints: refuse an unsafe image.
python3 toolchains/xilinx-ise/check_rmii.py "$OUT"
