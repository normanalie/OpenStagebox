@echo off
rem Build the S16 gateware (XC3S1400A-FT256): flash.bit for the USB update mode, top.bit and top.svf for volatile JTAG loading.
rem Usage (Windows, ISE 14.7): build.bat <flat folder: sources, top.ucf, top.prj, top.xst, impact_svf.txt, fw.hex, fw1.hex>
rem Optional variables: ISE_SETTINGS, XILINXD_LICENSE_FILE.
setlocal
if "%ISE_SETTINGS%"=="" set ISE_SETTINGS=C:\Xilinx\14.7\ISE_DS\settings64.bat
call %ISE_SETTINGS% >nul
cd /d %1
set PART=xc3s1400a-ft256-4
xst -ifn top.xst -ofn top.syr >xst.log 2>&1 || goto :err
ngdbuild -p %PART% -uc top.ucf top.ngc top.ngd >ngd.log 2>&1 || goto :err
map -p %PART% -w -o top_map.ncd top.ngd top.pcf >map.log 2>&1 || goto :err
par -w top_map.ncd top.ncd top.pcf >par.log 2>&1 || goto :err
trce -v 20 -u 20 top.ncd top.pcf -o top.twr >trce.log 2>&1 || goto :err
rem Shortest delays, for check_rmii.py.
trce -v 1 -u 1 -s min top.ncd top.pcf -o top_min.twr >trce_min.log 2>&1 || goto :err
rem Same placed and routed design twice. First for the flash memory, with the options of the SD8 (start-up on CCLK).
bitgen -w -g ConfigRate:25 -g DriveDone:Yes -g Compress -g UnusedPin:Pulldown top.ncd flash.bit top.pcf >bitgen_flash.log 2>&1 || goto :err
rem Then for JTAG loading: start-up on the JTAG clock, never to be written to flash.
rem DONE driven, compressed bitstream, unused pins pulled down.
bitgen -w -g StartUpClk:JtagClk -g DriveDone:Yes -g Compress -g UnusedPin:Pulldown top.ncd top.bit top.pcf >bitgen.log 2>&1 || goto :err
impact -batch impact_svf.txt >impact.log 2>&1 || goto :err
if not exist top.svf goto :err
echo BUILD_OK %1
exit /b 0
:err
echo BUILD_FAILED %1
exit /b 1
