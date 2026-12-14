#!/bin/sh
# Build the read-only flash bridge (firmware/targets/sd8/rtl/pont_flash) with ISE on a Windows
# computer reached by SSH. Result: pont_flash.svf, loaded by tools/diagnostics/sd8_flash_bridge.py.
# Configuration: as build_remote.sh; OUT defaults to build/firmware/sd8/flash-bridge.
set -e
. "$(dirname "$0")/remote.sh"
ise_config 'C:\openstagebox\sd8_flash_bridge'
cd "$(dirname "$0")/../.."
T=firmware/targets/sd8
OUT="${OUT:-build/firmware/sd8/flash-bridge}"
S=$OUT/src
rm -rf "$OUT"
mkdir -p "$S"
cp $T/rtl/pont_flash/pont_flash.v $T/ise/pont_flash/* $T/constraints/pont_flash.ucf "$S"/
ise_build pont_flash.bit pont_flash.svf pont_flash.par pont_flash_pad.txt pont_flash.syr xst.log \
          ngd.log map.log par.log bitgen.log impact.log pont_flash_map.mrp
