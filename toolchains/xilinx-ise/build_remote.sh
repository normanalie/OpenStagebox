#!/bin/sh
# Build the SD8 bitstream with ISE 14.7 on a Windows computer reached by SSH.
#
#   toolchains/xilinx-ise/build_remote.sh [IDENTITY]
#
# Configuration: local.env next to this script, or the environment (see local.env.example).
#   OUT       results (default build/firmware/sd8/ise); use another OUT and ISE_DIR to build in parallel
#   RATES     2 (default) or 4: sample rates announced to the network
#   VARIANT   no-preamps: preamplifier outputs hard-wired off, for a first converter board test
#   IDENTITY  empty: SD8 and IOX chosen by the output selector; D: test image
#   FWDEFS    extra firmware definitions, for a test image: -DSG_MAX_TX=1 -DSG_MAX_RX=1 lowers the stream limits
set -e
. "$(dirname "$0")/remote.sh"
ise_config 'C:\openstagebox\sd8'
cd "$(dirname "$0")/../.."
T=firmware/targets/sd8
OUT="${OUT:-build/firmware/sd8/ise}"
S=$OUT/src
rm -rf "$OUT"
mkdir -p "$S"
make -s -C $T/fw B="$(cd "$OUT" && pwd)/fw" IDENTITY="${1:-}" RATES="${RATES:-2}" FWDEFS="${FWDEFS:-}"
cp $T/rtl/top.v $T/rtl/soc.v $T/rtl/dna.v $T/rtl/cpu/rv32i.v $T/rtl/eth/*.v $T/rtl/mcu/*.v $T/rtl/audio/*.v \
   $T/ise/top.prj $T/ise/top.xst $T/ise/build.bat "$S"/
cp $T/constraints/sd8.ucf "$S"/top.ucf
cp "$OUT"/fw/fw.hex "$OUT"/fw/fw1.hex "$S"/     # ISE reads them next to the sources
case "${VARIANT:-}" in
    "") ;;
    no-preamps)
        sed -i.orig "s/parameter SANS_PRE = 0/parameter SANS_PRE = 1/" "$S"/top.v
        rm -f "$S"/top.v.orig
        grep -q "parameter SANS_PRE = 1" "$S"/top.v || { echo "variant not applied" >&2; exit 1; } ;;
    *) echo "unknown VARIANT $VARIANT" >&2; exit 2 ;;
esac
ise_build top.bit top.par top.twr top_min.twr top_pad.txt top.syr xst.log ngd.log map.log par.log trce.log bitgen.log top_map.mrp
# The loop through the PHY is not covered by the constraints: refuse an unsafe image.
python3 toolchains/xilinx-ise/check_rmii.py "$OUT"
# Size written to flash and limits: docs/hardware/behringer/sd8/flash-memory.md
python3 tools/firmware/image_size.py "$OUT"/top.bit
